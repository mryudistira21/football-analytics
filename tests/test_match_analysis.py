"""scripts/build_match_analysis.py — zones, mirroring, passing and pressing proxies."""
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_match_analysis as bma  # noqa: E402


def act(side, typ, x, y, ex=None, ey=None, outcome="ok", t=0.0, period=1):
    return {"side": side, "type": typ, "x": x, "y": y, "ex": ex, "ey": ey, "outcome": outcome,
            "t": t, "period": period, "priority": 1}


def test_zones_thirds_and_channels():
    assert bma.third(10) == 0 and bma.third(50) == 1 and bma.third(90) == 2
    assert bma.channel(5) == 0 and bma.channel(34) == 1 and bma.channel(60) == 2


def test_passing_counts_and_progressive():
    acts = [
        act("home", "pass", 40, 34, 60, 34),            # forward, completed, progressive (65 -> 45 m)
        act("home", "pass", 60, 34, 75, 34),            # final-third entry
        act("home", "pass", 80, 34, 95, 34),            # box entry
        act("home", "pass", 50, 34, 10, 34, "fail"),    # long, backward, failed
    ]
    b = bma.side_block(acts, [])["passing"]
    assert b["passes"] == 4 and b["completed"] == 3 and b["accuracy"] == 0.75
    assert b["final_third_entries"] == 1 and b["box_entries"] == 1
    assert b["long"] == 1 and b["long_completed"] == 0
    assert b["progressive"] >= 1


def test_zone_control_mirrors_the_away_team():
    home = bma.side_block([act("home", "pass", 90, 5, 95, 5)], [])        # home attacking third, left
    away = bma.side_block([act("away", "pass", 10, 60, 12, 60)], [])      # away own third, right (team frame)
    zc = bma.zone_control(home, away)
    # away's own-third/right is the home view's attacking-third/left: the same cell, shared 50/50
    assert zc[2][0] == 0.5
    assert zc[1][1] is None


def test_ppda_from_candidates():
    opp = [act("away", "pass", 20, 34, 30, 34) for _ in range(6)]          # opp build-up in their own 60 %
    ours = [act("home", "tackle", 80, 30), act("home", "interception", 70, 20), act("home", "recovery", 75, 20)]
    d = bma.side_block(ours, opp)["defending"]
    assert d["ppda_cand"] == 3.0                                          # 6 passes / 2 (recovery not counted)
    assert d["high_regains"] == 3


def test_build_end_to_end(tmp_path, monkeypatch):
    db = tmp_path / "f.db"
    con = sqlite3.connect(db)
    con.executescript("""
      create table matches(match_id, season, scope, round, date, home, away, home_score, away_score,
                           video_url, periods_json, home_dir_1h, swap_teams, updated_at);
      create table candidates(match_id, cand_id, period, t, t_end, side, type, outcome, track_id, track_to,
                              x, y, ex, ey, confidence, reason, review_status, event_id, priority, linked);
      create table team_metrics(match_id, period, side, metric, value);
      create table team_heatmaps(match_id, period, side, grid_json);
      create table team_physical(match_id, side, distance_km, hi_distance_km, sprint_distance_km,
                                 top_speed_kmh, touches, tracked_player_seconds);
    """)
    con.execute("insert into matches values ('m1','2026/27','league','Pekan 3','2026-11-21',"
                "'PERSIBA Bantul','Persika Karanganyar',0,1,'',null,null,0,'')")
    con.executemany("insert into candidates values ('m1',?,1,?,?,?,?,?,'1','2',?,?,?,?,'ok','',"
                    "'pending',null,?,null)", [
        ("c1", 10, 11, "home", "pass", "ok", 30, 30, 50, 30, 1),
        ("c2", 20, 21, "away", "shot", "on", 95, 34, None, None, 1),
        ("c3", 30, 31, "home", "pass", "ok", 30, 30, 50, 30, 3),        # priority 3 = noise, dropped
    ])
    con.executemany("insert into team_metrics values ('m1','all',?,?,?)",
                    [("home", "possession_share", 0.55), ("away", "possession_share", 0.45)])
    con.commit()
    con.close()
    monkeypatch.setattr(bma, "manual_details", lambda: {})
    res = bma.build(db)
    m = res["matches"]["m1"]
    assert m["home_short"] == "BTL" and m["away_short"] == "PKA" and m["fx_key"] == "3_BTL_PKA"
    assert m["teams"]["home"]["passing"]["passes"] == 1
    assert m["teams"]["home"]["goalkeeping"]["on_target_faced"] == 1
    assert m["teams"]["home"]["goalkeeping"]["saves_est"] == 0          # 1 on target, 1 conceded
    assert m["teams"]["home"]["shape"]["possession"] == 0.55
    assert res["clubs"]["BTL"]["record"]["l"] == 1


