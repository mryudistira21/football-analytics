#!/usr/bin/env python3
"""Enrich data/club_recommendations.json with Track B match_analysis.json metrics.

Safe to run even after runs/ is deleted. Adds per-30-min possession rates, xG/xG faced,
xT, high regains, fast-break shots, and targeted tactical recommendations to every club.
"""
from __future__ import annotations

import json
import pathlib
import shutil
from statistics import mean

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = ROOT / "site"
HUB = ROOT / "hub"

MA_KEYS = [
    "xg",
    "xg_faced",
    "xa",
    "xt",
    "passes_p30",
    "final_third_entries_p30",
    "box_entries_p30",
    "shots_p30",
    "high_regains",
    "fast_breaks",
    "ppda_cand",
    "accuracy",
    "avg_length_m",
]


def main() -> int:
    rec_path = DATA / "club_recommendations.json"
    ma_path = DATA / "match_analysis.json"
    if not rec_path.exists() or not ma_path.exists():
        print("Need both data/club_recommendations.json and data/match_analysis.json.")
        return 1

    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    ma = json.loads(ma_path.read_text(encoding="utf-8"))
    ma_clubs = ma.get("clubs", {})

    ma_avg: dict[str, float] = {}
    for k in MA_KEYS:
        vals = [float(c["avg"][k]) for c in ma_clubs.values() if (c.get("avg") or {}).get(k) is not None]
        if vals:
            ma_avg[k] = round(mean(vals), 3)

    added_recs = 0
    enriched = 0
    for sh, club in rec.get("clubs", {}).items():
        mc = ma_clubs.get(sh)
        if not mc or not mc.get("avg"):
            continue
        a = mc["avg"]
        club["match_analysis_avg"] = {k: a.get(k) for k in MA_KEYS if a.get(k) is not None}
        enriched += 1

        existing_titles = {r.get("title", "") for r in club.get("recommendations", [])}

        def add_rec(prio: str, cat: str, title: str, ev: str, act: str, drill: str) -> None:
            nonlocal added_recs
            if title in existing_titles:
                return
            club.setdefault("recommendations", []).append({
                "priority": prio,
                "category": cat,
                "title": title,
                "evidence": ev,
                "action": act,
                "drill_focus": drill,
                "clips": [],
            })
            existing_titles.add(title)
            added_recs += 1

        if a.get("xg_faced") is not None and ma_avg.get("xg_faced"):
            if float(a["xg_faced"]) > ma_avg["xg_faced"] * 1.2:
                add_rec(
                    "HIGH",
                    "Defense",
                    "Cut high-xG chances conceded in the box",
                    f"Tracking xG against {a['xg_faced']:.2f}/match (league {ma_avg['xg_faced']:.2f}), shots faced in box {a.get('shots_faced_in_box', '—')}.",
                    "Tighten central spacing and track late runners into the penalty area before shots are taken.",
                    "Defensive box organization 6v5 + block-the-cross drills",
                )

        if a.get("box_entries_p30") is not None and ma_avg.get("box_entries_p30"):
            if float(a["box_entries_p30"]) < ma_avg["box_entries_p30"] * 0.75:
                add_rec(
                    "MED",
                    "Attack",
                    "Increase box entries per 30 min in possession",
                    f"Only {a['box_entries_p30']:.1f} box entries / 30 min in poss (league {ma_avg['box_entries_p30']:.1f}; xT {a.get('xt', 0):.3f}).",
                    "Play more decisive forward passes and overlaps into the half-spaces instead of safe sideways circulation.",
                    "Penetration SSG: bonus point for controlled box entry",
                )

        if a.get("high_regains") is not None and ma_avg.get("high_regains"):
            if float(a["high_regains"]) >= ma_avg["high_regains"] * 1.25:
                add_rec(
                    "INFO",
                    "Pressing",
                    "Capitalize on strong final-third ball wins",
                    f"{a['high_regains']:.1f} high regains/match (league {ma_avg['high_regains']:.1f}; PPDA cand {a.get('ppda_cand', '—')}).",
                    "Turn high regains into shots within 6 seconds before opponents recover defensive shape.",
                    "High-press regain -> 2-pass finish",
                )

        if a.get("fast_breaks") is not None:
            threshold = max(0.5, ma_avg.get("fast_breaks", 0.0) * 1.4)
            if float(a["fast_breaks"]) >= threshold:
                add_rec(
                    "INFO",
                    "Transition",
                    "Keep exploiting fast-break shot volume",
                    f"{a['fast_breaks']:.2f} fast-break shots/match (league {ma_avg.get('fast_breaks', 0):.2f}).",
                    "Keep two forward outlets ready on defensive transitions to punish high opponent full-backs.",
                    "Vertical 3v2 transition counter drill",
                )

    rec["ma_league_avg"] = ma_avg
    rec_path.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copy2(rec_path, SITE / "club_recommendations.json")
    if HUB.exists():
        shutil.copy2(rec_path, HUB / "club_recommendations.json")
    print(f"Enriched {enriched} clubs with match_analysis.json (+{added_recs} tactical recommendations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
