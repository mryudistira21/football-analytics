#!/usr/bin/env python3
"""Generate league-wide club recommendations + evidence video clip playlists (Options A, B, C).

Reads all available Track B outputs in runs/*/:
  - report/*_team_report.json
  - *_candidates.csv (optional, for attacking/defensive clip evidence)
  - report/*_counterpress.csv (optional, for transition/regain clip evidence)
  - data/clubs.json, matches/persiba_2026-27.json
  - data/ppda.json (optional), data/fmcards.json (optional)

Writes:
  - data/club_recommendations.json  (and copies to site/club_recommendations.json)
  - site/clips/<SHORT>_reel.csv     (7-column Tagger Reel cut-list contract)
  - site/clips/<SHORT>_ffmpeg.bat   (Windows stream-copy clip cutter, no re-encode)

All metrics are clearly flagged as broadcast Track B proxies with direction confidence
warnings so clubs never mistake them for optical stadium tracking or official GPS.
"""
from __future__ import annotations

import csv
import datetime
import json
import pathlib
import re
import shutil
from collections import defaultdict
from statistics import mean
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
DATA = ROOT / "data"
SITE = ROOT / "site"
CLIPS_DIR = SITE / "clips"

ALIAS = {
    "persiba bantul": "BTL",
    "persika karanganyar": "PKA",
    "gresik united fc": "GRS",
    "persinga ngawi": "PNG",
    "putra sang fajar fc": "PSF",
    "persibangga purbalingga": "PBG",
    "persibo bojonegoro": "PBO",
    "persipa pati": "PIP",
    "persipa": "PIP",
    "batavia fc": "BAT",
    "persikotas nusantara": "PKN",
    "donggala united fc": "DON",
    "pasuruan united": "PSU",
    "persekabpas": "PKP",
    "persinab fc": "PNB",
    "perseden denpasar": "PSD",
    "persikutim united": "PKU",
    "persikutim patriot united": "PKU",
    "pekanbaru fc": "PKB",
    "persikota tangerang": "PKO",
    "persikota kota tangerang": "PKO",
    "pesik kuningan": "PSK",
    "persekat tegal": "PKT",
    "persekat": "PKT",
    "persitara jakarta utara": "PJU",
    "persipani": "PPI",
    "persipani paniai": "PPI",
    "ps ngada": "NGA",
}


def round_num(r: Any) -> int:
    m = re.search(r"\d+", str(r or ""))
    return int(m.group()) if m else 999


def hub_scores() -> dict[tuple[int, str, str], list[int]]:
    """Results the hub knows (ileague + hand-entered match details), by (round, home, away)."""
    out: dict[tuple[int, str, str], list[int]] = {}
    hub = load_json(ROOT / "hub" / "data.json", {}) or {}
    for f in hub.get("fixtures") or []:
        if f.get("hg") is not None and f.get("ag") is not None:
            out[(round_num(f.get("round")), f.get("home", ""), f.get("away", ""))] = [int(f["hg"]), int(f["ag"])]
    for src in (DATA / "match_events.json", DATA / "local" / "fixture_edits.json"):
        doc = load_json(src, {}) or {}
        for k, ed in (doc.get("matches", doc) if isinstance(doc, dict) else {}).items():
            parts = str(k).split("_")
            if len(parts) == 3 and isinstance(ed, dict) and ed.get("hg") not in ("", None) and ed.get("ag") not in ("", None):
                out[(round_num(parts[0]), parts[1], parts[2])] = [int(ed["hg"]), int(ed["ag"])]
    return out


