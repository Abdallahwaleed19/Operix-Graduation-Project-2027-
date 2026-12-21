/**
 * Bounding-box coordinate conversion and active-detection extraction
 * for Operix EventResponse / safety_event WebSocket payloads.
 *
 * Backend EventService.normalize_coordinates() outputs [0.0, 1.0] normalized
 * bbox_x, bbox_y, bbox_w, bbox_h (or bbox_normalized: [x, y, w, h] over WS).
 */

const ACTIVE_WINDOW_MS = 15_000;

export function isValidNormalizedBbox(bbox) {
  if (!bbox) return false;
  const x = Number(bbox.bbox_x);
  const y = Number(bbox.bbox_y);
  const w = Number(bbox.bbox_w);
  const h = Number(bbox.bbox_h);
  if (![x, y, w, h].every(Number.isFinite)) return false;
  if (w <= 0 || h <= 0) return false;
  if (x < -0.05 || y < -0.05 || x >= 1.05 || y >= 1.05) return false;
  return true;
}

/**
 * Convert normalized [0..1] bbox into CSS pixel/percent coordinates inside
 * a container, accounting for `<video style={{ objectFit: 'cover' }}>` cropping.
 */
export function mapNormalizedBboxToViewport(
  bbox,
  containerSize = null,
  videoSize = null,
  objectFit = 'cover'
) {
  if (!isValidNormalizedBbox(bbox)) return null;

  const x = Math.max(0, Math.min(1, Number(bbox.bbox_x)));
  const y = Math.max(0, Math.min(1, Number(bbox.bbox_y)));
  const w = Math.max(0, Math.min(1 - x, Number(bbox.bbox_w)));
  const h = Math.max(0, Math.min(1 - y, Number(bbox.bbox_h)));
  if (w <= 0 || h <= 0) return null;

  const cw = Number(containerSize?.width || 0);
  const ch = Number(containerSize?.height || 0);
  const vw = Number(videoSize?.width || 0);
  const vh = Number(videoSize?.height || 0);

  if (cw > 0 && ch > 0 && vw > 0 && vh > 0) {
    const scale =
      objectFit === 'contain'
        ? Math.min(cw / vw, ch / vh)
        : Math.max(cw / vw, ch / vh);
    const renderedW = vw * scale;
    const renderedH = vh * scale;
    const offsetX = (cw - renderedW) / 2;
    const offsetY = (ch - renderedH) / 2;

    const leftPx = offsetX + x * renderedW;
    const topPx = offsetY + y * renderedH;
    const widthPx = w * renderedW;
    const heightPx = h * renderedH;

    // Clamp to visible container
    const clampedLeft = Math.max(0, Math.min(cw, leftPx));
    const clampedTop = Math.max(0, Math.min(ch, topPx));
    const clampedRight = Math.max(clampedLeft, Math.min(cw, leftPx + widthPx));
    const clampedBottom = Math.max(clampedTop, Math.min(ch, topPx + heightPx));

    if (clampedRight - clampedLeft < 2 || clampedBottom - clampedTop < 2) {
      return null;
    }

    return {
      left: `${clampedLeft.toFixed(1)}px`,
      top: `${clampedTop.toFixed(1)}px`,
      width: `${(clampedRight - clampedLeft).toFixed(1)}px`,
      height: `${(clampedBottom - clampedTop).toFixed(1)}px`,
    };
  }

  return {
    left: `${(x * 100).toFixed(2)}%`,
    top: `${(y * 100).toFixed(2)}%`,
    width: `${(w * 100).toFixed(2)}%`,
    height: `${(h * 100).toFixed(2)}%`,
  };
}

/**
 * Extract active simultaneous detections for a camera from recent events.
 * Respects started/ongoing/ended transitions and ignores events without valid bboxes.
 */
