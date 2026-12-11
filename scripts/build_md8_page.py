#!/usr/bin/env python3
"""Build the Matchday-8 Persika vs Persiba scouting page (Sofascore-style) from
data/trackb_metrics.json + config scores -> site/md8_review.html."""
import json, os, html

M=json.load(open("data/trackb_metrics.json"))["matches"]
CFG={m["match_id"]:m for m in json.load(open("matches/persiba_2026-27.json"))["matches"]}
SHORT={"PERSIBA Bantul":"Persiba","Persika Karanganyar":"Persika","Gresik United FC":"Gresik",
"Persinga Ngawi":"Persinga","Putra Sang Fajar FC":"PSF","Persibangga Purbalingga":"Persibangga",
"Persibo Bojonegoro":"Persibo","Persipa Pati":"Persipa","Persipa":"Persipa"}
def sh(n): return SHORT.get(n,n)

def team_rows(kw):
    rows=[]
    for r in M:
        side = "home" if kw in r["home"].lower() else ("away" if kw in r["away"].lower() else None)
        if not side: continue
        opp = r["away"] if side=="home" else r["home"]
        a=r[f"{side}_all"]
        sc=CFG.get(r["match_id"],{}).get("score")
        gf=ga=None; res=None
        if sc:
            gf,ga=(sc[0],sc[1]) if side=="home" else (sc[1],sc[0])
            res = "W" if gf>ga else ("L" if gf<ga else "D")
        rows.append({"opp":sh(opp),"ha":"H" if side=="home" else "A","gf":gf,"ga":ga,"res":res,
                     "poss":a["poss"],"block":a["block"],"cp":a["cp_regain"],"rnd":r.get("round","")})
    return rows

def agg(rows):
    poss=[x["poss"] for x in rows if x["poss"] is not None]
    cp=[x["cp"] for x in rows if x["cp"] is not None]
    bl=[x["block"] for x in rows if x["block"] is not None]
    known=[x for x in rows if x["res"]]
    w=sum(1 for x in known if x["res"]=="W"); d=sum(1 for x in known if x["res"]=="D"); l=sum(1 for x in known if x["res"]=="L")
    gf=sum(x["gf"] for x in known); ga=sum(x["ga"] for x in known)
    return {"poss":sum(poss)/len(poss) if poss else 0,"cp":sum(cp)/len(cp) if cp else 0,
            "block":sum(bl)/len(bl) if bl else 0,"w":w,"d":d,"l":l,"gf":gf,"ga":ga,"n":len(rows),"nknown":len(known)}

PB=team_rows("bantul"); PK=team_rows("karanganyar")
ab=agg(PB); ak=agg(PK)

RED="#E5383B"; BLU="#3B82F6"
def bar(label, hv, av, fmt):
    tot=hv+av or 1; hp=100*hv/tot
    return f'''<div class="stat"><div class="stat-row"><span>{fmt(hv)}</span><span class="stat-label">{label}</span><span>{fmt(av)}</span></div>
<div class="track"><span class="fill-h" style="width:{hp:.0f}%"></span><span class="fill-a" style="width:{100-hp:.0f}%"></span></div></div>'''

def pct(v): return f"{v*100:.0f}%"
def m1(v): return f"{v:.0f}m"

def formrow(rows):
    cells=[]
    for x in rows:
        sc = f"{x['gf']}–{x['ga']}" if x['gf'] is not None else "–"
        cls = {"W":"w","D":"d","L":"l"}.get(x["res"],"u")
        cells.append(f'<tr><td class="mut">{html.escape(x["rnd"])}</td><td>{x["ha"]} · {html.escape(x["opp"])}</td>'
                     f'<td class="res {cls}">{sc}</td><td class="num">{pct(x["poss"]) if x["poss"] else "–"}</td></tr>')
    return "".join(cells)

def chips(rows):
    out=[]
    for x in rows:
        if not x["res"]: out.append('<span class="chip u">·</span>'); continue
        out.append(f'<span class="chip {x["res"].lower()}">{x["res"]}</span>')
    return "".join(out)

