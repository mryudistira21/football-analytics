#!/usr/bin/env python3
"""Connect Track A (Hub manual edits + match details) with Track B (tracking reports & OCR).

What it does (CPU-only, safe to run anytime):
  1. Reads manual edits from data/local/club_edits.json and data/local/fixture_edits.json
     (when present) and overlays them on top of data/clubs.json & hub/data.json.
  2. Updates data/scouting_teams.json scores/records using any manual fixture edits.
  3. Expands data/players_to_watch.json + hub/data.json to ALL 23 Liga Nusantara clubs
     (keeps curated Group B picks; auto-generates data-driven picks for the other clubs
     from official scorers + Track B OCR physical outputs + squad rosters).
  4. Reports how many Track A/B entities are linked (clubs, fixtures, players, OCR maps).

Usage:
    python scripts/sync_tracks.py
"""
from __future__ import annotations

import json
import pathlib
from collections import defaultdict
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
HUB = ROOT / "hub"
LOCAL = DATA / "local"


def load_json(path: pathlib.Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def resolve_short(name: str | None, name2short: dict[str, str]) -> str | None:
    if not name:
        return None
    k = name.strip().lower()
    if k in name2short:
        return name2short[k]
    for alias, sh in name2short.items():
        if len(alias) >= 5 and (alias in k or k in alias):
            return sh
    return None


def sync_players_to_watch(
    hub: dict[str, Any],
    clubs_by_short: dict[str, dict[str, Any]],
    name2short: dict[str, str],
    fm: dict[str, Any],
) -> tuple[int, int]:
    ptw_path = DATA / "players_to_watch.json"
    existing = load_json(ptw_path, {"schema": "players_to_watch_v1", "clubs": {}})
    ptw = dict(existing.get("clubs") or {})
    hub_ptw = dict(hub.get("players_to_watch") or {})
    for sh, info in ptw.items():
        if info.get("players"):
            hub_ptw.setdefault(sh, info)

    grp_of: dict[str, str] = {}
    for g, rows in (hub.get("standings") or {}).items():
        for r in rows:
            if r.get("short"):
                grp_of[r["short"]] = g

    scorers_by_club: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in hub.get("scorers") or []:
        if s.get("club"):
            scorers_by_club[s["club"]].append(s)

    phys_by_club: dict[str, dict[str, dict[str, Any]]] = defaultdict(
        lambda: defaultdict(lambda: {"minutes": 0.0, "distance_m": 0, "hi_m": 0, "sprint_m": 0, "name": None})
    )
    for m in fm.values():
        for side in ("home", "away"):
            sh = resolve_short(m.get(f"{side}_name"), name2short)
            if not sh:
                continue
            for p in ((m.get("teams") or {}).get(side) or {}).get("players") or []:
                no = str(p.get("number") or "").strip()
                if not no:
                    continue
                slot = phys_by_club[sh][no]
                slot["minutes"] = round(slot["minutes"] + float(p.get("minutes") or 0), 1)
                slot["distance_m"] += int(p.get("distance_m") or 0)
                slot["hi_m"] += int(p.get("hi_distance_m") or 0)
                slot["sprint_m"] += int(p.get("sprint_distance_m") or 0)
                if p.get("name"):
                    slot["name"] = p["name"]

    added = 0
    for sh, c in clubs_by_short.items():
        if sh in hub_ptw and hub_ptw[sh].get("players"):
            ptw[sh] = hub_ptw[sh]
            continue
        grp = c.get("group") or grp_of.get(sh, "")
        roster = [p for p in (c.get("players") or []) if not p.get("left")]
        by_no = {str(p.get("number")): p for p in roster}
        by_name = {str(p.get("name") or "").strip().lower(): p for p in roster}
        picks: list[dict[str, Any]] = []
        used: set[str] = set()

        for s in sorted(scorers_by_club.get(sh, []), key=lambda x: -int(x.get("goals") or 0))[:2]:
            pl = by_name.get(str(s.get("name") or "").strip().lower())
            no = str(pl["number"]) if pl else "?"
            used.add(no)
            goals = int(s.get("goals") or 0)
            picks.append({
                "no": int(no) if no.isdigit() else 0,
                "name": s.get("name", ""),
                "role": (pl.get("position") if pl else None) or "Top scorer",
                "why": f"{goals} goal(s) in official Liga Nusantara top scorers snapshot.",
                "why_id": f"{goals} gol di daftar top skor resmi Liga Nusantara.",
                "stats": {"goals": goals, "starts": 0, "sub_apps": 0, "minutes": 0},
            })

        for no, ph in sorted(phys_by_club.get(sh, {}).items(), key=lambda kv: -kv[1]["distance_m"]):
            if len(picks) >= 3:
                break
            if no in used or ph["minutes"] < 1.0:
                continue
            pl = by_no.get(no)
            nm = (pl.get("name") if pl else None) or ph["name"] or f"Player #{no}"
            used.add(no)
            picks.append({
                "no": int(no) if no.isdigit() else 0,
                "name": nm,
                "role": (pl.get("position") if pl else None) or "High work-rate (Track B)",
                "why": f"Leading tracked work-rate: {ph['distance_m']} m ({ph['hi_m']} m HI) across {ph['minutes']} tracked min (OCR).",
                "why_id": f"Output lari tracking tertinggi: {ph['distance_m']} m ({ph['hi_m']} m intensitas tinggi) dalam {ph['minutes']} menit terpantau (OCR).",
                "stats": {"goals": 0, "starts": 0, "sub_apps": 0, "minutes": ph["minutes"]},
            })

        if not picks and roster:
            for pl in sorted(roster, key=lambda p: (0 if p.get("position") else 1, int(p.get("number") or 999)))[:2]:
                no = str(pl.get("number") or 0)
                picks.append({
                    "no": int(no) if no.isdigit() else 0,
                    "name": pl.get("name", ""),
                    "role": pl.get("position") or "Squad player",
                    "why": "Featured from squad roster. Add match details or Track B OCR minutes for stats-backed notes.",
                    "why_id": "Ditampilkan otomatis dari daftar skuad. Tambahkan detail laga atau data OCR Track B untuk catatan berbasis statistik.",
                    "stats": {"goals": 0, "starts": 0, "sub_apps": 0, "minutes": 0},
                })

        if picks:
            entry = {"name": c.get("name", sh), "group": grp, "players": picks}
            ptw[sh] = entry
            hub_ptw[sh] = entry
            added += 1

    basis = (
        "Curated picks for 8 Group B clubs (R1-4) + auto-generated picks from official scorers, "
        "Track B OCR physicals, and active squad rosters for all other Liga Nusantara clubs."
    )
    existing["clubs"] = ptw
    existing["basis"] = basis
    ptw_path.write_text(json.dumps(existing, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    hub["players_to_watch"] = hub_ptw
    hub["ptw_basis"] = basis
    return added, len(hub_ptw)


def sync_scouting_scores(hub: dict[str, Any], fixture_edits: dict[str, Any]) -> int:
    sc_path = DATA / "scouting_teams.json"
    sc = load_json(sc_path)
    if not sc or not isinstance(sc.get("teams"), dict):
        return 0
    # Build lookup (round_lower, home_short, away_short) -> (hg, ag)
    scores: dict[tuple[str, str, str], tuple[int, int]] = {}
    for f in hub.get("fixtures") or []:
        hg, ag = f.get("hg"), f.get("ag")
        if hg is not None and ag is not None:
            scores[(str(f.get("round") or "").lower(), f.get("home", ""), f.get("away", ""))] = (int(hg), int(ag))
    for key, ed in fixture_edits.items():
        if not isinstance(ed, dict):
            continue
        hg, ag = ed.get("hg"), ed.get("ag")
        parts = key.split("|")
        if len(parts) == 3 and hg not in (None, "") and ag not in (None, ""):
            scores[(parts[0].lower(), parts[1], parts[2])] = (int(hg), int(ag))

    updated = 0
    for sh, t in sc["teams"].items():
        rows = t.get("rows") or []
        for r in rows:
            if r.get("gf") is not None and r.get("ga") is not None:
                continue
            rd = str(r.get("round") or "").lower()
            ha = r.get("ha")
            for (frd, fh, fa), (hg, ag) in scores.items():
                if rd and rd == frd and ((ha == "H" and fh == sh) or (ha == "A" and fa == sh)):
                    gf, ga = (hg, ag) if ha == "H" else (ag, hg)
                    r["gf"], r["ga"] = gf, ga
                    r["res"] = "W" if gf > ga else ("L" if gf < ga else "D")
                    updated += 1
                    break
        known = [x for x in rows if x.get("res")]
        agg = t.get("agg") or {}
        agg["w"] = sum(1 for x in known if x["res"] == "W")
        agg["d"] = sum(1 for x in known if x["res"] == "D")
        agg["l"] = sum(1 for x in known if x["res"] == "L")
        agg["gf"] = sum(int(x["gf"]) for x in known)
        agg["ga"] = sum(int(x["ga"]) for x in known)
        agg["nknown"] = len(known)
        t["agg"] = agg

    sc_path.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    if HUB.exists():
        (HUB / "scouting_teams.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    return updated


def main() -> int:
    hub_path = HUB / "data.json"
    hub = load_json(hub_path, {})
    clubs_doc = load_json(DATA / "clubs.json", {"clubs": []})
    club_edits = load_json(LOCAL / "club_edits.json", {})
    fixture_edits = load_json(LOCAL / "fixture_edits.json", {})
    fm = load_json(DATA / "fmcards.json", {})

    clubs_by_short: dict[str, dict[str, Any]] = {}
    name2short: dict[str, str] = {}
    for c in clubs_doc.get("clubs") or []:
        sh = (c.get("short") or "").upper()
        if not sh:
            continue
        merged = dict(c)
        if sh in club_edits and isinstance(club_edits[sh], dict):
            merged.update(club_edits[sh])
        clubs_by_short[sh] = merged
        name2short[str(merged.get("name") or "").strip().lower()] = sh
        name2short[sh.lower()] = sh

    ptw_added, ptw_total = sync_players_to_watch(hub, clubs_by_short, name2short, fm)
    hub_path.write_text(json.dumps(hub, ensure_ascii=False, indent=1), encoding="utf-8")
    sc_updated = sync_scouting_scores(hub, fixture_edits)

    print(
        f"Track A <-> B sync complete:\n"
        f"  local edits loaded: {len(club_edits)} club(s), {len(fixture_edits)} fixture(s)\n"
        f"  players_to_watch:   +{ptw_added} clubs -> {ptw_total} total clubs\n"
        f"  scouting scores:    {sc_updated} row(s) filled from Track A/Hub fixtures"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
