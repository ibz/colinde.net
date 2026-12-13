#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "faster-whisper",
#     "demucs",
#     "soundfile",
#     "numpy",
# ]
# ///
"""
Detect vocals, transcribe lyrics, and write a quality score into content/*.md.

Pipeline per episode:
  1. Demucs separates a vocals stem (htdemucs, CPU).
  2. Vocal-energy check -> instrumental vs has-lyrics.
  3. Instrumental  -> flag it, skip Whisper, score 0, empty lyrics block.
     Has lyrics     -> Whisper transcribes the ISOLATED VOCALS STEM (better than
                       the full mix), score reflects content density (not just
                       model confidence, which was inverted on instrumentals).

Idempotent and selective: pick episodes by audio filename or md name
(or --all). For each selected episode it OVERWRITES only:
  - the [extra] keys transcription_score, transcription_model, instrumental,
    vocal_energy
  - the body block between <!-- transcription:start --> / <!-- transcription:end -->
Everything else in the file (other frontmatter keys, ordering, comments, any body
text outside the markers) is left byte-for-byte untouched.

Run with uv (auto-installs deps from the inline metadata above):
  uv run transcribe.py manastirea-camarzani-colo-sus manastirea-camarzani-trei-pastori  # two episodes, by md name
  uv run transcribe.py manastirea_camarzani-colo_sus.mp3   # by audio filename
  uv run transcribe.py --all                   # everything
  uv run transcribe.py --all --only-missing    # resume: skip already-done
  uv run transcribe.py manastirea-camarzani-colo-sus --model medium # faster whisper, lower quality
  uv run transcribe.py manastirea-camarzani-colo-sus --dry-run      # run + print, write nothing

The htdemucs weights must be in ~/.cache/torch/hub/checkpoints/ (Demucs downloads
them on first use). Or, if executable: ./transcribe.py manastirea-camarzani-colo-sus
"""
import argparse
import datetime
import os
import re
import subprocess
import sys
import tempfile

CONTENT_DIR = "content"
AUDIO_DIR = "static/audio"
START = "<!-- transcription:start -->"
END = "<!-- transcription:end -->"
MANAGED_KEYS = ("transcription_score", "transcription_model", "instrumental", "vocal_energy")

# The lyric-correction invitation shown under real lyrics is no longer baked
# into each transcript; it lives once in the episode template (page.html) and
# renders only when the episode has lyrics.
PLACEHOLDERS = ("_(instrumental — no lyrics)_", "_(no lyrics detected)_")

# A track is "has lyrics" when the separated vocal stem is loud relative to the
# mix and present across enough of the track. Thresholds validated on a labeled
# sample (instrumentals read ~0% voiced; songs read 15-100%).
VOICED_MIN = 0.10
PEAK_MIN = 0.25

# Lines Whisper hallucinates over music/silence (lowercased substrings).
BOILERPLATE = (
    "mulțumit pentru vizionare", "mulțumesc pentru vizionare", "vă mulțumim",
    "vă mulțumesc", "nu uitați să vă abonați", "abonați-vă",
    "nu uitați să dați like", "dați like", "lăsați un comentariu",
    "distribuiți acest material", "material video", "rețele sociale",
    "facultatea de medicină", "muzica de intro", "subtitrare", "subtitrări",
    "subscribe", "thanks for watching", "like și abonați",
)
DROP_EXACT = ("muzica", "muzică", "muzică populară românească", "...", "")


# --------------------------------------------------------------------------- #
# Frontmatter / body surgery (no full re-serialization -> nothing else moves)
# --------------------------------------------------------------------------- #
def split_md(text):
    m = re.match(r"^\+\+\+\n(.*?)\n\+\+\+\n?(.*)$", text, re.S)
    if not m:
        raise ValueError("no +++ frontmatter")
    return m.group(1), m.group(2)


def parse_extra(fm_text):
    out = {}
    for ln in fm_text.splitlines():
        m = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.+?)\s*$", ln)
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"')
    return out


def _fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    return '"{}"'.format(str(v).replace('"', "'"))


