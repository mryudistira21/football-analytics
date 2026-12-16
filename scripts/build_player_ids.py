#!/usr/bin/env python3
"""Resolve Track B track fragments to named players, per match.

Track B fragments a player into many track_ids, and reads shirt numbers per
fragment (runs/<mid>/<mid>_track_map.csv). This pools those reads into stable
players:

  1. keep confident reads (confidence >= MIN_CONF and votes >= MIN_VOTES);
  2. group fragments by (team, number) — same number on the same team = one player;
  3. map (team, number) -> player name via the club squad in data/clubs.json,
     using the home/away clubs from the match's team report.

Writes runs/<mid>/report/<mid>_player_ids.json:
  { "home_club": "...", "away_club": "...",
    "by_track":  { "<track_id>": {team, number, name} },
    "by_player": { "home": {"9": {name, track_ids:[...], votes, confidence}} , "away": {...} } }

Run:  python scripts/build_player_ids.py            # all tracked matches
      python scripts/build_player_ids.py <match_id>
"""
import json, csv, sys, glob, pathlib
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
CLUBS = {c["name"].lower(): c for c in json.loads((ROOT / "data" / "clubs.json").read_text())["clubs"]}
ALIAS = {"persiba bantul": "persiba bantul", "persipa": "persipa pati"}
MIN_CONF = 0.60
MIN_VOTES = 2

def club_for(name):
    if not name:
        return None
    k = name.lower()
    return CLUBS.get(k) or CLUBS.get(ALIAS.get(k, ""), None) or \
        next((c for c in CLUBS.values() if c["name"].lower().startswith(k[:6])), None)

def squad_numbers(club):
    out = {}
    for p in (club or {}).get("players", []):
        if p.get("number") is not None:
            out[str(p["number"])] = p.get("name", "")
    return out

def process(d):
    mid = d.name
    tm = glob.glob(str(d / "*_track_map.csv"))
    rep = glob.glob(str(d / "report" / "*_team_report.json"))
    if not tm:
        return None
    report = json.load(open(rep[0])) if rep else {}
    home_club = club_for(report.get("home"))
    away_club = club_for(report.get("away"))
    nums = {"home": squad_numbers(home_club), "away": squad_numbers(away_club)}

    # pool reads by (team, number)
    votes = defaultdict(lambda: defaultdict(int))     # (team) -> number -> total votes
    tracks = defaultdict(list)                         # (team, number) -> [track_id]
    best_conf = defaultdict(float)
    by_track = {}
    with open(tm[0]) as f:
        for r in csv.DictReader(f):
            try:
                conf = float(r.get("confidence") or 0); v = int(float(r.get("votes") or 0))
            except ValueError:
                continue
            team, num = r.get("team"), (r.get("number") or "").strip()
            if team not in ("home", "away") or not num or conf < MIN_CONF or v < MIN_VOTES:
                continue
            tid = r["track_id"]
            name = nums.get(team, {}).get(num)
            by_track[tid] = {"team": team, "number": num, "name": name}
            votes[team][num] += v
            tracks[(team, num)].append(tid)
            best_conf[(team, num)] = max(best_conf[(team, num)], conf)

    by_player = {"home": {}, "away": {}}
    for (team, num), tids in tracks.items():
        by_player[team][num] = {"name": nums.get(team, {}).get(num) or f"#{num}",
                                "track_ids": tids, "votes": votes[team][num],
                                "confidence": round(best_conf[(team, num)], 3),
                                "named": bool(nums.get(team, {}).get(num))}
    out = {"match_id": mid,
           "home_club": home_club["name"] if home_club else report.get("home"),
           "away_club": away_club["name"] if away_club else report.get("away"),
           "by_track": by_track, "by_player": by_player}
    (d / "report").mkdir(exist_ok=True)
    (d / "report" / f"{mid}_player_ids.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    nh, na = len(by_player["home"]), len(by_player["away"])
    named = sum(1 for t in by_player.values() for p in t.values() if p["named"])
    print(f"{mid:30s} resolved {nh}+{na} numbers ({named} matched to squad names) from {len(by_track)} confident fragments")
    return out

def main():
    ds = [RUNS / sys.argv[1]] if len(sys.argv) > 1 else sorted(d for d in RUNS.glob("*/") if d.is_dir())
    n = 0
    for d in ds:
        if process(d):
            n += 1
    print(f"\n{n} match(es) processed.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
