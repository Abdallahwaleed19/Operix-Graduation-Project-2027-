"""Tests for src/camera_adapter.py and scripts/run_on_camera.py. A fake clock makes the 'real-time' tests instant."""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from src import camera_adapter as ca  # noqa: E402
from src.fall_detection_module import FallDetectionModule  # noqa: E402
from test_video_pipeline import ScriptedModel, fall_script  # noqa: E402

T0 = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, d):
        self.t += max(d, 1e-6)


def make_video(path: Path, fps=20, seconds=8, size=(640, 480)):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for i in range(int(fps * seconds)):
        img = np.full((size[1], size[0], 3), 40 + (i * 3) % 200, np.uint8)
        cv2.putText(img, str(i), (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 255), 3)      # every frame is different
        w.write(img)
    w.release()


class Spy(FallDetectionModule):
    resets = 0

    def reset(self):
        Spy.resets += 1
        super().reset()


def runner_for(clock, stream, module=None, **kw):
    module = module or Spy({"model": ScriptedModel(fall_script())})
    return ca.CameraRunner(stream, module, clock=clock.now, sleep=clock.sleep, utcnow=lambda: T0 + dt.timedelta(seconds=clock.t),
                           log=lambda m: None, status_every_s=0, **kw)


@pytest.fixture()
def video(tmp_path: Path):
    p = tmp_path / "cam.mp4"
    make_video(p)
    return p


def test_as_frame_accepts_the_usual_return_types():
    f = np.zeros((10, 10, 3), np.uint8)
    assert ca.as_frame(f) is f and ca.as_frame(None) is None and ca.as_frame(np.zeros((10, 10), np.uint8)) is None
    assert ca.as_frame((True, f)) is f and ca.as_frame((False, f)) is None and ca.as_frame((f, 123.4)) is f
    class Obj:
        frame = f
    assert ca.as_frame(Obj()) is f and ca.as_frame("x") is None and ca.as_frame([]) is None


def test_pacing_skips_extra_camera_frames_and_still_confirms_one_fall(video: Path):
    clock = Clock()
    sim = ca.FileStreamSimulator(str(video), clock=clock.now)                  # camera: 20 frames/s
    s = runner_for(clock, sim, target_fps=15.0).run(max_seconds=10)
    assert 140 <= s["processed"] <= 152 and s["duplicates"] == 0 and s["received"] == s["processed"]
    assert s["events_started"] == 1 and s["errors"] == 0 and s["warnings"] == []
    assert 13.5 <= s["achieved_fps"] <= 15.2


def test_a_slow_camera_gives_duplicates_that_are_skipped_and_a_warning(video: Path, tmp_path: Path):
    slow = tmp_path / "slow.mp4"
    make_video(slow, fps=5, seconds=10)
    clock = Clock()
    s = runner_for(clock, ca.FileStreamSimulator(str(slow), clock=clock.now), target_fps=15.0).run(max_seconds=10)
    assert s["duplicates"] > 0 and 45 <= s["processed"] <= 55
    assert any("below 8" in w for w in s["warnings"]) and any("evaluation" in w for w in s["warnings"])


def test_long_outage_resets_the_module_short_outage_does_not(video: Path):
    for outage, expected_resets in (((3.0, 8.0), 1), ((3.0, 2.0), 0)):
        clock = Clock()
        Spy.resets = 0
        sim = ca.FileStreamSimulator(str(video), outages=[outage], clock=clock.now)
        s = runner_for(clock, sim, reset_after_gap_s=5.0).run(max_seconds=20)
        assert s["reconnects"] == 1 and s["resets"] == expected_resets and Spy.resets == expected_resets
        assert abs(s["disconnected_s"] - outage[1]) < 0.3 and s["processed"] > 0


class Flaky:
    """Returns None, raises, then works: the loop must survive all of it."""
    def __init__(self, clock):
        self.clock, self.n, self.started, self.stopped = clock, 0, 0, 0
        self.is_connected = True

    def start(self):
        self.started += 1

    def stop(self):
        self.stopped += 1

    def get_frame(self):
        self.n += 1
        if self.n % 10 == 1:
            return None
        if self.n % 10 == 2:
            raise RuntimeError("read failed")
        img = np.full((480, 640, 3), self.n % 250, np.uint8)
        return (True, img) if self.n % 2 else img


def test_bad_reads_are_counted_and_the_loop_survives_and_the_stream_is_stopped():
    clock = Clock()
    stream = Flaky(clock)
    s = runner_for(clock, stream).run(max_seconds=5)
    assert s["no_frame"] > 0 and s["errors"] > 0 and s["processed"] > 20
    assert stream.started == 1 and stream.stopped == 1
    stream2 = Flaky(clock)
    runner_for(clock, stream2, manage_stream=False).run(max_seconds=1)
    assert stream2.started == 0 and stream2.stopped == 0