os.makedirs("site",exist_ok=True)
H=f"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8">
<title>Persika vs Persiba — Matchday 8</title>
<meta name="claude:search" content="A dark Sofascore-style scouting preview for the Liga Nusantara match Persika Karanganyar vs Persiba Bantul on 12 December at Manahan. Compares both teams' tracked form — possession, counter-press, block height — with per-match results and tactical keys. A football match-stats and team-comparison page.">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{{--bg:#0d1117;--panel:#161b22;--line:#232b36;--ink:#e6edf3;--mut:#8b949e;--red:{RED};--blu:{BLU}}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:Inter,system-ui,-apple-system,sans-serif;line-height:1.5}}
.wrap{{max-width:760px;margin:0 auto;padding:24px 16px 60px}}
h1{{font-size:15px;letter-spacing:.08em;text-transform:uppercase;color:var(--mut);font-weight:600;margin:0 0 4px}}
.score-head{{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:12px;margin:14px 0 6px}}
.team{{font-size:26px;font-weight:800}}
.team.pk{{color:var(--blu)}} .team.pb{{text-align:right;color:var(--red)}}
.vs{{color:var(--mut);font-weight:700}}
.meta{{text-align:center;color:var(--mut);font-size:13px;margin-bottom:22px}}
.verdict{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:22px;font-size:15px}}
.panel{{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px;margin-bottom:18px}}
.panel h2{{font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:var(--mut);margin:0 0 14px;font-weight:600}}
.stat{{margin-bottom:14px}}
.stat-row{{display:flex;justify-content:space-between;font-weight:700;font-size:15px;margin-bottom:5px}}
.stat-label{{color:var(--mut);font-weight:600;font-size:12px;letter-spacing:.04em;text-transform:uppercase;align-self:center}}
.track{{display:flex;height:8px;border-radius:4px;overflow:hidden;background:#0a0d12}}
.fill-h{{background:var(--blu)}} .fill-a{{background:var(--red)}}
.legend{{display:flex;justify-content:space-between;font-size:12px;color:var(--mut);margin-top:-6px;margin-bottom:12px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}
@media(max-width:560px){{.cols{{grid-template-columns:1fr}}}}
.chips{{display:flex;gap:5px;margin:2px 0 12px;flex-wrap:wrap}}
.chip{{width:22px;height:22px;border-radius:5px;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:800;color:#fff}}
.chip.w{{background:#2ea043}}.chip.d{{background:#8b949e}}.chip.l{{background:#da3633}}.chip.u{{background:#21262d;color:var(--mut)}}
table{{width:100%;border-collapse:collapse;font-size:13.5px}}
td{{padding:7px 4px;border-bottom:1px solid var(--line)}}
.num{{text-align:right;font-variant-numeric:tabular-nums}} .mut{{color:var(--mut);font-size:12px}}
.res{{font-weight:800;text-align:center}} .res.w{{color:#3fb950}}.res.l{{color:#f85149}}.res.d{{color:var(--mut)}}.res.u{{color:#3a4250}}
.rec{{font-size:22px;font-weight:800;text-align:center;margin-bottom:2px}}
.rec small{{font-size:12px;color:var(--mut);font-weight:600}}
ul.keys{{margin:0;padding-left:0;list-style:none}}
ul.keys li{{padding:10px 0;border-bottom:1px solid var(--line);font-size:14.5px}}
ul.keys li:last-child{{border:0}} ul.keys b{{color:var(--ink)}}
.foot{{color:var(--mut);font-size:12px;margin-top:18px;line-height:1.6}}
@media (prefers-reduced-motion:reduce){{*,*::before,*::after{{animation:none!important;transition:none!important}}}}
</style></head>
<body><div class="wrap">
<h1>Liga Nusantara · Grup B · Pekan 8 — Scouting</h1>
<div class="score-head"><div class="team pk">Persika</div><div class="vs">vs</div><div class="team pb">Persiba</div></div>
<div class="meta">Jumat 12 Desember · Stadion Manahan, Solo · Persika kandang</div>

<div class="verdict"><b>Dua tim penguasa bola yang sama-sama fluktuatif.</b> Persiba sempat mandul di kandang, lalu pesta <b style="color:var(--red)">5–2</b> lawan PSF (Pekan 7) — tren mulai berbalik. Persika efisien tapi tak lagi tak terkalahkan: kalah <b style="color:var(--blu)">2–3</b> di Persibangga. Di leg 1, Persika menang 0–1 di Sultan Agung.</div>

<div class="panel"><h2>Perbandingan rata-rata (data tracking)</h2>
<div class="legend"><span style="color:var(--blu)">● Persika ({ak['n']} laga)</span><span style="color:var(--red)">Persiba ({ab['n']} laga) ●</span></div>
{bar("Penguasaan bola", ak['poss'], ab['poss'], pct)}
{bar("Rebut bola cepat (counter-press)", ak['cp'], ab['cp'], pct)}
{bar("Tinggi blok (dari gawang sendiri)", ak['block'], ab['block'], m1)}
</div>

<div class="cols">
<div class="panel"><h2 style="color:var(--blu)">Persika — form</h2>
<div class="rec">{ak['w']}–{ak['d']}–{ak['l']} <small>W-D-L</small></div>
<div class="chips">{chips(PK)}</div>
<table>{formrow(PK)}</table>
<div class="mut" style="margin-top:8px">Rata-rata {pct(ak['poss'])} bola · {ak['gf']}–{ak['ga']} gol (dari {ak['nknown']} skor diketahui)</div>
</div>
<div class="panel"><h2 style="color:var(--red)">Persiba — form</h2>
<div class="rec">{ab['w']}–{ab['d']}–{ab['l']} <small>W-D-L</small></div>
<div class="chips">{chips(PB)}</div>
<table>{formrow(PB)}</table>
<div class="mut" style="margin-top:8px">Rata-rata {pct(ab['poss'])} bola · {ab['gf']}–{ab['ga']} gol (dari {ab['nknown']} skor diketahui)</div>
</div>
</div>

<div class="panel"><h2>Kunci laga</h2><ul class="keys">
<li><b>Jaga tren gol.</b> Setelah mandul di 2 laga kandang pertama, Persiba pesta 5–2 lawan PSF (Sandi Arta Samosir 2 gol). Bawa ketajaman itu ke Manahan — di tandang pun mereka berani (menang 3–1 di Persibangga, imbang 2–2 di Persipa).</li>
<li><b>Menit-menit awal.</b> 3 dari 4 gol lawan ke gawang Persiba musim ini lahir sebelum menit 30. Lawan Persika yang efisien, start lambat berbahaya.</li>
<li><b>Rebut bola kedua.</b> Keduanya seimbang di counter-press (~{pct(ab['cp'])} vs {pct(ak['cp'])}). Yang lebih cepat merebut bola kedua akan mengatur tempo.</li>
<li><b>Belajar dari leg 1.</b> Persika menang 0–1 di Bantul dengan main efisien, bukan dominan. Persiba harus waspada serangan balik, bukan cuma menguasai bola.</li>
</ul></div>

<div class="foot">
<b>Catatan data.</b> Angka penguasaan bola, blok, dan counter-press dari Track B (tracking video, hanya frame kamera lebar). Jarak lari tidak ditampilkan karena masih berupa proksi yang berisik. Skor 3 laga terbaru (Pekan 6–7) belum terindeks dan belum dimasukkan. Bandingkan antar laga, bukan dengan statistik resmi.<br>
Sumber: Track B (ileague.id video) · skor footballpredictions.ai · leg 1 ileague.id
</div>
</div></body></html>"""
open("site/md8_review.html","w").write(H)
print("wrote site/md8_review.html", len(H), "bytes")
print(f"Persiba agg: {ab}")
print(f"Persika agg: {ak}")
