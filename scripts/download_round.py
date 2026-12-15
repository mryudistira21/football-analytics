#!/usr/bin/env python3
"""Download every match video for one or more rounds, into per-round folders.

Wraps src/download_match.py (same yt-dlp setup, cookie-free player-client
rotation, 720p/30fps H.264 by default). Files land in:

    <out>/Pekan N/<GROUP>_<home>_vs_<away>.mp4

so you can drop each "Pekan N" folder straight into your Drive
"Analisis Video Bola" folder.

Examples
--------
  # this week's round, all groups, into the default video folder:
  python scripts/download_round.py 8

  # rounds 8 and 9, Group B only, straight into your Drive:
  python scripts/download_round.py 8,9 --group B --out "G:/My Drive/Analisis Video Bola"

  # just PERSIBA's matches across all rounds:
  python scripts/download_round.py all --team BTL

Already-downloaded files are skipped. Full matches are large (~1-2 GB each at
720p); use --height 480 for smaller files, or --first / --second for one half.
"""
import argparse, json, os, re, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CFG = REPO / "matches" / "persiba_2026-27.json"
DL = REPO / "src" / "download_match.py"
DEFAULT_OUT = Path(os.environ.get("FOOTBALL_VIDEO_DIR") or REPO.parent / "football-video")

SHORT = {  # display name -> short, for tidy filenames
    "persiba bantul": "BTL", "gresik united fc": "GRS", "gresik united": "GRS",
    "persika karanganyar": "PKA", "putra sang fajar fc": "PSF", "persinga ngawi": "PNG",
    "persibangga purbalingga": "PBG", "persibo bojonegoro": "PBO", "persipa": "PIP",
    "persipa pati": "PIP", "batavia fc": "BAT", "persitara jakarta utara": "PJU",
    "persikota kota tangerang": "PKO", "pekanbaru fc": "PKB", "persekat": "PKT",
    "pesik kuningan": "PSK", "persikotas nusantara": "PKN", "perseden denpasar": "PSD",
    "persekabpas": "PKP", "donggala united fc": "DON", "persikutim patriot united": "PKU",
    "pasuruan united": "PSU", "persipani paniai": "PPI", "persinab fc": "PNB",
    "ps ngada": "NGA", "ps. ngada": "NGA",
}
def short(nm):
    return SHORT.get(nm.strip().lower(), re.sub(r"[^A-Za-z]", "", nm)[:4].upper())
def sane(s):
    return re.sub(r"[^A-Za-z0-9]+", "", s)

def round_num(r):
    m = re.search(r"\d+", r or "")
    return m.group() if m else r

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rounds", help='round number(s): "8", "8,9", or "all"')
    ap.add_argument("--group", help="filter to one group: A, B or C")
    ap.add_argument("--team", help="filter to matches involving this short code, e.g. BTL")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"base output folder (default {DEFAULT_OUT})")
    ap.add_argument("--height", type=int, default=720, help="max height (480/720/1080, default 720)")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--half", choices=["first", "second"], help="download only one half (needs period times)")
    ap.add_argument("--cookies", type=Path, help="optional cookies.txt if a video is age/region gated")
    ap.add_argument("--dry-run", action="store_true", help="list what would download, do nothing")
    a = ap.parse_args()

    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    matches = cfg["matches"] if isinstance(cfg, dict) else cfg
    want = None if a.rounds.lower() == "all" else {round_num(f"Pekan {x.strip()}") for x in a.rounds.split(",")}

    jobs = []
    for m in matches:
        rn = round_num(m.get("round", ""))
        if want is not None and rn not in want:
            continue
        if a.group and m.get("group") != a.group:
            continue
        h, aw = short(m["home"]), short(m["away"])
        if a.team and a.team.upper() not in (h, aw):
            continue
        url = m.get("video_url", "")
        if not str(url).startswith("http"):
            print(f"  skip (no link): Pekan {rn} {h} vs {aw}")
            continue
        jobs.append((rn, m, h, aw))

    if not jobs:
        print("No matches matched those filters."); return 1
    print(f"{len(jobs)} match video(s) to download into {a.out}\n")

    ok = skip = fail = 0
    for rn, m, h, aw in jobs:
        out_dir = a.out / f"Pekan {rn}"
        name = f"{m.get('group','?')}_{h}_vs_{aw}"
        suffix = {"first": "_babak1", "second": "_babak2"}.get(a.half, "")
        target = out_dir / f"{name}{suffix}.mp4"
        label = f"Pekan {rn} · {m.get('group','?')} · {m['home']} vs {m['away']}"
        if target.exists():
            print(f"  ✓ already have: {target.name}"); skip += 1; continue
        if a.dry_run:
            print(f"  would download: {label} -> {target}"); continue
        cmd = [sys.executable, str(DL), url, "--out", str(out_dir), "--name", name + suffix,
               "--height", str(a.height), "--fps", str(a.fps)]
        if a.cookies:
            cmd += ["--cookies", str(a.cookies)]
        if a.half:
            per = m.get("periods", {}).get("1" if a.half == "first" else "2")
            if not per:
                print(f"  ! no period times for {label}, skipping half"); fail += 1; continue
            cmd += ["--start", per[0], "--end", per[1]]
        print(f"\n▶ {label}")
        rc = subprocess.run(cmd).returncode
        if rc == 0:
            ok += 1
        else:
            fail += 1; print(f"  ! failed (exit {rc}): {label}")

    print(f"\nDone. downloaded {ok}, skipped {skip}, failed {fail}.")
    print(f"Folders are under: {a.out}  (one 'Pekan N' per round — move them into your Drive).")
    return 0 if fail == 0 else 2

if __name__ == "__main__":
    sys.exit(main())
