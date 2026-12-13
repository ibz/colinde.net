#!/usr/bin/env python3
"""The keyword database for colinde.net: keywords.tsv, fed from Semrush pastes.

keywords.tsv has one row per keyword (exact spelling, so "colinde de crăciun"
and "colinde de craciun" are separate rows, as Semrush counts them):

    keyword  volume  kd  intent  seeds  first_seen  last_seen

`seeds` lists every paste the keyword came from; volume, KD and intent are
from the newest paste.

Usage:
    # merge a paste (Keyword Magic Tool, copied from the results table):
    python3 keywords.py add "colinde versuri" < paste.txt
    python3 keywords.py add "colinde versuri" --date 2026-12-13 < paste.txt

    # query:
    python3 keywords.py list                       # everything, by volume
    python3 keywords.py list --max-kd 15           # easiest
    python3 keywords.py list --grep versuri --min-vol 100
    python3 keywords.py list --by-kd --md          # Markdown table, easiest first
    python3 keywords.py stats

Paste format: one value per line, per keyword: keyword / intent letters
(I, N, C, T; one or more lines) / volume / KD / CPC / last update. A "Selected:0"
header and cut-off last rows (no CPC / update) are fine.
"""
import argparse
import csv
import datetime
import os
import re
import sys

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "keywords.tsv")
FIELDS = ["keyword", "volume", "kd", "intent", "seeds", "first_seen", "last_seen"]
INTENT = {"I": "info", "N": "nav", "C": "comm", "T": "trans"}


def parse(lines):
    rows, cur, nums = [], None, []

    def flush():
        if cur is not None:
            rows.append({
                "keyword": cur["kw"],
                "volume": int(nums[0].replace(",", "")) if nums else "",
                "kd": int(float(nums[1])) if len(nums) > 1 else "",
                "intent": "/".join(cur["intent"]),
            })

    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("Selected:"):
            continue
        if line in INTENT:
            if cur is not None:
                cur["intent"].append(INTENT[line])
        elif re.fullmatch(r"[\d,]+(\.\d+)?", line):
            nums.append(line)
        elif re.fullmatch(r"\d+ (month|week|day)s?", line):
            pass
        else:
            flush()
            cur, nums = {"kw": line, "intent": []}, []
    flush()
    return rows


def load():
    if not os.path.exists(DB):
        return {}
    with open(DB, newline="", encoding="utf-8") as f:
        return {r["keyword"]: r for r in csv.DictReader(f, delimiter="\t")}


def save(db):
    rows = sorted(db.values(), key=lambda r: (-int(r["volume"] or 0), r["keyword"]))
    tmp = DB + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, DB)


def cmd_add(a):
    pasted = parse(sys.stdin)
    if not pasted:
        sys.exit("Nothing parsed from stdin.")
    db = load()
    new = updated = 0
    for p in pasted:
        old = db.get(p["keyword"])
        if old is None:
            db[p["keyword"]] = {**p, "seeds": a.seed, "first_seen": a.date, "last_seen": a.date}
            new += 1
            continue
        seeds = [s for s in old["seeds"].split(", ") if s]
        if a.seed not in seeds:
            seeds.append(a.seed)
        old["seeds"] = ", ".join(seeds)
        if a.date >= old["last_seen"]:
            for k in ("volume", "kd", "intent"):
                if p[k] != "":
                    old[k] = p[k]
            old["last_seen"] = a.date
        updated += 1
    save(db)
    print(f'"{a.seed}" ({a.date}): {len(pasted)} rows, {new} new, '
          f'{updated} already known. Database: {len(db)} keywords.')


def cmd_list(a):
    rows = list(load().values())
    if a.grep:
        rx = re.compile(a.grep, re.I)
        rows = [r for r in rows if rx.search(r["keyword"])]
    if a.max_kd is not None:
        rows = [r for r in rows if r["kd"] != "" and int(r["kd"]) <= a.max_kd]
    if a.min_vol is not None:
        rows = [r for r in rows if int(r["volume"] or 0) >= a.min_vol]
    key = (lambda r: (int(r["kd"]) if r["kd"] != "" else 999, -int(r["volume"] or 0))) if a.by_kd \
        else (lambda r: (-int(r["volume"] or 0), r["keyword"]))
    rows.sort(key=key)
    if a.md:
        print("| keyword | volume | KD | intent |\n|---|---:|---:|---|")
        for r in rows:
            vol = f"{int(r['volume']):,}" if r["volume"] != "" else ""
            print(f"| {r['keyword']} | {vol} | {r['kd']} | {r['intent']} |")
    else:
        for r in rows:
            print(f"{int(r['volume'] or 0):>7,}  {r['kd']:>3}  {r['keyword']}")
    print(f"\n{len(rows)} keywords.", file=sys.stderr)


def cmd_stats(_):
    rows = list(load().values())
    print(f"{len(rows)} keywords")
    for lo, hi in [(0, 14), (15, 19), (20, 24), (25, 29), (30, 100)]:
        band = [r for r in rows if r["kd"] != "" and lo <= int(r["kd"]) <= hi]
        vol = sum(int(r["volume"] or 0) for r in band)
        print(f"  KD {lo:>2}–{hi:<3} {len(band):>4} keywords, {vol:>8,} searches/month")
    seeds = {}
    for r in rows:
        for s in r["seeds"].split(", "):
            seeds[s] = seeds.get(s, 0) + 1
    print("seeds: " + "; ".join(f"{s} ({n})" for s, n in sorted(seeds.items())))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add", help="merge a Semrush paste from stdin")
    p.add_argument("seed", help='what was searched, e.g. "colinde versuri"')
    p.add_argument("--date", default=datetime.date.today().isoformat())
    p.set_defaults(fn=cmd_add)
    p = sub.add_parser("list", help="query the database")
    p.add_argument("--grep")
    p.add_argument("--max-kd", type=int)
    p.add_argument("--min-vol", type=int)
    p.add_argument("--by-kd", action="store_true")
    p.add_argument("--md", action="store_true", help="Markdown table")
    p.set_defaults(fn=cmd_list)
    p = sub.add_parser("stats", help="totals per KD band and per seed")
    p.set_defaults(fn=cmd_stats)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
