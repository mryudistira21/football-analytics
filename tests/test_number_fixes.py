"""Shirt-number fixes from the Tagger: option 1 (per number) and option 2 (per track)."""
import csv
import json
import os
import time

import pandas as pd

from scripts import number_fixes as nf
from scripts.player_physical import by_player

MID = "aaa_bbb_20261201"

OCR = [
    {"track_id": "1", "team": "home", "number": "6", "votes": "5", "confidence": "0.9"},
    {"track_id": "2", "team": "home", "number": "6", "votes": "3", "confidence": "0.7"},
    {"track_id": "3", "team": "away", "number": "3", "votes": "4", "confidence": "0.8"},
    {"track_id": "4", "team": "home", "number": "9", "votes": "1", "confidence": "0.4"},
    {"track_id": "5", "team": "away", "number": "10", "votes": "6", "confidence": "0.95"},
]

FIXES = {
    "schema": "number_fixes_v1", "match_id": MID,
    "numbers": [{"team": "home", "number": "6", "set": "16"},
                {"team": "away", "number": "3", "drop": True},
                {"team": "away", "number": "10", "set": "10"}],          # no change -> ignored
    "tracks": [{"track_id": 2, "set": "8", "team": "home"},              # beats the "6 -> 16" rule
               {"track_id": 5, "drop": True, "reason": "referee"},
               {"track_id": 77, "set": "11", "team": "away"}],           # OCR never read it
}


def _by_tid(rows):
    return {str(r["track_id"]): r for r in rows}


def test_parse_normalises_and_skips_no_change():
    f = nf.parse(FIXES, MID)
    assert [n["number"] for n in f["numbers"]] == ["6", "3"]
    assert f["numbers"][0] == {"team": "home", "number": "6", "set": "16", "team_to": "home"}
    assert {t["track_id"] for t in f["tracks"]} == {"2", "5", "77"}


def test_parse_rejects_other_match_and_empty():
    assert nf.parse(FIXES, "other_match") is None
    assert nf.parse({"numbers": [], "tracks": []}, MID) is None


def test_apply_track_beats_number_beats_ocr():
    rows = _by_tid(nf.apply(OCR, nf.parse(FIXES, MID)))
    assert rows["1"]["number"] == "16" and rows["1"]["fixed"] == "number"
    assert rows["1"]["confidence"] == "0.9"                      # a number rule only renames
    assert rows["2"]["number"] == "8" and rows["2"]["fixed"] == "track"
    assert rows["2"]["confidence"] == 1.0 and rows["2"]["votes"] >= 99   # you checked it: certain
    assert "3" not in rows                                       # away "3" dropped
    assert "5" not in rows                                       # referee track dropped
    assert rows["4"]["number"] == "9" and "fixed" not in rows["4"]
    assert rows["77"]["number"] == "11" and rows["77"]["team"] == "away"


def test_apply_moves_a_number_to_the_other_team():
    f = nf.parse({"match_id": MID, "numbers": [{"team": "home", "number": "9", "set": "9", "team_to": "away"}]}, MID)
    rows = _by_tid(nf.apply(OCR, f))
    assert rows["4"]["team"] == "away" and rows["4"]["number"] == "9"


def test_apply_without_fixes_is_unchanged():
    assert nf.apply(OCR, None) == OCR


def test_load_finds_inbox_copy_and_copies_it_into_run(tmp_path):
    run = tmp_path / "runs" / MID
    run.mkdir(parents=True)
    inbox = tmp_path / "football-video" / "pekan 9"
    inbox.mkdir(parents=True)
    (inbox / f"{MID}_number_fixes (1).json").write_text(json.dumps(FIXES), encoding="utf-8")
    f = nf.load(run, MID, [tmp_path / "football-video"])
    assert f and len(f["tracks"]) == 3
    assert (run / f"{MID}_number_fixes.json").is_file()          # next scripts find it in runs/
    assert nf.load(run, MID) is not None


def test_load_prefers_the_newest(tmp_path):
    run = tmp_path / "runs" / MID
    run.mkdir(parents=True)
    old = dict(FIXES, tracks=[])
    (run / f"{MID}_number_fixes.json").write_text(json.dumps(old), encoding="utf-8")
    past = time.time() - 3600
    os.utime(run / f"{MID}_number_fixes.json", (past, past))
    inbox = tmp_path / "dl"
    inbox.mkdir()
    (inbox / f"{MID}_number_fixes.json").write_text(json.dumps(FIXES), encoding="utf-8")
    f = nf.load(run, MID, [inbox])
    assert len(f["tracks"]) == 3


