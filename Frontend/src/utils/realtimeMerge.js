/**
 * Deduplicating incremental mergers for WebSocket `safety_event` and `alert_created` messages.
 * Ensures reconnects or duplicate deliveries never create duplicate UI rows.
 */

export function normalizeWsSafetyEvent(msg) {
  const data = msg?.data;
  if (!data || !data.event_id) return null;
  const bbox = Array.isArray(data.bbox_normalized) && data.bbox_normalized.length >= 4
    ? data.bbox_normalized
    : null;

  const rawCameraId = data.camera_id ?? data.details?.camera_id ?? null;

  return {
    id: data.event_id,
    factory_id: msg.factory_id,
    event_type: data.event_type,
    camera_id: rawCameraId ? String(rawCameraId) : null,
    rule_id: data.rule_id || null,
    incident_id: data.incident_id || null,
    detected_at: data.timestamp || msg.sent_at || new Date().toISOString(),
    ingested_at: msg.sent_at || new Date().toISOString(),
    confidence: data.confidence ?? null,
    track_ref: data.track_id ?? null,
    bbox_x: bbox ? Number(bbox[0]) : null,
    bbox_y: bbox ? Number(bbox[1]) : null,
    bbox_w: bbox ? Number(bbox[2]) : null,
    bbox_h: bbox ? Number(bbox[3]) : null,
    details: {
      ...(data.details || {}),
      event_state: data.event_state || data.details?.event_state || 'started',
      module: data.module || data.details?.module,
      should_notify: data.should_notify,
    },
  };
}

export function mergeRealtimeEvent(prevEvents = [], msg, maxItems = 100) {
  const normalized = normalizeWsSafetyEvent(msg);
  if (!normalized) return prevEvents;
  const filtered = (prevEvents || []).filter((e) => e.id !== normalized.id);
  return [normalized, ...filtered].slice(0, maxItems);
}

export function mergeRealtimeAlert(prevAlerts = [], msg, maxItems = 100) {
  const data = msg?.data;
  if (!data || !data.alert_id) return prevAlerts;
  const existing = (prevAlerts || []).find((a) => a.id === data.alert_id) || {};
  const rawCameraId = data.camera_id ?? data.details?.camera_id ?? existing.camera_id ?? null;
  const record = {
    ...existing,
    id: data.alert_id,
    factory_id: msg.factory_id ?? existing.factory_id,
    incident_id: data.incident_id ?? existing.incident_id ?? null,
    camera_id: rawCameraId ? String(rawCameraId) : null,
    severity: data.severity || existing.severity || 'medium',
    message: data.message ?? existing.message ?? '',
    status: data.status || existing.status || 'pending',
    is_read: data.is_read !== undefined ? Boolean(data.is_read) : Boolean(existing.is_read ?? false),
    read_at: data.read_at !== undefined ? data.read_at : (existing.read_at ?? null),
    lifecycle_state: data.lifecycle_state || existing.lifecycle_state || 'open',
    acknowledged_at: data.acknowledged_at !== undefined ? data.acknowledged_at : (existing.acknowledged_at ?? null),
    resolved_at: data.resolved_at !== undefined ? data.resolved_at : (existing.resolved_at ?? null),
    resolution_note: data.resolution_note !== undefined ? data.resolution_note : (existing.resolution_note ?? null),
    deliveries_count: data.deliveries_queued ?? data.deliveries_count ?? existing.deliveries_count ?? 0,
    deliveries_queued: data.deliveries_queued ?? data.deliveries_count ?? existing.deliveries_queued ?? 0,
    created_at: existing.created_at || msg.sent_at || new Date().toISOString(),
  };
  const filtered = (prevAlerts || []).filter((a) => a.id !== record.id);
  return [record, ...filtered].slice(0, maxItems);
}
