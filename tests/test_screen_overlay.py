"""Track B screen rows for the Tagger's video overlay: format, homography scaling, chunk combine."""
import gzip
import importlib.util
import pathlib
import sys

import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except ImportError as e:   # heavy tracking deps (supervision, cv2) are not installed everywhere
        pytest.skip(f"{name} needs {e.name}")
    return mod


def test_screen_lines_format_and_homography():
    tv = _load("track_video")
    # pixel -> pitch: x_m = px / 10, y_m = py / 10
    M = np.diag([0.1, 0.1, 1.0])
    rows = tv.screen_lines(12.345, [[100, 200, 140, 300]], [7], ["p"], ["h"], 100000, 1280, 720,
                           ball_box=[630, 350, 650, 370], matrix=M)
    assert rows[0] == "12.35,100007,p,h,94,417,31,139"
    assert rows[1].startswith("12.35,0,b,u,500,500,")
    h = [float(v) for v in rows[2].split(",")[2:]]
    H = np.array(h).reshape(3, 3)
    # per-mille (500, 500) is pixel (640, 360) -> pitch (64, 36)
    p = H @ np.array([500.0, 500.0, 1.0])
    assert np.allclose(p[:2] / p[2], [64.0, 36.0])


def test_combine_screen_swaps_teams(tmp_path):
    rm = _load("run_match")
    run = tmp_path
    (run / "chunks").mkdir()
    chunks = [{"k": 0, "period": 1, "start": 0, "end": 10}, {"k": 1, "period": 2, "start": 3000, "end": 3010}]
    for c, body in zip(chunks, ["1.00,5,p,h,1,2,3,4\n1.00,H,1,0,0,0,1,0,0,0,1\n", "3001.00,100005,g,a,5,6,7,8\n"]):
        with gzip.open(run / "chunks" / (rm.chunk_name("m", c) + ".screen.csv.gz"), "wt") as f:
            f.write("t,tid,k,team,cx,by,w,h\n" + body)
    n = rm.combine_screen(run, "m", chunks, True, run / "m_screen.csv.gz")
    assert n == 3
    lines = gzip.open(run / "m_screen.csv.gz", "rt").read().splitlines()
    assert lines[0] == "t,tid,k,team,cx,by,w,h"
    assert lines[1] == "1.00,5,p,a,1,2,3,4" and lines[2].startswith("1.00,H,") and lines[3] == "3001.00,100005,g,h,5,6,7,8"
