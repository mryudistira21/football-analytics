"""Download a match video from YouTube with yt-dlp, ready for the Tagger.

Light on CPU, memory and disk by default:
  * 480p minimum and 720p maximum by default; resolution is prioritized for
    player tracking, ball detection and shirt-number OCR.
  * No FPS cap by default. At the same resolution, H.264, lower FPS, AAC and
    MP4 are preferred when available.
  * --start/--end trims WITHOUT re-encoding: the cut snaps to the nearest
    keyframe (usually within a few seconds), so the CPU stays idle.
    Add --exact only if you need frame-precise cuts (re-encodes, slower).
  * Checks free disk space before downloading.
  * --crop auto removes black bars (only needed for screen recordings).

YOUTUBE CLIENT FALLBACK
  YouTube serves different formats to different "player clients" (web, mweb,
  tv, ...), and it A/B-tests them: the "SABR-only" experiment strips the
  downloadable https formats from a client for a whole session, which yt-dlp
  reports as "formats have been skipped as they are missing a URL". Pinning a
  single client therefore fails as soon as that client is in the experiment.
  This script probes clients in order and uses the first one that actually
  offers a format between --min-height and --height:
      YT_PLAYER_CLIENTS (if set) -> default -> mweb -> web_safari (HLS)
      -> tv,tv_simply -> android_vr -> all
  Set YT_NO_CLIENT_FALLBACK=1 to try only YT_PLAYER_CLIENTS.
  `--list` prints which heights each client offers, for diagnosing.

WHERE VIDEOS GO
  Outside the repo, so the editor never indexes them. Order of preference:
  --out, then the FOOTBALL_VIDEO_DIR environment variable, then a sibling
  "football-video" folder next to the repo.
    setx FOOTBALL_VIDEO_DIR D:\\Video-Bola-Analis     (then open a NEW window)

JAVASCRIPT RUNTIME
  YouTube now needs a JS runtime for some formats. Install Deno once:
      winget install DenoLand.Deno
  and the yt-dlp extras:  pip install -U "yt-dlp[default]"
  Node or Bun also work if Deno isn't there; the script picks what it finds.

Usage:
    python src/download_match.py URL --name persiba_vs_gresik
    python src/download_match.py URL --start 17:00 --end 37:00 --name test20
    python src/download_match.py URL --min-height 480 --height 720
    python src/download_match.py URL --list
For personal analysis only: the footage belongs to the league or broadcaster.
"""
from __future__ import annotations
import argparse
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
REPO = Path(__file__).resolve().parent.parent
DEFAULT_OUT = Path(os.environ.get("FOOTBALL_VIDEO_DIR") or REPO.parent / "football-video")

# Tried in order after YT_PLAYER_CLIENTS. "default" = yt-dlp's own current pick;
# web_safari serves HLS (m3u8) formats, which the SABR experiment leaves alone;
# "all" is the slow last resort.
DEFAULT_CLIENT_PLANS: list[list[str]] = [
    ["default"], ["mweb"], ["web_safari"], ["tv", "tv_simply"], ["android_vr"], ["all"],
]


def to_seconds(t: str) -> float:
    secs = 0.0
    for p in t.strip().split(":"):
        secs = secs * 60 + float(p)
    return secs


def js_runtimes() -> dict:
    """Use whichever JS runtime is installed (yt-dlp only enables Deno by default)."""
    for name in ("deno", "node", "bun"):
        if shutil.which(name):
            return {name: {}}
    return {}


def client_plans() -> list[list[str]]:
    """YT_PLAYER_CLIENTS first (if set), then the fallbacks, without duplicates."""
    plans: list[list[str]] = []
    env = os.environ.get("YT_PLAYER_CLIENTS", "")
    if env.strip():
        plans.append([c.strip() for c in env.split(",") if c.strip()])
    if os.environ.get("YT_NO_CLIENT_FALLBACK") != "1" or not plans:
        plans += DEFAULT_CLIENT_PLANS
    seen: set[tuple[str, ...]] = set()
    out: list[list[str]] = []
    for p in plans:
        if p and tuple(p) not in seen:
            seen.add(tuple(p))
            out.append(p)
    return out


