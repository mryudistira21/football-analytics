#!/usr/bin/env python3
"""Render a Tagger playlist (…render.json from Clips → ⤓ Laptop render) into one MP4 with ffmpeg.

Each clip is cut from its video at full quality. Where a clip has a drawing, the video
freezes on that frame with the drawing on top for its hold time, then carries on.
A title card (if the job has one) opens each clip on its first frame.

    python scripts/render_clips.py "Playlist 1.render.json"
    python scripts/render_clips.py job.render.json --videos "D:/Video-Bola-Analis" --out talk.mp4 --height 1080

Videos are found by file name under --videos (searched recursively). Default search:
FOOTBALL_VIDEO_DIR, D:/Video-Bola-Analis, "G:/My Drive/Analisis Video Bola", ../football-video.
Needs ffmpeg + ffprobe on PATH (winget install ffmpeg).
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
FPS = 30


def video_dirs(extra: list[str]) -> list[pathlib.Path]:
    c = [*extra, os.environ.get("FOOTBALL_VIDEO_DIR", ""), "D:/Video-Bola-Analis", "G:/My Drive/Analisis Video Bola",
         str(ROOT.parent / "football-video"), str(pathlib.Path.home() / "Videos")]
    return [pathlib.Path(p) for p in c if p and pathlib.Path(p).is_dir()]


def find_video(name: str, dirs: list[pathlib.Path], job_dir: pathlib.Path) -> pathlib.Path | None:
    for d in [job_dir, *dirs]:
        hit = d / name
        if hit.is_file():
            return hit
    for d in dirs:
        for hit in d.rglob(name):
            if hit.is_file():
                return hit
    return None


def run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("ffmpeg failed:\n  " + " ".join(cmd) + "\n" + r.stderr[-1500:])


def png_file(data_url: str, path: pathlib.Path) -> pathlib.Path:
    path.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
    return path


def enc(height: int, crf: int) -> list[str]:
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2"]


def scale(height: int) -> str:
    return f"scale=-2:{height}:flags=bicubic,setsar=1,fps={FPS}"


def overlay_chain(base: str, ovs: list[int]) -> str:
    """Scale input 0 to the output height, then lay each overlay input (full-frame PNG) on top."""
    fc, cur = f"[{base}]scale=-2:{{H}}:flags=bicubic,setsar=1[b0]", "b0"
    for k, i in enumerate(ovs, 1):
        fc += f";[{i}:v][{cur}]scale2ref[o{k}][r{k}];[r{k}][o{k}]overlay=format=auto[b{k}]"
        cur = f"b{k}"
    return fc + f";[{cur}]fps={FPS},format=yuv420p[v]"


def segment(src: pathlib.Path, a: float, b: float, out: pathlib.Path, height: int, crf: int, has_audio: bool,
            footer: pathlib.Path | None = None) -> None:
    d = max(0.05, b - a)
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{a:.3f}", "-i", str(src), "-t", f"{d:.3f}"]
    n = 1
    if footer:
        cmd += ["-loop", "1", "-t", f"{d:.3f}", "-i", str(footer)]
        fi, n = n, n + 1
    if not has_audio:
        cmd += ["-f", "lavfi", "-t", f"{d:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
        ai = n
    if footer:
        cmd += ["-filter_complex", overlay_chain("0:v", [fi]).replace("{H}", str(height)), "-map", "[v]"]
    else:
        cmd += ["-vf", scale(height), "-map", "0:v:0"]
    cmd += ["-map", "0:a:0" if has_audio else f"{ai}:a:0", *enc(height, crf), "-t", f"{d:.3f}", str(out)]
    run(cmd)


def freeze(src: pathlib.Path, t: float, hold: float, overlay: pathlib.Path | None, out: pathlib.Path, height: int, crf: int,
           tmp: pathlib.Path, footer: pathlib.Path | None = None) -> None:
    frame = tmp / (out.stem + "_f.png")
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", str(frame)])
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-loop", "1", "-t", f"{hold:.3f}", "-i", str(frame)]
    ovs = [p for p in (overlay, footer) if p]
    for o in ovs:
        cmd += ["-loop", "1", "-t", f"{hold:.3f}", "-i", str(o)]
    cmd += ["-f", "lavfi", "-t", f"{hold:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    fc = overlay_chain("0:v", list(range(1, len(ovs) + 1))).replace("{H}", str(height))
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", f"{len(ovs) + 1}:a", *enc(height, crf), "-t", f"{hold:.3f}", str(out)]
    run(cmd)


def has_audio_stream(src: pathlib.Path) -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(src)],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", type=pathlib.Path)
    ap.add_argument("--videos", action="append", default=[], help="folder with the match videos (repeatable)")
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--height", type=int, help="output height (default: the job's, usually 720)")
    ap.add_argument("--crf", type=int, default=20, help="x264 quality, lower = better (default 20)")
    a = ap.parse_args()
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        sys.exit("ffmpeg / ffprobe not found — install with:  winget install ffmpeg   (then open a new window)")
    job = json.loads(a.job.read_text(encoding="utf-8"))
    if job.get("kind") != "pitchside_render_v1":
        sys.exit("That isn't a Tagger render job (…render.json)")
    height = a.height or int(job.get("height") or 720)
    out = a.out or a.job.with_name(a.job.name.replace(".render.json", "") + ".mp4")
    dirs = video_dirs(a.videos)
    clips = job.get("clips") or []
    missing = sorted({c["video"] for c in clips if not find_video(c["video"], dirs, a.job.parent)})
    if missing:
        print("Can't find these videos:", *missing, sep="\n  ")
        print("Searched:", *(str(d) for d in [a.job.parent, *dirs]), sep="\n  ")
        print("Pass the folder with --videos \"D:/path/to/videos\".")
        return 2
    with tempfile.TemporaryDirectory(prefix="render_") as td:
        tmp = pathlib.Path(td)
        parts: list[pathlib.Path] = []
        tsec = float(job.get("title_seconds") or 0)
        footer = png_file(job["footer_png"], tmp / "footer.png") if job.get("footer_png") else None
        for ci, c in enumerate(clips, 1):
            src = find_video(c["video"], dirs, a.job.parent)
            au = has_audio_stream(src)
            start, end = float(c["start"]), float(c["end"])
            print(f"[{ci}/{len(clips)}] {c.get('title', '')}  ({src.name} {start:.1f}–{end:.1f}s, {len(c.get('draws') or [])} drawing(s))")
            if tsec > 0 and c.get("title_png"):
                p = tmp / f"c{ci:03d}_00title.mp4"
                freeze(src, start, tsec, png_file(c["title_png"], tmp / f"c{ci:03d}_title.png"), p, height, a.crf, tmp, footer)
                parts.append(p)
            cur, k = start, 0
            for d in sorted(c.get("draws") or [], key=lambda d: d["t"]):
                t = min(max(float(d["t"]), start), end)
                if t - cur > 0.05:
                    p = tmp / f"c{ci:03d}_{k:02d}a.mp4"
                    segment(src, cur, t, p, height, a.crf, au, footer)
                    parts.append(p)
                p = tmp / f"c{ci:03d}_{k:02d}b.mp4"
                freeze(src, t, float(d.get("hold") or 3), png_file(d["png"], tmp / f"c{ci:03d}_{k:02d}.png"), p, height, a.crf, tmp, footer)
                parts.append(p)
                cur, k = t, k + 1
            if end - cur > 0.05:
                p = tmp / f"c{ci:03d}_{k:02d}z.mp4"
                segment(src, cur, end, p, height, a.crf, au, footer)
                parts.append(p)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
        run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
             "-movflags", "+faststart", str(out)])
    print(f"\nSaved {out}  ({out.stat().st_size / 1024 ** 2:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
