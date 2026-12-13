#!/usr/bin/env bash
#
# generate.sh — incrementally turn new videos in an input folder into MP3s and
# matching Zola content .md files. Safe to re-run: it only ever ADDS episodes.
#
# Usage: ./generate.sh [INPUT_DIR] [AUDIO_DIR] [CONTENT_DIR]
#   Defaults: INPUT_DIR=./input  AUDIO_DIR=./static/audio  CONTENT_DIR=./content
#
# For each video NOT yet in CONTENT_DIR it produces:
#   - AUDIO_DIR/<author>-<song>.mp3  e.g. manastirea_camarzani-colo_sus.mp3
#   - CONTENT_DIR/<slug>.md          front matter with audio_file = that name
#
# A video counts as "already imported" when some CONTENT_DIR/*.md carries its
# YouTube id (youtube_id, taken from the "[id]" yt-dlp puts in the filename) or,
# for files without one, its filename (source_file). Existing .md and .mp3
# files are never modified, so URLs, audio names, lyrics and hand edits are
# stable.
#
# audio_file is a bare file name: the templates prefix it with media_prefix
# (https://colinde.net/media/<name>.mp3) and transcribe.py joins it onto
# AUDIO_DIR.
#
# If a video's audio is already MP3 it is copied losslessly (stream copy),
# otherwise it is re-encoded to MP3 at the highest-quality VBR setting (-q:a 0).
#
# Per-track settings live in TRACKS_FILE (default ./tracks.tsv), keyed by
# YouTube id, so they apply again whenever an episode is regenerated:
#   <youtube_id> TAB <trim seconds> TAB <author> TAB <title>
# trim cuts that many seconds off the start of the MP3 (e.g. a spoken intro);
# author/title (with diacritics) replace what the filename gives. Empty fields
# keep the default (no trim / filename-derived). Lines starting with # are
# comments. Slugs and MP3 names are ASCII-folded, so they come out the same
# with or without diacritics.

set -euo pipefail

INPUT_DIR="${1:-./input/}"
AUDIO_DIR="${2:-./static/audio}"
CONTENT_DIR="${3:-./content}"
TRACKS_FILE="${TRACKS_FILE:-./tracks.tsv}"

# Video/audio extensions to look for (case-insensitive).
EXTENSIONS=(mp4 mkv mov avi webm flv m4v wmv mpg mpeg ts m4a opus)

for bin in ffmpeg ffprobe perl; do
    if ! command -v "$bin" >/dev/null 2>&1; then
        echo "Error: $bin is not installed." >&2
        exit 1
    fi
done

if [[ ! -d "$INPUT_DIR" ]]; then
    echo "Error: input directory '$INPUT_DIR' does not exist." >&2
    exit 1
fi

mkdir -p "$AUDIO_DIR" "$CONTENT_DIR"

# Run ffprobe with the given args; print its stdout. On failure, report
# ffprobe's error output and abort.
probe() {
    local out err rc=0
    err="$(mktemp)"
    out="$(ffprobe -v error "$@" 2>"$err")" || rc=$?
    if [[ $rc -ne 0 ]]; then
        echo "Error: ffprobe failed (exit $rc) on '${*: -1}':" >&2
        sed 's/^/    /' "$err" >&2
        rm -f "$err"
        exit 1
    fi
    rm -f "$err"
    printf '%s' "$out"
}

# Format a number of seconds as MM:SS or HH:MM:SS.
format_duration() {
    local total=${1%.*}            # strip fractional part
    local h=$((total / 3600))
    local m=$(((total % 3600) / 60))
    local s=$((total % 60))
    if [[ $h -gt 0 ]]; then
        printf '%d:%02d:%02d' "$h" "$m" "$s"
    else
        printf '%d:%02d' "$m" "$s"
    fi
}

# YouTube id from a yt-dlp filename stem: the trailing "[xxxxxxxxxxx]".
youtube_id() {
    if [[ "$1" =~ \[([A-Za-z0-9_-]{11})\][[:space:]]*$ ]]; then
        printf '%s' "${BASH_REMATCH[1]}"
    fi
}

