#!/usr/bin/env python3
"""Tracking CSV -> compact replay JSON + the viewer's index.

Each kept frame: [t_ms, period, [team,tid,x10,y10,...], [bx10,by10]|0, cam]
(team 0=home 1=away 2=other). Downsamples to TARGET_FPS.

Usage:
  python scripts/build_replay_data.py                # all tracked matches in runs/
  python scripts/build_replay_data.py <match_id>     # just one

Writes site/replay/<mid>.json and rebuilds site/replay/index.json
(home/away/score/round pulled from each match's Track B team report, else config).
"""
import csv, json, sys, os, glob, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
OUT = ROOT / "site" / "replay"
TARGET_FPS = 2.5

def convert(csv_path, out_path):
    from collections import defaultdict
    frames = defaultdict(lambda: {"t": None, "p": [], "b": 0, "per": 1, "cam": ""})
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            fr = int(row["frame"]); fo = frames[fr]
            fo["t"] = float(row["video_seconds"]); fo["per"] = int(row["period"]); fo["cam"] = row["camera_state"]
            if not row.get("x"):
                continue
            x = round(float(row["x"]) * 10); y = round(float(row["y"]) * 10)
            if row["role"] == "ball":
                fo["b"] = [x, y]
            else:
                t = {"home": 0, "away": 1}.get(row["team"], 2)
                fo["p"] += [t, int(row["track_id"]), x, y]
    keys = sorted(frames)
    out, last = [], -9
    for k in keys:
        fo = frames[k]
        if fo["t"] is None or fo["t"] - last < 1.0 / TARGET_FPS:
            continue
        last = fo["t"]
        out.append([int(fo["t"] * 1000), fo["per"], fo["p"], fo["b"], fo["cam"][:1]])
    json.dump({"fps": TARGET_FPS, "pitch": [105, 68], "frames": out},
              open(out_path, "w"), separators=(",", ":"))
    return len(out)

def _group_lookup():
    name2grp = {}
    hub_p = ROOT / "hub" / "data.json"
    if hub_p.exists():
        for g, rows in (json.load(open(hub_p, encoding="utf-8")).get("standings") or {}).items():
            for r in rows:
                name2grp[(r.get("name") or "").strip().lower()] = g
                name2grp[(r.get("short") or "").strip().lower()] = g
    clubs_p = ROOT / "data" / "clubs.json"
    if clubs_p.exists():
        for c in json.load(open(clubs_p, encoding="utf-8")).get("clubs", []):
            g = c.get("group") or name2grp.get((c.get("name") or "").strip().lower()) or ""
            if g:
                name2grp[(c.get("name") or "").strip().lower()] = g
                name2grp[(c.get("short") or "").strip().lower()] = g
    return name2grp

def meta_for(mid, name2grp=None):
    rep = glob.glob(str(RUNS / mid / "report" / "*_team_report.json"))
    if rep:
        j = json.load(open(rep[0]))
        home, away = j.get("home"), j.get("away")
        grp = ""
        if name2grp:
            for nm in (home, away):
                k = (nm or "").strip().lower()
                grp = name2grp.get(k) or next((g for a, g in name2grp.items() if len(a) >= 5 and (a in k or k in a)), "")
                if grp:
                    break
        return {"id": mid, "home": home, "away": away,
                "score": j.get("score"), "round": j.get("round"), "group": grp}
    return {"id": mid, "home": mid, "away": "", "score": None, "round": "", "group": ""}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 1:
        mids = [sys.argv[1]]
    else:
        mids = sorted(d.parent.name for d in RUNS.glob("*/*_tracking.csv"))
    if not mids:
        print("No tracking CSVs in runs/ — nothing to build."); return 0
    index = []
    name2grp = _group_lookup()
    for mid in mids:
        csvp = RUNS / mid / f"{mid}_tracking.csv"
        if not csvp.exists():
            print(f"  skip {mid}: no tracking.csv"); continue
        n = convert(csvp, OUT / f"{mid}.json")
        sz = (OUT / f"{mid}.json").stat().st_size / 1024
        index.append(meta_for(mid, name2grp))
        print(f"{mid}: {n} frames, {sz:.0f} KB")
    # merge into any existing index (keep matches not rebuilt this run)
    idx_path = OUT / "index.json"
    existing = {}
    if idx_path.exists():
        try:
            for m in json.load(open(idx_path)).get("matches", []):
                existing[m["id"]] = m
        except Exception:
            pass
    for m in index:
        existing[m["id"]] = m
    json.dump({"matches": list(existing.values())}, open(idx_path, "w"), ensure_ascii=False, indent=1)
    print(f"index.json: {len(existing)} matches")
    return 0

if __name__ == "__main__":
    sys.exit(main())
