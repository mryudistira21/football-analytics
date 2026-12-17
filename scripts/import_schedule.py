#!/usr/bin/env python3
"""Liga Nusantara schedule spreadsheet -> data/schedule.json.

    python scripts/import_schedule.py [data/schedule/linus_match.xlsx]

Columns: Pertandingan_ke (round), Grup, Home, Away, Stadion, Link (YouTube),
1st/2nd half start/end (video timestamps), Pengawas_Pertandingan, Wasit,
Asisten_Wasit_1, Asisten_Wasit_2, Cadangan_Wasit. Team names are matched to
the club short codes in data/clubs.json. Then run scripts/update_hub_r8.py,
which adds every scheduled match to the hub's fixtures.
"""
import json, re, sys
from pathlib import Path
import openpyxl

REPO = Path(__file__).resolve().parent.parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "data" / "schedule" / "linus_match.xlsx"
OUT = REPO / "data" / "schedule.json"
ALIASES = {"persipa": "PIP"}

def norm(s): return re.sub(r"\s+", " ", str(s or "")).strip()

clubs = json.loads((REPO / "data" / "clubs.json").read_text(encoding="utf-8"))["clubs"]
by_name = {c["name"].lower(): c["short"] for c in clubs}
by_name.update(ALIASES)

def short(name):
    n = norm(name).lower()
    if n in by_name: return by_name[n]
    hits = [s for k, s in by_name.items() if k.startswith(n + " ") or n.startswith(k + " ")]
    if len(hits) == 1: return hits[0]
    raise SystemExit(f"Unknown team name in the schedule: {name!r} — add it to ALIASES in {Path(__file__).name}")

ws = openpyxl.load_workbook(SRC, read_only=True, data_only=True).worksheets[0]
rows = list(ws.iter_rows(values_only=True))
head = [norm(h) for h in rows[0]]
col = {h: i for i, h in enumerate(head) if h}
def g(r, name):
    i = col.get(name)
    return norm(r[i]) if i is not None and i < len(r) and r[i] is not None else ""

out = []
for r in rows[1:]:
    if not r or r[col["Pertandingan_ke"]] in (None, ""): continue
    link = g(r, "Link")
    m = {"round": int(float(r[col["Pertandingan_ke"]])), "group": g(r, "Grup"),
         "home": short(g(r, "Home")), "away": short(g(r, "Away")), "venue": g(r, "Stadion"),
         "video": link if link.startswith("http") else "",
         "halves": {k: g(r, h) for k, h in (("h1_start", "1st half start"), ("h1_end", "1st half end"),
                                             ("h2_start", "2nd half start"), ("h2_end", "2nd half end")) if g(r, h)},
         "officials": {k: g(r, h) for k, h in (("commissioner", "Pengawas_Pertandingan"), ("referee", "Wasit"),
                                                ("ar1", "Asisten_Wasit_1"), ("ar2", "Asisten_Wasit_2"),
                                                ("fourth", "Cadangan_Wasit")) if g(r, h)}}
    if not link.startswith("http") and link: m["video_note"] = link
    out.append(m)
OUT.write_text(json.dumps({"source": SRC.name, "matches": out}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(out)} matches, rounds {min(m['round'] for m in out)}–{max(m['round'] for m in out)} -> {OUT.relative_to(REPO)}")
