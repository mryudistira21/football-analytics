#!/usr/bin/env python3
"""Update hub/data.json after Pekan 8.

Sources
-------
- Standings: authoritative ileague.id table page
  (https://ileague.id/table/index/LIGA_NUSANTARA_2026-27), snapshot 2026-12-16,
  full M/W/D/L/GF/GA/GD/Pts for all three groups through Pekan 8.
- Fixtures: Pekan 8 results added from matches/persiba_2026-27.json (which carry
  the ileague FT scores).
- Status: the analysis-pipeline tab, rebuilt from the config + which matches have
  a Track B report in runs/.

Run from repo root:  python3 scripts/update_hub_r8.py
"""
import json, pathlib
from pathlib import Path

ROOT = pathlib.Path(__file__).resolve().parent.parent
HUB = ROOT / "hub" / "data.json"
CFG = ROOT / "matches" / "persiba_2026-27.json"
RUNS = ROOT / "runs"

# ---- authoritative standings (ileague table, 2026-12-16, through Pekan 8) ----
# rows: short, M, W, D, L, GF, GA, Pts  (GD + rank derived); order = table order
STAND = {
    "A": [
        ("PKB", 7, 6, 0, 1, 16, 3, 18),
        ("PKT", 7, 4, 2, 1, 15, 7, 14),
        ("PKO", 7, 3, 1, 3, 12, 6, 10),
        ("PSK", 7, 3, 1, 3, 11, 10, 10),
        ("BAT", 7, 3, 0, 4, 17, 9, 9),
        ("PKN", 6, 2, 2, 2, 12, 9, 8),
        ("PJU", 7, 0, 0, 7, 3, 42, 0),
    ],
    "B": [
        ("GRS", 8, 4, 4, 0, 11, 4, 16),
        ("PSF", 8, 5, 1, 2, 10, 7, 16),
        ("PKA", 8, 4, 2, 2, 10, 7, 14),
        ("BTL", 8, 3, 2, 3, 13, 10, 11),
        ("PBO", 8, 2, 3, 3, 5, 6, 9),
        ("PBG", 8, 2, 2, 4, 9, 13, 8),
        ("PNG", 8, 1, 3, 4, 6, 10, 6),
        ("PIP", 8, 1, 3, 4, 5, 12, 3),  # 3-point deduction applied by ileague
    ],
    "C": [
        ("PSD", 8, 5, 2, 1, 10, 4, 17),
        ("PKP", 8, 4, 2, 2, 12, 10, 14),
        ("DON", 8, 2, 4, 2, 20, 17, 10),
        ("PKU", 8, 2, 4, 2, 12, 10, 10),
        ("PSU", 8, 3, 1, 4, 13, 12, 10),
        ("PPI", 8, 2, 4, 2, 12, 13, 10),
        ("PNB", 8, 1, 4, 3, 8, 15, 7),
        ("NGA", 8, 0, 5, 3, 10, 16, 5),
    ],
}
DEDUCTION = {"PIP": 3}  # clubs with a points deduction (shown as a note)

hub = json.loads(HUB.read_text(encoding="utf-8"))
by_short = {c["short"]: c for c in hub["clubs"]}

standings = {}
for g, rows in STAND.items():
    out = []
    for rank, (s, m, w, d, l, gf, ga, pts) in enumerate(rows, 1):
        row = {"short": s, "name": by_short[s]["name"], "rank": rank, "pts": pts,
               "p": m, "w": w, "d": d, "l": l, "gf": gf, "ga": ga, "gd": gf - ga}
        if s in DEDUCTION:
            row["deduction"] = DEDUCTION[s]
        out.append(row)
    standings[g] = out
hub["standings"] = standings
# The hub's live table starts from this snapshot and applies only results it does
# not already contain: changed scores, and matches after this round.
hub["standings_round"] = 8

# ---- fixtures: add Pekan 8 results from the config ----
cfg = json.loads(CFG.read_text(encoding="utf-8"))
matches = cfg["matches"] if isinstance(cfg, dict) else cfg

# config display name -> short
name2short = {c["name"].lower(): c["short"] for c in hub["clubs"]}
alias = {  # config spellings / ileague spellings -> short
    "persiba bantul": "BTL", "persika karanganyar": "PKA", "persipa": "PIP",
    "persipa pati": "PIP", "gresik united fc": "GRS", "gresik united": "GRS",
    "putra sang fajar fc": "PSF", "persinga ngawi": "PNG",
    "persibangga purbalingga": "PBG", "persibo bojonegoro": "PBO",
    "ps ngada": "NGA", "ps. ngada": "NGA", "pasuruan united": "PSU",
    "persipani paniai": "PPI", "persikutim patriot united": "PKU",
    "perseden denpasar": "PSD", "persinab fc": "PNB", "persinab": "PNB",
    "donggala united fc": "DON", "persekabpas": "PKP",
    "batavia fc": "BAT", "persitara jakarta utara": "PJU",
    "persikota kota tangerang": "PKO", "pekanbaru fc": "PKB",
    "persekat": "PKT", "pesik kuningan": "PSK", "persikotas nusantara": "PKN",
}
def short_of(nm):
    k = nm.strip().lower()
    return name2short.get(k) or alias.get(k) or k.upper()[:3]