class Boom:
    def process_frame(self, *a, **k):
        raise ValueError("bad")

    def reset(self):
        pass


def test_processing_errors_are_skipped_but_endless_failure_stops_the_run(video: Path):
    clock = Clock()
    sim = ca.FileStreamSimulator(str(video), clock=clock.now)
    with pytest.raises(RuntimeError):
        runner_for(clock, sim, module=Boom(), max_consecutive_errors=5).run(max_seconds=10)
    assert sim._cap is None                                                    # the stream was stopped anyway


def test_events_are_saved_with_a_snapshot_and_callbacks_are_called(video: Path, tmp_path: Path):
    clock = Clock()
    got, seen = [], []
    sim = ca.FileStreamSimulator(str(video), clock=clock.now)
    s = runner_for(clock, sim, save_dir=str(tmp_path / "out"), on_event=got.append, on_result=seen.append).run(max_seconds=10)
    lines = [json.loads(x) for x in (tmp_path / "out" / "events.jsonl").read_text().splitlines()]
    assert len(lines) == 1 == len(got) and lines[0]["event_state"] == "started" and "wall_time_utc" in lines[0]
    assert Path(lines[0]["snapshot"]).exists() and (tmp_path / "out" / "summary.json").exists()
    assert len(seen) == s["processed"]
    assert json.loads((tmp_path / "out" / "summary.json").read_text())["events_started"] == 1


def test_stop_flag_warm_up_and_argument_checks(video: Path):
    clock = Clock()
    r = runner_for(clock, ca.FileStreamSimulator(str(video), clock=clock.now))
    calls = {"n": 0}
    def flag():
        calls["n"] += 1
        return calls["n"] > 50
    assert r.run(stop_flag=flag)["processed"] <= 50
    mod = Spy({"model": ScriptedModel(fall_script())})
    runner_for(clock, ca.FileStreamSimulator(str(video), clock=clock.now), module=mod).warm_up()
    assert mod._counter == 0 and mod._t0 is None                                # the warm-up call left no trace
    for bad in ({"target_fps": 0}, {"poll_s": 0}, {"reset_after_gap_s": -1}):
        with pytest.raises(ValueError):
            runner_for(clock, ca.FileStreamSimulator(str(video), clock=clock.now), **bad)


def test_simulator_and_check_stream_and_overlay(video: Path, tmp_path: Path):
    clock = Clock()
    sim = ca.FileStreamSimulator(str(video), outages=[(2.0, 1.0)], clock=clock.now)
    assert sim.is_connected is False and sim.fps == pytest.approx(20, abs=1)
    sim.start()
    assert sim.is_connected and sim.get_frame().shape == (480, 640, 3)
    clock.t = 2.5
    assert sim.is_connected is False and sim.get_frame() is None
    sim.stop()
    with pytest.raises(FileNotFoundError):
        ca.FileStreamSimulator(str(tmp_path / "nope.mp4"))
    clock2 = Clock()
    report = ca.check_stream(ca.FileStreamSimulator(str(video), clock=clock2.now), seconds=5.0, clock=clock2.now, sleep=clock2.sleep)
    assert report["was_connected"] and "ndarray" in report["get_frame returned"] and report["frame shapes"] == [(480, 640, 3)]
    assert 18 <= report["camera frames per second (distinct)"] <= 21
    res = Spy({"model": ScriptedModel(fall_script())}).process_frame(np.full((480, 640, 3), 90, np.uint8), T0)
    assert ca.draw_overlay(np.full((480, 640, 3), 90, np.uint8), res).shape[1] == 640


def test_command_line_script_runs_a_simulated_camera(video: Path, tmp_path: Path):
    sys.path.insert(0, str(HERE.parent / "scripts"))
    import run_on_camera as cli
    code = cli.main(["--video", str(video), "--max-seconds", "2", "--save-dir", str(tmp_path / "o")],
                    module_factory=lambda a: FallDetectionModule({"model": ScriptedModel(fall_script())}))
    assert code == 0 and (tmp_path / "o" / "summary.json").exists()
    assert json.loads((tmp_path / "o" / "summary.json").read_text())["processed"] > 10
    assert cli.main(["--video", str(video), "--check-stream"]) == 0
    with pytest.raises(SystemExit):
        cli.build_stream(cli.parse_args(["--url-env", "NO_SUCH_VARIABLE_FOR_TEST"]))
