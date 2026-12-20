"""Tests for scripts/build_club_recommendations.py."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_club_recommendations as bcr


def test_select_balanced_clips_spreads_categories():
    clips = [
        {"category": "attack_chance", "label": "ok", "match_id": "m1", "start_s": float(i)}
        for i in range(50)
    ] + [
        {"category": "counter_press_win", "label": "ok", "match_id": "m1", "start_s": float(i)}
        for i in range(10)
    ] + [
        {"category": "transition_risk", "label": "review", "match_id": "m2", "start_s": float(i)}
        for i in range(10)
    ]
    picked = bcr.select_balanced_clips(clips, limit=15)
    cats = {c["category"] for c in picked}
    assert len(picked) == 15
    assert cats == {"attack_chance", "counter_press_win", "transition_risk"}


def test_generate_recommendations_flags_quality_and_tactics():
    agg = {
        "n": 1, "nknown": 1, "w": 0, "d": 0, "l": 1, "gf": 0, "ga": 2,
        "poss": 0.58, "block": 52.0, "block_in": 55.0, "block_out": 48.0,
        "def_line": 36.0, "width": 44.0, "length": 39.0,
        "press": 0.05, "cp_regain": 0.14, "cp_pressers": 1.1,
        "p1_block": 54.0, "p2_block": 50.0, "p1_poss": 0.60, "p2_poss": 0.54,
        "dist_km": 40.0, "hi_km": 6.0, "sprint_km": 1.5, "ppda_proxy": 1.9,
    }
    avg = {
        "poss": 0.50, "block": 47.0, "def_line": 33.0, "width": 44.0, "length": 34.0,
        "press": 0.08, "cp_regain": 0.22, "dist_km": 38.0, "hi_km": 5.5,
    }
    pcts = {"poss": 85, "block": 80, "def_line": 70, "width": 50, "length": 85, "press": 25, "cp_regain": 20, "dist_km": 60, "hi_km": 60}
    clips = [{"match_id": "m1", "category": "transition_risk", "start_s": 100.0, "end_s": 108.0, "duration_s": 8.0, "start_clock": "01:40", "events": "turnover", "label": "review"}]
    recs = bcr.generate_recommendations("TST", "Test FC", agg, avg, pcts, clips, {"conflict_matches": 1, "none_matches": 0})
    cats = {r["category"] for r in recs}
    assert "Data Quality" in cats
    assert "Attack" in cats
    assert "Transition" in cats
    assert "Fitness & Game Management" in cats


def test_load_clips_parses_boolean_counterpress_regained(tmp_path):
    rep_dir = tmp_path / "report"
    rep_dir.mkdir()
    (rep_dir / "m1_counterpress.csv").write_text(
        "period,t,side,pressers,regained,regain_s\n"
        "1,120.0,home,3,True,2.1\n"
        "1,240.0,home,0,False,\n",
        encoding="utf-8",
    )
    out = bcr.load_clips_for_match(tmp_path, "m1", "BTL", "GRS", "R1")
    cats = {c["category"] for c in out["BTL"]}
    assert cats == {"counter_press_win", "transition_risk"}
