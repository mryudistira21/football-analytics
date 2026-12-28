#!/usr/bin/env python3
"""Shirt-number fixes for Track B (from the Tagger's "Fix numbers" tab).

Track B reads shirt numbers with OCR (<id>_track_map.csv: track_id, team, number, votes,
confidence ...). OCR misreads (a "6" that is really a "16", a referee read as "#3"). The
Tagger's Fix numbers tab lets you correct them and downloads <id>_number_fixes.json:

    {
      "schema": "number_fixes_v1",
      "match_id": "persiba_persika_20261121",
      "numbers": [                                   # option 1: per match, per number
        {"team": "home", "number": "6", "set": "16"},          # every home "6" is really #16
        {"team": "away", "number": "3", "drop": true},         # away "3" is no player: ignore it
        {"team": "home", "number": "9", "set": "9", "team_to": "away"}   # it's the other team's #9
      ],
      "tracks": [                                    # option 2: one track, checked on its clip
        {"track_id": 412, "set": "8", "team": "home"},         # this track is home #8
        {"track_id": 977, "drop": true, "reason": "referee"}   # not a player
      ]
    }

Rules: a track rule beats a number rule, and a number rule beats the OCR. OCR numbers outside 1-99
(or with a leading zero) are dropped even without a fixes file: shirt numbers are 1-99 (Pasal 39). The OCR file itself
is never changed — every script that reads it applies the fixes on the fly:
player_physical / refresh_reports (per-player running), build_player_ids, build_fmcards,
build_event_candidates (Tagger review suggestions) and save_to_db (track_map table).

A track you set yourself counts as certain (confidence 1.0, 99 votes), so it passes every
threshold. A per-number rule only renames: each track keeps its OCR confidence and votes.

Where the file is looked for: runs/<id>/<id>_number_fixes.json (also runs/<id>/tagger/ and
runs/<id>/report/), then the --inbox folders (subfolders too, browser copies like
"<id>_number_fixes (1).json"). A newer copy found in an inbox is copied into runs/<id>/.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Iterable

SCHEMA = "number_fixes_v1"
CERTAIN_CONF, CERTAIN_VOTES = 1.0, 99


def file_name(mid: str) -> str:
    return f"{mid}_number_fixes.json"


def _norm_no(v: Any) -> str:
    s = str(v if v is not None else "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s


def _side(v: Any) -> str | None:
    s = str(v or "").strip().lower()
    if s in ("home", "h", "0"):
        return "home"
    if s in ("away", "a", "1"):
        return "away"
    return None


def _candidates(run_dir: Path, mid: str, inboxes: Iterable[Path]) -> list[Path]:
    name = file_name(mid)
    stem = name[:-5]
    hits = [d / name for d in (run_dir, run_dir / "tagger", run_dir / "report") if (d / name).is_file()]
    for d in inboxes:
        d = Path(d)
        if d.is_dir():
            hits += [p for p in d.rglob(f"{stem}*.json") if p.is_file()
                     and (p.stem == stem or p.stem.startswith(stem + " ("))]
    return hits


def locate(run_dir: Path, mid: str, inboxes: Iterable[Path] = ()) -> Path | None:
    """The newest <id>_number_fixes.json for this match, or None."""
    hits = _candidates(Path(run_dir), mid, inboxes)
    return max(hits, key=lambda p: p.stat().st_mtime) if hits else None


def parse(data: Any, mid: str | None = None) -> dict[str, Any] | None:
    """Validate + normalise a fixes dict. None when it's empty or for another match."""
    if not isinstance(data, dict):
        return None
    if mid and data.get("match_id") and data["match_id"] != mid:
        return None
    nums, trks = [], []
    for r in data.get("numbers") or []:
        side, no = _side(r.get("team")), _norm_no(r.get("number"))
        if not side or not no:
            continue
        if r.get("drop"):
            nums.append({"team": side, "number": no, "drop": True})
            continue
        to = _norm_no(r.get("set")) or no
        to_team = _side(r.get("team_to")) or side
        if to == no and to_team == side:
            continue                                   # no change
        nums.append({"team": side, "number": no, "set": to, "team_to": to_team})
    for r in data.get("tracks") or []:
        try:
            tid = str(int(float(r.get("track_id"))))
        except (TypeError, ValueError):
            continue
        if r.get("drop"):
            trks.append({"track_id": tid, "drop": True, "reason": str(r.get("reason") or "")})
            continue
        no = _norm_no(r.get("set"))
        if not no:
            continue
        trks.append({"track_id": tid, "set": no, "team": _side(r.get("team"))})
    if not nums and not trks:
        return None
    return {"schema": SCHEMA, "match_id": data.get("match_id") or mid, "numbers": nums, "tracks": trks}