def upsert_extra_keys(fm_text, kv):
    """Replace MANAGED_KEYS in-place if present, else append to end of [extra]."""
    lines = fm_text.split("\n")
    lines = [
        ln for ln in lines
        if (ln.split("=", 1)[0].strip() if "=" in ln else None) not in kv
    ]
    new = [f"{k} = {_fmt(v)}" for k, v in kv.items()]
    extra_i = next((i for i, ln in enumerate(lines) if ln.strip() == "[extra]"), None)
    if extra_i is None:
        if lines and lines[-1].strip():
            lines.append("")
        return "\n".join(lines + ["[extra]"] + new)
    end_i = len(lines)
    for j in range(extra_i + 1, len(lines)):
        if lines[j].lstrip().startswith("["):
            end_i = j
            break
    ins = end_i
    while ins > extra_i + 1 and not lines[ins - 1].strip():
        ins -= 1
    lines[ins:ins] = new
    return "\n".join(lines)


def upsert_toplevel_key(fm_text, key, value):
    """Set a top-level key (the region before the first [table]). Replaces in
    place if present, else inserts right after `date` (or `title`, or at the end
    of the top-level region). `value` is written verbatim (TOML dates unquoted)."""
    lines = fm_text.split("\n")
    tbl = next((i for i, l in enumerate(lines) if l.lstrip().startswith("[")), len(lines))
    head = [l for l in lines[:tbl]
            if (l.split("=", 1)[0].strip() if "=" in l else None) != key]
    anchor = None
    for i, l in enumerate(head):
        k = l.split("=", 1)[0].strip() if "=" in l else None
        if k in ("date", "title"):
            anchor = i + 1
    if anchor is None:
        anchor = len(head)
        while anchor > 0 and not head[anchor - 1].strip():
            anchor -= 1
    head[anchor:anchor] = [f"{key} = {value}"]
    return "\n".join(head + lines[tbl:])


def replace_body_block(body, lyrics_md):
    block = f"{START}\n{lyrics_md}\n{END}"
    if START in body and END in body:
        return re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: block, body, flags=re.S)
    base = body.strip()
    return (base + "\n\n" if base else "") + block + "\n"


def write_md(path, lyrics_lines, meta, dry_run=False):
    text = open(path, encoding="utf-8").read()
    fm, body = split_md(text)
    fm = upsert_extra_keys(fm, meta)
    if lyrics_lines:
        lyrics_md = "  \n".join(lyrics_lines)
    elif meta.get("instrumental"):
        lyrics_md = "_(instrumental — no lyrics)_"
    else:
        lyrics_md = "_(no lyrics detected)_"
    body = replace_body_block(body, lyrics_md)
    new_text = f"+++\n{fm}\n+++\n\n{body.lstrip(chr(10))}"
    # `updated` feeds the sitemap's <lastmod>, so only bump it when the episode
    # actually changed — a re-run that reproduces the same result leaves the
    # file (and its date) untouched.
    if new_text == text:
        return text
    fm = upsert_toplevel_key(fm, "updated", datetime.date.today().isoformat())
    new_text = f"+++\n{fm}\n+++\n\n{body.lstrip(chr(10))}"
    if not dry_run:
        open(path, "w", encoding="utf-8").write(new_text)
    return new_text


# --------------------------------------------------------------------------- #
# Audio + Demucs vocal separation / detection
# --------------------------------------------------------------------------- #
def load_audio(path, sr=44100):
    import numpy as np
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le",
         "-acodec", "pcm_f32le", "-ac", "2", "-ar", str(sr), "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2), sr


def _win_rms(x, sr, win=1.0):
    import numpy as np
    n = int(sr * win)
    if n <= 0 or len(x) < n:
        return np.array([np.sqrt(np.mean(x ** 2))]) if len(x) else np.array([0.0])
    return np.array([np.sqrt(np.mean(x[i:i + n] ** 2))
                     for i in range(0, len(x) - n + 1, n)])