fixtures = [f for f in hub["fixtures"] if f.get("round") != "Pekan 8"]  # replace any R8
for m in matches:
    if m.get("round") != "Pekan 8" or not m.get("score"):
        continue
    hg, ag = m["score"]
    fixtures.append({
        "date": m.get("date", "2026-12-12"),
        "home": short_of(m["home"]), "hg": hg, "ag": ag, "away": short_of(m["away"]),
        "venue": m.get("stadion", ""), "round": "Pekan 8", "group": m.get("group", ""),
        "scorers_home": [], "scorers_away": [],
    })
# ---- every config match becomes a fixture (so any match can be opened/edited) ----
# The hub used to carry only the tracked matches + Pekan 8. Add the rest from the
# match config. Most config rows have no date: borrow one from the same round
# (same group first), else PERSIBA's date that round. Played rounds without a
# known score are flagged score_unknown so they list under Results, not Upcoming.
import re as _re0
def _rnum(r):
    m = _re0.search(r"\d+", str(r or ""))
    return int(m.group()) if m else 0
def _key(rnd, h, a):
    return f"{_rnum(rnd)}_{h}_{a}"
have = {_key(f.get("round"), f["home"], f["away"]): f for f in fixtures}
round_dates = {}
for f in fixtures:
    if f.get("date"):
        round_dates.setdefault((f.get("round"), f.get("group")), f["date"])
        round_dates.setdefault((f.get("round"), None), f["date"])
for s in hub.get("persiba_schedule", []) or []:
    round_dates.setdefault((f"Pekan {s.get('round')}", None), s.get("date"))
played_upto = max([_rnum(m.get("round")) for m in matches if m.get("score")] + [0])
added = 0
for m in matches:
    h, a = short_of(m["home"]), short_of(m["away"])
    k = _key(m.get("round"), h, a)
    if k in have:
        f = have[k]
        if f.get("hg") is None and m.get("score"):
            f["hg"], f["ag"] = m["score"]
            f.pop("score_unknown", None)
        elif f.get("hg") is None and _rnum(m.get("round")) <= played_upto:
            f["score_unknown"] = True
        continue
    sc = m.get("score")
    date = (m.get("date") or round_dates.get((m.get("round"), m.get("group")))
            or round_dates.get((m.get("round"), None)) or "")
    f = {"date": date, "home": h, "hg": sc[0] if sc else None, "ag": sc[1] if sc else None, "away": a,
         "venue": m.get("stadion", ""), "round": m.get("round", ""), "group": m.get("group", ""),
         "scorers_home": [], "scorers_away": []}
    if not sc and _rnum(m.get("round")) <= played_upto:
        f["score_unknown"] = True
    fixtures.append(f); have[k] = f; added += 1
# PERSIBA's known run-in beyond the config (upcoming; scores entered in the hub
# then count in the live table).
for s in hub.get("persiba_schedule", []) or []:
    if _rnum(s.get("round")) <= played_upto:
        continue
    rnd = f"Pekan {_rnum(s.get('round'))}"
    k = _key(rnd, s["home"], s["away"])
    if k in have:
        continue
    nm = hub.get("next_match") or {}
    venue = nm.get("venue", "") if (nm.get("home"), nm.get("away")) == (s["home"], s["away"]) else ""
    f = {"date": s.get("date", ""), "home": s["home"], "hg": None, "ag": None, "away": s["away"],
         "venue": venue, "round": rnd, "group": "B", "scorers_home": [], "scorers_away": []}
    fixtures.append(f); have[k] = f; added += 1
