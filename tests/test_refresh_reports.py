"""refresh_reports.py: recompute reports from a bundle zip without unzipping it."""
import json
import zipfile

from scripts.refresh_reports import Source, refresh
from tests.test_team_report import _synthetic


def test_refresh_from_bundle_zip(tmp_path):
    csv = tmp_path / "t_tracking.csv"
    _synthetic(csv, home_right_1h=True)
    run = tmp_path / "runs" / "t"
    run.mkdir(parents=True)
    old = {"direction_check": {"used": "R"}}
    with zipfile.ZipFile(run / "t_trackb_bundle.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(csv, "t_tracking.csv")
        z.writestr("t_tracking.meta.json", json.dumps({"fps": 30, "frame_stride": 3}))
        z.writestr("report/t_team_report.json", json.dumps(old))
    csv.unlink()                                         # only the zip is left, like on the laptop
    src = Source(tmp_path, "t", [])
    status = refresh(src, {"match_id": "t", "home": "H", "away": "A"})
    assert status.startswith("ok"), status
    rep = json.loads((run / "report" / "t_team_report.json").read_text())
    assert rep["periods"]["all"]["home"]["phase_progression_share"] == 1.0
    phys = json.loads((run / "report" / "t_player_physical.json").read_text())
    assert len(phys["team_totals"]["home"]["zones_km"]) == 5
    assert not (run / "t_tracking.csv").exists()          # nothing was unzipped
    assert (run / "report" / "t_player_physical.csv").is_file()   # build_fmcards.py needs it


def test_refresh_skips_without_direction(tmp_path):
    csv = tmp_path / "runs" / "u" / "u_tracking.csv"
    csv.parent.mkdir(parents=True)
    _synthetic(csv)
    assert "direction unknown" in refresh(Source(tmp_path, "u", []), {"match_id": "u", "home": "H", "away": "A"})


def test_bundle_found_in_inbox_subfolder(tmp_path):
    inbox = tmp_path / "football-video" / "Pekan 1"
    inbox.mkdir(parents=True)
    (inbox / "t_trackb_bundle (1).zip").write_bytes(b"PK\x05\x06" + b"\0" * 18)   # empty zip
    (tmp_path / "runs").mkdir()
    src = Source(tmp_path, "t", [tmp_path / "football-video"])
    assert src.bundle is not None and src.bundle.name == "t_trackb_bundle (1).zip"
    assert Source(tmp_path, "tx", [tmp_path / "football-video"]).bundle is None