def separate_and_detect(demucs_model, path, sr=44100):
    """Return (vocals_mono_44k, has_vocals, energy_ratio_pct, peak, voiced_frac)."""
    import numpy as np
    import torch
    from demucs.apply import apply_model

    audio, sr = load_audio(path, sr)
    wav = torch.from_numpy(audio.T.copy())
    ref = wav.mean(0)
    wav = (wav - ref.mean()) / (ref.std() + 1e-8)
    with torch.no_grad():
        sources = apply_model(demucs_model, wav[None], device="cpu", progress=False)[0]
    sources = sources * ref.std() + ref.mean()

    names = demucs_model.sources
    voc = sources[names.index("vocals")].mean(0).numpy()
    other = sum(sources[i].mean(0).numpy() for i, n in enumerate(names) if n != "vocals")
    mix = voc + other

    rv, rm = _win_rms(voc, sr), _win_rms(mix, sr)
    ev, eo = float(np.sum(voc ** 2)), float(np.sum(other ** 2))
    energy_pct = round(100 * ev / (ev + eo + 1e-12), 1)
    peak = float(np.percentile(rv, 95) / (np.percentile(rm, 95) + 1e-12))
    n = min(len(rv), len(rm))
    voiced = float(np.mean((rv[:n] / (rm[:n] + 1e-12)) > 0.30)) if n else 0.0
    has_vocals = voiced > VOICED_MIN and peak > PEAK_MIN
    return voc, sr, has_vocals, energy_pct, peak, voiced


# --------------------------------------------------------------------------- #
# Lyrics cleanup + content-based scoring
# --------------------------------------------------------------------------- #
def clean_segment(text):
    toks = [t for t in re.split(r"[,\s]+", text.strip()) if t]
    if len(toks) > 4 and len({re.sub(r"\W", "", t).lower() for t in toks}) <= 1:
        return f"{toks[0]} (×{len(toks)})"
    return text.strip()


def clean_lyrics(segments):
    lines = []
    for s in segments:
        t = s.text.strip()
        low = t.lower().strip(" .!?")
        if low in DROP_EXACT or any(b in low for b in BOILERPLATE):
            continue
        lines.append(clean_segment(t))
    return lines


def score_transcription(segments, lyrics_lines, voiced_seconds):
    """Content-aware score: confidence gated by how much real text was produced
    relative to how much singing is present. Few words over lots of singing
    (Whisper failed) -> low score, even if the few words were 'confident'."""
    if not segments:
        return 0
    total = sum(s.end - s.start for s in segments) or 1.0
    w_logprob = sum((s.end - s.start) * s.avg_logprob for s in segments) / total
    rep = sum((s.end - s.start) for s in segments if s.compression_ratio > 2.4) / total
    conf = max(0.0, min(1.0, (w_logprob + 1.2) / 1.2))

    words = sum(len(re.findall(r"\w+", ln)) for ln in lyrics_lines)
    # ~0.7 words/sec of singing == "full" coverage of the vocal content.
    expected = max(1.0, 0.7 * max(voiced_seconds, 1.0))
    coverage = min(1.0, words / expected)

    score = 100 * conf * coverage * (1 - 0.5 * rep)
    return round(max(0.0, min(100.0, score)))