# Derive the full title from a filename stem (split_author then separates a
# leading "Choir - " into the author field):
#   - drop a "(05⧸23)" track number ("⧸" is U+29F8, yt-dlp's stand-in for "/")
#   - keep only the part before any other "⧸", if present
#   - drop anything between [ ] brackets
#   - collapse leftover whitespace and trim
make_title() {
    local t
    t="$(printf '%s' "$1" | sed -E 's/\([0-9]+⧸[0-9]+\)//g')"
    t="${t%%⧸*}"
    printf '%s' "$t" | sed -E 's/\[[^]]*\]//g; s/[[:space:]]+/ /g; s/^ //; s/ $//'
}

# Split a "Choir - Song" title at the FIRST " - " (or " – " / " — "): sets
# globals AUTHOR="Choir" and SONG="Song". Without a separator (or with an
# empty side) AUTHOR is empty and SONG is the whole title.
split_author() {
    AUTHOR=""
    SONG="$1"
    local sep pos best=-1 bsep=""
    for sep in " - " " – " " — "; do
        if [[ "$1" == *"$sep"* ]]; then
            pos="${1%%"$sep"*}"; pos=${#pos}
            if (( best < 0 || pos < best )); then best=$pos; bsep="$sep"; fi
        fi
    done
    (( best < 0 )) && return 0
    local a="${1:0:best}" b="${1:best+${#bsep}}"
    if [[ -n "${a// /}" && -n "${b// /}" ]]; then
        AUTHOR="$a"
        SONG="$b"
    fi
}

# Derive the .md filename slug from a (already cleaned) title:
#   - anything between ( ) or { } dropped
#   - diacritics reduced to their ASCII base letter (é -> e, ž -> z, ...)
#   - any other non-ASCII character (emoji, ...) dropped
#   - lowercased
#   - commas stripped
#   - anything else outside [a-z0-9] (spaces, apostrophes, quotes, stray
#     brackets, ...) replaced by a hyphen; repeated/edge hyphens collapsed
make_slug() {
    local s
    s="$(printf '%s' "$1" | sed -E 's/\([^)]*\)//g; s/\{[^}]*\}//g')"
    s="$(printf '%s' "$s" | perl -CSDA -MUnicode::Normalize \
        -pe '$_=NFD($_); s/\p{M}//g; s/[^\x00-\x7F]//g')"
    s="${s,,}"
    s="${s//,/}"
    printf '%s' "$s" | sed -E 's/[^a-z0-9]+/-/g; s/^-//; s/-$//'
}

# Audio file stem from author and song: ASCII-folded, lowercased, every run of
# other characters (spaces, apostrophes, hyphens, ...) turned into "_", then
# "<author>-<song>" -- so the only "-" is the author/song separator. With no
# author it is just "<song>".
audio_part() {
    printf '%s' "$1" | perl -CSDA -MUnicode::Normalize \
        -pe '$_=NFD($_); s/\p{M}//g; $_=lc; s/[^a-z0-9]+/_/g; s/^_+|_+$//g'
}
make_audio_name() {
    local a s
    a="$(audio_part "$1")"
    s="$(audio_part "$2")"
    if [[ -n "$a" ]]; then printf '%s-%s' "$a" "$s"; else printf '%s' "$s"; fi
}

# Escape a string for a TOML basic string.
toml_escape() {
    local s="${1//\\/\\\\}"
    printf '%s' "${s//\"/\\\"}"
}

# --- Per-track settings (tracks.tsv) --------------------------------------
declare -A meta_trim meta_author meta_title
if [[ -f "$TRACKS_FILE" ]]; then
    n=0
    while IFS= read -r line || [[ -n "$line" ]]; do
        n=$((n + 1))
        line="${line%$'\r'}"
        [[ -z "${line//[[:space:]]/}" || "$line" == \#* ]] && continue
        # Split on single tabs by hand: `read` with IFS=tab would merge empty
        # fields (tab is IFS whitespace), shifting author into trim.
        id="${line%%$'\t'*}";       line="${line#"$id"}"; line="${line#$'\t'}"
        trim="${line%%$'\t'*}";     line="${line#"$trim"}"; line="${line#$'\t'}"
        m_author="${line%%$'\t'*}"; line="${line#"$m_author"}"; line="${line#$'\t'}"
        m_title="$line"
        if [[ -n "$trim" && ! "$trim" =~ ^[0-9]+(\.[0-9]+)?$ ]]; then
            echo "Error: $TRACKS_FILE line $n: trim '$trim' is not a number of seconds." >&2
            exit 1
        fi
        meta_trim[$id]="$trim"
        meta_author[$id]="$m_author"
        meta_title[$id]="$m_title"
    done < "$TRACKS_FILE"
fi

# --- What is already imported, and which audio names are taken -----------
declare -A known_ids known_files known_audio known_aliases
shopt -s nullglob
for md in "$CONTENT_DIR"/*.md; do
    while IFS= read -r line; do
        if [[ "$line" =~ ^youtube_id\ =\ \"(.*)\"$ ]]; then
            known_ids[${BASH_REMATCH[1]}]=1
        elif [[ "$line" =~ ^source_file\ =\ \"(.*)\"$ ]]; then
            known_files[${BASH_REMATCH[1]}]=1
        elif [[ "$line" =~ ^audio_file\ =\ \"(.*)\.mp3\"$ ]]; then
            known_audio[${BASH_REMATCH[1]}]=1
        elif [[ "$line" =~ ^aliases\ =\ \[(.*)\]$ ]]; then
            # aliases = ["/old-slug/", ...] -> old-slug
            rest="${BASH_REMATCH[1]}"
            while [[ "$rest" =~ \"/?([^\"/]+)/?\"(.*) ]]; do
                known_aliases[${BASH_REMATCH[1]}]=1
                rest="${BASH_REMATCH[2]}"
            done
        fi
    done < "$md"
done
# An MP3 without a .md still holds its name.
for mp3 in "$AUDIO_DIR"/*.mp3; do
    known_audio[$(basename "$mp3" .mp3)]=1
done
shopt -u nullglob

# --- Collect the videos ----------------------------------------------------
find_args=()
for i in "${!EXTENSIONS[@]}"; do
    [[ $i -gt 0 ]] && find_args+=(-o)
    find_args+=(-iname "*.${EXTENSIONS[$i]}")
done
# Sorted by name with a pinned collation, so when two new videos collide on a
# name, which one gets the "_2" is the same regardless of the caller's locale.
SORT_LOCALE="en_US.UTF-8"
if ! locale -a 2>/dev/null | grep -qix 'en_US\.utf-\?8'; then
    echo "Error: locale $SORT_LOCALE is not available (see 'locale -a')." >&2
    exit 1
fi
mapfile -d '' -t videos < <(find -L "$INPUT_DIR" -maxdepth 1 -type f \( "${find_args[@]}" \) -print0 | LC_ALL="$SORT_LOCALE" sort -z)

added=0
skipped=0
today="$(date +%Y-%m-%d)"

for video in "${videos[@]}"; do
    base="$(basename "$video")"
    stem="${base%.*}"
    yid="$(youtube_id "$stem")"

    if [[ -n "$yid" && -n "${known_ids[$yid]:-}" ]] || [[ -z "$yid" && -n "${known_files[$base]:-}" ]]; then
        skipped=$((skipped + 1))
        continue
    fi

    echo "$base"

    codec="$(probe -select_streams a:0 \
        -show_entries stream=codec_name -of csv=p=0 "$video")"
    if [[ -z "$codec" ]]; then
        echo "    -> no audio stream found, skipping."
        continue
    fi

    split_author "$(make_title "$stem")"
    author="$AUTHOR"
    title="$SONG"
    trim=""
    if [[ -n "$yid" ]]; then
        [[ -n "${meta_author[$yid]:-}" ]] && author="${meta_author[$yid]}"
        [[ -n "${meta_title[$yid]:-}" ]] && title="${meta_title[$yid]}"
        trim="${meta_trim[$yid]:-}"
    fi
    song="$title"
    # Slug = "<author>-<song>" (e.g. manastirea-camarzani-colo-sus), or just
    # the song without an author.
    if [[ -n "$author" ]]; then
        slug="$(make_slug "$author $title")"
    else
        slug="$(make_slug "$title")"
    fi
    if [[ -z "$slug" ]]; then
        echo "Error: '$base' gives an empty slug; rename the file." >&2
        exit 1
    fi
    # Slug already taken (the same author + song imported before): the
    # existing one keeps the bare name, this one gets -2, -3, ... and a
    # matching " (2)", " (3)", ... on the title. A section folder (e.g.
    # content/colinde/ for the /colinde/ list) and an old URL kept as a page's
    # redirect (aliases) also hold their URL.
    slug_taken() {
        [[ -e "$CONTENT_DIR/$1.md" || -d "$CONTENT_DIR/$1" || -n "${known_aliases[$1]:-}" ]]
    }
    if slug_taken "$slug"; then
        k=2
        while slug_taken "$slug-$k"; do k=$((k + 1)); done
        title="$title ($k)"
        slug="$slug-$k"
    fi
    md="$CONTENT_DIR/$slug.md"

    # Audio name taken (same author + song already imported): add _2, _3, ...
    audio="$(make_audio_name "$author" "$song")"
    if [[ -n "${known_audio[$audio]:-}" ]]; then
        k=2
        while [[ -n "${known_audio[${audio}_$k]:-}" ]]; do k=$((k + 1)); done
        audio="${audio}_$k"
    fi
    known_audio[$audio]=1
    out="$AUDIO_DIR/$audio.mp3"
    tmp="$AUDIO_DIR/.$audio.part.mp3"

    # Trim: -ss after -i is output seeking, i.e. exact (decodes up to the cut).
    cut=()
    if [[ -n "$trim" && "$trim" != "0" ]]; then
        cut=(-ss "$trim")
        echo "    -> cutting the first ${trim}s."
    fi
    if [[ "$codec" == "mp3" ]]; then
        echo "    -> audio is mp3, copying losslessly."
        ffmpeg -nostdin -loglevel error -y -i "$video" "${cut[@]}" -vn -acodec copy "$tmp"
    else
        echo "    -> audio is $codec, re-encoding to mp3 (-q:a 0)."
        ffmpeg -nostdin -loglevel error -y -i "$video" "${cut[@]}" -vn -q:a 0 "$tmp"
    fi
    mv "$tmp" "$out"
    echo "    -> wrote $out"

    # Duration of the MP3 as written (i.e. after any trim).
    secs="$(probe -show_entries format=duration -of csv=p=0 "$out")"
    if [[ "$secs" =~ ^[0-9] ]]; then
        duration="$(format_duration "$secs")"
    else
        duration="0:00"
    fi

    if [[ -n "$yid" ]]; then
        source_line="youtube_id = \"$yid\""
        known_ids[$yid]=1
    else
        source_line="source_file = \"$(toml_escape "$base")\""
        known_files[$base]=1
    fi

    author_line=""
    [[ -n "$author" ]] && author_line="author = \"$(toml_escape "$author")\""$'\n'

    cat > "$md" <<EOF
+++
title = "$(toml_escape "$title")"
date = $today

[extra]
${author_line}audio_file = "$audio.mp3"
duration = "$duration"
$source_line
+++
EOF
    echo "    -> wrote $md"
    added=$((added + 1))
done

if [[ "${#videos[@]}" -eq 0 ]]; then
    echo "No video files found in '$INPUT_DIR'."
else
    echo "Done. Added $added, already imported $skipped."
fi
