"""scripts/render_clips.py — renders a tiny job with ffmpeg (skipped when ffmpeg is missing)."""
import base64
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs ffmpeg")
def test_render_job(tmp_path):
    vid = tmp_path / "m.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25", "-f", "lavfi",
                    "-i", "sine=frequency=440", "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(vid)], check=True)
    ov = tmp_path / "ov.png"   # a full-frame transparent overlay, like the ones the Tagger exports
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black@0.0:s=320x180,format=rgba",
                    "-frames:v", "1", str(ov)], check=True)
    url = "data:image/png;base64," + base64.b64encode(ov.read_bytes()).decode()
    job = {"kind": "pitchside_render_v1", "name": "t", "height": 180, "title_seconds": 1.0, "footer_png": url,
           "clips": [{"title": "a", "video": "m.mp4", "start": 1, "end": 4, "title_png": url,
                      "draws": [{"t": 2.0, "hold": 1.5, "png": url}]}]}
    jp = tmp_path / "t.render.json"
    jp.write_text(json.dumps(job))
    out = tmp_path / "t.mp4"
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "render_clips.py"), str(jp), "--out", str(out)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)],
                             capture_output=True, text=True).stdout)
    assert 5.0 < d < 6.2   # 1 s title + 3 s clip + 1.5 s freeze
