#!/usr/bin/env python3
"""Download match videos for one or more rounds, into per-round folders.

Wraps src/download_match.py (same yt-dlp setup, cookie-free player-client
rotation; best quality between --min-height and --height, any codec/fps, by default). Files land in:

    <out>/Pekan N/<GROUP>_<home>_vs_<away>[_babak1|_babak2].mp4

so you can drop each "Pekan N" folder straight into your Drive
"Analisis Video Bola" folder.

MODES
  (default)    one file per match = the FULL video.
  --halves     TWO files per match, babak 1 and babak 2: downloads the full video once
               (fast, parallel fragments), then cuts both halves with ffmpeg stream copy
               (seconds, no re-encode) and deletes the full file (--keep-full to keep it).
               --sections = old behaviour (yt-dlp section download: slow, no progress bar).
               Cut at the config's
               period times (keyframe cut, no re-encode — fast, no GPU).
  --half first|second   just one half.

Examples
--------
  python scripts/download_round.py 8 --halves            # both halves, every match in Pekan 8
  python scripts/download_round.py 8 --group B --halves  # both halves, Group B only (4 matches)
  python scripts/download_round.py 8                     # full videos, every match
  python scripts/download_round.py all --team BTL --halves

Already-downloaded files are SKIPPED by checking <out> (the folder you pass with
--out) — NOT your Drive. If you download to /content on Colab and copy to Drive
afterwards, a blank Drive will not stop a re-run from skipping, because the check
looks at /content. Use --redownload to force.

Full matches are ~1-2 GB each at 720p; a half is roughly half that.
By default, only formats from 480p through 720p are accepted.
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
def round_num(r):
    m = re.search(r"\d+", r or "")
    return m.group() if m else r

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rounds", help='round number(s): "8", "8,9", or "all"')
    ap.add_argument("--group", help="filter to one group: A, B or C")
    ap.add_argument("--team", help="filter to matches involving this short code, e.g. BTL")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"base output folder (default {DEFAULT_OUT})")
    ap.add_argument("--min-height", type=int, default=480, help="minimum video height (default 480)")
    ap.add_argument("--height", type=int, default=720, help="preferred / maximum video height (default 720)")
    ap.add_argument("--max-height", type=int, default=0, help="accept up to this height when --height isn't offered (e.g. 1080); 0 = --height")
    ap.add_argument("--fps", type=int, default=0, help="max fps (0 = no cap; an FPS cap can exclude HD-only 60fps formats)")
    ap.add_argument("--halves", action="store_true", help="download BOTH halves as separate files")
    ap.add_argument("--half", choices=["first", "second"], help="download only one half")
    ap.add_argument("--redownload", action="store_true", help="re-download even if the file exists")
    ap.add_argument("--sections", action="store_true", help="with --halves/--half: let yt-dlp download only each section (slow; old behaviour)")
    ap.add_argument("--keep-full", action="store_true", help="with --halves: keep the full video next to the halves")
    ap.add_argument("--cookies", type=Path, help="optional cookies.txt if a video is age/region gated")
    ap.add_argument("--dry-run", action="store_true", help="list what would download, do nothing")
    a = ap.parse_args()
    if a.min_height < 1 or a.min_height > a.height:
        ap.error("--min-height must be positive and <= --height")

    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    matches = cfg["matches"] if isinstance(cfg, dict) else cfg
    want = None if a.rounds.lower() == "all" else {round_num(f"Pekan {x.strip()}") for x in a.rounds.split(",")}

    # which parts to grab per match
    if a.halves:
        parts = [("first", "_babak1", "1"), ("second", "_babak2", "2")]
    elif a.half:
        parts = [(a.half, "_babak1" if a.half == "first" else "_babak2", "1" if a.half == "first" else "2")]
    else:
        parts = [(None, "", None)]  # full video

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
    total = len(jobs) * len(parts)
    kind = "both halves" if a.halves else (a.half + " half" if a.half else "full video")
    print(f"{len(jobs)} match(es) x {len(parts)} part = {total} file(s) to download ({kind}) into {a.out}\n")

    def secs(t):
        x = 0.0
        for q in str(t).strip().split(":"):
            x = x * 60 + float(q)
        return x

    def cut(src, start, end, dst):
        """Stream-copy one half out of the full video (starts at the keyframe just before `start`)."""
        tmp = dst.with_suffix(".part.mp4")
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{secs(start):.2f}", "-i", str(src),
               "-t", f"{secs(end) - secs(start):.2f}", "-c", "copy", "-avoid_negative_ts", "make_zero",
               "-movflags", "+faststart", str(tmp)]
        rc = subprocess.run(cmd).returncode
        if rc == 0 and tmp.exists() and tmp.stat().st_size > 0:
            tmp.replace(dst)
            return True
        tmp.unlink(missing_ok=True)
        return False

    ok = skip = fail = 0
    for rn, m, h, aw in jobs:
        if parts[0][2] and not a.sections:
            # fast path: one full download, then cut the half/halves locally
            out_dir = a.out / f"Pekan {rn}"
            name0 = f"{m.get('group','?')}_{h}_vs_{aw}"
            label0 = f"Pekan {rn} · {m.get('group','?')} · {m['home']} vs {m['away']}"
            todo = [(half, suffix, k) for half, suffix, k in parts
                    if a.redownload or not (out_dir / f"{name0}{suffix}.mp4").exists()]
            for half, suffix, k in parts:
                if (half, suffix, k) not in todo:
                    print(f"  ✓ already in {out_dir.name}/: {name0}{suffix}.mp4  (use --redownload to force)"); skip += 1
            if not todo:
                continue
            missing = [k for _, _, k in todo if not (m.get("periods") or {}).get(k)]
            for k in missing:
                print(f"  ! no period times for {label0} [babak{k}], skipping this half"); fail += 1
            todo = [t for t in todo if t[2] not in missing]
            if not todo:
                continue
            if a.dry_run:
                for _, suffix, _ in todo:
                    print(f"  would download + cut: {label0} -> {out_dir / (name0 + suffix + '.mp4')}")
                continue
            full_dir = out_dir / "_full"
            full = full_dir / f"{name0}.mp4"
            print(f"\n▶ {label0} [full video, then cut {len(todo)} half/halves]")
            if not full.exists() or a.redownload:
                cmd = [sys.executable, str(DL), m["video_url"], "--out", str(full_dir), "--name", name0,
                       "--min-height", str(a.min_height), "--height", str(a.height),
                       "--max-height", str(a.max_height or a.height), "--fps", str(a.fps)]
                if a.cookies:
                    cmd += ["--cookies", str(a.cookies)]
                rc = subprocess.run(cmd).returncode
                if rc != 0 or not full.exists():
                    fail += len(todo); print(f"  ! FAILED (exit {rc}): {label0}"); continue
            for half, suffix, k in todo:
                per = m["periods"][k]
                dst = out_dir / f"{name0}{suffix}.mp4"
                if cut(full, per[0], per[1], dst):
                    ok += 1; print(f"  ✓ cut babak {k} ({per[0]}–{per[1]}) -> {dst.name}")
                else:
                    fail += 1; print(f"  ! could not cut babak {k} of {label0} (is ffmpeg installed?)")
            if not a.keep_full:
                full.unlink(missing_ok=True)
                try:
                    full_dir.rmdir()
                except OSError:
                    pass
            continue
        out_dir = a.out / f"Pekan {rn}"
        name0 = f"{m.get('group','?')}_{h}_vs_{aw}"
        label0 = f"Pekan {rn} · {m.get('group','?')} · {m['home']} vs {m['away']}"
        for half, suffix, perkey in parts:
            target = out_dir / f"{name0}{suffix}.mp4"
            label = label0 + (f" [{suffix[1:]}]" if suffix else " [full]")
            if target.exists() and not a.redownload:
                print(f"  ✓ already in {out_dir.name}/: {target.name}  (use --redownload to force)")
                skip += 1; continue
            cmd = [sys.executable, str(DL), m["video_url"], "--out", str(out_dir),
                   "--name", name0 + suffix, "--min-height", str(a.min_height),
                   "--height", str(a.height), "--max-height", str(a.max_height or a.height), "--fps", str(a.fps)]
            if a.cookies:
                cmd += ["--cookies", str(a.cookies)]
            if perkey:
                per = m.get("periods", {}).get(perkey)
                if not per:
                    print(f"  ! no period times for {label}, skipping this half"); fail += 1; continue
                cmd += ["--start", per[0], "--end", per[1]]
            if a.dry_run:
                print(f"  would download: {label} -> {target}"); continue
            print(f"\n▶ {label}")
            rc = subprocess.run(cmd).returncode
            if rc == 0:
                ok += 1
            else:
                fail += 1; print(f"  ! FAILED (exit {rc}): {label}")

    print(f"\nDone. downloaded {ok}, skipped {skip}, failed {fail}  (of {total}).")
    if fail:
        print("Some downloads FAILED — usually YouTube's bot wall on a datacenter IP. "
              "Pass --cookies cookies.txt (see the Colab notebook) and re-run; skips are free.")
    print(f"Folders are under: {a.out}  (one 'Pekan N' per round).")
    return 0 if fail == 0 else 2

if __name__ == "__main__":
    sys.exit(main())
