#!/usr/bin/env python3
"""Combine per-match Track B team reports (runs/*/report/*_team_report.json) into
data/trackb_metrics.json, and print PERSIBA and Persika form summaries."""
import json, glob, os
from collections import defaultdict

def norm(n): return n.lower()
matches=[]
for jp in sorted(glob.glob("runs/*/report/*_team_report.json")):
    d=json.load(open(jp))
    mid=d["match_id"]
    dirc=d.get("direction_check",{})
    rec={"match_id":mid,"round":d.get("round"),"home":d["home"],"away":d["away"],
         "score":d.get("score"),"dir_conf":dirc.get("confidence"),"dir_used":dirc.get("used")}
    for ph in ("1","2","all"):
        P=d["periods"].get(ph,{})
        for side in ("home","away"):
            s=P.get(side,{})
            rec[f"{side}_{ph}"]={
                "poss":s.get("possession_share"),"block":s.get("block_height_m"),
                "defline":s.get("def_line_m"),"width":s.get("width_m"),"length":s.get("length_m"),
                "press":s.get("press_share"),"cp_regain":s.get("counter_press_regain_share"),
                "cp_losses":s.get("counter_press_losses"),
            }
        rec[f"terr_{ph}"]=P.get("territory_home_view")
    rec["phys"]={side:d["physical"]["team_totals"].get(side,{}) for side in ("home","away")}
    matches.append(rec)

os.makedirs("data",exist_ok=True)
json.dump({"matches":matches},open("data/trackb_metrics.json","w"),indent=1,ensure_ascii=False)
print(f"wrote data/trackb_metrics.json ({len(matches)} matches)\n")

def side_of(rec, team_kw):
    if team_kw in norm(rec["home"]): return "home"
    if team_kw in norm(rec["away"]): return "away"
    return None

def form(team_kw, label):
    print(f"=== {label} — full-match, per game ===")
    print(f"{'match':30s} {'H/A':3s} {'score':6s} {'poss':>5} {'block':>6} {'press':>6} {'cp':>5} {'dist':>6} {'HI':>5} {'dir':>8}")
    agg=defaultdict(list)
    for r in sorted(matches,key=lambda x:x["match_id"]):
        sd=side_of(r,team_kw)
        if not sd: continue
        a=r[f"{sd}_all"]; ph=r["phys"][sd]
        sc=r["score"]; scs=f"{sc[0]}-{sc[1]}" if sc else "?"
        poss=a["poss"] or 0; 
        print(f"{r['match_id']:30s} {sd[0].upper():3s} {scs:6s} {poss*100:4.0f}% {str(a['block'])+'m':>6} {(a['press'] or 0)*100:4.0f}% {(a['cp_regain'] or 0)*100:3.0f}% {ph.get('distance_km','?'):>5}k {ph.get('hi_distance_km','?'):>4} {str(r['dir_conf']):>8}")
        agg["poss"].append(poss); 
        if a["block"]: agg["block"].append(a["block"])
        if ph.get("distance_km"): agg["dist"].append(ph["distance_km"])
        if a["cp_regain"] is not None: agg["cp"].append(a["cp_regain"])
    import statistics as st
    def m(k): v=agg[k]; return sum(v)/len(v) if v else 0
    print(f"  AVG poss {m('poss')*100:.0f}% · block {m('block'):.1f}m · cp-regain {m('cp')*100:.0f}% · dist {m('dist'):.1f}km\n")

form("bantul","PERSIBA Bantul")
form("karanganyar","Persika Karanganyar")
