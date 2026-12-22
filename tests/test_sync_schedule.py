"""scripts/sync_schedule.py — time, score and date parsing."""
import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import sync_schedule as ss  # noqa: E402


def test_secs():
    assert ss.secs("08:10") == 490 and ss.secs("128:30") == 7710 and ss.secs("1:04:41") == 3881
    assert ss.secs("-") is None and ss.secs(None) is None


def test_score_and_date():
    assert ss.score("3-2") == [3, 2] and ss.score("0 – 11") == [0, 11] and ss.score("") is None
    assert ss.date_of(datetime.datetime(2026, 12, 16)) == "2026-12-16" and ss.date_of("16-12-26") == "2026-12-16"


def test_schedule_entry_and_file(tmp_path):
    row = {"round": 12, "group": "B", "home": "Putra Sang Fajar", "away": "Persiba Bantul", "stadion": "Gelora Soepriadi",
           "date": "2027-01-10", "score": None}
    up = ss.schedule_entry(row, None, "", "Putra Sang Fajar FC", "PERSIBA Bantul")
    assert up["status"] == "upcoming" and up["round"] == "Pekan 12" and "match_id" not in up and up["home"] == "Putra Sang Fajar FC"
    m = {"match_id": "psf_persiba_r12", "home": "PSF", "away": "PERSIBA Bantul", "score": [1, 2]}
    rd = ss.schedule_entry({**row, "score": [1, 2]}, m, "https://y", "x", "y")
    assert rd["status"] == "ready" and rd["match_id"] == "psf_persiba_r12" and rd["home"] == "PSF" and "video_url" not in rd
    out = tmp_path / "s.json"
    ss.write_schedule(out, [rd, {**up, "round": "Pekan 2"}], "2026-27")
    import json
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert [x["round"] for x in doc["matches"]] == ["Pekan 2", "Pekan 12"]
