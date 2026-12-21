import test from 'node:test';
import assert from 'node:assert/strict';
import { buildLiveOverlayDetections } from '../../utils/detectionGeometry.js';

test('buildLiveOverlayDetections renders green ok, red violation, and pulsing red fall boxes', () => {
  const now = 1_700_000_000_000;
  const liveFrame = {
    camera_id: 'cam-1',
    receivedAtMs: now - 150,
    detections: [
      {
        id: 'p1',
        kind: 'person',
        status: 'ok',
        label: 'PPE OK · Helmet · Vest',
        confidence: 0.93,
        bbox_x: 0.1,
        bbox_y: 0.1,
        bbox_w: 0.3,
        bbox_h: 0.7,
      },
      {
        id: 'i0',
        kind: 'ppe',
        status: 'violation',
        label: 'No Helmet',
        confidence: 0.88,
        bbox_x: 0.5,
        bbox_y: 0.12,
        bbox_w: 0.15,
        bbox_h: 0.15,
        attached: true,
      },
      {
        id: 'p2',
        kind: 'person',
        status: 'fall',
        label: 'FALL DETECTED',
        confidence: 0.81,
        bbox_x: 0.2,
        bbox_y: 0.6,
        bbox_w: 0.5,
        bbox_h: 0.3,
      },
    ],
  };

  const boxes = buildLiveOverlayDetections(liveFrame, [], now);
  assert.equal(boxes.length, 3);
  assert.equal(boxes[0].type, 'success');
  assert.match(boxes[0].label, /PPE OK/);
  assert.equal(boxes[1].type, 'danger');
  assert.equal(boxes[1].isSubBox, true);
  assert.equal(boxes[2].type, 'danger fall-alert');
  assert.match(boxes[2].label, /FALL DETECTED/);
});

test('buildLiveOverlayDetections clears boxes immediately on fresh empty frame and falls back when stale', () => {
  const now = 1_700_000_000_000;
  const fallbackEvents = [
    {
      id: 'ev-1',
      event_type: 'ppe_violation',
      detected_at: new Date(now - 5000).toISOString(),
      confidence: 0.9,
      bbox_x: 0.2,
      bbox_y: 0.2,
      bbox_w: 0.2,
      bbox_h: 0.4,
      details: { event_state: 'started' },
    },
  ];

  // Fresh empty frame -> zero boxes (person left frame)
  const freshEmpty = buildLiveOverlayDetections({ receivedAtMs: now - 200, detections: [] }, fallbackEvents, now);
  assert.equal(freshEmpty.length, 0);

  // Stale frame (> 3s) -> falls back to recent event
  const stale = buildLiveOverlayDetections({ receivedAtMs: now - 5000, detections: [] }, fallbackEvents, now);
  assert.equal(stale.length, 1);
});
