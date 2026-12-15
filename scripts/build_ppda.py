#!/usr/bin/env python3
"""Tracking-based PPDA proxy for every tracked match.

True PPDA = opponent passes / defensive actions, in the opponent's build-up zone.
We have no confirmed pass/tackle events, so this is a PROXY computed from Track B
positions only:

  * build-up zone = the team-in-possession's own 60% of the pitch (toward their
    own goal), using the resolved attack direction per period.
  * "opponent build-up actions" = ball receipts: a new team-mate becoming the
    closest player to the ball (holder within 2.0 m) while the ball is in that zone.
  * "pressing actions" = the defending team's nearest player closing within 3.0 m
    of the ball in that zone, debounced to 1 s.
  * PPDA_proxy (for the pressing team) = opponent build-up receipts / pressing actions.
    Lower = more aggressive pressing (fewer opponent actions allowed per press).

It is a pressing-intensity index, directional and comparable across our tracked
matches — NOT the event-data PPDA you'd see on Opta/Wyscout. Labelled as such in
the hub.

Writes data/ppda.json.  Run from repo root.
"""
import json, glob, pathlib, csv
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
OUT = ROOT / "data" / "ppda.json"

HOLDER_M = 2.0      # closest player within this = ball holder
PRESS_M = 3.0       # defender within this = pressing the ball
PRESS_DEBOUNCE = 1.0
LOOSE_RESET = 5.0
ZONE = 0.60         # build-up zone = own 60%
PITCH_X = 105.0

def report_for(d):
    g = glob.glob(str(d / "report" / "*_team_report.json"))
    return json.load(open(g[0])) if g else None

def dir_right_home(rep, period):
    """True if HOME attacks toward +x in this period."""
    v = rep.get("home_attacks_right_by_period")
    if isinstance(v, dict):
        x = v.get(str(period))
        if x is not None:
            return bool(x)
    # fallback: direction_check 'used' R means home attacks right in 1H
    used = (rep.get("direction_check") or {}).get("used", "R")
    base = (used == "R")
    return base if period == 1 else (not base)

def buildup_zone_ok(x, attack_right):
    """Ball in the possessing team's own 60% (their build-up third/zone)."""
    if attack_right:                       # own goal at x=0
        return x <= ZONE * PITCH_X
    return x >= (1 - ZONE) * PITCH_X       # own goal at x=105

def process(d):
    rep = report_for(d)
    if not rep:
        return None
    trk = glob.glob(str(d / "*_tracking.csv"))
    if not trk:
        return None
    home, away = rep.get("home"), rep.get("away")
    # per-frame accumulation
    frames = defaultdict(lambda: {"ball": None, "pl": []})  # frame -> ball + players
    order = []
    with open(trk[0]) as f:
        r = csv.DictReader(f)
        for row in r:
            if row.get("camera_state") != "wide":
                continue
            try:
                x = float(row["x"]); y = float(row["y"])
            except (ValueError, KeyError):
                continue
            fr = int(row["frame"]); t = float(row["video_seconds"]); per = int(row["period"])
            rec = frames[fr]
            if not rec["pl"] and rec["ball"] is None:
                order.append((fr, t, per))
            if row["role"] == "ball":
                rec["ball"] = (x, y)
            elif row["team"] in (home, away) or row["team"] in ("home", "away"):
                tm = row["team"]
                rec["pl"].append((tm, row["track_id"], x, y))
    order.sort(key=lambda o: o[1])

    receipts = defaultdict(int)     # building team -> receipts in its zone
    pressures = defaultdict(int)    # defending team -> presses in opp zone
    under_pressure = defaultdict(int)
    holder = None                   # (team, tid)
    last_t = None
    last_press_t = defaultdict(lambda: -9)
    teams = set()

    def teamkey(tm):
        if tm in (home, away):
            return tm
        return home if tm == "home" else away

    for fr, t, per in order:
        rec = frames[fr]
        ball = rec["ball"]
        if ball is None or not rec["pl"]:
            continue
        bx, by = ball
        dr_home = dir_right_home(rep, per)
        # nearest overall + nearest per team
        best = None; bestd = 1e9
        nearest_team = {}
        for tm, tid, x, y in rec["pl"]:
            tk = teamkey(tm); teams.add(tk)
            dd = (x - bx) ** 2 + (y - by) ** 2
            if dd < nearest_team.get(tk, (1e9,))[0]:
                nearest_team[tk] = (dd, tid)
            if dd < bestd:
                bestd = dd; best = (tk, tid)
        # possession / holder update
        new_holder = holder
        if bestd <= HOLDER_M ** 2 and best is not None:
            new_holder = best
        elif last_t is not None and (t - last_t) > LOOSE_RESET:
            new_holder = None
        poss_team = new_holder[0] if new_holder else None
        if poss_team:
            attack_right = dr_home if poss_team == home else (not dr_home)
            if buildup_zone_ok(bx, attack_right):
                deft = away if poss_team == home else home
                # receipt: holder changed to a NEW same-team player
                if (new_holder and holder and new_holder[0] == holder[0]
                        and new_holder[1] != holder[1]):
                    receipts[poss_team] += 1
                    nd = nearest_team.get(deft)
                    if nd and nd[0] <= PRESS_M ** 2:
                        under_pressure[deft] += 1
                # pressing action by defender (debounced)
                nd = nearest_team.get(deft)
                if nd and nd[0] <= PRESS_M ** 2 and (t - last_press_t[deft]) > PRESS_DEBOUNCE:
                    pressures[deft] += 1
                    last_press_t[deft] = t
        holder = new_holder
        last_t = t

    def ppda(defteam, bldteam):
        p = pressures[defteam]
        return round(receipts[bldteam] / p, 2) if p else None

    res = {}
    for defteam, bldteam, side in ((home, away, "home"), (away, home, "away")):
        res[side] = {
            "team": defteam,
            "ppda_proxy": ppda(defteam, bldteam),
            "pressing_actions": pressures[defteam],
            "opp_buildup_receipts": receipts[bldteam],
            "receipts_under_pressure": under_pressure[defteam],
        }
    res["match_id"] = rep.get("match_id", d.name)
    res["home_name"], res["away_name"], res["score"] = home, away, rep.get("score")
    return res

def main():
    out = {}
    for d in sorted(RUNS.glob("*/")):
        try:
            r = process(d)
        except Exception as e:
            print(f"  ! {d.name}: {e}")
            continue
        if r:
            out[r["match_id"]] = r
            print(f"{r['match_id']:30s} {r['home_name'][:12]:12s} PPDA={r['home']['ppda_proxy']}  "
                  f"{r['away_name'][:12]:12s} PPDA={r['away']['ppda_proxy']}  "
                  f"(press {r['home']['pressing_actions']}/{r['away']['pressing_actions']})")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nwrote {OUT} ({len(out)} matches)")

if __name__ == "__main__":
    main()
