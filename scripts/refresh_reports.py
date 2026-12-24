#!/usr/bin/env python3
"""Recompute the Track B team report and physical numbers for matches that were ALREADY tracked.

Use it after an update adds new report metrics (e.g. the FIFA-style phases of play, line
height / team length per phase, and speed zones) — no GPU, no Kaggle, no re-download.

It reads each match's tracking CSV from runs/<id>/<id>_tracking.csv, or straight from inside
its bundle zip (runs/<id>/<id>_trackb_bundle.zip, runs/<id>/tagger/ or an --inbox folder)
WITHOUT unzipping it to disk, and writes two small files:

    runs/<id>/report/<id>_player_physical.json (+ .csv, _byplayer.csv)
    runs/<id>/<id>_track_map.csv               (shirt numbers, copied from the bundle if missing)
    runs/<id>/report/<id>_team_report.json   (+ .md and _counterpress.csv)

Shirt-number fixes from the Tagger (<id>_number_fixes.json, in runs/<id>/ or an --inbox folder)
are applied to the per-player numbers; see scripts/number_fixes.py.

Then it saves them into football.db (save_to_db.py), unless --no-db. Afterwards run
    python scripts/rebuild_all.py
to refresh the Hub data.

    python scripts/refresh_reports.py --all
    python scripts/refresh_reports.py --match persiba_gresik_20261113,persipa_persiba_20261117
    python scripts/refresh_reports.py --all --inbox "%USERPROFILE%/Downloads"
    python scripts/refresh_reports.py --all --inbox "D:/Codingan/football-video"   (subfolders searched too)

The attack direction is taken from the match's previous report (direction_check.used), then
from home_dir_1h in the config; if neither is known the match is skipped (set home_dir_1h).
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from scripts import number_fixes, player_physical, team_report  # noqa: E402
from scripts.save_to_db import find_in_inboxes  # noqa: E402

CFG = REPO / "matches" / "persiba_2026-27.json"
OTHER = REPO / "matches" / "other_matches.json"


def load_matches(config: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in (config, OTHER):
        if p.is_file():
            for m in json.loads(p.read_text(encoding="utf-8")).get("matches", []):
                if m.get("match_id"):
                    out.setdefault(m["match_id"], m)
    return out


class Source:
    """Where one match's files are: the run folder first, then the newest bundle zip."""

    def __init__(self, root: Path, mid: str, inboxes: list[Path]):
        self.mid, self.run = mid, root / "runs" / mid
        self.inboxes = list(inboxes)
        hits = [d / f"{mid}_trackb_bundle.zip" for d in (self.run, self.run / "tagger", *inboxes)]
        hits = [h for h in hits if h.is_file()] or find_in_inboxes(inboxes, f"{mid}_trackb_bundle.zip")
        self.bundle = max(hits, key=lambda p: p.stat().st_mtime) if hits else None

    def _member(self, name: str) -> str | None:
        if not self.bundle:
            return None
        with zipfile.ZipFile(self.bundle) as z:
            for n in z.namelist():
                if n == name or n.endswith("/" + name):
                    return n
        return None

    def has(self, name: str, rel: str | None = None) -> bool:
        return (self.run / (rel or name)).is_file() or self._member(name) is not None

    def opener(self, name: str, rel: str | None = None) -> Callable[[], Any] | None:
        """A function that opens the file in binary mode (folder copy first, else the zip member)."""
        p = self.run / (rel or name)
        if p.is_file():
            return lambda: p.open("rb")
        n = self._member(name)
        if n is None:
            return None
        bundle = self.bundle

        def _open() -> Any:
            z = zipfile.ZipFile(bundle)
            return z.open(n)
        return _open

    def read_json(self, name: str, rel: str | None = None) -> dict[str, Any] | None:
        op = self.opener(name, rel)
        if not op:
            return None
        with op() as fh:
            try:
                return json.loads(fh.read().decode("utf-8"))
            except ValueError:
                return None