# Full league schedule (data/schedule.json, from scripts/import_schedule.py):
# adds any match still missing (rounds 1-14) and fills venue, video link and officials.
_sched = ROOT / "data" / "schedule.json"
if Path(_sched).exists():
    sched = json.loads(Path(_sched).read_text(encoding="utf-8"))["matches"]
    nsched = 0
    for m in sched:
        rnd = f"Pekan {m['round']}"
        k = _key(rnd, m["home"], m["away"])
        f = have.get(k)
        if f is None:
            # same pairing listed the other way round in the older data: keep that one
            if _key(rnd, m["away"], m["home"]) in have:
                continue
            f = {"date": "", "home": m["home"], "hg": None, "ag": None, "away": m["away"], "venue": m["venue"],
                 "round": rnd, "group": m["group"], "scorers_home": [], "scorers_away": []}
            if m["round"] <= played_upto:
                f["score_unknown"] = True
            fixtures.append(f); have[k] = f; added += 1; nsched += 1
        if not f.get("venue"): f["venue"] = m["venue"]
        if not f.get("group"): f["group"] = m["group"]
        if m.get("video"): f["video"] = m["video"]
        if m.get("officials"): f["officials"] = m["officials"]
    print(f"schedule: +{nsched} matches from data/schedule.json")
fixtures.sort(key=lambda f: (_rnum(f.get("round")), f.get("date") or "9999", f.get("group") or "", f["home"]))
print(f"fixtures: +{added} from the match config / PERSIBA run-in / schedule ({len(fixtures)} total)")
fixtures.sort(key=lambda f: (_rnum(f.get("round")), f.get("date") or "", f["home"]))
hub["fixtures"] = fixtures

# ---- status: analysis pipeline (all groups), rebuilt from config + runs/ + football.db ----
# stages use the hub renderer's vocabulary: analysed / queued / ready / needs_times / not_set_up
tracked = set()
reported = set()
for d in RUNS.glob("*/report/*_team_report.json"):
    tracked.add(d.parent.parent.name)
    reported.add(d.parent.parent.name)
for d in RUNS.glob("*/"):
    if list(d.glob("*_tracking.csv")):
        tracked.add(d.name)
# The laptop keeps every processed match in football.db even after runs/ is cleaned up,
# and the replay index lists matches whose tracking was turned into a 2D replay.
import os, sqlite3
_db = Path(os.environ.get("FOOTBALL_DB") or ROOT / "football.db")
if _db.exists():
    try:
        _con = sqlite3.connect(str(_db))
        for (mid,) in _con.execute("select distinct match_id from team_metrics"):
            tracked.add(mid); reported.add(mid)
        _con.close()
    except sqlite3.Error as e:
        print(f"  (could not read {_db.name}: {e})")
for _m in (json.loads((ROOT / "site" / "replay" / "index.json").read_text(encoding="utf-8")).get("matches", [])
           if (ROOT / "site" / "replay" / "index.json").exists() else []):
    tracked.add(_m.get("id"))

nm = hub.get("next_match", {})
next_opp = next((s for s in (nm.get("home"), nm.get("away")) if s and s != "BTL"), None)

status = []
for m in matches:
    mid = m.get("match_id")
    h, a = short_of(m["home"]), short_of(m["away"])
    has_report = bool(mid and mid in reported)
    is_tracked = bool(mid and mid in tracked)
    has_video = bool(m.get("video_url") and str(m.get("video_url")).startswith("http"))
    has_periods = bool(m.get("periods", {}).get("1"))
    if is_tracked and has_report:
        stage, label, why = "analysed", "Analysed ✓", ["Track B report in runs/"]
    elif is_tracked:
        stage, label, why = "queued", "Queued (tracking done)", ["tracking.csv present, report pending"]
    elif has_video and has_periods:
        stage, label, why = "ready", "Ready to run", ["video + period times set"]
    elif has_video:
        stage, label, why = "needs_times", "Needs period times", ["has video, no 1H/2H splits"]
    else:
        stage, label, why = "not_set_up", "Not set up", ["no video link yet"]
    # 'why' drives the "PERSIBA + next opponent" filter: non-empty only for those rows
    rel = []
    if "BTL" in (h, a):
        rel = ["PERSIBA match"] + why
    elif next_opp and next_opp in (h, a):
        rel = ["next opponent"] + why
    status.append({
        "match_id": mid, "date": m.get("date", ""), "round": m.get("round", ""), "group": m.get("group", ""),
        "home": h, "away": a,
        "hg": (m["score"][0] if m.get("score") else None),
        "ag": (m["score"][1] if m.get("score") else None),
        "played": bool(m.get("score")), "stage": stage, "label": label,
        "why": rel, "notes": " · ".join(why)}  )
hub["status"] = status

# ---- sync clubs from data/clubs.json (squads + editable profile fields) ----
# data/clubs.json is the source of truth: the hub's "Export clubs.json" writes it,
# including player DOB / foot / height / weight / club history and club details.
# Keep only the hub-computed group (and a stadium the source doesn't set).
src_clubs = {c["short"]: c for c in json.loads((ROOT / "data" / "clubs.json").read_text(encoding="utf-8"))["clubs"]}
for c in hub["clubs"]:
    s = src_clubs.get(c["short"])
    if not s:
        continue
    keep = {"group": c.get("group")}
    if not s.get("stadium") and c.get("stadium"):
        keep["stadium"] = c["stadium"]
    c.clear()
    c.update(json.loads(json.dumps(s)))
    c.update({k: v for k, v in keep.items() if v})
    c.pop("_edited", None)