def test_xg_xa_and_pass_value():
    acts = [
        act("home", "pass", 70, 34, 95, 30, t=100.0),             # ends 2 m from the shot, 3 s before: assist
        act("home", "shot", 96, 31, t=103.0),
        act("home", "pass", 40, 34, 60, 34, t=200.0),              # too far from the next shot: no assist
        act("home", "shot", 80, 34, t=230.0),
    ]
    b = bma.side_block(acts, acts[:0])
    at = b["attacking"]
    assert at["shots"] == 2 and at["xg"] > 0
    assert b["passing"]["key_passes"] == 1
    assert abs(at["xa"] - at["shot_list"][0]["xg"]) < 1e-6 and at["shot_list"][0]["ast"] and not at["shot_list"][1]["ast"]
    assert b["passing"]["xt"] > 0


def test_quality_grade():
    assert bma.quality_grade(200, 0.8, 0.7)[0] == "good"
    assert bma.quality_grade(80, 0.65, 0.4)[0] == "partial"
    assert bma.quality_grade(20, 0.9, 0.9)[0] == "weak"
    assert bma.hms_s("1:04:41") == 3881 and bma.hms_s("17:00") == 1020


def test_phases_block_from_flat_metrics():
    from scripts.build_match_analysis import phases_block
    assert phases_block({"possession_share": 0.5}) is None
    m = {"phase_build_up_share": 0.33, "phase_build_up_line_m": 19.04, "phase_low_block_share": 0.38}
    b = phases_block(m)
    assert b["in"]["build_up"] == {"share": 0.33, "line_m": 19.0, "length_m": None, "width_m": None}
    assert b["out"]["low_block"]["share"] == 0.38 and b["out"]["high_block"]["share"] is None


def test_per30_rates_normalise_for_possession_and_camera():
    from scripts.build_match_analysis import per30_block
    blk = {"shape": {"possession": 0.6}, "passing": {"passes": 216, "box_entries": 9},
           "attacking": {"shots": 6}, "defending": {"actions": 40, "high_regains": 4}}
    r = per30_block(blk, wide_share=0.8)                 # 72 seen minutes -> 43.2 in, 28.8 out
    assert r["min_in"] == 43.2 and r["min_out"] == 28.8
    assert r["passes"] == 150.0 and r["shots"] == 4.17
    assert r["def_actions"] == 41.7
    assert per30_block({"shape": {"possession": None}}, 0.8) is None


def test_half_match_coverage_and_normalisation():
    from scripts.build_match_analysis import coverage_of, per30_block
    c = coverage_of({"1": ["14:40", "59:30"]}, True)
    assert c == {"periods": [1], "partial": True, "nominal_minutes": 45, "label": "1st half only"}
    assert coverage_of({"1": ["0:00", "45:00"], "2": ["60:00", "105:00"]})["partial"] is False
    assert coverage_of({})["nominal_minutes"] == 90
    blk = {"shape": {"possession": 0.5}, "passing": {"passes": 100}, "attacking": {"shots": 4}, "defending": {}}
    half, full = per30_block(blk, 1.0, 45.0), per30_block(blk, 1.0, 90.0)
    assert abs(half["passes"] - 2 * full["passes"]) < 0.2   # same counts in half the minutes
