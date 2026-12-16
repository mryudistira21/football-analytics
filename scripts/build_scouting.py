#!/usr/bin/env python3
"""Per-team scouting data for every tracked team, so the hub Scouting tab can
compare ANY matchup (not just Pekan 8).

Reads data/trackb_metrics.json (+ config scores) and writes
data/scouting_teams.json:
  { "generated": "...",
    "teams": { "<SHORT>": {name, short, rows:[{opp,ha,gf,ga,res,round,poss,block,cp}],
                           agg:{poss,cp,block,w,d,l,gf,ga,n,nknown}} } }

Team names in the metrics vary (PERSIBA/Persiba, Persipa/Persipa Pati), so we key
everything by the club short code from data/clubs.json.
"""
import json, pathlib, datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
M = json.loads((ROOT / "data" / "trackb_metrics.json").read_text())["matches"]
CLUBS = json.loads((ROOT / "data" / "clubs.json").read_text())["clubs"]
CFG = {m["match_id"]: m for m in json.loads((ROOT / "matches" / "persiba_2026-27.json").read_text())["matches"]}

name2short = {c["name"].lower(): c["short"] for c in CLUBS}
ALIAS = {"persiba bantul": "BTL", "persika karanganyar": "PKA", "gresik united fc": "GRS",
         "persinga ngawi": "PNG", "putra sang fajar fc": "PSF", "persibangga purbalingga": "PBG",
         "persibo bojonegoro": "PBO", "persipa pati": "PIP", "persipa": "PIP"}
short_name = {c["short"]: c["name"] for c in CLUBS}
display = {"BTL": "Persiba", "PKA": "Persika", "GRS": "Gresik", "PNG": "Persinga",
           "PSF": "PSF", "PBG": "Persibangga", "PBO": "Persibo", "PIP": "Persipa"}

def short_of(n):
    k = n.strip().lower()
    return name2short.get(k) or ALIAS.get(k) or k.upper()[:3]

def disp(sh):
    return display.get(sh, short_name.get(sh, sh))

def rows_for(short):
    out = []
    for r in M:
        side = "home" if short_of(r["home"]) == short else ("away" if short_of(r["away"]) == short else None)
        if not side:
            continue
        opp = r["away"] if side == "home" else r["home"]
        a = r[f"{side}_all"]
        sc = CFG.get(r["match_id"], {}).get("score") or r.get("score")
        gf = ga = res = None
        if sc:
            gf, ga = (sc[0], sc[1]) if side == "home" else (sc[1], sc[0])
            res = "W" if gf > ga else ("L" if gf < ga else "D")
        out.append({"opp": disp(short_of(opp)), "ha": "H" if side == "home" else "A",
                    "gf": gf, "ga": ga, "res": res, "round": r.get("round", ""),
                    "poss": a["poss"], "block": a["block"], "cp": a["cp_regain"]})
    out.sort(key=lambda x: x["round"])
    return out

def agg(rs):
    f = lambda k: [x[k] for x in rs if x.get(k) is not None]
    mean = lambda v: round(sum(v) / len(v), 4) if v else 0
    k = [x for x in rs if x["res"]]
    return {"poss": mean(f("poss")), "cp": mean(f("cp")), "block": mean(f("block")),
            "w": sum(x["res"] == "W" for x in k), "d": sum(x["res"] == "D" for x in k),
            "l": sum(x["res"] == "L" for x in k), "gf": sum(x["gf"] for x in k),
            "ga": sum(x["ga"] for x in k), "n": len(rs), "nknown": len(k)}

shorts = sorted({short_of(r["home"]) for r in M} | {short_of(r["away"]) for r in M})
teams = {}
for s in shorts:
    rs = rows_for(s)
    if rs:
        teams[s] = {"name": disp(s), "short": s, "rows": rs, "agg": agg(rs)}

out = {"generated": datetime.date.today().isoformat(), "teams": teams}
(ROOT / "data" / "scouting_teams.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"wrote data/scouting_teams.json — {len(teams)} teams: " +
      ", ".join(f"{s}({t['agg']['n']})" for s, t in teams.items()))
