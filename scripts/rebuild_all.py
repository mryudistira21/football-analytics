#!/usr/bin/env python3
"""Rebuild every hub/site data file from the source JSON, in dependency order.

Source you edit by hand:
  matches/persiba_2026-27.json   fixtures, scores, video links, period times
  data/clubs.json                clubs, colours, squads, optional profile fields
  scripts/update_hub_r8.py       the ileague standings snapshot (STAND = ...)

Then run this once:
  python scripts/rebuild_all.py

It regenerates (skipping steps whose inputs are missing):
  data/trackb_metrics.json   <- runs/*/report/*_team_report.json
  data/ppda.json             <- runs/*/ tracking
  data/fmcards.json          <- runs/*/ physical
  data/scouting_teams.json   <- trackb_metrics + clubs + config
  data/match_analysis.json   <- football.db candidates + metrics (+ hub match details)
  site/replay/*.json         <- runs/*/ tracking   (only if bundles present)
  hub/data.json              <- config + clubs + standings snapshot + the above

After it finishes, republish the hub artifact (or just reopen it locally with
scripts/serve_local.py). Nothing here touches the GPU.
"""
import subprocess, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUNS = ROOT / "runs"
have_reports = bool(list(RUNS.glob("*/report/*_team_report.json")))
have_tracking = bool(list(RUNS.glob("*/*_tracking.csv")))
import os
have_db = pathlib.Path(os.environ.get("FOOTBALL_DB") or ROOT / "football.db").exists()

# (script, human label, should-run)
STEPS = [
    ("build_trackb_metrics.py", "team metrics", have_reports),
    ("build_ppda.py",           "PPDA (pressing)", have_tracking),
    ("reid_merge.py",           "re-ID (merge fragments by appearance)", have_tracking),
    ("build_player_ids.py",     "player identities (OCR numbers -> names)", have_reports),
    ("build_fmcards.py",        "physical cards", have_reports),
    ("build_scouting.py",       "per-team scouting", have_reports),
    ("sync_tracks.py",          "Track A <-> B sync + players to watch", True),
    ("build_club_recommendations.py", "club recommendations & clips", have_reports),
    ("enrich_match_meta.py",    "round/group on ppda + fmcards (page filters)", True),
    ("build_match_analysis.py", "match analysis (possession by area, passing, GK, ...)", have_db),
    ("build_replay_data.py",    "2D replay data", have_tracking),
    ("update_hub_r8.py",        "hub data.json (standings/fixtures/status)", True),
]

def main():
    if not (have_reports or have_tracking):
        print("No Track B bundles in runs/ — rebuilding hub data only "
              "(standings/fixtures/status). Copy bundles from Kaggle into runs/ for "
              "pressing/physical/scouting/replay.\n")
    ok, skipped, failed = [], [], []
    for script, label, run in STEPS:
        if not run:
            skipped.append(label); print(f"— skip {label} (no inputs in runs/)"); continue
        print(f"\n=== {label}  ({script}) ===")
        rc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT).returncode
        (ok if rc == 0 else failed).append(label)
        if rc != 0:
            print(f"  ! {label} failed (exit {rc})")
    print("\n" + "=" * 50)
    print(f"rebuilt: {', '.join(ok) or 'nothing'}")
    if skipped: print(f"skipped: {', '.join(skipped)}")
    if failed:  print(f"FAILED : {', '.join(failed)}")
    print("Next: republish the hub artifact, or run scripts/serve_local.py to view locally.")
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
