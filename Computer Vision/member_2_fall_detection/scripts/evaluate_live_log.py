"""Turn a live test (events.jsonl written by the camera runner + your logbook) into numbers.

Logbook CSV (one row per staged fall you performed), times in YOUR local time:
    start_local,end_local
    2026-12-01 14:03:10,2026-12-01 14:03:25
``end_local`` may be left empty (10 seconds after the start are used).

Example:
    python member_2_fall_detection\\scripts\\evaluate_live_log.py --events out_live\\events.jsonl --logbook falls.csv --utc-offset-hours 2 --normal-minutes 45
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.metrics import MatchRules, false_alarm_upper_bound_per_hour  # noqa: E402


def _parse_local(text: str, offset_hours: float) -> dt.datetime:
    d = dt.datetime.fromisoformat(text.strip())
    return (d - dt.timedelta(hours=offset_hours)).replace(tzinfo=dt.timezone.utc)


def load_started_events(path: str) -> list[dt.datetime]:
    out = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = json.loads(line)
            if rec.get("event_state") == "started":
                out.append(dt.datetime.fromisoformat(rec["wall_time_utc"]).astimezone(dt.timezone.utc))
    return sorted(out)


def load_logbook(path: str, offset_hours: float) -> list[tuple[dt.datetime, dt.datetime]]:
    falls = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            start = _parse_local(row["start_local"], offset_hours)
            end = _parse_local(row["end_local"], offset_hours) if (row.get("end_local") or "").strip() else start + dt.timedelta(seconds=10)
            falls.append((start, end))
    return sorted(falls)


def evaluate(events: list[dt.datetime], falls: list[tuple[dt.datetime, dt.datetime]], normal_minutes: float,
             rules: MatchRules = MatchRules()) -> dict:
    used, tp, latencies, matched = set(), 0, [], []
    for start, end in falls:
        lo, hi = start - dt.timedelta(seconds=rules.tol_before_s), end + dt.timedelta(seconds=rules.tol_after_s)
        hits = [i for i, e in enumerate(events) if lo <= e <= hi and i not in used]
        if hits:
            tp += 1
            used.add(hits[0])
            latencies.append((events[hits[0]] - start).total_seconds())
            used.update(hits[1:])                                   # further events of the same fall are duplicates, not false alarms
            matched.append(hits[0])
    false_alarms = len(events) - len(used)
    hours = normal_minutes / 60.0
    lat = sorted(latencies)
    out = {"staged falls": len(falls), "detected": tp, "missed": len(falls) - tp,
           "recall": round(tp / len(falls), 3) if falls else None,
           "duplicate events for the same fall": len(used) - tp, "false alarms": false_alarms,
           "normal-activity minutes": normal_minutes,
           "false alarms per hour": round(false_alarms / hours, 2) if hours > 0 else None,
           "95% upper bound per hour": round(false_alarm_upper_bound_per_hour(false_alarms, hours), 1) if hours > 0 else None,
           "alert delay median (s)": round(lat[len(lat) // 2], 2) if lat else None, "alert delay max (s)": round(lat[-1], 2) if lat else None}
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--events", required=True)
    p.add_argument("--logbook", required=True)
    p.add_argument("--utc-offset-hours", type=float, required=True, help="your local time minus UTC, e.g. 2")
    p.add_argument("--normal-minutes", type=float, default=0.0, help="total minutes of NORMAL activity during the test (for false alarms per hour)")
    a = p.parse_args(argv)
    print(json.dumps(evaluate(load_started_events(a.events), load_logbook(a.logbook, a.utc_offset_hours), a.normal_minutes), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