# ---- merge hand-entered match details (hub "Export match data") ----
# data/match_events.json: {"matches": {"<round#>_<HOME>_<AWAY>": {hg, ag, goals, xi,
# subs, cards, notes}}}. Sets the score, rebuilds the scorer strings and keeps the
# full detail as fixture["events"] for the hub's match page.
import re as _re
ev_path = ROOT / "data" / "match_events.json"
if ev_path.exists():
    events = json.loads(ev_path.read_text(encoding="utf-8")).get("matches", {})
    squads = {c["short"]: {str(p["number"]): p["name"] for p in c.get("players", [])} for c in hub["clubs"]}
    def fx_key(f):
        return f"{_re.sub(r'[^0-9]', '', str(f.get('round', ''))) or 'x'}_{f['home']}_{f['away']}"
    def scorer_label(f, g):
        own = g.get("kind") == "own goal"
        side = g.get("side")
        team = (f["away"] if side == "home" else f["home"]) if own else (f["home"] if side == "home" else f["away"])
        no = str(g.get("scorer", ""))
        name = squads.get(team, {}).get(no) or (f"#{no}" if no else "Unknown")
        minute = f" {g['min']}'" if g.get("min") not in ("", None) else ""
        tag = " (pen)" if g.get("kind") == "penalty" else (" (og)" if own else "")
        return f"{name}{minute}{tag}"
    merged = 0
    # Matches added in the hub ("+ Add match") travel with their own definition.
    have_keys = {fx_key(f) for f in hub["fixtures"]}
    for k, ed in events.items():
        fx = ed.get("fx") if isinstance(ed, dict) else None
        if fx and k not in have_keys and fx.get("home") and fx.get("away"):
            hub["fixtures"].append({"date": fx.get("date", ""), "home": fx["home"], "hg": None, "ag": None,
                                    "away": fx["away"], "venue": fx.get("venue", ""), "round": fx.get("round", ""),
                                    "group": fx.get("group", ""), "scorers_home": [], "scorers_away": []})
            have_keys.add(k)
    for f in hub["fixtures"]:
        ed = events.get(fx_key(f))
        if not ed:
            continue
        clean = {k: v for k, v in ed.items() if k not in ("round", "home", "away", "fx")}
        f["events"] = clean
        # keep the published score: the hub's live table needs it to apply a correction
        f.setdefault("orig_score", [f.get("hg"), f.get("ag")])
        if clean.get("hg") not in ("", None) and clean.get("ag") not in ("", None):
            f["hg"], f["ag"] = int(clean["hg"]), int(clean["ag"])
        goals = sorted(clean.get("goals") or [], key=lambda g: int(g.get("min") or 0))
        if goals:
            f["scorers_home"] = [scorer_label(f, g) for g in goals if g.get("side") == "home"]
            f["scorers_away"] = [scorer_label(f, g) for g in goals if g.get("side") == "away"]
        merged += 1
    print(f"match details merged into {merged} fixture(s) from data/match_events.json")
    hub["fixtures"].sort(key=lambda f: (_rnum(f.get("round")), f.get("date") or "", f["home"]))

# ---- enrich clubs with home stadium from the config (real data) ----
stad = {}
for m in matches:
    s = short_of(m["home"]); v = m.get("stadion")
    if v and s not in stad:
        stad[s] = v
for c in hub["clubs"]:
    if c["short"] in stad and not c.get("stadium"):
        c["stadium"] = stad[c["short"]]

# ---- meta ----
hub["updated"] = "2026-12-16"
hub["note"] = ("Standings: ileague.id table (through Pekan 8, snapshot 2026-12-16). "
               "Fixtures: Pekan 8 FT scores from ileague. Scorers list is older "
               "(through ~Pekan 4) pending the ileague top-skor page. Status = Track B pipeline.")

HUB.write_text(json.dumps(hub, ensure_ascii=False, indent=1), encoding="utf-8")
nt = sum(1 for s in status if s["stage"] in ("analysed", "queued"))
print(f"standings: A={len(standings['A'])} B={len(standings['B'])} C={len(standings['C'])}")
print(f"fixtures: {len(fixtures)} (R8 added)")
print(f"status: {len(status)} rows, {nt} tracked")
print("Group B order:", " ".join(f"{r['short']}={r['pts']}" for r in standings["B"]))