def test_by_player_uses_fixes(tmp_path):
    tm = tmp_path / "tm.csv"
    with tm.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(OCR[0]))
        w.writeheader()
        w.writerows(OCR)
    pt = pd.DataFrame([
        {"track_id": t, "team": side, "role": "player", "minutes": 2.0, "distance_m": 200.0,
         "hi_distance_m": 10.0, "sprint_distance_m": 0.0, "top_speed_kmh": 20.0, "touches": 1}
        for t, side in ((1, "home"), (2, "home"), (3, "away"), (4, "home"), (5, "away"))])
    plain = by_player(pt, tm)
    assert set(zip(plain.team, plain.number)) == {("home", "6"), ("away", "3"), ("away", "10")}
    fixed = by_player(pt, tm, nf.parse(FIXES, MID))
    got = {(r.team, r.number): r.minutes for r in fixed.itertuples()}
    assert got == {("home", "16"): 2.0, ("home", "8"): 2.0}       # 3 and 10 dropped, 6 split


def test_by_player_track_moved_to_other_team(tmp_path):
    tm = tmp_path / "tm.csv"
    pd.DataFrame(OCR).to_csv(tm, index=False)
    pt = pd.DataFrame([{"track_id": 1, "team": "home", "role": "player", "minutes": 3.0, "distance_m": 300.0,
                        "hi_distance_m": 0.0, "sprint_distance_m": 0.0, "top_speed_kmh": 18.0, "touches": 0}])
    f = nf.parse({"match_id": MID, "tracks": [{"track_id": 1, "set": "4", "team": "away"}]}, MID)
    out = by_player(pt, tm, f)
    assert list(zip(out.team, out.number)) == [("away", "4")]


def test_fmcards_load_numbers_applies_fixes(tmp_path):
    from scripts import build_fmcards
    d = tmp_path / MID
    d.mkdir()
    pd.DataFrame(OCR).to_csv(d / f"{MID}_track_map.csv", index=False)
    assert build_fmcards.load_numbers(d) == {"1": "6", "2": "6", "3": "3", "5": "10"}
    (d / f"{MID}_number_fixes.json").write_text(json.dumps(FIXES), encoding="utf-8")
    assert build_fmcards.load_numbers(d) == {"1": "16", "2": "8", "77": "11"}


def test_save_to_db_track_numbers_use_fixes(tmp_path):
    import sqlite3
    import subprocess
    import sys
    from pathlib import Path
    repo = Path(__file__).resolve().parents[1]
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({"season": "S", "matches": [{"match_id": MID, "home": "H", "away": "A"}]}))
    run = tmp_path / "root" / "runs" / MID
    run.mkdir(parents=True)
    pd.DataFrame(OCR).to_csv(run / f"{MID}_track_map.csv", index=False)
    inbox = tmp_path / "Downloads"
    inbox.mkdir()
    (inbox / f"{MID}_number_fixes.json").write_text(json.dumps(FIXES), encoding="utf-8")
    r = subprocess.run([sys.executable, str(repo / "scripts" / "save_to_db.py"), "--config", str(cfg),
                        "--root", str(tmp_path / "root"), "--match", MID, "--inbox", str(inbox)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    con = sqlite3.connect(tmp_path / "root" / "football.db")
    got = dict(con.execute("select track_id, player from track_map where source='ocr'").fetchall())
    assert got == {"1": "16", "2": "8", "4": "9", "77": "11"}
    assert (run / f"{MID}_number_fixes.json").is_file()


def test_ocr_numbers_outside_1_99_are_dropped():
    rows = [{"track_id": "1", "team": "home", "number": "0"}, {"track_id": "2", "team": "home", "number": "100"},
            {"track_id": "3", "team": "home", "number": "07"}, {"track_id": "4", "team": "home", "number": "99"},
            {"track_id": "5", "team": "home", "number": "1.0"}]
    assert [r["track_id"] for r in nf.apply(rows, None)] == ["4", "5"]
