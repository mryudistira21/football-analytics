#!/usr/bin/env python3
"""Per-match Track B analysis for the hub: possession by area, passing, attacking,
defending and goalkeeper proxies, built from football.db.

Reads (CPU only, nothing touches the GPU):
  football.db                       candidates, team_metrics, team_heatmaps,
                                    team_physical (scripts/save_to_db.py)
  matches/persiba_2026-27.json      round, group, date, score per match_id
  data/clubs.json                   club names -> short codes
  data/ppda.json                    pressing proxy (optional)
  data/match_events.json            hand-entered match details from the hub (optional)
  data/local/fixture_edits.json     the same, saved by serve_local.py (optional, newer wins)

Writes data/match_analysis.json (schema match_analysis_v1):
  {"schema", "generated", "method", "matches": {match_id: {...}}, "clubs": {short: {...}}}

Every number is a broadcast-tracking proxy. Event candidates are automatic
(not reviewed), so counts are lower than the real match (only wide-camera time is
seen) and some actions are wrong. Compare shares and ratios, and trends across
matches, not exact totals. The hub shows hand-entered (Sofascore) stats next to
these so the gap is visible.

Coordinates: candidates are in the TEAM frame (DATA_CONTRACT §6b): the acting
side attacks toward x = 105; y = 0 is that team's LEFT touchline
(top of the broadcast picture when attacking right). "Home view" mirrors the
away team (x' = 105 - x, y' = 68 - y) so both share one picture with the home
team attacking right.

Usage:
    python scripts/build_match_analysis.py [--db PATH] [--out PATH]
The DB defaults to $FOOTBALL_DB, then <repo>/football.db.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import pathlib
import re
import sqlite3
from collections import defaultdict
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
import sys  # noqa: E402
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.xg_model import xg as shot_xg  # noqa: E402
from src.xt_model import xt_added  # noqa: E402
PL, PW = 105.0, 68.0
THIRD_X = (35.0, 70.0)                 # own third | middle third | attacking third
CHANNEL_Y = (PW / 3, 2 * PW / 3)       # left | centre | right (team frame)
BOX_X, BOX_Y0, BOX_Y1 = 88.5, 13.84, 54.16
LONG_M = 30.0                          # long ball
SHORT_M = 15.0
GK_ZONE = (16.5, BOX_Y0, BOX_Y1)       # own penalty area: goal kicks, keeper and build-up passes
HIGH_REGAIN_X = 70.0                   # regain in the attacking third
PPDA_OPP_X = 63.0                      # opponent's own 60 % (their frame)
PPDA_OUR_X = PL - PPDA_OPP_X           # = 42: our actions in the opponent's 60 %
FAST_BREAK_S = 15.0
DEF_TYPES = ("tackle", "interception", "recovery", "clearance")
REGAIN_TYPES = ("tackle", "interception", "recovery")
ASSIST_S = 10.0                        # a completed pass ending near the shot within 10 s = shot assist
ASSIST_M = 12.0                        # ... and within 12 m of where the shot was taken

ALIAS = {
    "persiba bantul": "BTL", "persiba": "BTL", "persika karanganyar": "PKA", "persipa": "PIP",
    "persipa pati": "PIP", "gresik united fc": "GRS", "gresik united": "GRS", "gresik": "GRS",
    "putra sang fajar fc": "PSF", "persinga ngawi": "PNG", "persibangga purbalingga": "PBG",
    "persibo bojonegoro": "PBO", "ps ngada": "NGA", "ps. ngada": "NGA", "pasuruan united": "PSU",
    "persipani paniai": "PPI", "persikutim patriot united": "PKU", "perseden denpasar": "PSD",
    "persinab fc": "PNB", "persinab": "PNB", "donggala united fc": "DON", "persekabpas": "PKP",
    "batavia fc": "BAT", "persitara jakarta utara": "PJU", "persikota kota tangerang": "PKO",
    "pekanbaru fc": "PKB", "persekat": "PKT", "pesik kuningan": "PSK", "persikotas nusantara": "PKN",
}


def load_json(path: pathlib.Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def rnum(r: Any) -> int:
    m = re.search(r"\d+", str(r or ""))
    return int(m.group()) if m else 0


def fx_key(rnd: Any, home: str, away: str) -> str:
    return f"{re.sub(r'[^0-9]', '', str(rnd or '')) or 'x'}_{home}_{away}"


def r1(v: float | None, nd: int = 1) -> float | None:
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else round(float(v), nd)


def share(a: float, b: float) -> float | None:
    return round(a / b, 3) if b else None


def mean(vals: list[float]) -> float | None:
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def third(x: float) -> int:
    return 0 if x < THIRD_X[0] else (1 if x < THIRD_X[1] else 2)


def channel(y: float) -> int:
    return 0 if y < CHANNEL_Y[0] else (1 if y < CHANNEL_Y[1] else 2)


def in_box(x: float | None, y: float | None) -> bool:
    return x is not None and y is not None and x >= BOX_X and BOX_Y0 <= y <= BOX_Y1


def goal_dist(x: float, y: float) -> float:
    return math.hypot(PL - x, PW / 2 - y)


def club_lookup() -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    clubs = (load_json(ROOT / "data" / "clubs.json", {}) or {}).get("clubs") or []
    n2s = dict(ALIAS)
    by_short = {}
    for c in clubs:
        n2s[c["name"].strip().lower()] = c["short"]
        by_short[c["short"]] = c
    return n2s, by_short


def short_of(name: str | None, n2s: dict[str, str]) -> str | None:
    if not name:
        return None
    k = name.strip().lower()
    if k in n2s:
        return n2s[k]
    for alias, sh in n2s.items():
        if len(alias) >= 5 and (alias in k or k in alias):
            return sh
    return None


def manual_details() -> dict[str, dict[str, Any]]:
    """Hand-entered match details keyed by the hub's fixture key; local edits win."""
    out: dict[str, dict[str, Any]] = {}
    ev = (load_json(ROOT / "data" / "match_events.json", {}) or {}).get("matches") or {}
    for k, v in ev.items():
        if isinstance(v, dict):
            out[k] = v
    loc = load_json(ROOT / "data" / "local" / "fixture_edits.json", {}) or {}
    if isinstance(loc, dict):
        for k, v in loc.items():
            if isinstance(v, dict):
                out[k] = v
    return out