def fmt_clock(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"


def load_json(path: pathlib.Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def safe_mean(vals: list[float | None]) -> float | None:
    clean = [float(v) for v in vals if v is not None]
    return round(mean(clean), 4) if clean else None


def percentile_rank(value: float | None, pool: list[float]) -> int | None:
    if value is None or not pool:
        return None
    below = sum(1 for x in pool if x < value)
    equal = sum(1 for x in pool if x == value)
    return int(round(100.0 * (below + 0.5 * equal) / len(pool)))


def build_club_lookup() -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    clubs_doc = load_json(DATA / "clubs.json", {"clubs": []})
    hub_doc = load_json(ROOT / "hub" / "data.json", {})
    standings_by_short: dict[str, dict[str, Any]] = {}
    for grp, rows in (hub_doc.get("standings") or {}).items():
        for row in rows:
            sh = (row.get("short") or "").upper()
            if sh:
                standings_by_short[sh] = {"group": grp, **{k: row.get(k) for k in ("rank", "pts", "p", "w", "d", "l", "gf", "ga", "gd")}}
    by_short: dict[str, dict[str, Any]] = {}
    name2short: dict[str, str] = dict(ALIAS)
    for c in clubs_doc.get("clubs", []):
        sh = (c.get("short") or "").upper()
        if not sh:
            continue
        st = standings_by_short.get(sh, {})
        by_short[sh] = {
            "short": sh,
            "name": c.get("name", sh),
            "group": c.get("group") or st.get("group") or "",
            "color": c.get("color", "#3b82f6"),
            "city": c.get("city", ""),
            "standing": {k: st.get(k) for k in ("rank", "pts", "p", "w", "d", "l", "gf", "ga", "gd")} if st else None,
        }
        name2short[c.get("name", "").strip().lower()] = sh
        name2short[sh.lower()] = sh
    return by_short, name2short


def resolve_short(name: str | None, name2short: dict[str, str]) -> str:
    if not name:
        return "UNK"
    k = name.strip().lower()
    if k in name2short:
        return name2short[k]
    for alias, sh in name2short.items():
        if len(alias) >= 5 and (alias in k or k in alias):
            return sh
    return k[:3].upper()


def load_clips_for_match(
    run_dir: pathlib.Path,
    match_id: str,
    home_short: str,
    away_short: str,
    round_label: str,
    max_per_cat: int = 4,
) -> dict[str, list[dict[str, Any]]]:
    """Extract curated evidence video clips per team side from counterpress & candidates."""
    out: dict[str, list[dict[str, Any]]] = {home_short: [], away_short: []}

    def add_clip(side: str, cat: str, label: str, t_start: float, t_end: float, desc: str, conf: str = "review"):
        sh = home_short if side == "home" else away_short
        start_s = max(0.0, round(t_start, 2))
        end_s = max(start_s + 2.0, round(t_end, 2))
        out[sh].append({
            "match_id": match_id,
            "round": round_label,
            "category": cat,
            "moment": f"{match_id}_{cat}_{int(start_s)}",
            "start_s": start_s,
            "end_s": end_s,
            "duration_s": round(end_s - start_s, 1),
            "start_clock": fmt_clock(start_s),
            "events": desc,
            "label": conf,
        })

    # 1. Counter-press events (high-value regains & unrecovered turnovers)
    cp_files = sorted((run_dir / "report").glob("*_counterpress.csv"))
    if cp_files:
        regains: dict[str, list[dict[str, str]]] = {"home": [], "away": []}
        failures: dict[str, list[dict[str, str]]] = {"home": [], "away": []}
        with open(cp_files[0], encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                side = (row.get("side") or "").strip().lower()
                if side not in ("home", "away"):
                    continue
                try:
                    t = float(row.get("t") or 0)
                    pressers = int(float(row.get("pressers") or 0))
                except ValueError:
                    continue
                reg_raw = str(row.get("regained") or "").strip().lower()
                regained = 1 if reg_raw in ("1", "true", "yes") else 0
                rec = {"t": t, "pressers": pressers, "regained": regained, "regain_s": row.get("regain_s") or ""}
                if regained == 1:
                    regains[side].append(rec)
                else:
                    failures[side].append(rec)
        for side in ("home", "away"):
            top_r = sorted(regains[side], key=lambda r: (-r["pressers"], r["t"]))[:max_per_cat]
            for r in top_r:
                add_clip(
                    side,
                    "counter_press_win",
                    "Counter-press regain",
                    r["t"] - 3.0,
                    r["t"] + 5.0,
                    f"cp_regain_{r['pressers']}pressers",
                    "ok" if r["pressers"] >= 2 else "review",
                )
            top_f = sorted(failures[side], key=lambda r: (r["pressers"], r["t"]))[:max_per_cat]
            for r in top_f:
                add_clip(
                    side,
                    "transition_risk",
                    "Turnover (no regain)",
                    r["t"] - 2.0,
                    r["t"] + 6.0,
                    f"turnover_no_regain_{r['pressers']}pressers",
                    "review",
                )

    # 2. Event candidates (shots, final-third passes, tackles/interceptions)
    cand_files = sorted(run_dir.glob("*_candidates.csv"))
    if cand_files:
        by_side_cat: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        with open(cand_files[0], encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                side = (row.get("side") or "").strip().lower()
                if side not in ("home", "away"):
                    continue
                ctype = (row.get("type") or "").strip().lower()
                try:
                    t = float(row.get("t") or 0)
                    t_end = float(row.get("t_end") or (t + 2.0))
                    prio = int(float(row.get("priority") or 3))
                    x = float(row.get("x") or 0)
                except ValueError:
                    continue
                if prio > 2:
                    continue
                conf = "ok" if (row.get("confidence") or "").lower() == "ok" or prio == 1 else "review"
                item = {"t": t, "t_end": t_end, "prio": prio, "x": x, "type": ctype, "outcome": row.get("outcome", ""), "conf": conf}
                if ctype in ("shot", "cross"):
                    by_side_cat[(side, "attack_chance")].append(item)
                elif ctype == "pass" and x >= 70.0:
                    by_side_cat[(side, "final_third_pass")].append(item)
                elif ctype in ("interception", "tackle", "recovery"):
                    by_side_cat[(side, "defensive_action")].append(item)
        for (side, cat), items in by_side_cat.items():
            ranked = sorted(items, key=lambda i: (i["prio"], -i["x"], i["t"]))[:max_per_cat]
            for it in ranked:
                desc = f"{it['type']}_{it['outcome']}" if it["outcome"] else it["type"]
                add_clip(side, cat, desc, it["t"] - 3.0, max(it["t_end"], it["t"]) + 3.0, desc, it["conf"])

    return out


def generate_recommendations(
    short: str,
    team_name: str,
    agg: dict[str, Any],
    league_avg: dict[str, float],
    pcts: dict[str, int | None],
    clips: list[dict[str, Any]],
    quality: dict[str, Any],
) -> list[dict[str, Any]]:
    recs: list[dict[str, Any]] = []

    def pick_clips(cats: tuple[str, ...], limit: int = 4) -> list[dict[str, Any]]:
        matched = [c for c in clips if c["category"] in cats]
        matched.sort(key=lambda c: (0 if c["label"] == "ok" else 1, c["match_id"], c["start_s"]))
        return matched[:limit]

    # Data quality advisory first if needed
    if quality["conflict_matches"] > 0 or quality["none_matches"] > 0:
        recs.append({
            "priority": "INFO",
            "category": "Data Quality",
            "title": "Verify attack direction on flagged broadcasts",
            "evidence": (
                f"{quality['conflict_matches']} match(es) have conflicting direction votes and "
                f"{quality['none_matches']} have no automatic direction vote (out of {agg['n']} tracked)."
            ),
            "action": (
                "Before presenting block height or territory to coaching staff, double-check the first 10 seconds "
                "of those broadcasts in the Tagger and lock `home_dir_1h` in `matches/persiba_2026-27.json`."
            ),
            "drill_focus": "Video QA check (5 min per flagged match)",
            "clips": [],
        })

    if agg["n"] < 2:
        recs.append({
            "priority": "INFO",
            "category": "Data Quality",
            "title": "Small sample size — 1 tracked match available",
            "evidence": f"Metrics for {team_name} come from only {agg['n']} Track B bundle.",
            "action": "Treat tactical tendencies as single-match observations until at least 2–3 matches are tracked.",
            "drill_focus": "Track next 1–2 fixtures before locking season profile",
            "clips": [],
        })

    poss = agg.get("poss")
    block = agg.get("block")
    block_in = agg.get("block_in")
    block_out = agg.get("block_out")
    def_line = agg.get("def_line")
    width = agg.get("width")
    length = agg.get("length")
    press = agg.get("press")
    cp_regain = agg.get("cp_regain")
    cp_pressers = agg.get("cp_pressers")
    ppda = agg.get("ppda_proxy")
    gf_pg = (agg["gf"] / agg["nknown"]) if agg["nknown"] > 0 else None
    ga_pg = (agg["ga"] / agg["nknown"]) if agg["nknown"] > 0 else None
    p2_block_delta = (agg.get("p2_block") - agg.get("p1_block")) if (agg.get("p1_block") is not None and agg.get("p2_block") is not None) else None
    p2_poss_delta = (agg.get("p2_poss") - agg.get("p1_poss")) if (agg.get("p1_poss") is not None and agg.get("p2_poss") is not None) else None

    # 1. Possession vs Goal Output (Efficiency)
    if poss is not None and gf_pg is not None:
        if poss >= league_avg["poss"] + 0.02 and gf_pg < 1.2:
            recs.append({
                "priority": "HIGH",
                "category": "Attack",
                "title": "Convert territorial possession into higher-value box entries",
                "evidence": (
                    f"{poss*100:.0f}% avg possession ({pcts.get('poss')}th pct vs league {league_avg['poss']*100:.0f}%), "
                    f"but only {gf_pg:.2f} goals/match across {agg['nknown']} scored match(es)."
                ),
                "action": (
                    "Speed up circulation between the lines once past midfield; prioritize early half-space passes "
                    "and weak-side third-man runs instead of recycling laterally."
                ),
                "drill_focus": "Final-third 6-second shot clock SSG + cutback finishing",
                "clips": pick_clips(("attack_chance", "final_third_pass")),
            })
        elif poss <= league_avg["poss"] - 0.02 and gf_pg >= 1.2:
            recs.append({
                "priority": "MED",
                "category": "Attack",
                "title": "Protect direct-transition strengths & raise set-piece efficiency",
                "evidence": (
                    f"Direct profile: {poss*100:.0f}% possession (league {league_avg['poss']*100:.0f}%) "
                    f"while scoring {gf_pg:.2f} goals/match."
                ),
                "action": (
                    "Keep vertical outlet lanes open for fast breaks after defensive regains; maximize second-ball "
                    "support around the target striker so counter-attacks end with a shot."
                ),
                "drill_focus": "3v2 / 4v3 transition counters from mid-block regain",
                "clips": pick_clips(("attack_chance", "counter_press_win")),
            })

    # 2. High block vs Counter-press protection
    if block is not None and cp_regain is not None:
        if block >= league_avg["block"] + 1.5 and cp_regain <= league_avg["cp_regain"]:
            recs.append({
                "priority": "HIGH",
                "category": "Transition",
                "title": "Tighten rest-defence behind the high block after turnovers",
                "evidence": (
                    f"Avg block height {block:.1f} m (league {league_avg['block']:.1f} m), "
                    f"but counter-press regain is only {cp_regain*100:.0f}% (league {league_avg['cp_regain']*100:.0f}%)."
                ),
                "action": (
                    "Commit 2–3 immediate pressers around the ball-loss zone for 3 seconds or drop the back line "
                    "3–5 m on risky vertical passes to eliminate space in behind."
                ),
                "drill_focus": "Rondo 5-second immediate counter-press + rest-defence 2+1 screening",
                "clips": pick_clips(("transition_risk",)),
            })
        elif cp_regain >= league_avg["cp_regain"] + 0.04:
            recs.append({
                "priority": "MED",
                "category": "Pressing",
                "title": "Leverage elite counter-pressing into quick shot sequences",
                "evidence": (
                    f"Strong counter-press regain rate: {cp_regain*100:.0f}% ({pcts.get('cp_regain')}th pct vs "
                    f"league {league_avg['cp_regain']*100:.0f}%), avg {cp_pressers or 0:.1f} pressers within 5 m."
                ),
                "action": (
                    "Script 1–2 touch vertical passes immediately after regaining the ball while the opponent is still "
                    "in attacking shape."
                ),
                "drill_focus": "High-zone regain → shoot within 5 seconds",
                "clips": pick_clips(("counter_press_win", "attack_chance")),
            })

    # 3. Pressing intensity (press_share & PPDA proxy)
    if press is not None and press <= league_avg["press"] - 0.02:
        ppda_txt = f", PPDA proxy {ppda:.2f}" if ppda is not None else ""
        recs.append({
            "priority": "MED",
            "category": "Pressing",
            "title": "Define clearer front-line pressing triggers in opponent build-up",
            "evidence": (
                f"Press share in opponent build-up third is {press*100:.1f}% "
                f"(league {league_avg['press']*100:.1f}%{ppda_txt})."
            ),
            "action": (
                "Agree one cue (backward pass to CB, wide bounce pass, or heavy touch) to trigger a coordinated "
                "jump from the #9 and nearest winger instead of isolated chasing."
            ),
            "drill_focus": "11v7 phased build-up press trapping to the touchline",
            "clips": pick_clips(("defensive_action", "counter_press_win")),
        })

    # 4. Defensive compactness (length & back line)
    if length is not None and length >= league_avg["length"] + 2.0:
        recs.append({
            "priority": "HIGH",
            "category": "Defense",
            "title": "Reduce vertical team length to close gaps between midfield and defence",
            "evidence": (
                f"Average team length {length:.1f} m (league {league_avg['length']:.1f} m), "
                f"opening space between lines during defensive transitions."
            ),
            "action": (
                "Push the back line up 3–5 m when forwards press, or ask midfielders to screen centrally "
                "rather than stepping independently."
            ),
            "drill_focus": "Compact 3-line sliding block (max 30 m vertical distance)",
            "clips": pick_clips(("transition_risk", "defensive_action")),
        })

    if width is not None and width <= league_avg["width"] - 2.0:
        recs.append({
            "priority": "MED",
            "category": "Attack",
            "title": "Increase attacking width to stretch compact mid/low blocks",
            "evidence": f"Average width {width:.1f} m vs league {league_avg['width']:.1f} m.",
            "action": (
                "Pin opposition full-backs with one wide player on each touchline during settled build-up "
                "to open interior passing lanes."
            ),
            "drill_focus": "Possession game with mandatory wide-channel switch bonus",
            "clips": pick_clips(("final_third_pass", "attack_chance")),
        })

    # 5. Half-to-half fade (P1 -> P2)
    if p2_block_delta is not None and p2_block_delta <= -2.5:
        poss_txt = f" and possession shifts {p2_poss_delta*100:+.1f}%" if p2_poss_delta is not None else ""
        recs.append({
            "priority": "HIGH",
            "category": "Fitness & Game Management",
            "title": "Address second-half territorial drop-off",
            "evidence": (
                f"Block height drops {abs(p2_block_delta):.1f} m in the 2nd half "
                f"({agg['p1_block']:.1f} m → {agg['p2_block']:.1f} m){poss_txt}."
            ),
            "action": (
                "Plan proactive 60'–70' substitutions in wide/midfield pressing roles and adjust press height "
                "selectively after taking the lead so the team drops by design, not fatigue."
            ),
            "drill_focus": "Late-game scenario conditioning (70'–90' lead/chase states)",
            "clips": pick_clips(("transition_risk",)),
        })
    elif p2_block_delta is not None and p2_block_delta >= 2.5:
        recs.append({
            "priority": "INFO",
            "category": "Fitness & Game Management",
            "title": "Strong second-half push — bring that tempo earlier",
            "evidence": f"Block height rises {p2_block_delta:+.1f} m in the 2nd half ({agg['p1_block']:.1f} m → {agg['p2_block']:.1f} m).",
            "action": "Audit 1st-half opening 20 minutes to ensure match-start intensity matches 2nd-half levels.",
            "drill_focus": "High-tempo opening 15-minute warm-up & game start script",
            "clips": pick_clips(("attack_chance",)),
        })

    # 6. Goals conceded alert
    if ga_pg is not None and ga_pg >= 1.5 and def_line is not None:
        recs.append({
            "priority": "HIGH",
            "category": "Defense",
            "title": "Stabilize defensive concession rate & protect the central corridor",
            "evidence": f"Conceding {ga_pg:.2f} goals/match across {agg['nknown']} scored match(es) (avg back line {def_line:.1f} m).",
            "action": (
                "Review conceded-goal clips to separate wide crosses vs central through-balls; prioritize "
                "marking discipline in Zone 14 and at the far post."
            ),
            "drill_focus": "Box-defending 6v5 + central lane protection",
            "clips": pick_clips(("defensive_action", "transition_risk")),
        })

    # Guarantee at least 2 concrete takeaways even for balanced teams
    if len([r for r in recs if r["category"] != "Data Quality"]) < 2:
        recs.append({
            "priority": "MED",
            "category": "Attack",
            "title": "Maintain balanced profile — tag 15-min windows for deeper xG/xT insights",
            "evidence": (
                f"{team_name} tracks close to the league average across core shape and pressing metrics "
                f"(poss {((poss or 0)*100):.0f}%, block {(block or 0):.1f} m, CP {((cp_regain or 0)*100):.0f}%)."
            ),
            "action": (
                "Import this match's `candidates.csv` into Pitchside Tagger to add confirmed shots, xG, xA, and "
                "pass networks so recommendations can target specific players and zones."
            ),
            "drill_focus": "Review top 10 tagged attacking & defensive moments with staff",
            "clips": pick_clips(("attack_chance", "counter_press_win", "defensive_action")),
        })

    prio_rank = {"HIGH": 0, "MED": 1, "INFO": 2}
    recs.sort(key=lambda r: (prio_rank.get(r["priority"], 3), r["category"]))
    return recs


def select_balanced_clips(clips: list[dict[str, Any]], limit: int = 40) -> list[dict[str, Any]]:
    """Select a diverse, high-signal set of clips across all available categories."""
    cats_order = ["counter_press_win", "transition_risk", "attack_chance", "final_third_pass", "defensive_action"]
    buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in clips:
        buckets[c["category"]].append(c)
    for cat in buckets:
        buckets[cat].sort(key=lambda c: (0 if c["label"] == "ok" else 1, c["match_id"], c["start_s"]))
    picked: list[dict[str, Any]] = []
    idx = 0
    while len(picked) < limit:
        added = False
        for cat in cats_order:
            if idx < len(buckets[cat]):
                picked.append(buckets[cat][idx])
                added = True
                if len(picked) >= limit:
                    break
        if not added:
            break
        idx += 1
    return picked


def export_club_clips(short: str, ordered: list[dict[str, Any]]) -> dict[str, str]:
    """Write Option C per-club clip files: 7-col Tagger Reel CSV + Windows FFmpeg cut script."""
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    reel_path = CLIPS_DIR / f"{short}_reel.csv"
    bat_path = CLIPS_DIR / f"{short}_ffmpeg.bat"

    with open(reel_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["moment", "start_s", "end_s", "duration_s", "start_clock", "events", "label"])
        for c in ordered:
            w.writerow([c["moment"], c["start_s"], c["end_s"], c["duration_s"], c["start_clock"], c["events"], c["label"]])

    lines = [
        "@echo off",
        f"rem Auto-generated FFmpeg stream-copy clip cutter for {short} (no re-encode).",
        "rem Put your master videos in D:\\Video-Bola-Analis\\<match_id>.mp4 (or edit VIDEO_DIR below).",
        'set "VIDEO_DIR=D:\\Video-Bola-Analis"',
        f'set "OUT_DIR=clips_{short}"',
        'if not exist "%OUT_DIR%" mkdir "%OUT_DIR%"',
        "",
    ]
    for idx, c in enumerate(ordered, start=1):
        mid = c["match_id"]
        out_name = f"{idx:02d}_{mid}_{c['category']}_{int(c['start_s'])}s.mp4"
        lines.append(
            f'if exist "%VIDEO_DIR%\\{mid}.mp4" ffmpeg -loglevel warning -ss {c["start_s"]:.2f} -to {c["end_s"]:.2f} '
            f'-i "%VIDEO_DIR%\\{mid}.mp4" -c copy -avoid_negative_ts make_zero "%OUT_DIR%\\{out_name}"'
        )
    lines.append("echo Done. Clips saved in %OUT_DIR%\\")
    lines.append("pause")
    bat_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "reel_csv": f"clips/{short}_reel.csv",
        "ffmpeg_bat": f"clips/{short}_ffmpeg.bat",
    }


def main() -> int:
    by_short, name2short = build_club_lookup()
    cfg_doc = load_json(ROOT / "matches" / "persiba_2026-27.json", {"matches": []})
    cfg_map = {m["match_id"]: m for m in cfg_doc.get("matches", [])}
    ppda_doc = load_json(DATA / "ppda.json", {})
    ppda_matches = ppda_doc.get("matches", ppda_doc) if isinstance(ppda_doc, dict) else {}
    fm_doc = load_json(DATA / "fmcards.json", {})
    known_scores = hub_scores()

    team_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    team_clips: dict[str, list[dict[str, Any]]] = defaultdict(list)
    team_players: dict[str, dict[str, dict[str, Any]]] = defaultdict(dict)
    team_quality: dict[str, dict[str, int]] = defaultdict(lambda: {"conflict_matches": 0, "none_matches": 0, "medium_matches": 0, "high_matches": 0})
    matches_meta: dict[str, dict[str, Any]] = {}
    flagged_matches: list[dict[str, Any]] = []

    report_files = sorted(RUNS.glob("*/report/*_team_report.json"))
    if not report_files:
        print("No team_report.json files found in runs/.")
        return 1

    # Also track any run folders missing team_report.json
    for run_dir in sorted(p for p in RUNS.iterdir() if p.is_dir()):
        if not list((run_dir / "report").glob("*_team_report.json")):
            mid = run_dir.name
            cm = cfg_map.get(mid, {})
            flagged_matches.append({
                "match_id": mid,
                "home": cm.get("home", mid),
                "away": cm.get("away", ""),
                "round": cm.get("round", ""),
                "status": "missing_report",
                "confidence": "none",
                "detail": "Direction unresolved in bundle; team report skipped.",
            })

    for rp in report_files:
        run_dir = rp.parent.parent
        rep = load_json(rp)
        if not rep:
            continue
        mid = rep.get("match_id") or run_dir.name
        cm = cfg_map.get(mid, {})
        home_name = rep.get("home") or cm.get("home") or mid
        away_name = rep.get("away") or cm.get("away") or ""
        hs = resolve_short(home_name, name2short)
        as_ = resolve_short(away_name, name2short)
        round_label = str(rep.get("round") or cm.get("round") or "")
        score = cm.get("score") or rep.get("score") or known_scores.get((round_num(round_label), hs, as_))
        dc = rep.get("direction_check") or {}
        dconf = str(dc.get("confidence") or "none").lower()
        dused = dc.get("used")
        matches_meta[mid] = {"match_id": mid, "home": hs, "away": as_, "round": round_label, "score": score, "dir_conf": dconf, "dir_used": dused}

        if dconf in ("conflict", "none"):
            flagged_matches.append({
                "match_id": mid,
                "home": by_short.get(hs, {}).get("name", home_name),
                "away": by_short.get(as_, {}).get("name", away_name),
                "round": round_label,
                "status": f"direction_{dconf}",
                "confidence": dconf,
                "dir_used": dused,
                "detail": f"Automatic direction votes: {len(dc.get('votes') or [])} (used={dused}).",
            })

        clips_by_club = load_clips_for_match(run_dir, mid, hs, as_, round_label)
        team_clips[hs].extend(clips_by_club[hs])
        team_clips[as_].extend(clips_by_club[as_])

        ppda_m = ppda_matches.get(mid, {}) if isinstance(ppda_matches, dict) else {}
        fm_m = fm_doc.get(mid, {}) if isinstance(fm_doc, dict) else {}
        phys_totals = (rep.get("physical") or {}).get("team_totals") or {}

        for side, sh, opp_sh, opp_name in (("home", hs, as_, away_name), ("away", as_, hs, home_name)):
            if dconf == "conflict":
                team_quality[sh]["conflict_matches"] += 1
            elif dconf == "none":
                team_quality[sh]["none_matches"] += 1
            elif dconf == "medium":
                team_quality[sh]["medium_matches"] += 1
            else:
                team_quality[sh]["high_matches"] += 1

            for pl in ((fm_m.get("teams") or {}).get(side) or {}).get("players", []):
                num = str(pl.get("number") or "").strip()
                if not num:
                    continue
                pname = pl.get("name") or ""
                pkey = f"{num}:{pname}" if pname else f"{num}"
                slot = team_players[sh].setdefault(pkey, {
                    "number": num, "name": pname or f"Player #{num}", "matches": 0,
                    "minutes": 0.0, "distance_m": 0, "hi_distance_m": 0, "sprint_distance_m": 0,
                })
                slot["matches"] += 1
                slot["minutes"] = round(slot["minutes"] + float(pl.get("minutes") or 0), 1)
                slot["distance_m"] += int(pl.get("distance_m") or 0)
                slot["hi_distance_m"] += int(pl.get("hi_distance_m") or 0)
                slot["sprint_distance_m"] += int(pl.get("sprint_distance_m") or 0)

            p_all = (rep.get("periods") or {}).get("all", {}).get(side, {})
            p_1 = (rep.get("periods") or {}).get("1", {}).get(side, {})
            p_2 = (rep.get("periods") or {}).get("2", {}).get(side, {})
            ph = phys_totals.get(side, {})
            ppda_side = (ppda_m.get(side) or {}) if isinstance(ppda_m, dict) else {}

            gf = ga = res = None
            if isinstance(score, list) and len(score) == 2 and score[0] is not None and score[1] is not None:
                gf, ga = (int(score[0]), int(score[1])) if side == "home" else (int(score[1]), int(score[0]))
                res = "W" if gf > ga else ("L" if gf < ga else "D")

            team_rows[sh].append({
                "match_id": mid,
                "round": round_label,
                "date": rep.get("date") or cm.get("date") or "",
                "ha": "H" if side == "home" else "A",
                "opp_short": opp_sh,
                "opp_name": by_short.get(opp_sh, {}).get("name", opp_name),
                "gf": gf,
                "ga": ga,
                "res": res,
                "dir_conf": dconf,
                "dir_used": dused,
                "poss": p_all.get("possession_share") if p_all.get("possession_share") is not None else p_all.get("ball_proximity_share"),
                "block": p_all.get("block_height_m"),
                # team report keys (trackb_team_report_v1); the old *_poss_m names never existed
                "block_in": p_all.get("block_height_in_possession_m", p_all.get("block_height_in_poss_m")),
                "block_out": p_all.get("block_height_out_of_possession_m", p_all.get("block_height_out_poss_m")),
                "def_line": p_all.get("def_line_m"),
                "width": p_all.get("width_m"),
                "length": p_all.get("length_m"),
                "press": p_all.get("press_share"),
                "cp_regain": p_all.get("counter_press_regain_share"),
                "cp_pressers": p_all.get("counter_press_avg_pressers"),
                "cp_losses": p_all.get("counter_press_losses"),
                "p1_block": p_1.get("block_height_m"),
                "p2_block": p_2.get("block_height_m"),
                "p1_poss": p_1.get("possession_share"),
                "p2_poss": p_2.get("possession_share"),
                "dist_km": ph.get("distance_km"),
                "hi_km": ph.get("hi_distance_km"),
                "sprint_km": ph.get("sprint_distance_km"),
                "ppda_proxy": ppda_side.get("ppda_proxy") if isinstance(ppda_side, dict) else None,
            })

    # Compute per-club aggregates first so we can derive real league averages & percentiles
    aggs: dict[str, dict[str, Any]] = {}
    for sh, rows in team_rows.items():
        rows.sort(key=lambda r: (round_num(r["round"]), r["match_id"]))   # Pekan 10 after Pekan 9
        known = [r for r in rows if r["res"] is not None]
        aggs[sh] = {
            "n": len(rows),
            "nknown": len(known),
            "w": sum(1 for r in known if r["res"] == "W"),
            "d": sum(1 for r in known if r["res"] == "D"),
            "l": sum(1 for r in known if r["res"] == "L"),
            "gf": sum(r["gf"] for r in known),
            "ga": sum(r["ga"] for r in known),
            "poss": safe_mean([r["poss"] for r in rows]),
            "block": safe_mean([r["block"] for r in rows]),
            "block_in": safe_mean([r["block_in"] for r in rows]),
            "block_out": safe_mean([r["block_out"] for r in rows]),
            "def_line": safe_mean([r["def_line"] for r in rows]),
            "width": safe_mean([r["width"] for r in rows]),
            "length": safe_mean([r["length"] for r in rows]),
            "press": safe_mean([r["press"] for r in rows]),
            "cp_regain": safe_mean([r["cp_regain"] for r in rows]),
            "cp_pressers": safe_mean([r["cp_pressers"] for r in rows]),
            "p1_block": safe_mean([r["p1_block"] for r in rows]),
            "p2_block": safe_mean([r["p2_block"] for r in rows]),
            "p1_poss": safe_mean([r["p1_poss"] for r in rows]),
            "p2_poss": safe_mean([r["p2_poss"] for r in rows]),
            "dist_km": safe_mean([r["dist_km"] for r in rows]),
            "hi_km": safe_mean([r["hi_km"] for r in rows]),
            "sprint_km": safe_mean([r["sprint_km"] for r in rows]),
            "ppda_proxy": safe_mean([r["ppda_proxy"] for r in rows]),
        }

    metrics_keys = ["poss", "block", "def_line", "width", "length", "press", "cp_regain", "dist_km", "hi_km"]
    pools: dict[str, list[float]] = {
        k: [a[k] for a in aggs.values() if a.get(k) is not None]
        for k in metrics_keys
    }
    league_avg: dict[str, float] = {
        k: (round(mean(v), 4) if v else 0.0)
        for k, v in pools.items()
    }

    clubs_out: dict[str, dict[str, Any]] = {}
    for sh in sorted(aggs.keys()):
        meta = by_short.get(sh, {"short": sh, "name": sh, "group": "", "color": "#3b82f6", "city": ""})
        agg = aggs[sh]
        pcts = {k: percentile_rank(agg.get(k), pools[k]) for k in metrics_keys}
        clips = select_balanced_clips(team_clips[sh], limit=40)
        quality = dict(team_quality[sh])
        recs = generate_recommendations(sh, meta["name"], agg, league_avg, pcts, clips, quality)
        exports = export_club_clips(sh, clips)
        players_list = sorted(
            [
                {
                    **p,
                    "dist_per_min": round(p["distance_m"] / p["minutes"]) if p["minutes"] > 0 else 0,
                }
                for p in team_players[sh].values()
                if p["minutes"] >= 0.5
            ],
            key=lambda p: (-p["distance_m"], -p["minutes"]),
        )[:12]
        clubs_out[sh] = {
            **meta,
            "agg": agg,
            "percentiles": pcts,
            "quality": quality,
            "matches": team_rows[sh],
            "players": players_list,
            "recommendations": recs,
            "clips": clips,
            "exports": exports,
        }

    payload = {
        "schema": "club_recommendations_v1",
        "generated": datetime.date.today().isoformat(),
        "total_matches_with_report": len(matches_meta),
        "total_clubs": len(clubs_out),
        "league_avg": league_avg,
        "flagged_matches": flagged_matches,
        "clubs": clubs_out,
    }
    DATA.mkdir(parents=True, exist_ok=True)
    SITE.mkdir(parents=True, exist_ok=True)
    out_data = DATA / "club_recommendations.json"
    out_data.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.copy2(out_data, SITE / "club_recommendations.json")
    print(f"wrote {out_data.relative_to(ROOT)} + site/club_recommendations.json — {len(clubs_out)} clubs, {len(matches_meta)} matches, {len(flagged_matches)} flagged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
