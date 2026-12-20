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
