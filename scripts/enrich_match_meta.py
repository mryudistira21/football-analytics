#!/usr/bin/env python3
"""Add round / group / date / club short codes to the per-match data files, so
every page can filter by Pekan and Group.

Updates in place (only adds keys, never removes):
  data/ppda.json       {match_id: {..., round, group, date, home_short, away_short}}
  data/fmcards.json    same

Meta comes from matches/persiba_2026-27.json (by match_id), then from the
"_rN" suffix of the id, and the group from data/clubs.json via the home club.

Usage:  python scripts/enrich_match_meta.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build_match_analysis import club_lookup, load_json, short_of  # noqa: E402


def enrich(store: dict, cfg_by_id: dict, n2s: dict, clubs: dict) -> int:
    changed = 0
    for mid, m in store.items():
        if not isinstance(m, dict):
            continue
        c = cfg_by_id.get(mid) or {}
        hs = m.get("home_short") or short_of(m.get("home_name") or c.get("home"), n2s)
        as_ = m.get("away_short") or short_of(m.get("away_name") or c.get("away"), n2s)
        rnd = m.get("round") or c.get("round")
        if not rnd:
            r = re.search(r"_r(\d+)$", mid)
            rnd = f"Pekan {r.group(1)}" if r else ""
        add = {"round": rnd, "group": m.get("group") or c.get("group") or (clubs.get(hs or "") or {}).get("group", ""),
               "date": m.get("date") or c.get("date") or "", "home_short": hs, "away_short": as_}
        for k, v in add.items():
            if v and m.get(k) != v:
                m[k] = v
                changed += 1
    return changed


def main() -> int:
    n2s, clubs = club_lookup()
    cfg = load_json(ROOT / "matches" / "persiba_2026-27.json", {}) or {}
    cfg_by_id = {m["match_id"]: m for m in cfg.get("matches", [])}
    for name in ("ppda.json", "fmcards.json"):
        p = ROOT / "data" / name
        store = load_json(p)
        if not isinstance(store, dict):
            print(f"— skip data/{name} (missing)")
            continue
        n = enrich(store, cfg_by_id, n2s, clubs)
        p.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"data/{name}: {len(store)} matches, {n} fields added")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
