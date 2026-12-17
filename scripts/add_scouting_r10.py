#!/usr/bin/env python3
"""Featured scouting preview: Pekan 10 · Persiba vs Persibo (Sun 20 Dec 2026, Sultan Agung).

Track B rows/averages come from data/trackb_metrics.json (same method as
add_scouting_to_hub.py); results and table position from hub/data.json.
Run after update_hub_r8.py:  python scripts/add_scouting_r10.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
M = json.loads((ROOT / "data" / "trackb_metrics.json").read_text(encoding="utf-8"))["matches"]
CFG = {m["match_id"]: m for m in json.loads((ROOT / "matches" / "persiba_2026-27.json").read_text(encoding="utf-8"))["matches"]}
SHORT = {"PERSIBA Bantul": "Persiba", "Persika Karanganyar": "Persika", "Gresik United FC": "Gresik",
         "Persinga Ngawi": "Persinga", "Putra Sang Fajar FC": "PSF", "Persibangga Purbalingga": "Persibangga",
         "Persibo Bojonegoro": "Persibo", "Persipa Pati": "Persipa", "Persipa": "Persipa"}


def rows(kw):
    out = []
    for r in M:
        side = "home" if kw in r["home"].lower() else ("away" if kw in r["away"].lower() else None)
        if not side:
            continue
        opp = r["away"] if side == "home" else r["home"]
        a = r[f"{side}_all"]
        sc = CFG.get(r["match_id"], {}).get("score")
        gf = ga = res = None
        if sc:
            gf, ga = (sc[0], sc[1]) if side == "home" else (sc[1], sc[0])
            res = "W" if gf > ga else ("L" if gf < ga else "D")
        out.append({"opp": SHORT.get(opp, opp), "ha": "H" if side == "home" else "A", "gf": gf, "ga": ga, "res": res,
                    "round": r.get("round", ""), "poss": a["poss"], "block": a["block"], "cp": a["cp_regain"]})
    return out


def agg(rs):
    f = lambda k: [x[k] for x in rs if x[k] is not None]
    mean = lambda v: sum(v) / len(v) if v else 0
    k = [x for x in rs if x["res"]]
    return {"poss": mean(f("poss")), "cp": mean(f("cp")), "block": mean(f("block")),
            "w": sum(x["res"] == "W" for x in k), "d": sum(x["res"] == "D" for x in k), "l": sum(x["res"] == "L" for x in k),
            "gf": sum(x["gf"] for x in k), "ga": sum(x["ga"] for x in k), "n": len(rs), "nknown": len(k)}


PB, PO = rows("bantul"), rows("bojonegoro")
hub = ROOT / "hub" / "data.json"
d = json.loads(hub.read_text(encoding="utf-8"))
d["scouting"] = {
    "title": "Pekan 10 · Persiba vs Persibo",
    "when": "Minggu 20 Desember · Stadion Sultan Agung, Bantul · Persiba kandang",
    "result": "",
    "verdict": ("Sebelum Pekan 9 Persiba ada di peringkat 4 (11 poin) dan Persibo di peringkat 5 (9 poin). "
                "Persiba punya lini serang tertajam di Grup B (13 gol dalam 8 laga) tapi baru kalah 1–3 di Ngawi; "
                "Persibo kebalikannya: baru 5 gol dalam 8 laga, kebobolan cuma 6, dan menang 2–1 di leg 1 dengan hanya 39% penguasaan bola. "
                "Laga sabar melawan tim yang nyaman tanpa bola — gol pertama sangat berharga."),
    "home": {"name": "Persiba", "short": "BTL", "rows": PB, "agg": agg(PB)},
    "away": {"name": "Persibo", "short": "PBO", "rows": PO, "agg": agg(PO)},
    "keys": [
        "Bongkar blok rendah. Semua 8 laga Persibo berakhir dengan selisih maksimal 1 gol (tiga kali 0–0/1–1, tiga kekalahan 1 gol). "
        "Di leg 1 mereka membiarkan Persiba menguasai bola (61%) lalu menang 2–1. Penguasaan bola saja tidak cukup: butuh umpan terobosan dan tembakan dari luar kotak.",
        "Kandang belum angker. Di Sultan Agung Persiba baru menang 1 dari 4 (0–0 Gresik, 0–1 Persika, 0–1 Persinga, 5–2 PSF) dan tiga kali gagal mencetak gol. "
        "Gol cepat mengubah rencana tim yang datang untuk bertahan.",
        "Jaga transisi bertahan. Persiba kebobolan 3 di Ngawi. Melawan tim yang rela tanpa bola, serangan balik adalah peluang utama Persibo — "
        "sisakan pemain untuk menutup ruang di belakang saat full-back naik.",
        "Persibo juga tidak tajam di tandang: 2 gol dalam 4 laga tandang (kalah 1–2 di Persibangga, 0–1 di PSF, menang 1–0 di Ngawi, 0–0 di Gresik).",
    ],
    "caveat": ("Tracking (Track B) Persibo baru dari 1 laga (leg 1 vs Persiba), jadi rata-ratanya belum mewakili. "
               "Skor Persinga 1–0 Persibo (Pekan 5) disimpulkan dari klasemen. Hasil Pekan 9 selain Persinga 3–1 Persiba (termasuk Persibo vs PSF) belum masuk."),
    "source": "ileague.id (hasil & klasemen s.d. Pekan 8), laporan hasil Pekan 9 (Persinga 3–1 Persiba), Track B (tracking video)",
}
hub.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
print("scouting:", d["scouting"]["title"], "| Persiba tracked", len(PB), "| Persibo tracked", len(PO))
print([(r["round"], r["opp"], r["ha"], r["gf"], r["ga"], round(r["poss"], 3)) for r in PO])
