"""Test for scripts/evaluate_live_log.py"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))

import evaluate_live_log as ev  # noqa: E402


def test_live_log_matching_and_rates(tmp_path: Path):
    utc = lambda h, m, s: dt.datetime(2026, 12, 1, h, m, s, tzinfo=dt.timezone.utc)
    events = tmp_path / "events.jsonl"
    rows = [(12, 3, 12), (12, 3, 13), (12, 20, 0), (12, 40, 0)]               # 2 events for one fall, 1 false alarm, 1 for the third fall
    events.write_text("\n".join(json.dumps({"event_state": "started", "wall_time_utc": utc(*r).isoformat()}) for r in rows) +
                      "\n" + json.dumps({"event_state": "ended", "wall_time_utc": utc(12, 3, 30).isoformat()}) + "\n")
    book = tmp_path / "falls.csv"
    book.write_text("start_local,end_local\n2026-12-01 14:03:10,2026-12-01 14:03:25\n2026-12-01 14:10:00,\n2026-12-01 14:40:00,2026-12-01 14:40:05\n")
    out = ev.evaluate(ev.load_started_events(str(events)), ev.load_logbook(str(book), 2.0), normal_minutes=30)
    assert out["staged falls"] == 3 and out["detected"] == 2 and out["missed"] == 1 and out["recall"] == pytest.approx(0.667, abs=1e-3)
    assert out["duplicate events for the same fall"] == 1 and out["false alarms"] == 1
    assert out["false alarms per hour"] == pytest.approx(2.0) and out["alert delay median (s)"] in (2.0, 3.0)
    assert ev.main(["--events", str(events), "--logbook", str(book), "--utc-offset-hours", "2", "--normal-minutes", "30"]) == 0
