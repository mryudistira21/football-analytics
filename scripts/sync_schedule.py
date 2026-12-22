#!/usr/bin/env python3
"""linus_match.xlsx -> Track B match config + Kaggle run lists.

Reads your schedule spreadsheet (Link, half times, Date, Skor, Track B …), adds every
played match that has a YouTube link and half times to matches/persiba_2026-27.json
(the list Kaggle / Colab / the laptop run from), and prints the matches still marked
Track B = "Not Yet" split into Kaggle runs per account.
It also writes matches/schedule_2026-27.json: EVERY match in the sheet (upcoming rounds
included, no video needed), which the Pitchside Tagger lists under "Prefill from a fixture".

    python scripts/sync_schedule.py                       # data/schedule/linus_match.xlsx
    python scripts/sync_schedule.py path/to/linus_match.xlsx
    python scripts/sync_schedule.py --rounds 9,10         # only these rounds in the run lists
    python scripts/sync_schedule.py --group B             # only Group B in the run lists
    python scripts/sync_schedule.py --db football.db      # also skip matches already in the database
    python scripts/sync_schedule.py --dry-run             # show what would change, write nothing
    python scripts/sync_schedule.py --no-schedule         # leave matches/schedule_2026-27.json alone

Existing matches keep their match_id. A link or half time that differs from the config
is reported, not overwritten (use --update to take the sheet's values).
Run lists: newest round first, PERSIBA and Group B first within a round, at most
--per-run matches per Kaggle commit (6 = about 5-6 h on 2x T4, under the 12 h limit).
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
CFG = ROOT / "matches" / "persiba_2026-27.json"
SCHEDULE = ROOT / "matches" / "schedule_2026-27.json"
XLSX = ROOT / "data" / "schedule" / "linus_match.xlsx"
CLUBS = ROOT / "data" / "clubs.json"
ALIASES = {"persipa": "PIP", "batavia fc": "BAT", "persiba": "BTL"}
FOCUS = "BTL"


def norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def clubs() -> tuple[dict[str, str], dict[str, str]]:
    cs = json.loads(CLUBS.read_text(encoding="utf-8"))["clubs"]
    by_name = {c["name"].lower(): c["short"] for c in cs}
    by_name.update(ALIASES)
    return by_name, {c["short"]: c["name"] for c in cs}


def short_of(name: str, by_name: dict[str, str]) -> str | None:
    n = norm(name).lower()
    if n in by_name:
        return by_name[n]
    hits = {s for k, s in by_name.items() if k.startswith(n + " ") or n.startswith(k + " ")}
    return hits.pop() if len(hits) == 1 else None


def secs(v) -> float | None:
    """'08:10' / '128:30' (MM:SS) / '1:04:41' (H:MM:SS) -> seconds."""
    if v is None:
        return None
    if isinstance(v, datetime.time):
        v = f"{v.hour}:{v.minute:02d}:{v.second:02d}"
    t = norm(v)
    if not re.fullmatch(r"\d+(:\d{1,2}){1,2}", t):
        return None
    s = 0.0
    for p in t.split(":"):
        s = s * 60 + float(p)
    return s


def tstr(v) -> str:
    if isinstance(v, datetime.time):
        return f"{v.hour}:{v.minute:02d}:{v.second:02d}"
    return norm(v)


def score(v) -> list[int] | None:
    m = re.fullmatch(r"\s*(\d+)\s*[-–:]\s*(\d+)\s*", str(v or ""))
    return [int(m.group(1)), int(m.group(2))] if m else None


def date_of(v) -> str:
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.strftime("%Y-%m-%d")
    m = re.fullmatch(r"(\d{1,2})-(\d{1,2})-(\d{2,4})", norm(v))
    if m:
        y = int(m.group(3))
        return f"{y + 2000 if y < 100 else y:04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return norm(v)


def read_sheet(path: pathlib.Path) -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    # the match list is the sheet whose header has "Pertandingan_ke" (other tabs, e.g. a recap, are skipped)
    ws = next((w for w in wb.worksheets
               if any(norm(c.value) == "Pertandingan_ke" for c in next(w.iter_rows(min_row=1, max_row=1), []))),
              wb.worksheets[0])
    rows = list(ws.iter_rows(values_only=True))
    head = [norm(h) for h in rows[0]]
    col = {h: i for i, h in enumerate(head) if h}

    def g(r, *names):
        for n in names:
            i = col.get(n)
            if i is not None and i < len(r) and r[i] not in (None, ""):
                return r[i]
        return None

    out = []
    for r in rows[1:]:
        if not r or g(r, "Pertandingan_ke") in (None, ""):
            continue
        out.append({"round": int(float(g(r, "Pertandingan_ke"))), "group": norm(g(r, "Grup")),
                    "home": norm(g(r, "Home")), "away": norm(g(r, "Away")), "stadion": norm(g(r, "Stadion")),
                    "date": date_of(g(r, "Date (dd-mm-yy)", "Date", "Tanggal")), "link": norm(g(r, "Link")),
                    "h": [g(r, "1st half start"), g(r, "1st half end"), g(r, "2nd half start"), g(r, "2nd half end")],
                    "score": score(g(r, "Skor", "Score")), "trackb": norm(g(r, "Track B")),
                    "note": norm(g(r, "Catatan", "Notes"))})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("xlsx", nargs="?", type=pathlib.Path, default=XLSX)
    ap.add_argument("--rounds", help='run lists only for these rounds, e.g. "9,10"')
    ap.add_argument("--group", help="run lists only for this group (A, B or C)")
    ap.add_argument("--accounts", type=int, default=2)
    ap.add_argument("--per-run", type=int, default=6, help="matches per Kaggle commit (default 6)")
    ap.add_argument("--db", type=pathlib.Path, help="football.db: skip matches already tracked there")
    ap.add_argument("--update", action="store_true", help="overwrite config links/half times that differ from the sheet")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--oldest-first", action="store_true", help="run lists from round 1 up (default: newest round first)")
    ap.add_argument("--save-runs", type=pathlib.Path, help="also write the run lists to this text file")
    ap.add_argument("--schedule", type=pathlib.Path, default=SCHEDULE, help="full fixture list for the Tagger (default %(default)s)")
    ap.add_argument("--no-schedule", action="store_true", help="don't write the full fixture list")
    a = ap.parse_args()

    by_name, names = clubs()
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    ms = cfg["matches"]
    # how existing ids spell each club ("psngada", "persikotas" …): learn it from *_rN ids
    slug: dict[str, str] = {}
    for m in ms:
        p = re.fullmatch(r"([a-z0-9]+)_([a-z0-9]+)_r\d+", m.get("match_id", ""))
        hs, as_ = short_of(m.get("home", ""), by_name), short_of(m.get("away", ""), by_name)
        if p and hs and as_:
            slug.setdefault(hs, p.group(1))
            slug.setdefault(as_, p.group(2))
    cfg_key = {}
    for m in ms:
        rn = int(re.sub(r"\D", "", str(m.get("round", ""))) or 0)
        hs, as_ = short_of(m.get("home", ""), by_name), short_of(m.get("away", ""), by_name)
        cfg_key[(rn, hs, as_)] = m

    tracked: set[str] = set()
    if a.db:
        con = sqlite3.connect(str(a.db))
        for q in ("select distinct match_id from candidates", "select distinct match_id from team_metrics"):
            try:
                tracked |= {r[0] for r in con.execute(q)}
            except sqlite3.Error:
                pass
        con.close()

    added, updated, warn, todo, notready, sched = [], [], [], [], [], []
    for r in read_sheet(a.xlsx):
        hs, as_ = short_of(r["home"], by_name), short_of(r["away"], by_name)
        tag = f"Pekan {r['round']} {r['group']} {r['home']} vs {r['away']}"
        if not hs or not as_:
            warn.append(f"{tag}: unknown team name — add it to ALIASES in {pathlib.Path(__file__).name}")
            continue
        h = r["h"]
        s1, e1, s2, e2 = (secs(x) for x in h)
        periods = {}
        if s1 is not None and e1 is not None:
            periods["1"] = [tstr(h[0]), tstr(h[1])]
        if s2 is not None and e2 is not None:
            periods["2"] = [tstr(h[2]), tstr(h[3])]
        for k, (s, e) in (("1st", (s1, e1)), ("2nd", (s2, e2))):
            if s is not None and e is not None:
                mins = (e - s) / 60
                if e <= s:
                    warn.append(f"{tag}: {k} half ends before it starts ({h})")
                elif not 40 <= mins <= 62:
                    warn.append(f"{tag}: {k} half is {mins:.0f} min long in the video ({h}) — check the times")
        if s2 is not None and e1 is not None and s2 < e1:
            warn.append(f"{tag}: 2nd half starts before the 1st half ends ({h})")
        link = r["link"] if r["link"].startswith("http") else ""
        m = cfg_key.get((r["round"], hs, as_))
        if m is None and link and "1" in periods:
            mid = f"{slug.get(hs, hs.lower())}_{slug.get(as_, as_.lower())}_r{r['round']}"
            m = {"match_id": mid, "round": f"Pekan {r['round']}", "group": r["group"], "home": names.get(hs, r["home"]),
                 "away": names.get(as_, r["away"]), "stadion": r["stadion"], "video_url": link, "periods": periods,
                 "home_dir_1h": None, "scope": "league"}
            if r["date"]:
                m["date"] = r["date"]
            if r["score"]:
                m["score"] = r["score"]
            if "2" not in periods:
                m["partial"] = True
                warn.append(f"{tag}: only the 1st half has times — it is added as a partial match")
            ms.append(m)
            cfg_key[(r["round"], hs, as_)] = m
            added.append(mid)
        elif m is not None:
            ch = []
            if link and m.get("video_url") != link:
                if not m.get("video_url") or a.update:
                    m["video_url"] = link
                    ch.append("video")
                else:
                    warn.append(f"{m['match_id']}: sheet link differs from the config (kept the config's; --update to take the sheet's)")
            def close(p1, p2):
                if set(p1 or {}) != set(p2 or {}) or any(not v for v in list((p1 or {}).values()) + list((p2 or {}).values())):
                    return False
                return all(secs(x) is not None and secs(y) is not None and abs(secs(x) - secs(y)) <= 20
                           for k in p1 for x, y in zip(p1[k] or [], p2[k] or []))
            if periods and m.get("periods") != periods and not close(m.get("periods"), periods):
                if not (m.get("periods") or {}).get("1") or not (m.get("periods") or {}).get("2") and "2" in periods or a.update:
                    m["periods"] = periods
                    ch.append("half times")
                else:
                    warn.append(f"{m['match_id']}: sheet half times {periods} differ from the config {m.get('periods')} (kept the config's)")
            if r["score"] and not m.get("score"):
                m["score"] = r["score"]
                ch.append("score")
            if r["date"] and not m.get("date"):
                m["date"] = r["date"]
                ch.append("date")
            if ch:
                updated.append(f"{m['match_id']} ({', '.join(ch)})")

        sched.append(schedule_entry(r, m, link, names.get(hs, r["home"]), names.get(as_, r["away"])))

        # what still needs Track B
        if r["trackb"].lower() in ("not yet", "belum", "no", ""):
            if not r["score"] and r["trackb"].lower() == "":
                continue
            ready = m is not None and str(m.get("video_url", "")).startswith("http") and (m.get("periods") or {}).get("1")
            if m is not None and m.get("match_id") in tracked:
                continue
            item = {"r": r, "m": m, "hs": hs, "as": as_}
            (todo if ready else notready).append(item)

    if not a.dry_run and (added or updated):
        CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Config: {len(added)} added, {len(updated)} updated{' (dry run: nothing written)' if a.dry_run else ''} — {CFG.relative_to(ROOT)}")
    if not a.no_schedule:
        rounds = sorted({int(x["round"].split()[-1]) for x in sched})
        up = sum(x["status"] == "upcoming" for x in sched)
        if not a.dry_run:
            write_schedule(a.schedule, sched, cfg.get("season", ""))
        print(f"Schedule: {len(sched)} matches, Pekan {rounds[0] if rounds else '-'}–{rounds[-1] if rounds else '-'}"
              f" ({up} upcoming){' (dry run)' if a.dry_run else ''} — {_rel(a.schedule)}")
    for x in added:
        print(f"  + {x}")
    for x in updated:
        print(f"  ~ {x}")
    if warn:
        print("\nCheck these:")
        for w in warn:
            print(f"  ! {w}")

    want = None if not a.rounds else {int(x) for x in re.findall(r"\d+", a.rounds)}
    pick = [t for t in todo if (want is None or t["r"]["round"] in want) and (not a.group or t["r"]["group"] == a.group)]
    pick.sort(key=lambda t: ((t["r"]["round"] if a.oldest_first else -t["r"]["round"]), 0 if FOCUS in (t["hs"], t["as"]) else 1,
                             0 if t["r"]["group"] == "B" else 1, t["r"]["group"]))
    nr = [t for t in notready if (want is None or t["r"]["round"] in want) and (not a.group or t["r"]["group"] == a.group)]
    print(f"\nStill to track (sheet says Track B = Not Yet{', not in the database' if a.db else ''}): {len(pick)} ready"
          + (f", {len(nr)} missing a link or half times" if nr else ""))
    if nr:
        for t in nr:
            print(f"  - Pekan {t['r']['round']} {t['r']['group']} {t['r']['home']} vs {t['r']['away']}: needs the YouTube link and half times")
    if not pick:
        return 0
    import contextlib
    import io
    buf = io.StringIO()
    tee = contextlib.redirect_stdout(buf) if a.save_runs else contextlib.nullcontext()
    with tee:
        _print_runs(pick, a)
    if a.save_runs:
        a.save_runs.write_text(buf.getvalue(), encoding="utf-8")
        print(buf.getvalue(), end="")
        print(f"\nRun lists saved to {a.save_runs}")
    return 0


def schedule_entry(r: dict, m: dict | None, link: str, home: str, away: str) -> dict:
    """One sheet row for the Tagger's fixture list. status: ready = in the Track B config,
    played = has a score but no link/half times yet, upcoming = not played yet."""
    e = {"round": f"Pekan {r['round']}", "group": r["group"],
         "home": m["home"] if m else home, "away": m["away"] if m else away}
    for k in ("stadion", "date"):
        if r[k]:
            e[k] = r[k]
    sc = (m or {}).get("score") or r["score"]
    if sc:
        e["score"] = sc
    if m:
        e["match_id"] = m["match_id"]
        e["status"] = "ready"
    else:
        e["status"] = "played" if r["score"] else "upcoming"
        if link:
            e["video_url"] = link
    return e


def write_schedule(path: pathlib.Path, sched: list[dict], season: str) -> None:
    rn = lambda e: int(e["round"].split()[-1])
    sched = sorted(sched, key=lambda e: (rn(e), e["group"], e.get("date", ""), e["home"]))
    doc = {"season": season, "source": "linus_match.xlsx via scripts/sync_schedule.py",
           "notes": ["Every match in the schedule sheet, upcoming ones too. Read by the Pitchside Tagger (New match → "
                     "Prefill from a fixture). Track B does NOT run from this file: it runs from persiba_2026-27.json "
                     "(status 'ready' = already there)."],
           "matches": sched}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _rel(p: pathlib.Path) -> str:
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p)


def _print_runs(pick: list, a) -> None:
    n, per = max(1, a.accounts), max(1, a.per_run)
    acc = [[] for _ in range(n)]
    for i, t in enumerate(pick):
        acc[i % n].append(t)
    print(f"\nKaggle: paste each block into cell 1 (MATCHES = [...]) of notebooks/match_kaggle.ipynb, "
          f"one commit per block. ~{per} matches = 5-6 h on 2x T4.")
    for i, lst in enumerate(acc, 1):
        for j in range(0, len(lst), per):
            blk = lst[j:j + per]
            print(f"\n# Account {i} — run {j // per + 1}")
            print("MATCHES = [")
            for t in blk:
                sc = t["m"].get("score")
                print(f'    "{t["m"]["match_id"]}",   # Pekan {t["r"]["round"]} {t["r"]["group"]}  '
                      f'{t["r"]["home"]} {"-".join(map(str, sc)) if sc else "vs"} {t["r"]["away"]}')
            print("]")


if __name__ == "__main__":
    sys.exit(main())
