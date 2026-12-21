import apiClient from './apiClient.js';

export const ZONE_CANVAS_WIDTH = 600;
export const ZONE_CANVAS_HEIGHT = 400;

/**
 * Convert SVG canvas pixel points (600x400) to normalized [0.0, 1.0] backend polygon vertices.
 */
export function canvasPointsToNormalized(points, width = ZONE_CANVAS_WIDTH, height = ZONE_CANVAS_HEIGHT) {
  if (!Array.isArray(points)) return [];
  return points.map((pt) => {
    const rawX = Array.isArray(pt) ? Number(pt[0]) : Number(pt?.x ?? 0);
    const rawY = Array.isArray(pt) ? Number(pt[1]) : Number(pt?.y ?? 0);
    const nx = Math.max(0, Math.min(1, rawX / width));
    const ny = Math.max(0, Math.min(1, rawY / height));
    return {
      x: Number(nx.toFixed(5)),
      y: Number(ny.toFixed(5)),
    };
  });
}

/**
 * Convert normalized [0.0, 1.0] backend polygon vertices back to SVG canvas pixel points (600x400).
 */
export function normalizedToCanvasPoints(polygon, width = ZONE_CANVAS_WIDTH, height = ZONE_CANVAS_HEIGHT) {
  if (!Array.isArray(polygon)) return [];
  return polygon.map((pt) => {
    const rawX = Array.isArray(pt) ? Number(pt[0]) : Number(pt?.x ?? 0);
    const rawY = Array.isArray(pt) ? Number(pt[1]) : Number(pt?.y ?? 0);
    return {
      x: Math.round(Math.max(0, Math.min(1, rawX)) * width * 10) / 10,
      y: Math.round(Math.max(0, Math.min(1, rawY)) * height * 10) / 10,
    };
  });
}

export function mapBackendZone(z) {
  if (!z) return null;
  return {
    id: z.id,
    factory_id: z.factory_id,
    camera_id: z.camera_id,
    camera_name: z.camera_name || null,
    department_id: z.department_id || null,
    name: z.name || 'Unnamed Zone',
    zone_type: z.zone_type || 'restricted',
    polygon: Array.isArray(z.polygon) ? z.polygon : [],
    version: z.version ?? 1,
    is_active: z.is_active !== undefined ? Boolean(z.is_active) : true,
    created_at: z.created_at || null,
    updated_at: z.updated_at || null,
  };
}

/**
 * Persistent Monitoring Zones Service (`/api/v1/zones`).
 */
export const zoneService = {
  async getZones(filters = {}) {
    const query = new URLSearchParams();
    if (filters.camera_id) query.set('camera_id', filters.camera_id);
    if (filters.zone_type) query.set('zone_type', filters.zone_type);
    if (filters.is_active !== undefined) query.set('is_active', String(filters.is_active));
    if (filters.limit) query.set('limit', String(filters.limit));
    if (filters.offset) query.set('offset', String(filters.offset));

    const qs = query.toString();
    const res = await apiClient.get(`/zones${qs ? `?${qs}` : ''}`);
    const items = res?.items || (Array.isArray(res) ? res : []);
    return items.map(mapBackendZone);
  },

  async getZoneById(zoneId) {
    const res = await apiClient.get(`/zones/${zoneId}`);
    return mapBackendZone(res);
  },

  async createZone(payload) {
    const body = {
      name: String(payload.name || '').trim(),
      camera_id: payload.camera_id,
      zone_type: payload.zone_type || 'restricted',
      polygon: payload.polygon,
      is_active: payload.is_active !== undefined ? Boolean(payload.is_active) : true,
    };
    if (payload.department_id) body.department_id = payload.department_id;
    const res = await apiClient.post('/zones', body);
    return mapBackendZone(res);
  },

  async updateZone(zoneId, payload) {
    const body = {};
    if (payload.name !== undefined) body.name = String(payload.name).trim();
    if (payload.camera_id !== undefined) body.camera_id = payload.camera_id;
    if (payload.department_id !== undefined) body.department_id = payload.department_id;
    if (payload.clear_department !== undefined) body.clear_department = Boolean(payload.clear_department);
    if (payload.zone_type !== undefined) body.zone_type = payload.zone_type;
    if (payload.polygon !== undefined) body.polygon = payload.polygon;
    if (payload.is_active !== undefined) body.is_active = Boolean(payload.is_active);
    const res = await apiClient.patch(`/zones/${zoneId}`, body);
    return mapBackendZone(res);
  },

  async deleteZone(zoneId) {
    return apiClient.delete(`/zones/${zoneId}`);
  },
};

export default zoneService;