# --------------------------------------------------------------------------- per side
def side_block(acts: list[dict[str, Any]], opp_acts: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything for one team from its own candidates (team frame) + the opponent's."""
    passes = [a for a in acts if a["type"] in ("pass", "cross")]
    ok = [a for a in passes if a["outcome"] == "ok"]
    with_end = [a for a in passes if a["ex"] is not None and a["ey"] is not None]

    def length(a: dict[str, Any]) -> float:
        return math.hypot(a["ex"] - a["x"], a["ey"] - a["y"])

    lens = [length(a) for a in with_end]
    long_ = [a for a in with_end if length(a) >= LONG_M]
    short_ = [a for a in with_end if length(a) < SHORT_M]
    fwd = [a for a in with_end if a["ex"] - a["x"] > 5]
    back = [a for a in with_end if a["ex"] - a["x"] < -5]
    prog = [a for a in ok if a["ex"] is not None and a["ex"] > a["x"]
            and goal_dist(a["ex"], a["ey"]) <= 0.75 * goal_dist(a["x"], a["y"])]
    ft_entry = [a for a in ok if a["ex"] is not None and a["x"] < THIRD_X[1] <= a["ex"]]
    box_entry = [a for a in ok if in_box(a["ex"], a["ey"]) and not in_box(a["x"], a["y"])]
    crosses = [a for a in acts if a["type"] == "cross"]

    # possession by area: where this team's passes started (thirds x channels)
    zones = [[0, 0, 0] for _ in range(3)]          # zones[third][channel]
    for a in passes:
        zones[third(a["x"])][channel(a["y"])] += 1
    n = len(passes) or 1
    by_third = [round(sum(zones[t]) / n, 3) for t in range(3)]
    by_channel = [round(sum(zones[t][c] for t in range(3)) / n, 3) for c in range(3)]

    shots = [a for a in acts if a["type"] == "shot"]
    # xG: same model as the Tagger. Track B can't tell headers or set pieces, so every shot is an open-play kick.
    for a in shots:
        a["_xg"] = shot_xg(a["x"], a["y"])
    # shot assist: the last completed pass/cross of this team, same period, <= 10 s before, ending <= 12 m from the shot
    key_passes = []
    for sh in shots:
        best = None
        for a in ok:
            if a["period"] == sh["period"] and a["ex"] is not None and 0 <= sh["t"] - a["t"] <= ASSIST_S \
                    and math.hypot(a["ex"] - sh["x"], a["ey"] - sh["y"]) <= ASSIST_M:
                if best is None or a["t"] > best["t"]:
                    best = a
        if best is not None:
            sh["_ast"] = True
            key_passes.append({"x": r1(best["x"]), "y": r1(best["y"]), "ex": r1(best["ex"]), "ey": r1(best["ey"]),
                               "xa": round(sh["_xg"], 3), "t": r1(best["t"], 1), "p": best["period"],
                               "cross": best["type"] == "cross"})
    xt_vals = [xt_added(a["x"], a["y"], a["ex"], a["ey"]) for a in ok if a["ex"] is not None]
    shot_list = [{"x": r1(a["x"]), "y": r1(a["y"]), "on": a["outcome"] == "on", "p": a["period"],
                  "t": r1(a["t"], 1), "box": in_box(a["x"], a["y"]), "xg": round(a["_xg"], 3),
                  "ast": bool(a.get("_ast"))} for a in shots]
    sd = [goal_dist(a["x"], a["y"]) for a in shots]

    defs = [a for a in acts if a["type"] in DEF_TYPES]
    regains = [a for a in acts if a["type"] in REGAIN_TYPES]
    def_by_third = [sum(1 for a in defs if third(a["x"]) == t) for t in range(3)]
    high = [a for a in regains if a["x"] >= HIGH_REGAIN_X]

    # PPDA from candidates: opponent passes in their own 60 % per our
    # tackles + interceptions in that zone (our frame x >= 42).
    opp_build = [a for a in opp_acts if a["type"] in ("pass", "cross") and a["x"] < PPDA_OPP_X]
    our_press = [a for a in acts if a["type"] in ("tackle", "interception") and a["x"] >= PPDA_OUR_X]
    ppda = round(len(opp_build) / len(our_press), 2) if our_press else None

    # fast breaks: a shot within 15 s of our own-half regain, same period
    fast = 0
    own_half_regains = sorted((a for a in regains if a["x"] < PL / 2), key=lambda a: a["t"])
    for s in shots:
        if any(r["period"] == s["period"] and 0 <= s["t"] - r["t"] <= FAST_BREAK_S for r in own_half_regains):
            fast += 1

    # goalkeeper proxies: passes from the own penalty area (goal kicks, keeper and first build-up passes);
    # broadcast wide shots rarely show the keeper himself, so the 6-yard area alone gives ~1 pass a match
    gk = [a for a in with_end if a["x"] < GK_ZONE[0] and GK_ZONE[1] <= a["y"] <= GK_ZONE[2]]
    gk_lens = [length(a) for a in gk]
    opp_shots = [a for a in opp_acts if a["type"] == "shot"]
    box_defs = [a for a in defs if a["x"] <= 16.5 and BOX_Y0 <= a["y"] <= BOX_Y1]

    return {
        "passing": {
            "passes": len(passes), "completed": len(ok), "accuracy": share(len(ok), len(passes)),
            "avg_length_m": r1(mean(lens)), "long": len(long_),
            "long_completed": sum(1 for a in long_ if a["outcome"] == "ok"),
            "short": len(short_), "forward_share": share(len(fwd), len(with_end)),
            "backward_share": share(len(back), len(with_end)),
            "progressive": len(prog), "final_third_entries": len(ft_entry),
            "box_entries": len(box_entry), "crosses": len(crosses),
            "crosses_completed": sum(1 for a in crosses if a["outcome"] == "ok"),
            "xt": round(sum(xt_vals), 3), "xt_per_pass": round(sum(xt_vals) / len(xt_vals), 4) if xt_vals else None,
            "key_passes": len(key_passes),
        },
        "possession_area": {"zones": zones, "by_third": by_third, "by_channel": by_channel},
        "attacking": {
            "shots": len(shots), "on_target": sum(1 for a in shots if a["outcome"] == "on"),
            "inside_box": sum(1 for a in shots if in_box(a["x"], a["y"])),
            "outside_box": sum(1 for a in shots if not in_box(a["x"], a["y"])),
            "avg_shot_dist_m": r1(mean(sd)), "fast_breaks": fast,
            "box_entries": len(box_entry), "final_third_entries": len(ft_entry), "shot_list": shot_list,
            "xg": round(sum(a["_xg"] for a in shots), 3),
            "xg_per_shot": round(sum(a["_xg"] for a in shots) / len(shots), 3) if shots else None,
            "xa": round(sum(k["xa"] for k in key_passes), 3), "key_pass_list": key_passes,
        },
        "defending": {
            "tackles_won": sum(1 for a in acts if a["type"] == "tackle"),
            "interceptions": sum(1 for a in acts if a["type"] == "interception"),
            "recoveries": sum(1 for a in acts if a["type"] == "recovery"),
            "clearances": sum(1 for a in acts if a["type"] == "clearance"),
            "actions": len(defs), "by_third": def_by_third,
            "avg_height_m": r1(mean([a["x"] for a in defs])),
            "high_regains": len(high), "ppda_cand": ppda,
            "opp_box_entries": sum(1 for a in opp_acts if a["type"] in ("pass", "cross") and a["outcome"] == "ok"
                                   and in_box(a["ex"], a["ey"]) and not in_box(a["x"], a["y"])),
            "def_list": [{"x": r1(a["x"]), "y": r1(a["y"]), "k": a["type"][0]} for a in defs],
        },
        "goalkeeping": {
            "shots_faced": len(opp_shots), "xg_faced": round(sum(shot_xg(a["x"], a["y"]) for a in opp_shots), 3),
            "on_target_faced": sum(1 for a in opp_shots if a["outcome"] == "on"),
            "shots_faced_in_box": sum(1 for a in opp_shots if in_box(a["x"], a["y"])),
            "distribution": len(gk), "distribution_completed": sum(1 for a in gk if a["outcome"] == "ok"),
            "distribution_long_share": share(sum(1 for v in gk_lens if v >= LONG_M), len(gk)),
            "distribution_avg_m": r1(mean(gk_lens)), "box_actions": len(box_defs),
        },
    }


def hms_s(v: Any) -> float | None:
    """'1:04:41' / '17:00' / 1020 -> seconds."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        parts = [float(x) for x in str(v).strip().split(":")]
    except ValueError:
        return None
    sec = 0.0
    for x in parts:
        sec = sec * 60 + x
    return sec


PHASES_IN = ("build_up", "progression", "final_third", "att_transition")
PHASES_OUT = ("high_block", "mid_block", "low_block", "def_transition")


def phases_block(m: dict[str, Any]) -> dict[str, Any] | None:
    """FIFA-style phases of play from the team report's flat phase_* metrics (None if absent)."""
    if not any(k.startswith("phase_") for k in m):
        return None
    def one(n: str) -> dict[str, Any]:
        return {"share": r1(m.get(f"phase_{n}_share"), 3), "line_m": r1(m.get(f"phase_{n}_line_m")),
                "length_m": r1(m.get(f"phase_{n}_length_m")), "width_m": r1(m.get(f"phase_{n}_width_m"))}
    return {"in": {n: one(n) for n in PHASES_IN}, "out": {n: one(n) for n in PHASES_OUT}}


P30_IN = ("passes", "progressive", "final_third_entries", "box_entries", "crosses")
P30_OUT = ("actions", "high_regains", "interceptions")


def per30_block(blk: dict[str, Any], wide_share: float | None, match_min: float = 90.0) -> dict[str, Any] | None:
    """FIFA-style rates: counts per 30 minutes IN possession (attacking) / OUT of possession (defending).

    Track B counts only what the wide camera saw, so the minutes are the camera-visible minutes
    split by possession: 90 x wide_share x possession (or 1 - possession). Raw counts favour
    teams with more of the ball and matches with better footage; these rates don't.
    """
    poss = (blk.get("shape") or {}).get("possession")
    if poss is None or not wide_share:
        return None
    seen = match_min * float(wide_share)
    m_in, m_out = seen * poss, seen * (1 - poss)
    out: dict[str, Any] = {"min_in": r1(m_in), "min_out": r1(m_out)}
    for k in P30_IN:
        v = (blk.get("passing") or {}).get(k)
        out[k] = r1(v * 30 / m_in) if v is not None and m_in >= 5 else None
    v = (blk.get("attacking") or {}).get("shots")
    out["shots"] = r1(v * 30 / m_in, 2) if v is not None and m_in >= 5 else None
    for k in P30_OUT:
        v = (blk.get("defending") or {}).get(k)
        out[f"def_{k}"] = r1(v * 30 / m_out) if v is not None and m_out >= 5 else None
    return out


def coverage_of(periods: dict[str, Any], partial: bool = False) -> dict[str, Any]:
    """Which halves the video covers. A first-half-only match is kept, but labelled and normalised."""
    have = sorted(int(k) for k, v in (periods or {}).items()
                  if str(k).isdigit() and isinstance(v, (list, tuple)) and len(v) == 2)
    full = {1, 2} <= set(have)
    if not have:                       # unknown: assume a full match (older runs)
        return {"periods": [], "partial": bool(partial), "nominal_minutes": 90, "label": "full match"}
    nominal = sum(45 if p in (1, 2) else 15 for p in have)
    label = "full match" if full else ("1st half only" if have == [1] else "2nd half only")
    return {"periods": have, "partial": not full, "nominal_minutes": nominal, "label": label}


def quality_grade(n_cand: int, wide: float | None, known: float | None) -> tuple[str, str]:
    """good / partial / weak — how far a match's Track B numbers can be trusted."""
    bits = [f"{n_cand} events"]
    if wide is not None:
        bits.append(f"{round(wide * 100)}% wide camera")
    if known is not None:
        bits.append(f"{round(known * 100)}% players with a team")
    w = 1.0 if wide is None else wide
    k = 1.0 if known is None else known
    if n_cand >= 150 and w >= 0.75 and k >= 0.6:
        g = "good"
    elif n_cand >= 60 and w >= 0.6:
        g = "partial"
    else:
        g = "weak"
    return g, ", ".join(bits)


def by_period(acts: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for p in sorted({a["period"] for a in acts}):
        aa = [a for a in acts if a["period"] == p]
        ps = [a for a in aa if a["type"] in ("pass", "cross")]
        out[str(p)] = {"passes": len(ps), "completed": sum(1 for a in ps if a["outcome"] == "ok"),
                       "shots": sum(1 for a in aa if a["type"] == "shot"),
                       "def_actions": sum(1 for a in aa if a["type"] in DEF_TYPES)}
    return out


def zone_control(home: dict[str, Any], away: dict[str, Any]) -> list[list[float | None]]:
    """Home-view grid [third][channel]: home share of all passes started in that cell."""
    hz, az = home["possession_area"]["zones"], away["possession_area"]["zones"]
    out = []
    for t in range(3):
        row = []
        for c in range(3):
            h = hz[t][c]
            a = az[2 - t][2 - c]          # mirror the away team into the home view
            row.append(round(h / (h + a), 3) if h + a else None)
        out.append(row)
    return out


# --------------------------------------------------------------------------- main
def build(db_path: pathlib.Path) -> dict[str, Any]:
    n2s, clubs = club_lookup()
    cfg = load_json(ROOT / "matches" / "persiba_2026-27.json", {}) or {}
    cfg_by_id = {m["match_id"]: m for m in (cfg.get("matches") if isinstance(cfg, dict) else cfg) or []}
    ppda = load_json(ROOT / "data" / "ppda.json", {}) or {}
    manual = manual_details()
    hub = load_json(ROOT / "hub" / "data.json", {}) or {}
    hub_score = {fx_key(f.get("round"), f.get("home", ""), f.get("away", "")): [f["hg"], f["ag"]]
                 for f in hub.get("fixtures") or [] if f.get("hg") is not None and f.get("ag") is not None}

    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    db_matches = {r["match_id"]: dict(r) for r in con.execute("select * from matches")}
    cand: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in con.execute("select match_id, period, t, side, type, outcome, x, y, ex, ey, priority "
                         "from candidates where x is not null and y is not null"):
        d = dict(r)
        d["priority"] = int(d["priority"] or 2)
        if d["priority"] >= 3:          # 'probably noise' (hidden in the Tagger's default queue)
            continue
        d["outcome"] = d["outcome"] or ""
        cand[d["match_id"]].append(d)
    metrics: dict[str, dict[str, dict[str, dict[str, float]]]] = defaultdict(lambda: defaultdict(dict))
    for r in con.execute("select match_id, period, side, metric, value from team_metrics"):
        metrics[r["match_id"]][r["period"]].setdefault(r["side"], {})[r["metric"]] = r["value"]
    heat: dict[str, dict[str, Any]] = defaultdict(dict)
    for r in con.execute("select match_id, side, grid_json from team_heatmaps where period = 'all'"):
        try:
            g = json.loads(r["grid_json"])
            heat[r["match_id"]][r["side"]] = [[round(v, 2) for v in col] for col in g]
        except (TypeError, ValueError):
            pass
    phys = {(r["match_id"], r["side"]): dict(r) for r in con.execute("select * from team_physical")}
    con.close()

    ids = sorted(set(cand) | set(metrics), key=lambda m: (rnum((cfg_by_id.get(m) or db_matches.get(m) or {}).get("round")), m))
    matches: dict[str, Any] = {}
    for mid in ids:
        c = cfg_by_id.get(mid) or {}
        d = db_matches.get(mid) or {}
        home_n, away_n = c.get("home") or d.get("home"), c.get("away") or d.get("away")
        hs, as_ = short_of(home_n, n2s), short_of(away_n, n2s)
        rnd = c.get("round") or d.get("round") or ""
        group = c.get("group") or (clubs.get(hs or "", {}) or {}).get("group") or ""
        key = fx_key(rnd, hs or "", as_ or "")
        score, src = None, None
        man = manual.get(key) or {}
        if man.get("hg") not in ("", None) and man.get("ag") not in ("", None):
            score, src = [int(man["hg"]), int(man["ag"])], "manual"
        elif c.get("score"):
            score, src = list(c["score"]), "config"
        elif d.get("home_score") is not None and d.get("away_score") is not None:
            score, src = [d["home_score"], d["away_score"]], "db"
        elif key in hub_score:
            score, src = hub_score[key], "ileague"

        acts = cand.get(mid, [])
        sides = {s: [a for a in acts if a["side"] == s] for s in ("home", "away")}
        teams: dict[str, Any] = {}
        mm = metrics.get(mid, {})
        periods = c.get("periods") or {}
        if not periods and d.get("periods_json"):
            try:
                periods = json.loads(d["periods_json"]) or {}
            except (TypeError, ValueError):
                periods = {}
        cover = coverage_of(periods, bool(c.get("partial")))
        for s, o in (("home", "away"), ("away", "home")):
            blk = side_block(sides[s], sides[o])
            m_all = mm.get("all", {}).get(s, {})
            blk["shape"] = {
                "possession": r1(m_all.get("possession_share", m_all.get("ball_proximity_share")), 3),
                "possession_1h": r1(mm.get("1", {}).get(s, {}).get("possession_share"), 3),
                "possession_2h": r1(mm.get("2", {}).get(s, {}).get("possession_share"), 3),
                "block_height_m": r1(m_all.get("block_height_m")),
                "block_in_m": r1(m_all.get("block_height_in_possession_m")),
                "block_out_m": r1(m_all.get("block_height_out_of_possession_m")),
                "def_line_m": r1(m_all.get("def_line_m")), "width_m": r1(m_all.get("width_m")),
                "length_m": r1(m_all.get("length_m")), "press_share": r1(m_all.get("press_share"), 3),
                "cp_regain": r1(m_all.get("counter_press_regain_share"), 3),
                "cp_losses": m_all.get("counter_press_losses"),
                "cp_pressers": r1(m_all.get("counter_press_avg_pressers"), 2),
            }
            p = (ppda.get(mid) or {}).get(s) or {}
            blk["defending"]["ppda_proxy"] = p.get("ppda_proxy")
            ph = phys.get((mid, s))
            if ph:
                blk["physical"] = {k: ph.get(k) for k in ("distance_km", "hi_distance_km", "sprint_distance_km",
                                                         "top_speed_kmh", "touches")}
                zk = [m_all.get(f"phys_z{i}_km") for i in range(1, 6)]
                if any(v is not None for v in zk):
                    blk["physical"]["zones_km"] = [r1(v, 2) for v in zk]
            blk["phases"] = phases_block(m_all)
            blk["per30"] = per30_block(blk, mm.get("all", {}).get("match", {}).get("quality_wide_share"),
                                       float(cover["nominal_minutes"]))
            blk["heatmap"] = heat.get(mid, {}).get(s)
            blk["by_period"] = by_period(sides[s])
            if score:
                gf, ga = (score[0], score[1]) if s == "home" else (score[1], score[0])
                gkb = blk["goalkeeping"]
                gkb["goals_conceded"] = ga
                gkb["saves_est"] = max(0, gkb["on_target_faced"] - ga) if gkb["on_target_faced"] else None
            teams[s] = blk
        q = mm.get("all", {}).get("match", {})
        grade, why = quality_grade(len(acts), q.get("quality_wide_share"), q.get("quality_known_team_share"))
        if cover["partial"]:
            why = f"{cover['label']} — {why}"
        terr = {k: r1(q.get(f"territory_{k}"), 3) for k in ("def_third", "middle", "att_third")}
        matches[mid] = {
            "match_id": mid, "round": rnd, "group": group, "date": c.get("date") or d.get("date") or "",
            "home": home_n, "away": away_n, "home_short": hs, "away_short": as_, "fx_key": key,
            "score": score, "score_source": src, "n_candidates": len(acts), "coverage": cover,
            "grade": grade, "grade_why": why, "video_url": c.get("video_url") or d.get("video_url") or "",
            "periods_video": {k: [hms_s(v[0]), hms_s(v[1])] for k, v in periods.items()
                              if isinstance(v, (list, tuple)) and len(v) == 2},
            "quality": {k: r1(q.get(f"quality_{k}"), 3) for k in
                        ("wide_share", "known_team_share", "ball_visible_share", "possession_known_share")},
            "territory_home_view": terr, "zone_control_home_view": zone_control(teams["home"], teams["away"]),
            "teams": teams,
        }
        if man.get("stats"):
            matches[mid]["manual_stats"] = man["stats"]
    return {"matches": matches, "clubs": club_summaries(matches)}


# averages of these are shares / ratios / rates, so a half match needs no scaling
RATE_KEYS = {"possession", "block_height_m", "def_line_m", "width_m", "cp_regain", "press_share", "accuracy",
             "avg_length_m", "forward_share", "avg_shot_dist_m", "def_height_m", "ppda_cand", "ppda_proxy",
             "gk_long_share", "block_in_m", "block_out_m", "passes_p30", "progressive_p30",
             "final_third_entries_p30", "box_entries_p30", "crosses_p30", "shots_p30", "def_actions_p30",
             "high_regains_p30"}

AVG_KEYS = {
    "possession": ("shape", "possession"), "block_height_m": ("shape", "block_height_m"),
    "def_line_m": ("shape", "def_line_m"), "width_m": ("shape", "width_m"), "cp_regain": ("shape", "cp_regain"),
    "press_share": ("shape", "press_share"), "passes": ("passing", "passes"), "accuracy": ("passing", "accuracy"),
    "avg_length_m": ("passing", "avg_length_m"), "long": ("passing", "long"), "progressive": ("passing", "progressive"),
    "final_third_entries": ("passing", "final_third_entries"), "box_entries": ("passing", "box_entries"),
    "crosses": ("passing", "crosses"), "forward_share": ("passing", "forward_share"),
    "shots": ("attacking", "shots"), "inside_box": ("attacking", "inside_box"), "fast_breaks": ("attacking", "fast_breaks"),
    "avg_shot_dist_m": ("attacking", "avg_shot_dist_m"), "def_actions": ("defending", "actions"),
    "tackles_won": ("defending", "tackles_won"), "interceptions": ("defending", "interceptions"),
    "recoveries": ("defending", "recoveries"), "clearances": ("defending", "clearances"),
    "def_height_m": ("defending", "avg_height_m"), "high_regains": ("defending", "high_regains"),
    "ppda_cand": ("defending", "ppda_cand"), "ppda_proxy": ("defending", "ppda_proxy"),
    "opp_box_entries": ("defending", "opp_box_entries"), "shots_faced": ("goalkeeping", "shots_faced"),
    "shots_faced_in_box": ("goalkeeping", "shots_faced_in_box"), "gk_distribution": ("goalkeeping", "distribution"),
    "gk_long_share": ("goalkeeping", "distribution_long_share"), "distance_km": ("physical", "distance_km"),
    "xg": ("attacking", "xg"), "xa": ("attacking", "xa"), "xt": ("passing", "xt"), "key_passes": ("passing", "key_passes"),
    "xg_faced": ("goalkeeping", "xg_faced"), "block_in_m": ("shape", "block_in_m"), "block_out_m": ("shape", "block_out_m"),
    # FIFA-style rates: per 30 minutes in / out of possession
    "passes_p30": ("per30", "passes"), "progressive_p30": ("per30", "progressive"),
    "final_third_entries_p30": ("per30", "final_third_entries"), "box_entries_p30": ("per30", "box_entries"),
    "crosses_p30": ("per30", "crosses"), "shots_p30": ("per30", "shots"),
    "def_actions_p30": ("per30", "def_actions"), "high_regains_p30": ("per30", "def_high_regains"),
}


def club_summaries(matches: dict[str, Any]) -> dict[str, Any]:
    per: dict[str, list[tuple[str, str, dict[str, Any]]]] = defaultdict(list)
    for mid, m in matches.items():
        for s in ("home", "away"):
            sh = m.get(f"{s}_short")
            if sh:
                per[sh].append((mid, s, m))
    out: dict[str, Any] = {}
    for sh, rows in per.items():
        avg: dict[str, float | None] = {}
        for k, (blk, key) in AVG_KEYS.items():
            vals = []
            for _, s, m in rows:
                v = (m["teams"][s].get(blk) or {}).get(key)
                nom = float((m.get("coverage") or {}).get("nominal_minutes") or 90)
                if v is not None and k not in RATE_KEYS and nom and nom < 90:
                    v = v * 90.0 / nom              # a half match counts as a 90-minute equivalent
                vals.append(v)
            v = mean(vals)
            avg[k] = None if v is None else round(v, 3 if isinstance(v, float) and v < 1.5 else 1)
        zones = [[0.0] * 3 for _ in range(3)]
        heat_sum = None
        n_heat = 0
        for _, s, m in rows:
            pa = m["teams"][s]["possession_area"]["zones"]
            tot = sum(map(sum, pa)) or 1
            for t in range(3):
                for c in range(3):
                    zones[t][c] += pa[t][c] / tot / len(rows)
            h = m["teams"][s].get("heatmap")
            if h:
                mx = max(max(col) for col in h) or 1
                if heat_sum is None:
                    heat_sum = [[0.0] * len(h[0]) for _ in h]
                for i, col in enumerate(h):
                    for j, v in enumerate(col):
                        heat_sum[i][j] += v / mx
                n_heat += 1
        if heat_sum:
            mx = max(max(col) for col in heat_sum) or 1
            heat_sum = [[round(v / mx, 2) for v in col] for col in heat_sum]
        rec = {"w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "known": 0}
        log = []
        for mid, s, m in sorted(rows, key=lambda r: rnum(r[2]["round"])):
            sc = m.get("score")
            res = None
            if sc:
                gf, ga = (sc[0], sc[1]) if s == "home" else (sc[1], sc[0])
                res = "W" if gf > ga else ("L" if gf < ga else "D")
                rec["w" if res == "W" else "l" if res == "L" else "d"] += 1
                rec["gf"] += gf
                rec["ga"] += ga
                rec["known"] += 1
            opp = m["away_short"] if s == "home" else m["home_short"]
            log.append({"match_id": mid, "round": m["round"], "ha": "H" if s == "home" else "A", "opp": opp,
                        "score": sc, "res": res, "possession": m["teams"][s]["shape"]["possession"],
                        "passes": m["teams"][s]["passing"]["passes"], "shots": m["teams"][s]["attacking"]["shots"],
                        "grade": m.get("grade"), "xg": m["teams"][s]["attacking"]["xg"],
                        "coverage": (m.get("coverage") or {}).get("label", "full match"),
                        "xg_against": m["teams"][s]["goalkeeping"]["xg_faced"],
                        "xa": m["teams"][s]["attacking"]["xa"], "xt": m["teams"][s]["passing"]["xt"],
                        "accuracy": m["teams"][s]["passing"]["accuracy"],
                        "long": m["teams"][s]["passing"]["long"], "crosses": m["teams"][s]["passing"]["crosses"],
                        "ppda": m["teams"][s]["defending"]["ppda_cand"],
                        "def_height_m": m["teams"][s]["defending"]["avg_height_m"],
                        "block_height_m": m["teams"][s]["shape"]["block_height_m"],
                        "def_line_m": m["teams"][s]["shape"]["def_line_m"],
                        "high_regains": m["teams"][s]["defending"]["high_regains"]})
        n_partial = sum(1 for _, _, m in rows if (m.get("coverage") or {}).get("partial"))
        out[sh] = {"n": len(rows), "n_partial": n_partial, "record": rec, "avg": avg,
                   "zones": [[round(v, 3) for v in r] for r in zones], "heatmap": heat_sum, "matches": log}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", type=pathlib.Path,
                    default=pathlib.Path(os.environ.get("FOOTBALL_DB") or ROOT / "football.db"))
    ap.add_argument("--out", type=pathlib.Path, default=ROOT / "data" / "match_analysis.json")
    a = ap.parse_args()
    if not a.db.exists():
        print(f"No database at {a.db} — run Simpan ke Database.bat (scripts/save_to_db.py) first, "
              "or pass --db / set FOOTBALL_DB.")
        return 1
    res = build(a.db)
    out = {
        "schema": "match_analysis_v1",
        "generated": datetime.date.today().isoformat(),
        "method": {
            "source": "football.db event candidates (priority 1-2, unreviewed) + team_metrics + team_heatmaps",
            "frame": "team frame: each side attacks toward x = 105; y = 0 is its left touchline",
            "zones": "thirds at 35 / 70 m (own, middle, attacking); channels at 22.7 / 45.3 m (left, centre, right)",
            "possession_area": "share of a team's passes that started in each zone",
            "zone_control": "home view: home team's share of all passes started in each zone",
            "progressive": "completed forward pass that cuts the distance to goal by >= 25 %",
            "long_ball_m": LONG_M, "ppda_cand": "opponent passes in their own 60 % / our tackles + interceptions there",
            "gk_distribution": "passes starting inside the own penalty area (goal kicks, keeper and first build-up passes)",
            "saves_est": "on-target shots faced minus goals conceded (Track B rarely sees 'on target', so often empty)",
            "xg": "src/xg_model.py (same as the Tagger); every Track B shot is treated as an open-play kick",
            "xa": f"shot assist = last completed pass/cross of the team <= {ASSIST_S:.0f} s before a shot, ending "
                  f"<= {ASSIST_M:.0f} m from it; xA = that shot's xG",
            "xt": "pass value = sum of expected threat added by completed passes (src/xt_model.py)",
            "grade": "good: >= 150 events, >= 75 % wide camera, >= 60 % players with a team; "
                     "partial: >= 60 events and >= 60 % wide; else weak",
            "coverage": "periods the video covers; a match marked partial (one half only) is included and "
                        "labelled: per-30 rates use its own minutes, club averages scale its counts to 90 minutes",
            "caveat": "Broadcast-tracking proxies from wide-camera time only. Counts run low versus the real match; "
                      "compare shares, ratios and trends, not totals.",
        },
        **res,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    n = len(res["matches"])
    print(f"wrote {a.out.relative_to(ROOT) if a.out.is_relative_to(ROOT) else a.out} — {n} matches, "
          f"{len(res['clubs'])} clubs ({a.out.stat().st_size / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