def refresh(src: Source, match: dict[str, Any]) -> str:
    """Recompute one match; returns a one-line status."""
    mid = src.mid
    csv_open = src.opener(f"{mid}_tracking.csv")
    if not csv_open:
        return "skipped — no tracking CSV in runs/ or in a bundle"
    old = src.read_json(f"{mid}_team_report.json", f"report/{mid}_team_report.json") or {}
    used = (old.get("direction_check") or {}).get("used") or match.get("home_dir_1h")
    if used not in ("R", "L"):
        return "skipped — attack direction unknown (set home_dir_1h for this match in the config)"
    meta = src.read_json(f"{mid}_tracking.meta.json") or {}
    out = src.run / "report"
    out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        tmap, tm_bytes = None, None
        tm_open = src.opener(f"{mid}_track_map.csv")
        if tm_open:                                  # tiny file; player_physical wants a path
            tmap = Path(td) / "track_map.csv"
            with tm_open() as fh:
                tm_bytes = fh.read()
            tmap.write_bytes(tm_bytes)
        fixes = number_fixes.load(src.run, mid, src.inboxes) if src.run.is_dir() else None
        with csv_open() as fh:
            phys = player_physical.build(fh, tmap, fixes)
    pt, players = phys.pop("per_track"), phys.pop("by_player")
    # same small side files player_physical.py writes — build_fmcards.py (physical cards) needs them
    pt.to_csv(out / f"{mid}_player_physical.csv", index=False)
    if len(players):
        players.to_csv(out / f"{mid}_player_physical_byplayer.csv", index=False)
    if tm_bytes is not None and not (src.run / f"{mid}_track_map.csv").is_file():
        (src.run / f"{mid}_track_map.csv").write_bytes(tm_bytes)      # shirt numbers (a few KB)
    phys["per_track_rows"] = int(len(pt))
    phys["by_player"] = players.to_dict("records")
    (out / f"{mid}_player_physical.json").write_text(json.dumps(phys, indent=2), encoding="utf-8")

    with csv_open() as fh:
        rep = team_report.build(fh, match, meta, used, phys)
    (out / f"{mid}_team_report.json").write_text(json.dumps(rep, separators=(",", ":")), encoding="utf-8")
    (out / f"{mid}_team_report.md").write_text(team_report.markdown(rep), encoding="utf-8")
    pd.DataFrame(rep.get("counter_press_events") or [],
                 columns=["period", "t", "side", "pressers", "regained", "regain_s"]).to_csv(
        out / f"{mid}_counterpress.csv", index=False)
    a = rep["periods"]["all"]
    ph = a.get("home", {}).get("phase_build_up_share")
    return (f"ok — direction {used}{' (from previous report)' if (old.get('direction_check') or {}).get('used') else ''}"
            f"{'' if ph is None else f', home build-up {ph:.0%} of possession'}"
            + (f"; {number_fixes.describe(fixes)}" if fixes else "")
            + "".join(f"; WARNING {w}" for w in rep.get("warnings") or []))


def main() -> int:
    ap = argparse.ArgumentParser(description="Recompute Track B reports for already-tracked matches (no GPU).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--match", help="match_id (comma-separated for several)")
    g.add_argument("--all", action="store_true", help="every match with a tracking CSV or bundle")
    ap.add_argument("--config", type=Path, default=CFG)
    ap.add_argument("--root", type=Path, default=REPO)
    ap.add_argument("--inbox", type=Path, action="append", default=[], help="extra folder with bundles; repeatable")
    ap.add_argument("--no-db", action="store_true", help="don't save into football.db")
    a = ap.parse_args()
    matches = load_matches(a.config)
    if a.match:
        ids = [m.strip() for m in a.match.split(",") if m.strip()]
    else:
        ids = sorted(mid for mid in matches
                     if Source(a.root, mid, a.inbox).has(f"{mid}_tracking.csv"))
    if not ids:
        print("No tracked matches found (runs/<id>/<id>_tracking.csv or <id>_trackb_bundle.zip).")
        return 1
    done = []
    for mid in ids:
        m = matches.get(mid)
        if not m:
            print(f"{mid}: skipped — not in {a.config.name} or other_matches.json")
            continue
        try:
            status = refresh(Source(a.root, mid, a.inbox), m)
        except Exception as e:   # one broken match must not stop the rest
            status = f"FAILED — {type(e).__name__}: {e}"
        print(f"{mid}: {status}")
        if status.startswith("ok"):
            done.append(mid)
    print(f"\n{len(done)} of {len(ids)} matches refreshed.")
    if done and not a.no_db:
        cmd = [sys.executable, str(REPO / "scripts" / "save_to_db.py"), "--config", str(a.config),
               "--root", str(a.root), "--match", ",".join(done), "--no-tracking"]
        for ib in a.inbox:
            cmd += ["--inbox", str(ib)]
        print("Saving into the database ...")
        subprocess.run(cmd, check=True, cwd=str(REPO))
    if done:
        print("Next: python scripts/rebuild_all.py   (then reopen or republish the Hub)")
    return 0 if done else 1


if __name__ == "__main__":
    raise SystemExit(main())
