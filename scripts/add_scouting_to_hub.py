#!/usr/bin/env python3
"""Add a 'scouting' block (MD8 Persika vs Persiba, from Track B) to hub/data.json."""
import json
M=json.load(open("data/trackb_metrics.json"))["matches"]
CFG={m["match_id"]:m for m in json.load(open("matches/persiba_2026-27.json"))["matches"]}
SHORT={"PERSIBA Bantul":"Persiba","Persika Karanganyar":"Persika","Gresik United FC":"Gresik",
"Persinga Ngawi":"Persinga","Putra Sang Fajar FC":"PSF","Persibangga Purbalingga":"Persibangga",
"Persibo Bojonegoro":"Persibo","Persipa Pati":"Persipa","Persipa":"Persipa"}
def sh(n): return SHORT.get(n,n)
def rows(kw):
    out=[]
    for r in M:
        side="home" if kw in r["home"].lower() else ("away" if kw in r["away"].lower() else None)
        if not side: continue
        opp=r["away"] if side=="home" else r["home"]; a=r[f"{side}_all"]
        sc=CFG.get(r["match_id"],{}).get("score"); gf=ga=res=None
        if sc: gf,ga=(sc[0],sc[1]) if side=="home" else (sc[1],sc[0]); res="W" if gf>ga else("L" if gf<ga else "D")
        out.append({"opp":sh(opp),"ha":"H" if side=="home" else "A","gf":gf,"ga":ga,"res":res,
                    "round":r.get("round",""),"poss":a["poss"],"block":a["block"],"cp":a["cp_regain"]})
    return out
def agg(rs):
    f=lambda k:[x[k] for x in rs if x[k] is not None]
    mean=lambda v:sum(v)/len(v) if v else 0
    k=[x for x in rs if x["res"]]
    return {"poss":mean(f("poss")),"cp":mean(f("cp")),"block":mean(f("block")),
            "w":sum(x["res"]=="W" for x in k),"d":sum(x["res"]=="D" for x in k),"l":sum(x["res"]=="L" for x in k),
            "gf":sum(x["gf"] for x in k),"ga":sum(x["ga"] for x in k),"n":len(rs),"nknown":len(k)}
PB,PK=rows("bantul"),rows("karanganyar")
d=json.load(open("hub/data.json"))
d["scouting"]={
 "title":"Pekan 8 · Persika vs Persiba","when":"Jumat 12 Desember · Stadion Manahan, Solo · Persika kandang",
 "verdict":"Dua tim penguasa bola yang sama-sama fluktuatif. Persiba sempat mandul di kandang lalu pesta 5–2 lawan PSF; Persika efisien tapi tak lagi tak terkalahkan (kalah 2–3 di Persibangga). Di leg 1 Persika menang 0–1 di Sultan Agung.",
 "home":{"name":"Persika","short":"PKA","rows":PK,"agg":agg(PK)},
 "away":{"name":"Persiba","short":"BTL","rows":PB,"agg":agg(PB)},
 "keys":[
  "Jaga tren gol. Setelah mandul di 2 laga kandang pertama, Persiba pesta 5–2 lawan PSF (Sandi Arta Samosir 2 gol); di tandang pun berani (menang 3–1 di Persibangga, imbang 2–2 di Persipa).",
  "Menit-menit awal. 3 dari 4 gol lawan ke gawang Persiba lahir sebelum menit 30 — start lambat berbahaya lawan Persika yang efisien.",
  "Rebut bola kedua. Keduanya seimbang di counter-press; yang lebih cepat merebut bola kedua mengatur tempo.",
  "Belajar dari leg 1. Persika menang bukan dengan dominasi tapi efisiensi — waspada serangan balik."],
 "caveat":"Dari Track B (tracking video, frame kamera lebar). Jarak lari tak ditampilkan (proksi berisik). Skor 3 laga terbaru (Pekan 6–7) belum masuk.",
 "source":"Track B · skor footballpredictions.ai & ileague.id"}
json.dump(d,open("hub/data.json","w"),indent=1,ensure_ascii=False)
print("added scouting block; home rows",len(PK),"away rows",len(PB))
print("Persika agg",agg(PK)); print("Persiba agg",agg(PB))