# --------------------------------------------------------------------------- #
# Selection
# --------------------------------------------------------------------------- #
def build_index(content_dir):
    idx = []
    for name in sorted(os.listdir(content_dir)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(content_dir, name)
        try:
            fm, _ = split_md(open(path, encoding="utf-8").read())
        except (ValueError, OSError):
            continue
        idx.append((path, parse_extra(fm)))
    return idx


def select(idx, selectors):
    wanted = set(selectors)
    out = []
    for path, extra in idx:
        af = extra.get("audio_file", "")
        keys = {
            af,
            af[:-4] if af.endswith(".mp3") else af,
            os.path.basename(path), os.path.basename(path)[:-3],
        }
        if keys & wanted:
            out.append((path, extra))
    return out


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="Detect vocals, transcribe -> lyrics + score in .md")
    ap.add_argument("selectors", nargs="*", help="audio filename (with or without .mp3) or md name")
    ap.add_argument("--all", action="store_true", help="process every episode")
    ap.add_argument("--only-missing", action="store_true", help="skip already-processed episodes")
    ap.add_argument("--force", action="store_true",
                    help="also re-process episodes with transcription_manual_override = true")
    ap.add_argument("--model", default="large-v3", help="whisper model (default: large-v3)")
    ap.add_argument("--content-dir", default=CONTENT_DIR)
    ap.add_argument("--audio-dir", default=AUDIO_DIR)
    ap.add_argument("--dry-run", action="store_true", help="run but do not write")
    args = ap.parse_args()

    if not args.all and not args.selectors:
        ap.error("specify episode selectors or --all")

    idx = build_index(args.content_dir)
    targets = idx if args.all else select(idx, args.selectors)
    if not args.all:
        found = set()
        for p, e in targets:
            af = e.get("audio_file", "")
            md = os.path.basename(p)
            found |= {af, af.removesuffix(".mp3"), md, md.removesuffix(".md")}
        for s in args.selectors:
            if s not in found:
                print(f"  ! no episode matched selector: {s}", file=sys.stderr)
    if not targets:
        print("nothing to do", file=sys.stderr)
        return 1
    if args.only_missing:
        targets = [(p, e) for (p, e) in targets if START not in open(p, encoding="utf-8").read()]
        if not targets:
            print("all selected episodes already processed", file=sys.stderr)
            return 0

    # Protect hand-corrected transcriptions: skip episodes flagged
    # transcription_manual_override = true unless --force is given.
    if not args.force:
        protected = [(p, e) for (p, e) in targets
                     if e.get("transcription_manual_override", "").lower() == "true"]
        for p, e in protected:
            print(f"  ~ skipping {os.path.basename(p)}: manual override "
                  f"(use --force to override)",
                  file=sys.stderr)
        targets = [(p, e) for (p, e) in targets
                   if e.get("transcription_manual_override", "").lower() != "true"]
        if not targets:
            print("nothing to do — all selected episodes are manual-override protected",
                  file=sys.stderr)
            return 0

    print("Loading demucs (htdemucs, CPU)...", flush=True)
    from demucs.pretrained import get_model
    demucs_model = get_model("htdemucs")
    demucs_model.eval()
    whisper = None  # lazy: only load if a vocal track shows up

    failures = 0
    for n, (path, extra) in enumerate(targets, 1):
        audio = os.path.join(args.audio_dir, extra.get("audio_file", ""))
        base = os.path.basename(path)
        ep = base.removesuffix(".md")
        if not os.path.isfile(audio):
            print(f"[{n}/{len(targets)}] ep {ep}: MISSING audio {audio}", file=sys.stderr)
            failures += 1
            continue

        print(f"[{n}/{len(targets)}] ep {ep}: separating {audio} ...", flush=True)
        voc, sr, has_vocals, energy_pct, peak, voiced = separate_and_detect(demucs_model, audio)

        if not has_vocals:
            meta = {"transcription_score": 0, "transcription_model": args.model,
                    "instrumental": True, "vocal_energy": energy_pct}
            write_md(path, [], meta, dry_run=args.dry_run)
            tag = "DRY-RUN" if args.dry_run else "written"
            print(f"           INSTRUMENTAL (vocal {energy_pct}%, voiced {voiced*100:.0f}%) "
                  f"-> skip whisper, score 0 -> {tag} {base}", flush=True)
            continue

        if whisper is None:
            print(f"           loading whisper {args.model} ...", flush=True)
            from faster_whisper import WhisperModel
            whisper = WhisperModel(args.model, device="cpu", compute_type="int8")

        # Transcribe the isolated vocals stem (write temp wav; faster-whisper
        # decodes/resamples it via av — avoids torchaudio's torchcodec backend).
        import soundfile as sf
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tmp = tf.name
        try:
            sf.write(tmp, voc, sr)
            segments, info = whisper.transcribe(
                tmp, language="ro", beam_size=5, condition_on_previous_text=False,
                no_speech_threshold=0.4, log_prob_threshold=-0.7,
                compression_ratio_threshold=2.0, temperature=[0.0, 0.2, 0.4],
                word_timestamps=True, hallucination_silence_threshold=2.0,
                vad_filter=False,
            )
            segs = list(segments)
        finally:
            os.unlink(tmp)

        lyrics = clean_lyrics(segs)
        voiced_seconds = voiced * info.duration
        score = score_transcription(segs, lyrics, voiced_seconds)
        meta = {"transcription_score": score, "transcription_model": args.model,
                "instrumental": False, "vocal_energy": energy_pct}
        write_md(path, lyrics, meta, dry_run=args.dry_run)
        tag = "DRY-RUN" if args.dry_run else "written"
        print(f"           HAS LYRICS (vocal {energy_pct}%), score {score}/100, "
              f"{len(lyrics)} lines -> {tag} {base}", flush=True)

    print(f"Done. {len(targets) - failures} ok, {failures} failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
