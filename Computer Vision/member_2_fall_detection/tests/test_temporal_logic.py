"""Tests for the temporal fall logic using synthetic movements. No model, no video, no GPU needed.

Profiles are lists of segments (duration_s, cy0, cy1, torso0, torso1, aspect0, aspect1): a straight line between the
start and end values. cy is the hip-centre height in pixels (bigger = lower in the picture). torso None = not visible.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from src.fall_detector import FallDetector, replay_video, started  # noqa: E402
from src.person_association import AssociationConfig, GreedyIoUAssociator  # noqa: E402
from src.temporal_analyzer import DetectionConfig, Features  # noqa: E402

FPS = 15.0
STAND = (300, 3, 0.4)         # cy, torso, aspect
LYING = (480, 85, 2.8)


def seg(dur, a, b, torso=True):
    return (dur, a[0], b[0], a[1] if torso else None, b[1] if torso else None, a[2], b[2])


def stand(dur):
    return seg(dur, STAND, STAND)


def lie(dur):
    return seg(dur, LYING, LYING)


def fall(dur=0.5):
    return seg(dur, STAND, LYING)


def rise(dur=0.8):
    return seg(dur, LYING, STAND)


def make_features(profile, cx=500.0, track_id=None, fps=FPS, t0=0.0, frame0=0):
    """One Features object per frame along the profile."""
    out, t_seg, frame = [], 0.0, frame0
    for dur, cy0, cy1, to0, to1, as0, as1 in profile:
        n = int(round(dur * fps))
        for i in range(n):
            u = i / max(n, 1)
            cy, asp = cy0 + (cy1 - cy0) * u, as0 + (as1 - as0) * u
            torso = None if to0 is None else to0 + (to1 - to0) * u
            h = 340.0 if asp < 0.9 else 120.0
            w = asp * h
            out.append(Features(frame, t0 + frame / fps, (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), (cx, cy),
                                math.hypot(w, h), torso, asp, 0.9, "good", track_id))
            frame += 1
    return out


def run(profile, cfg=None, **kw):
    det = FallDetector(cfg or DetectionConfig(), record_trace=kw.pop("trace", False))
    events = []
    for f in make_features(profile, **kw):
        events += det.update([f], f.time_s)
    return events, det


def kinds(events):
    return [e.kind for e in events]


def test_single_fall_is_confirmed_once_with_sane_timing():
    events, det = run([stand(2.0), fall(), lie(5.0)])
    assert kinds(events) == ["started"]
    e = events[0]
    assert 1.8 <= e.onset_time_s <= 2.5                        # the drop started around t = 2.0 s
    assert 2.9 <= e.time_s <= 4.5 and e.reason == "drop_and_stay_low"
    assert 0.0 <= e.confidence <= 1.0 and e.attributes["drop_ratio"] >= 0.3
    assert e.attributes["delay_from_onset_s"] == pytest.approx(e.time_s - e.onset_time_s, abs=1e-3)


def test_long_lying_does_not_repeat_the_event():
    events, _ = run([stand(2.0), fall(), lie(30.0)])
    assert kinds(events) == ["started"]                        # one incident = one started event


def test_recovery_ends_event_then_cooldown_then_second_fall():
    events, _ = run([stand(2.0), fall(), lie(3.0), rise(), stand(10.0), fall(), lie(4.0)])
    assert kinds(events) == ["started", "ended", "started"]
    assert events[0].event_id == events[1].event_id != events[2].event_id
    assert events[1].reason == "recovered" and events[1].attributes["duration_s"] > 1.0


def test_second_fall_inside_cooldown_is_suppressed():
    events, _ = run([stand(2.0), fall(), lie(3.0), rise(), stand(1.8), fall(), lie(4.0)])
    assert kinds(events)[:2] == ["started", "ended"]
    assert kinds(events).count("started") == 1


def test_normal_activities_raise_no_event():
    slow_lie_down = [stand(2.0), seg(5.0, STAND, LYING), lie(3.0)]                                   # lying down slowly
    sit_fast_upright = [stand(2.0), seg(0.5, STAND, (440, 10, 0.8)), seg(3.0, (440, 10, 0.8), (440, 10, 0.8))]
    kneel = [stand(2.0), seg(1.0, STAND, (420, 20, 0.6)), seg(3.0, (420, 20, 0.6), (420, 20, 0.6))]
    walking = [stand(8.0)]
    for name, prof in {"slow_lie": slow_lie_down, "sit_fast": sit_fast_upright, "kneel": kneel, "walk": walking}.items():
        events, _ = run(prof)
        assert events == [], name


def test_bend_down_and_quick_recovery_is_not_a_fall():
    bend = (450, 70, 1.0)
    events, _ = run([stand(2.0), seg(0.3, STAND, bend), seg(0.4, bend, bend), seg(0.3, bend, STAND), stand(4.0)])
    assert events == []


def test_person_who_appears_lying_never_triggers_until_rearmed():
    events, det = run([lie(6.0)])
    assert events == []
    events2, _ = run([lie(6.0), rise(), stand(3.0), fall(), lie(4.0)])
    assert kinds(events2) == ["started"] and events2[0].time_s > 10.0


def test_missing_torso_angle_still_works_through_aspect_ratio():
    events, _ = run([seg(2.0, STAND, STAND, torso=False), seg(0.5, STAND, LYING, torso=False), seg(4.0, LYING, LYING, torso=False)])
    assert kinds(events) == ["started"]
    # a person without torso angle and with a moderate aspect ratio that drops is not enough
    moderate = (440, None, 0.6)
    events2, _ = run([seg(2.0, STAND, STAND, torso=False), seg(0.5, STAND, moderate, torso=False), seg(4.0, moderate, moderate, torso=False)])
    assert events2 == []


def test_two_people_are_never_mixed():
    a = make_features([stand(8.0)], cx=200.0)
    b = make_features([stand(2.0), fall(), lie(5.0)], cx=800.0)
    det, events = FallDetector(), []
    for fa, fb in zip(a, b):
        events += det.update([fa, fb], fa.time_s)
    assert kinds(events) == ["started"]
    assert events[0].bbox[0] > 500                                   # the event belongs to the person on the right
    assert det.n_people == 2
    ids = {e.local_id for e in events}
    assert len(ids) == 1
    det2, events2 = FallDetector(), []
    for fa, fb in zip(a, b):
        events2 += det2.update([fb, fa], fa.time_s)                  # other order inside the frame
    assert kinds(events2) == ["started"] and events2[0].bbox[0] > 500


def test_tracker_ids_are_used_and_an_id_switch_does_not_crash():
    feats = make_features([stand(2.0), fall(), lie(1.0)], track_id=7) + make_features([lie(4.0)], track_id=9, t0=3.5, frame0=53)
    det, events = FallDetector(), []
    for f in feats:
        events += det.update([f], f.time_s)
    assert len(started(events)) <= 1
    assert all(e.person_key[0] == "track" for e in events)


def test_person_lost_after_drop_default_and_optional_confirmation():
    prof = make_features([stand(2.0), fall(0.4)])
    for confirm, expected in ((False, []), (True, ["started", "ended"])):
        det, events = FallDetector(DetectionConfig(confirm_on_loss=confirm)), []
        last = 0.0
        for f in prof:
            events += det.update([f], f.time_s)
            last = f.time_s
        for i in range(1, 80):                                         # nobody visible any more
            events += det.update([], last + i / FPS)
        assert kinds(events) == expected, confirm
        if confirm:
            assert events[0].reason == "lost_after_drop" and events[1].reason == "lost" and events[0].confidence <= 0.7


def test_confirmed_fall_ends_when_the_person_disappears():
    feats = make_features([stand(2.0), fall(), lie(2.5)])
    det, events = FallDetector(), []
    for f in feats:
        events += det.update([f], f.time_s)
    last = feats[-1].time_s
    for i in range(1, 80):
        events += det.update([], last + i / FPS)
    assert kinds(events) == ["started", "ended"] and events[1].reason == "lost"
    assert det.n_people == 0


def test_bad_time_is_handled_safely():
    det = FallDetector()
    f = make_features([stand(1.0)])
    for x in f:
        det.update([x], x.time_s)
    assert det.update(f[:1], float("nan")) == [] and det.update(f[:1], None) == []
    det.update(f[:1], 0.0)                                            # time went backwards: reset, no exception
    assert det.n_people == 1
    det.reset()
    assert det.n_people == 0 and det.trace == []


def test_trace_shows_why_the_decision_was_made():
    events, det = run([stand(2.0), fall(), lie(3.0)], trace=True)
    states = [r["state"] for r in det.trace]
    assert states[0] == "NORMAL" and "POSSIBLE_FALL" in states and states[-1] == "FALL_CONFIRMED"
    assert states.index("POSSIBLE_FALL") < states.index("FALL_CONFIRMED")
    row = det.trace[0]
    assert {"time_s", "drop_ratio", "torso_angle_deg", "aspect_ratio", "lying", "armed"} <= set(row)


def test_config_validation_and_shipped_file(tmp_path: Path):
    assert DetectionConfig.from_dict({}).min_drop_ratio == 0.30
    for bad in ({"min_drop_ratio": 0}, {"low_fraction": 1.5}, {"possible_torso_angle_deg": 70}, {"drop_window_s": 10},
                {"loss_confirm_s": 5}, {"lying_torso_angle_deg": 120}, {"min_window_samples": 1}, {"cooldown_s": -1}, {"bogus": 1}):
        with pytest.raises(ValueError):
            DetectionConfig.from_dict(bad)
    shipped = HERE.parent / "configs" / "thresholds.yaml"
    cfg = DetectionConfig.from_yaml(shipped)
    assert cfg.confirm_low_s == 1.0 and cfg.confirm_on_loss is False
    assert AssociationConfig.from_dict({"iou_thr": 0.3}).iou_thr == 0.3
    with pytest.raises(ValueError):
        AssociationConfig.from_dict({"x": 1})


def test_features_from_row_and_observation():
    row = {"frame_index": 3, "time_s": 0.2, "box_x1": 1, "box_y1": 2, "box_x2": 11, "box_y2": 22, "body_cx": 6, "body_cy": 12,
           "scale_px": 22.4, "torso_angle_deg": float("nan"), "aspect_ratio": 0.5, "box_conf": 0.8, "quality": "partial", "track_id": float("nan")}
    f = Features.from_row(row)
    assert f.torso_angle_deg is None and f.track_id is None and f.box_xyxy == (1, 2, 11, 22) and f.quality == "partial"
    row["torso_angle_deg"], row["track_id"] = 12.5, 4.0
    f2 = Features.from_row(row)
    assert f2.torso_angle_deg == 12.5 and f2.track_id == 4
    obs = SimpleNamespace(frame_index=1, time_s=0.1, box_xyxy=(0, 0, 10, 20), body_center=(5, 10), scale_px=22.0,
                          torso_angle_deg=5.0, aspect_ratio=0.5, box_conf=0.9, quality="good", track_id=None)
    assert Features.from_observation(obs).body_center == (5, 10)


def _rows(profile, fps=FPS, stride=1):
    rows = []
    for f in make_features(profile, fps=fps):
        if f.frame_index % stride == 0:
            rows.append({"frame_index": f.frame_index, "time_s": f.time_s, "box_x1": f.box_xyxy[0], "box_y1": f.box_xyxy[1],
                         "box_x2": f.box_xyxy[2], "box_y2": f.box_xyxy[3], "body_cx": f.body_center[0], "body_cy": f.body_center[1],
                         "scale_px": f.scale_px, "torso_angle_deg": f.torso_angle_deg if f.torso_angle_deg is not None else float("nan"),
                         "aspect_ratio": f.aspect_ratio, "box_conf": 0.9, "quality": "good", "track_id": float("nan")})
    return pd.DataFrame(rows)


def test_replay_video_matches_live_behaviour_and_handles_empty_frames():
    prof = [stand(2.0), fall(), lie(4.0)]
    df = _rows(prof)
    events, trace = replay_video(df, fps=FPS, n_frames=len(df) + 30, stride=1, trace=True)
    assert kinds(events) == ["started"] and len(trace) == len(df)
    none, _ = replay_video(pd.DataFrame(columns=df.columns), fps=FPS, n_frames=100, stride=1)
    assert none == []
    ev30, _ = replay_video(_rows(prof, fps=30.0, stride=2), fps=30.0, n_frames=len(make_features(prof, fps=30.0)), stride=2)
    assert kinds(ev30) == ["started"]                                 # same result at 30 fps sampled every 2nd frame
    with pytest.raises(ValueError):
        replay_video(df, fps=0, n_frames=10, stride=1)


def test_association_keeps_ids_and_does_not_mix_people():
    assoc = GreedyIoUAssociator()
    a, b = (100, 100, 200, 400), (600, 100, 700, 400)
    assert assoc.assign([a, b], 0.0) == [1, 2]
    moved_a, moved_b = (110, 100, 210, 400), (590, 100, 690, 400)
    assert assoc.assign([moved_b, moved_a], 0.1) == [2, 1]            # order changed, ids follow the people
    assert assoc.assign([moved_a], 0.2) == [1]
    assert assoc.assign([], 5.0) == []                                # everybody expired
    assert assoc.assign([moved_a], 5.1) == [3]                        # a new local id, never a reused one
    assoc.reset()
    assert assoc.assign([a], 0.0) == [1]


# --------------------------------------------------------------------------- optional v2 features (Checkpoint 7)
import dataclasses  # noqa: E402

SIT = (420, 5, 0.7)
LOW_LYING = (450, 85, 2.5)


def test_posture_trigger_catches_falls_from_low_positions_but_not_slow_lying_down():
    low_fall = [seg(2.0, SIT, SIT), seg(0.4, SIT, LOW_LYING), seg(4.0, LOW_LYING, LOW_LYING)]       # hips barely drop, posture flips fast
    slow_bed = [seg(2.0, SIT, SIT), seg(1.7, SIT, LOW_LYING), seg(4.0, LOW_LYING, LOW_LYING)]       # lying down on a bed on purpose
    base = DetectionConfig()
    assert run(low_fall, base)[0] == []                                                           # off by default: nothing happens
    ev, _ = run(low_fall, dataclasses.replace(base, posture_trigger=True))
    assert kinds(ev) == ["started"] and ev[0].attributes["trigger"] == "posture"
    assert run(slow_bed, dataclasses.replace(base, posture_trigger=True))[0] == []


def test_sliding_confirmation_is_earlier_and_still_confirms_once():
    prof = [stand(2.0), seg(1.4, STAND, LYING), lie(4.0)]
    v1, _ = run(prof, DetectionConfig())
    v2, _ = run(prof, dataclasses.replace(DetectionConfig(), confirm_mode="sliding"))
    assert kinds(v1) == ["started"] and kinds(v2) == ["started"]
    assert v2[0].time_s < v1[0].time_s
    long_ev, _ = run([stand(2.0), fall(), lie(20.0)], dataclasses.replace(DetectionConfig(), confirm_mode="sliding"))
    assert kinds(long_ev) == ["started"]


def test_new_options_are_validated_and_defaults_are_unchanged():
    d = DetectionConfig()
    assert d.confirm_mode == "since_possible" and d.posture_trigger is False
    for bad in ({"confirm_mode": "x"}, {"posture_window_s": 0}, {"posture_window_s": 9}, {"min_torso_increase_deg": 0}):
        with pytest.raises(ValueError):
            DetectionConfig.from_dict(bad)


def test_trace_and_last_frame_carry_the_new_indicators():
    prof = [stand(2.0), fall(), lie(3.0)]
    events, det = run(prof, trace=True)
    assert {"torso_increase_deg", "aspect_increase"} <= set(det.trace[0])
    assert max(r["torso_increase_deg"] for r in det.trace) > 45
    info = det.last_frame
    assert len(info) == 1 and info[0]["state"] == "FALL_CONFIRMED" and len(info[0]["box_xyxy"]) == 4


# --------------------------------------------------------------------------- box de-duplication and edge-cut guard
def test_duplicate_boxes_of_one_person_are_merged_only_when_enabled():
    from src.person_association import AssociationConfig as AC
    main = make_features([stand(3.0)])
    dup = []
    for f in main:                                              # a second, slightly shifted and smaller box on the same person
        x1, y1, x2, y2 = f.box_xyxy
        dup.append(Features(f.frame_index, f.time_s, (x1 + 5, y1 + 5, x2 - 5, y2 - 5), f.body_center, f.scale_px, f.torso_angle_deg,
                            f.aspect_ratio, 0.5, "good", None))
    off, on = FallDetector(), FallDetector(assoc_cfg=AC(dedupe_iou=0.5))
    for a, b in zip(main, dup):
        off.update([a, b], a.time_s)
        on.update([a, b], a.time_s)
    assert off.n_people == 2 and on.n_people == 1
    far = make_features([stand(1.0)], cx=900.0)                  # a different person far away is never merged
    det = FallDetector(assoc_cfg=AC(dedupe_iou=0.5, dedupe_containment=0.8))
    for a, b in zip(main[:15], far):
        det.update([a, b], a.time_s)
    assert det.n_people == 2
    with pytest.raises(ValueError):
        AC(dedupe_iou=1.5)
    assert AC.from_dict({"dedupe_iou": 0.4}).dedupe_iou == 0.4


def test_edge_cut_can_silence_the_posture_trigger():
    low_fall = [seg(2.0, SIT, SIT), seg(0.4, SIT, LOW_LYING), seg(4.0, LOW_LYING, LOW_LYING)]
    cfg_on = dataclasses.replace(DetectionConfig(), posture_trigger=True)
    cfg_ignore = dataclasses.replace(cfg_on, posture_ignore_edge_cut=True)
    feats = make_features(low_fall)
    for f in feats:
        f.edge_cut = True                                        # the person is partly outside the picture all the time
    for cfg, expected in ((cfg_on, ["started"]), (cfg_ignore, [])):
        det, events = FallDetector(cfg), []
        for f in feats:
            events += det.update([f], f.time_s)
        assert kinds(events) == expected
    row = {"frame_index": 1, "time_s": 0.1, "box_x1": 0, "box_y1": 2, "box_x2": 11, "box_y2": 22, "body_cx": 6, "body_cy": 12, "scale_px": 22.4,
           "torso_angle_deg": 10.0, "aspect_ratio": 0.5, "cut_left": True, "cut_right": False, "cut_top": False}
    assert Features.from_row(row).edge_cut is True