def format_selector(min_height: int, height: int, fps: int) -> str:
    # Enforce the quality floor and maximum resolution. Do not silently fall back
    # to 360p when the source has no format at or above min_height.
    h = f"[height>={min_height}][height<={height}]"
    if fps:  # user explicitly requested an FPS cap
        f = f"[fps<={fps}]"
        return f"bv*{h}{f}+ba/b{h}{f}/bv*{h}+ba/b{h}"
    return f"bv*{h}+ba/b{h}"


# Pick, among streams allowed by the selector: the resolution closest to the
# preferred height (the largest at or below it, else the smallest above it), then
# H.264 (a same-res H.264 beats VP9), then lower fps (smaller files), then AAC/mp4.
def format_sort(height: int) -> list[str]:
    return [f"res:{height}", "vcodec:h264", "+fps", "acodec:aac", "ext:mp4:m4a"]


FORMAT_SORT = format_sort(720)   # kept for callers that import the old constant


def video_heights(info: dict) -> list[int]:
    """Heights of the video formats a client actually offers (SABR-stripped ones are already gone)."""
    return sorted({
        int(f["height"])
        for f in (info.get("formats") or [])
        if f.get("vcodec") not in (None, "none") and f.get("height")
    })


def short_error(e: BaseException) -> str:
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(e)).strip().splitlines()[0] if str(e).strip() else type(e).__name__
    msg = re.sub(r"^ERROR:\s*", "", msg)
    msg = re.sub(r"^\[youtube\]\s*[\w-]+:\s*", "", msg)
    return msg[:160]


def estimate_bytes(info: dict) -> float | None:
    fmts = info.get("requested_formats") or [info]
    total = 0.0
    for f in fmts:
        size = f.get("filesize") or f.get("filesize_approx")
        if not size:
            return None
        total += size
    return total


def gb(n: float) -> str:
    return f"{n / 1024**3:.2f} GB"


def resolve_output(info: dict, out_dir: Path, stem: str) -> Path | None:
    """The final merged file, not an intermediate video/audio component.

    yt-dlp's top-level `filepath` is set after merge + post-processing; a
    `requested_downloads` entry can still point at a component. Try both, then
    fall back to the newest matching file actually on disk.
    """
    cands: list[str] = []
    rd = info.get("requested_downloads") or []
    if rd:
        cands += [rd[0].get("filepath"), rd[0].get("_filename")]
    cands += [info.get("filepath"), info.get("_filename")]
    for c in cands:
        if c and Path(c).exists():
            return Path(c)
    if "%" not in stem:
        hits = sorted(out_dir.glob(stem + ".*"), key=lambda p: p.stat().st_mtime, reverse=True)
        vids = [h for h in hits if h.suffix.lower() in (".mp4", ".mkv", ".webm", ".mov")]
        if vids or hits:
            return (vids or hits)[0]
    return None


