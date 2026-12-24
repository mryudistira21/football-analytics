#!/usr/bin/env python3
"""Resolve Track B fragments to players, pooling across re-ID identities.

Pipeline: reid_merge.py groups fragments into identities; this pools each
identity's shirt-number reads (so sparse per-fragment reads add up) and maps the
number to a squad name.

  1. identity map (runs/<mid>/report/<mid>_track_identity.csv) groups track_ids;
     without it, each track is its own identity (pre-re-ID fallback).
  2. per identity, sum shirt-number votes across member tracks (reads with
     confidence >= 0.4) and take the best number if pooled votes >= MIN_VOTES.
  3. map (team, number) -> player name via the club squad in data/clubs.json,
     using the home/away clubs from the match team report.

Writes runs/<mid>/report/<mid>_player_ids.json:
  { home_club, away_club,
    by_track:  {track_id: {identity, team, number, name}},
    by_player: {identity: {team, number, name, track_ids, votes, named}} }

  python scripts/build_player_ids.py [match_id]
"""
import json, csv, sys, glob, pathlib
from collections import defaultdict, Counter

try:
    from scripts import number_fixes
except ImportError:   # run as a plain script from scripts/
    import number_fixes  # type: ignore[no-redef]

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
CLUBS = {c["name"].lower(): c for c in json.loads((ROOT / "data" / "clubs.json").read_text())["clubs"]}
ALIAS = {"persipa": "persipa pati"}
MIN_VOTES = 2
MIN_ROW_CONF = 0.4

def club_for(name):
    if not name:
        return None
    k = name.lower()
    return CLUBS.get(k) or CLUBS.get(ALIAS.get(k, ""), None) or \
        next((c for c in CLUBS.values() if c["name"].lower().startswith(k[:6])), None)

def squad_numbers(club, date=None):
    """Shirt number -> name. A player who moved club stays in the old club with
    "left": {"date", "to"}; the new club's copy has "joined". With a match date,
    pick whoever wore the number then; without one, current players win."""
    def at(p):
        if not date:
            return not p.get("left")
        left, joined = (p.get("left") or {}).get("date"), p.get("joined")
        return (not left or left >= date) and (not joined or joined <= date)
    ps = [p for p in (club or {}).get("players", []) if p.get("number") is not None]
    out = {}
    for p in sorted(ps, key=at):          # matching players last, so they win
        out[str(p["number"])] = p.get("name", "")
    return out

def load_identity(d):
    p = glob.glob(str(d / "report" / "*_track_identity.csv"))
    if not p:
        return None
    m = {}
    with open(p[0]) as f:
        for r in csv.DictReader(f):
            m[r["track_id"]] = (r["identity_id"], r.get("team", "unknown"))
    return m

def process(d):
    mid = d.name
    tm = glob.glob(str(d / "*_track_map.csv"))
    rep = glob.glob(str(d / "report" / "*_team_report.json"))
    if not tm:
        return None
    report = json.load(open(rep[0])) if rep else {}
    home_club, away_club = club_for(report.get("home")), club_for(report.get("away"))
    mdate = str(report.get("date") or "")[:10] or None
    nums = {"home": squad_numbers(home_club, mdate), "away": squad_numbers(away_club, mdate)}

    identity = load_identity(d)                         # track_id -> (identity, team) or None
    def ident_of(tid, team):
        return identity[tid][0] if (identity and tid in identity) else tid

    # pool number votes + team per identity
    votes = defaultdict(lambda: defaultdict(int))      # identity -> number -> votes
    team_votes = defaultdict(Counter)                  # identity -> team -> weight
    with open(tm[0]) as f:
        tm_rows = number_fixes.apply(csv.DictReader(f), number_fixes.load(d, mid))   # Tagger fixes on top of OCR
        for r in tm_rows:
            try:
                conf = float(r.get("confidence") or 0); v = int(float(r.get("votes") or 0))
            except ValueError:
                continue
            team, num, tid = r.get("team"), (r.get("number") or "").strip(), r["track_id"]
            if team not in ("home", "away"):
                continue
            iid = ident_of(tid, team)
            team_votes[iid][team] += max(1, v)
            if num and conf >= MIN_ROW_CONF:
                votes[iid][num] += v

    # members per identity (from identity map, so physical fragments are covered too)
    members = defaultdict(list)
    if identity:
        for tid, (iid, _team) in identity.items():
            members[iid].append(tid)
    else:
        for iid in votes:
            members[iid] = [iid]

    by_track, by_player = {}, {"home": {}, "away": {}}
    for iid in set(list(votes) + list(members)):
        team = (team_votes[iid].most_common(1)[0][0] if team_votes[iid]
                else (identity[iid][1] if identity and iid in identity else "unknown"))
        if team not in ("home", "away"):
            continue
        best_num, best_v = None, 0
        for num, v in votes[iid].items():
            if v > best_v:
                best_num, best_v = num, v
        number = best_num if best_v >= MIN_VOTES else None
        name = nums.get(team, {}).get(number) if number else None
        mem = members.get(iid, [iid])
        if number:
            by_player[team][str(iid)] = {"number": number, "name": name or f"#{number}",
                                         "track_ids": mem, "votes": best_v,
                                         "named": bool(name)}
        for tid in mem:
            by_track[tid] = {"identity": str(iid), "team": team, "number": number, "name": name}

    out = {"match_id": mid,
           "home_club": home_club["name"] if home_club else report.get("home"),
           "away_club": away_club["name"] if away_club else report.get("away"),
           "reid": bool(identity), "by_track": by_track, "by_player": by_player}
    (d / "report").mkdir(exist_ok=True)
    (d / "report" / f"{mid}_player_ids.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    nh, na = len(by_player["home"]), len(by_player["away"])
    named = sum(1 for t in by_player.values() for p in t.values() if p["named"])
    print(f"{mid:30s} {'re-ID ' if identity else 'per-track '}| {nh}+{na} numbers "
          f"({named} named) from {len(by_track)} fragments")
    return out

def main():
    ds = [RUNS / sys.argv[1]] if len(sys.argv) > 1 else sorted(d for d in RUNS.glob("*/") if d.is_dir())
    n = sum(1 for d in ds if process(d))
    print(f"\n{n} match(es) processed.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