export function buildCameraDetections(camEvents = [], nowMs = Date.now(), maxAgeMs = ACTIVE_WINDOW_MS) {
  if (!Array.isArray(camEvents) || camEvents.length === 0) return [];

  // Sort newest first
  const sorted = [...camEvents].sort((a, b) => {
    const ta = new Date(a.detected_at || a.timestamp || 0).getTime();
    const tb = new Date(b.detected_at || b.timestamp || 0).getTime();
    return tb - ta;
  });

  // Track latest 'ended' timestamp per event_type so ended falls clear older started/ongoing boxes
  const endedAtByType = new Map();
  for (const ev of sorted) {
    const state = String(ev?.details?.event_state || ev?.event_state || 'started').toLowerCase();
    const t = new Date(ev.detected_at || ev.timestamp || 0).getTime();
    const etype = String(ev.event_type || '');
    if (state === 'ended' && !endedAtByType.has(etype)) {
      endedAtByType.set(etype, t);
    }
  }

  const detections = [];
  const seenKeys = new Set();

  for (const ev of sorted) {
    const t = new Date(ev.detected_at || ev.timestamp || 0).getTime();
    if (!Number.isFinite(t) || nowMs - t > maxAgeMs) continue;

    const state = String(ev?.details?.event_state || ev?.event_state || 'started').toLowerCase();
    if (state === 'ended') continue;

    const etype = String(ev.event_type || 'event');
    const endedAt = endedAtByType.get(etype);
    if (endedAt && t <= endedAt) continue;

    if (!isValidNormalizedBbox(ev)) continue;

    const dedupKey = `${etype}:${ev.track_ref ?? ev.id}`;
    if (seenKeys.has(dedupKey)) continue;
    seenKeys.add(dedupKey);

    const sev = String(ev?.details?.rule_evaluation?.highest_severity || ev?.severity || '').toLowerCase();
    const conf = ev.confidence != null ? `${Math.round(Number(ev.confidence) * 100)}%` : null;
    const stateTag = state === 'ongoing' ? 'ONGOING' : 'ACTIVE';

    detections.push({
      id: ev.id,
      bbox_x: ev.bbox_x,
      bbox_y: ev.bbox_y,
      bbox_w: ev.bbox_w,
      bbox_h: ev.bbox_h,
      event_state: state,
      label: `${etype.replace(/_/g, ' ')}${conf ? ` (${conf})` : ''} · ${stateTag}`,
      type: sev === 'high' || sev === 'critical' || etype === 'fall' ? 'danger' : 'warning',
    });
  }

  return detections;
}

const LIVE_OVERLAY_MAX_AGE_MS = 3_000;

/**
 * Convert real-time `live_detections` WS frames into instant green (compliant PPE),
 * red (PPE violation / fall), or neutral bounding boxes.
 * Falls back to persisted `safety_event` boxes when no fresh live frame is available.
 */
export function buildLiveOverlayDetections(
  liveFrame = null,
  fallbackEvents = [],
  nowMs = Date.now(),
  liveMaxAgeMs = LIVE_OVERLAY_MAX_AGE_MS
) {
  const hasFreshLive =
    liveFrame &&
    Number.isFinite(liveFrame.receivedAtMs) &&
    nowMs - liveFrame.receivedAtMs <= liveMaxAgeMs;

  if (!hasFreshLive) {
    return buildCameraDetections(fallbackEvents, nowMs);
  }

  const rawList = Array.isArray(liveFrame.detections) ? liveFrame.detections : [];
  const boxes = [];

  for (let i = 0; i < rawList.length; i += 1) {
    const item = rawList[i];
    if (!isValidNormalizedBbox(item)) continue;

    const status = String(item.status || 'neutral').toLowerCase();
    const kind = String(item.kind || 'object').toLowerCase();
    const conf = item.confidence != null ? `${Math.round(Number(item.confidence) * 100)}%` : null;
    const rawLabel = String(item.label || kind);

    let type = 'neutral';
    let label = rawLabel;
    if (status === 'fall') {
      type = 'danger fall-alert';
      label = `⚠ ${rawLabel}${conf ? ` ${conf}` : ''}`;
    } else if (status === 'violation') {
      type = 'danger';
      label = `✕ ${rawLabel}${conf ? ` ${conf}` : ''}`;
    } else if (status === 'ok') {
      type = 'success';
      label = `✓ ${rawLabel}${conf ? ` ${conf}` : ''}`;
    } else if (status === 'warning') {
      type = 'warning';
      label = `${rawLabel}${conf ? ` ${conf}` : ''}`;
    } else {
      type = 'neutral';
      label = `${rawLabel}${conf ? ` ${conf}` : ''}`;
    }

    boxes.push({
      id: item.id || `live-${i}`,
      bbox_x: Number(item.bbox_x),
      bbox_y: Number(item.bbox_y),
      bbox_w: Number(item.bbox_w),
      bbox_h: Number(item.bbox_h),
      kind,
      status,
      isSubBox: kind === 'ppe' && Boolean(item.attached),
      label,
      type,
    });
  }

  return boxes;
}