def list_clients(yt_dlp, base_opts: dict, url: str, plans: list[list[str]]) -> int:
    """Diagnostic: which heights does each player client offer for this video?"""
    print(f"Video heights offered per YouTube client for {url}:")
    for plan in plans:
        label = ",".join(plan)
        opts = {**base_opts, "extractor_args": {"youtube": {"player_client": plan}},
                "quiet": True, "no_warnings": True}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                raw = ydl.extract_info(url, download=False, process=False)
            hs = video_heights(raw)
            print(f"  {label:<16} {', '.join(f'{h}p' for h in hs) or 'no video formats'}")
        except Exception as e:  # noqa: BLE001 - diagnostic: report and keep going
            print(f"  {label:<16} failed: {short_error(e)}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Download a match video for tagging.")
    ap.add_argument("url")
    ap.add_argument("--min-height", type=int, default=480, help="minimum video height (default 480)")
    ap.add_argument("--height", type=int, default=720, help="preferred (and by default maximum) video height (default 720)")
    ap.add_argument("--max-height", type=int, default=0,
                    help="accept up to this height when --height isn't offered (e.g. 1080 when a video has no 720p); "
                         "0 = same as --height. The closest to --height is picked.")
    ap.add_argument("--fps", type=int, default=0, help="max frame rate (0 = no cap; an FPS cap can exclude HD-only 60fps formats)")
    ap.add_argument("--start", help="start time mm:ss or hh:mm:ss (download only a part)")
    ap.add_argument("--end", help="end time mm:ss or hh:mm:ss")
    ap.add_argument("--exact", action="store_true", help="frame-precise cuts (re-encodes: slow, CPU-heavy)")
    ap.add_argument("--crop", default="none", help="'none' (default), 'auto', or w:h:x:y")
    ap.add_argument("--keep-original", action="store_true", help="keep the uncropped file after --crop")
    ap.add_argument("--threads", type=int, default=4, help="CPU threads when re-encoding (default 4)")
    ap.add_argument("--name", help="output file name without extension (default: video title)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help=f"output folder (default: {DEFAULT_OUT})")
    ap.add_argument("--cookies", type=Path, help="Netscape cookies.txt for YouTube "
                    "(gets past the 'confirm you're not a bot' check on datacenter IPs)")
    ap.add_argument("--list", action="store_true", help="show which heights each YouTube client offers, then exit")
    a = ap.parse_args()
    if a.min_height < 1 or a.min_height > a.height:
        ap.error("--min-height must be positive and <= --height")
    a.max_height = max(a.height, a.max_height or a.height)

    try:
        import yt_dlp
        from yt_dlp.utils import DownloadError
    except ImportError:
        print('yt-dlp is not installed. Run:  pip install -U "yt-dlp[default]"')
        return 1
    if shutil.which("ffmpeg") is None:
        print("ffmpeg was not found on PATH. Install it (winget install Gyan.FFmpeg) and open a new window.")
        return 1

    runtimes = js_runtimes()
    if not runtimes:
        print("Note: no JavaScript runtime found, so some YouTube formats may be missing.\n"
              "      Fix once with:  winget install DenoLand.Deno   (then open a new window)\n")
    base_opts: dict = {"js_runtimes": runtimes} if runtimes else {}
    base_opts["concurrent_fragment_downloads"] = 4   # fetch DASH fragments in parallel (much faster on Colab/Kaggle)
    if a.cookies:
        ck = a.cookies
        if ck.is_dir():   # a Kaggle dataset folder was passed: find the cookie file inside it
            files = [p for p in sorted(ck.rglob("*")) if p.is_file()]
            ck = next((p for p in files if "cookie" in p.name.lower()), None) \
                or next((p for p in files if p.suffix.lower() == ".txt"), None)
        if not ck or not ck.is_file():
            print(f"--cookies: no cookie file found at {a.cookies}")
            return 1
        # yt-dlp rewrites the cookie file when it closes; the source may be on a
        # read-only filesystem (e.g. a Kaggle /kaggle/input dataset), so work from
        # a writable copy. Unique per process so parallel downloads don't collide.
        import tempfile
        work_ck = Path(tempfile.gettempdir()) / f"yt_cookies_{os.getpid()}.txt"
        try:
            shutil.copyfile(ck, work_ck)
            base_opts["cookiefile"] = str(work_ck)
        except OSError:
            base_opts["cookiefile"] = str(ck)   # fall back to the original
        print(f"Using cookies from {ck}")

    plans = client_plans()
    if a.list:
        return list_clients(yt_dlp, base_opts, a.url, plans)

    out_dir: Path = a.out
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = a.name or "%(title).80B"
    opts = {
        **base_opts,
        "format": format_selector(a.min_height, a.max_height, a.fps),
        "format_sort": format_sort(a.height),
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / f"{stem}.%(ext)s"),
        "restrictfilenames": a.name is None,
        "noplaylist": True,
    }
    start = to_seconds(a.start) if a.start else 0.0
    end = to_seconds(a.end) if a.end else None
    if a.start or a.end:
        from yt_dlp.utils import download_range_func
        opts["download_ranges"] = download_range_func(None, [(start, end if end else float("inf"))])
        opts["force_keyframes_at_cuts"] = a.exact          # False = stream copy, no re-encode
        if a.exact:
            opts["external_downloader_args"] = {"ffmpeg_o": ["-threads", str(a.threads), "-preset", "veryfast"]}

    # Probe clients until one offers a format in [min_height, height] that the
    # selector accepts. extract_info(process=False) lists formats WITHOUT running
    # format selection, so a client with nothing in range doesn't abort the run.
    tried: list[tuple[str, list[int] | None, str]] = []
    chosen = None
    for plan in plans:
        label = ",".join(plan)
        ydl = yt_dlp.YoutubeDL({**opts, "extractor_args": {"youtube": {"player_client": plan}}})
        try:
            raw = ydl.extract_info(a.url, download=False, process=False)
        except DownloadError as e:
            tried.append((label, None, short_error(e)))
            ydl.close()
            print(f"-> client {label}: {short_error(e)}; trying the next client ...")
            continue
        hs = video_heights(raw)
        if not any(a.min_height <= h <= a.max_height for h in hs):
            tried.append((label, hs, "nothing in range"))
            ydl.close()
            print(f"-> client {label}: heights {', '.join(map(str, hs)) or 'none'} "
                  f"(none in {a.min_height}-{a.max_height}p); trying the next client ...")
            continue
        try:
            info = ydl.process_ie_result(raw, download=False)
        except DownloadError as e:
            tried.append((label, hs, short_error(e)))
            ydl.close()
            print(f"-> client {label}: {short_error(e)}; trying the next client ...")
            continue
        chosen = (ydl, info, label)
        break

    if chosen is None:
        print(f"\nNo YouTube client offered a {a.min_height}p-{a.max_height}p format for this video. Tried:")
        for label, hs, why in tried:
            heights = ", ".join(map(str, hs)) if hs else "-"
            print(f"  {label:<16} heights: {heights:<28} {why}")
        print("\nWhat to try:\n"
              "  * update yt-dlp (YouTube changes weekly):  pip install -U --pre \"yt-dlp[default]\"\n"
              "  * check the PO-token provider is running (Kaggle notebook setup cell)\n"
              "  * pass --cookies cookies.txt from a logged-in browser\n"
              "  * if every client tops out below the floor, the upload itself is low-res: "
              "lower --min-height")
        return 2

    ydl, info, label = chosen
    try:
        print(f"Using YouTube client: {label}")
        # Disk check before a single byte is written.
        est = estimate_bytes(info)
        duration = info.get("duration") or 0
        if est and duration and (a.start or a.end):
            span = (end or duration) - start
            est *= max(0.0, min(1.0, span / duration))
        free = shutil.disk_usage(out_dir).free
        if est:
            need = est * (2.1 if a.crop != "none" else 1.1)   # cropping briefly keeps two copies
            print(f"Estimated download {gb(est)}; free space on {out_dir.anchor or out_dir} {gb(free)}")
            if need > free:
                print(f"Not enough disk space (needs about {gb(need)}). Free some space or use --out on another drive.")
                return 1

        info = ydl.process_ie_result(info, download=True)
    finally:
        ydl.close()

    path = resolve_output(info, out_dir, stem)
    if not path or not path.exists():
        print("Download finished but the merged output file could not be located in", out_dir)
        return 1
    fps = info.get("fps")
    got_h = info.get("height") or 0
    print(f"\nSaved: {path}")
    if got_h and got_h < a.min_height:
        print(f"ERROR: the file is {got_h}p, below the {a.min_height}p minimum. Delete it and retry "
              "(update yt-dlp, check the PO-token provider, or pass --cookies).")
        return 3
    print(f"{info.get('width')}x{info.get('height')} @ {fps} fps, codec {info.get('vcodec')}, "
          f"{gb(path.stat().st_size)} (client {label})")
    over_fps = a.fps and fps and fps > a.fps + 1
    if over_fps:
        print(f"Note: YouTube had no {a.fps} fps stream at this height, so this is {fps} fps. "
              f"Add --crop auto, or --fps {a.fps} on a re-encode, to bring it down; "
              "the Tagger plays it fine either way.")

    if a.crop != "none":
        from crop_broadcast import crop_video, detect_crop
        crop = detect_crop(path) if a.crop == "auto" else a.crop
        if not crop:
            print("No black bars found: no crop needed.")
        else:
            cropped = path.with_name(path.stem + "_crop.mp4")
            cap = a.fps if over_fps else None   # re-encoding anyway: apply the fps cap too
            crop_video(path, cropped, crop, a.threads, cap)
            if not a.keep_original:
                path.unlink()
                cropped.rename(path)
                cropped = path
            print(f"Cropped to {crop}: {cropped}")

    print("\nIn the Tagger, click 'Choose video file' and pick this file.")
    if a.start and not a.exact:
        print("The cut snapped to the nearest keyframe, so the clip may begin a few seconds before "
              f"{a.start}. Read the scoreboard on the first frame for 'Match clock at video 0:00'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
