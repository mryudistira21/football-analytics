#!/usr/bin/env python3
"""Per-match physical 'FM cards' from Track B.

Honest about the data limit: shirt-number OCR resolved almost no players
(track_map coverage is tiny), and tracks are fragmented, so we CANNOT produce
named per-player season cards. What we can give per match is:

  * reliable TEAM physical totals (distance, high-intensity, sprint, touches);
  * a 'top running outputs' list = the longest-lived track fragments with their
    distance, dist/min, high-intensity and sprint distance — each an unresolved
    track fragment, NOT a named player. Where track_map resolved a shirt number
    with confidence, it is shown.

top_speed is clamped at the pipeline max (32.4 km/h) so it is not a per-fragment
discriminator; we report distance-based outputs instead.

Writes data/fmcards.json.  Run from repo root.
"""
import json, glob, csv, pathlib
from collections import defaultdict

try:
    from scripts import number_fixes
except ImportError:   # run as a plain script from scripts/
    import number_fixes  # type: ignore[no-redef]

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
OUT = ROOT / "data" / "fmcards.json"

MIN_MINUTES = 0.5
TOP_N = 10

def load_numbers(d):
    """track_id -> shirt number, only reasonably confident reads."""
    g = glob.glob(str(d / "*_track_map.csv"))
    nums = {}
    if not g:
        return nums
    with open(g[0]) as f:
        rows = number_fixes.apply(csv.DictReader(f), number_fixes.load(d, d.name))   # Tagger fixes on top of OCR
        for row in rows:
            try:
                conf = float(row.get("confidence") or 0); votes = int(float(row.get("votes") or 0))
            except ValueError:
                continue
            if conf >= 0.6 and votes >= 2 and row.get("number"):
                nums[row["track_id"]] = row["number"]
    return nums

def process(d):
    pj = glob.glob(str(d / "report" / "*_player_physical.json"))
    pc = glob.glob(str(d / "report" / "*_player_physical.csv"))
    rep = glob.glob(str(d / "report" / "*_team_report.json"))
    if not (pj and pc and rep):
        return None
    totals = json.load(open(pj[0])).get("team_totals", {})
    report = json.load(open(rep[0]))
    nums = load_numbers(d)
    # resolved identities (track_id -> number + name), when build_player_ids has run
    pid = glob.glob(str(d / "report" / "*_player_ids.json"))
    tid_num, tid_name, tid_ident = {}, {}, {}
    have_reid = False
    if pid:
        pj = json.load(open(pid[0])); have_reid = bool(pj.get("reid"))
        for tid, info in pj.get("by_track", {}).items():
            tid_num[tid] = info.get("number"); tid_name[tid] = info.get("name")
            tid_ident[tid] = info.get("identity")
    rows = defaultdict(list)
    with open(pc[0]) as f:
        for r in csv.DictReader(f):
            try:
                mins = float(r["minutes"]); dist = float(r["distance_m"])
            except (ValueError, KeyError):
                continue
            # keep tiny fragments: with re-ID they merge into a player. The per-fragment
            # MIN_MINUTES floor is applied only to the 'top outputs' fallback list below.
            tm = r["team"] if r["team"] in ("home", "away") else ("home" if r["team"] == report.get("home") else "away")
            tid = r["track_id"]
            rows[tm].append({
                "track_id": tid, "number": tid_num.get(tid) or nums.get(tid),
                "name": tid_name.get(tid), "identity": tid_ident.get(tid),
                "minutes": round(mins, 1), "distance_m": round(dist),
                "dist_per_min": round(float(r.get("dist_per_min", 0))),
                "hi_distance_m": round(float(r.get("hi_distance_m", 0))),
                "sprint_distance_m": round(float(r.get("sprint_distance_m", 0))),
                "top_speed_kmh": round(float(r.get("top_speed_kmh", 0)), 1),
            })

    def aggregate_players(side_rows):
        """Merge fragments into players: by re-ID identity when available, else by
        resolved shirt number. A merged player (>=2 fragments) or a numbered one is
        kept; lone unnamed fragments are left to the 'top outputs' list."""
        groups = {}
        for x in side_rows:
            key = ("id", x["identity"]) if x.get("identity") else (("num", x["number"]) if x["number"] else None)
            if key is None:
                continue
            p = groups.setdefault(key, {"number": x["number"], "name": x["name"],
                "minutes": 0.0, "distance_m": 0, "hi_distance_m": 0, "sprint_distance_m": 0,
                "top_speed_kmh": 0.0, "fragments": 0})
            p["minutes"] += x["minutes"]; p["distance_m"] += x["distance_m"]
            p["hi_distance_m"] += x["hi_distance_m"]; p["sprint_distance_m"] += x["sprint_distance_m"]
            p["top_speed_kmh"] = max(p["top_speed_kmh"], x["top_speed_kmh"])
            p["number"] = p["number"] or x["number"]; p["name"] = p["name"] or x["name"]
            p["fragments"] += 1
        out = []
        for p in groups.values():
            if not (p["number"] or p["fragments"] >= 2):
                continue
            p["minutes"] = round(p["minutes"], 1)
            p["dist_per_min"] = round(p["distance_m"] / p["minutes"]) if p["minutes"] else 0
            out.append(p)
        return sorted(out, key=lambda p: p["distance_m"], reverse=True)

    teams = {}
    for side in ("home", "away"):
        top = sorted([x for x in rows[side] if x["minutes"] >= MIN_MINUTES],
                     key=lambda x: x["distance_m"], reverse=True)[:TOP_N]
        teams[side] = {"totals": totals.get(side, {}), "top": top,
                       "players": aggregate_players(rows[side]), "fragments": len(rows[side])}
    named = sum(1 for t in teams.values() for p in t["players"] if p.get("name"))
    return {"match_id": report.get("match_id", d.name),
            "home_name": report.get("home"), "away_name": report.get("away"),
            "score": report.get("score"), "round": report.get("round"),
            "resolved_numbers": sum(len(t["players"]) for t in teams.values()),
            "named_players": named, "teams": teams}

def main():
    out = {}
    for d in sorted(RUNS.glob("*/")):
        r = process(d)
        if r:
            out[r["match_id"]] = r
            print(f"{r['match_id']:30s} {r['home_name'][:12]:12s} "
                  f"{r['teams']['home']['totals'].get('distance_km','?')}km  vs  "
                  f"{r['away_name'][:12]:12s} {r['teams']['away']['totals'].get('distance_km','?')}km  "
                  f"(numbers resolved: {r['resolved_numbers']})")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nwrote {OUT} ({len(out)} matches)")

if __name__ == "__main__":
    main()