def load(run_dir: Path, mid: str, inboxes: Iterable[Path] = ()) -> dict[str, Any] | None:
    """Read this match's fixes (copying a newer inbox download into runs/<id>/)."""
    run_dir = Path(run_dir)
    p = locate(run_dir, mid, inboxes)
    if not p:
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    fixes = parse(data, mid)
    if fixes is None:
        return None
    home = run_dir / file_name(mid)
    if p.parent != run_dir and run_dir.is_dir() and p != home:
        try:
            if not home.is_file() or p.stat().st_mtime > home.stat().st_mtime:
                shutil.copy2(p, home)                   # a few hundred bytes
        except OSError:
            pass
    fixes["_path"] = str(p)
    return fixes


def valid_number(v: Any) -> bool:
    """Shirt numbers are 1-99 (Regulasi Liga Nusantara 2026/27, Pasal 39 (6))."""
    s = _norm_no(v)
    return s.isdigit() and 1 <= int(s) <= 99 and not (len(s) > 1 and s.startswith("0"))


def apply(rows: Iterable[dict[str, Any]], fixes: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Apply fixes to track_map rows (dicts with track_id, team, number, confidence, votes ...).

    Returns new row dicts; dropped tracks are left out; a fixed row gets "fixed" = "track" or
    "number". Tracks you set that the OCR never read are added."""
    rows = [dict(r) for r in rows if valid_number(r.get("number"))]   # OCR misreads like "0" / "100"
    if not fixes:
        return rows
    trk = {t["track_id"]: t for t in fixes.get("tracks") or []}
    num = {(n["team"], n["number"]): n for n in fixes.get("numbers") or []}
    out, seen = [], set()
    for r in rows:
        tid = _norm_no(r.get("track_id"))
        seen.add(tid)
        t = trk.get(tid)
        if t:
            if t.get("drop"):
                continue
            r["number"] = t["set"]
            if t.get("team"):
                r["team"] = t["team"]
            r["confidence"], r["votes"], r["fixed"] = CERTAIN_CONF, max(_int(r.get("votes")), CERTAIN_VOTES), "track"
            out.append(r)
            continue
        n = num.get((_side(r.get("team")) or "", _norm_no(r.get("number"))))
        if n:
            if n.get("drop"):
                continue
            r["number"], r["team"], r["fixed"] = n["set"], n["team_to"], "number"
        out.append(r)
    for tid, t in trk.items():
        if tid not in seen and not t.get("drop") and t.get("team"):
            out.append({"track_id": tid, "team": t["team"], "number": t["set"],
                        "confidence": CERTAIN_CONF, "votes": CERTAIN_VOTES, "fixed": "track"})
    return out


def _int(v: Any) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return 0


def apply_df(df: Any, fixes: dict[str, Any] | None) -> Any:
    """Same as apply() for a pandas track_map DataFrame."""
    if not fixes or df is None:
        return df
    import pandas as pd
    recs = apply(df.to_dict("records"), fixes)
    cols = list(df.columns) + (["fixed"] if "fixed" not in df.columns else [])
    out = pd.DataFrame(recs, columns=cols) if recs else pd.DataFrame(columns=cols)
    if "track_id" in out:
        out["track_id"] = pd.to_numeric(out["track_id"], errors="coerce")
        out = out.dropna(subset=["track_id"])
        out["track_id"] = out["track_id"].astype(int)
    out["number"] = out["number"].map(_norm_no)
    out["confidence"] = pd.to_numeric(out.get("confidence"), errors="coerce")
    out["votes"] = pd.to_numeric(out.get("votes"), errors="coerce")
    return out


def dropped_tracks(fixes: dict[str, Any] | None) -> set[str]:
    return {t["track_id"] for t in (fixes or {}).get("tracks") or [] if t.get("drop")}


def team_overrides(fixes: dict[str, Any] | None) -> dict[str, str]:
    """track_id -> team for track rules that name a team (moves a track to the other side)."""
    out = {t["track_id"]: t["team"] for t in (fixes or {}).get("tracks") or [] if t.get("team") and not t.get("drop")}
    return out


def describe(fixes: dict[str, Any] | None) -> str:
    if not fixes:
        return ""
    n, t = len(fixes.get("numbers") or []), len(fixes.get("tracks") or [])
    parts = []
    if n:
        parts.append(f"{n} number rule{'s' if n != 1 else ''}")
    if t:
        parts.append(f"{t} track rule{'s' if t != 1 else ''}")
    return "number fixes: " + ", ".join(parts)
