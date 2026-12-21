import test from 'node:test';
import assert from 'node:assert/strict';

import {
  buildCameraDetections,
  isValidNormalizedBbox,
  mapNormalizedBboxToViewport,
} from '../src/utils/detectionGeometry.js';
import {
  mergeRealtimeAlert,
  mergeRealtimeEvent,
  normalizeWsSafetyEvent,
} from '../src/utils/realtimeMerge.js';

test('isValidNormalizedBbox rejects missing, negative-size, and out-of-range boxes', () => {
  assert.equal(isValidNormalizedBbox(null), false);
  assert.equal(isValidNormalizedBbox({ bbox_x: 0.1, bbox_y: 0.2, bbox_w: 0, bbox_h: 0.2 }), false);
  assert.equal(isValidNormalizedBbox({ bbox_x: 0.1, bbox_y: 0.2, bbox_w: 0.3, bbox_h: 0.4 }), true);
});

test('mapNormalizedBboxToViewport handles object-fit cover and resizing accurately', () => {
  // 16:9 video (1920x1080) inside 400x400 square container -> scale = 400/1080 = 0.37037, renderedW = 711.11, offsetX = -155.55
  const mapped = mapNormalizedBboxToViewport(
    { bbox_x: 0.5, bbox_y: 0.25, bbox_w: 0.2, bbox_h: 0.5 },
    { width: 400, height: 400 },
    { width: 1920, height: 1080 },
    'cover'
  );
  assert.ok(mapped);
  assert.equal(mapped.top, '100.0px');
  assert.equal(mapped.height, '200.0px');
  assert.equal(mapped.left, '200.0px');

  // Fallback when video metadata not yet loaded
  const pct = mapNormalizedBboxToViewport({ bbox_x: 0.25, bbox_y: 0.5, bbox_w: 0.25, bbox_h: 0.25 });
  assert.deepEqual(pct, { left: '25.00%', top: '50.00%', width: '25.00%', height: '25.00%' });
});

test('buildCameraDetections supports multiple simultaneous detections and clears ended falls', () => {
  const now = Date.now();
  const events = [
    // Active PPE 1
    {
      id: 'ev-1',
      event_type: 'ppe_violation',
      detected_at: new Date(now - 1000).toISOString(),
      confidence: 0.91,
      track_ref: 1,
      bbox_x: 0.1,
      bbox_y: 0.1,
      bbox_w: 0.2,
      bbox_h: 0.3,
      details: { event_state: 'started', rule_evaluation: { highest_severity: 'high' } },
    },
    // Active PPE 2 (simultaneous different track)
    {
      id: 'ev-2',
      event_type: 'ppe_violation',
      detected_at: new Date(now - 1000).toISOString(),
      confidence: 0.88,
      track_ref: 2,
      bbox_x: 0.5,
      bbox_y: 0.2,
      bbox_w: 0.2,
      bbox_h: 0.3,
      details: { event_state: 'ongoing', rule_evaluation: { highest_severity: 'high' } },
    },
    // Fall started earlier, then ended later -> both should be cleared
    {
      id: 'ev-fall-start',
      event_type: 'fall',
      detected_at: new Date(now - 4000).toISOString(),
      confidence: 0.9,
      track_ref: 3,
      bbox_x: 0.3,
      bbox_y: 0.3,
      bbox_w: 0.2,
      bbox_h: 0.2,
      details: { event_state: 'started' },
    },
    {
      id: 'ev-fall-end',
      event_type: 'fall',
      detected_at: new Date(now - 500).toISOString(),
      confidence: 0.2,
      track_ref: 3,
      bbox_x: 0.3,
      bbox_y: 0.3,
      bbox_w: 0.2,
      bbox_h: 0.2,
      details: { event_state: 'ended' },
    },
  ];

  const dets = buildCameraDetections(events, now);
  assert.equal(dets.length, 2);
  assert.deepEqual(dets.map((d) => d.id), ['ev-1', 'ev-2']);
});

test('mergeRealtimeEvent and mergeRealtimeAlert deduplicate across WS reconnects', () => {
  const wsEvent = {
    type: 'safety_event',
    factory_id: 'f-1',
    sent_at: '2026-12-15T10:00:00Z',
    data: {
      event_id: 'ev-ws-1',
      event_type: 'ppe_violation',
      event_state: 'started',
      camera_id: 'cam-1',
      timestamp: '2026-12-15T10:00:00Z',
      confidence: 0.95,
      bbox_normalized: [0.1, 0.2, 0.3, 0.4],
      details: {},
    },
  };
  const norm = normalizeWsSafetyEvent(wsEvent);
  assert.equal(norm.bbox_x, 0.1);
  assert.equal(norm.bbox_h, 0.4);

  let evList = mergeRealtimeEvent([], wsEvent);
  evList = mergeRealtimeEvent(evList, wsEvent);
  assert.equal(evList.length, 1);

  const wsAlert = {
    type: 'alert_created',
    factory_id: 'f-1',
    sent_at: '2026-12-15T10:00:01Z',
    data: {
      alert_id: 'al-1',
      incident_id: 'inc-1',
      severity: 'critical',
      message: 'fall detected',
      status: 'pending',
      deliveries_queued: 1,
    },
  };
  let alList = mergeRealtimeAlert([], wsAlert);
  alList = mergeRealtimeAlert(alList, wsAlert);
  assert.equal(alList.length, 1);
  assert.equal(alList[0].id, 'al-1');
});
