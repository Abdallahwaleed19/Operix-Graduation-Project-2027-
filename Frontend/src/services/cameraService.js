import apiClient, { isMockEnabled } from './apiClient.js';
import { initialCameras } from '../data/mockData.js';

export function mapBackendCamera(c) {
  if (!c) return null;
  const isOnline = c.is_active && String(c.status || '').toLowerCase() !== 'unavailable';
  return {
    id: c.id,
    factory_id: c.factory_id,
    department_id: c.department_id,
    name: c.name,
    type: c.camera_type === 'thermal' ? 'Thermal' : 'CCTV',
    camera_type: c.camera_type,
    location: c.location_label || 'Factory Floor',
    location_label: c.location_label || '',
    department: c.department_id ? `Dept ${String(c.department_id).slice(0, 8)}` : 'General',
    zone: c.location_label || 'Monitored Zone',
    streamUrl: c.stream_url_ref,
    stream_url_ref: c.stream_url_ref,
    mac_address: c.mac_address || null,
    current_ip: c.current_ip || null,
    previous_ip: c.previous_ip || null,
    manufacturer: c.manufacturer || null,
    model: c.model || null,
    onvif_supported: Boolean(c.onvif_supported),
    last_seen_at: c.last_seen_at || null,
    status: c.is_active ? (isOnline ? 'Online' : 'Recovering') : 'Disabled',
    raw_status: c.status,
    status_since: c.status_since || c.updated_at || null,
    is_active: Boolean(c.is_active),
    activeDetections: Boolean(c.is_active),
    created_at: c.created_at,
    updated_at: c.updated_at
  };
}

function normalizeCameraPayload(payload) {
  const body = {};
  if (payload.name !== undefined) body.name = payload.name;
  if (payload.camera_type !== undefined) body.camera_type = String(payload.camera_type).toLowerCase();
  else if (payload.type !== undefined) body.camera_type = String(payload.type).toLowerCase() === 'thermal' ? 'thermal' : 'cctv';
  if (payload.location_label !== undefined) body.location_label = payload.location_label;
  else if (payload.location !== undefined) body.location_label = payload.location;
  if (payload.stream_url_ref !== undefined) body.stream_url_ref = payload.stream_url_ref;
  else if (payload.streamUrl !== undefined) body.stream_url_ref = payload.streamUrl;
  if (payload.department_id !== undefined && payload.department_id) body.department_id = payload.department_id;
  if (payload.is_active !== undefined) body.is_active = Boolean(payload.is_active);
  if (payload.mac_address !== undefined) body.mac_address = payload.mac_address;
  if (payload.current_ip !== undefined) body.current_ip = payload.current_ip;
  if (payload.manufacturer !== undefined) body.manufacturer = payload.manufacturer;
  if (payload.model !== undefined) body.model = payload.model;
  if (payload.onvif_supported !== undefined) body.onvif_supported = Boolean(payload.onvif_supported);
  return body;
}

/**
 * Camera Streams Service
 * Connects to FastAPI endpoint `/api/v1/devices/cameras`
 */
export const cameraService = {
  async getCameras(filters = {}) {
    if (isMockEnabled('cameras')) {
      let result = [...initialCameras];
      if (filters.zone && filters.zone !== 'All') {
        result = result.filter(c => c.zone === filters.zone);
      }
      if (filters.status && filters.status !== 'All') {
        result = result.filter(c => c.status.toLowerCase() === filters.status.toLowerCase());
      }
      return result;
    }

    const params = new URLSearchParams();
    if (filters.status && filters.status !== 'All') params.set('status', filters.status.toLowerCase());
    if (filters.is_active !== undefined) params.set('is_active', String(filters.is_active));
    if (filters.department_id) params.set('department_id', filters.department_id);
    if (filters.limit) params.set('limit', String(filters.limit));
    if (filters.offset) params.set('offset', String(filters.offset));

    const data = await apiClient.get(`/api/v1/devices/cameras${params.toString() ? `?${params}` : ''}`);
    const items = data?.items || (Array.isArray(data) ? data : []);
    return items.map(mapBackendCamera);
  },

  async getCameraById(id) {
    if (isMockEnabled('cameras')) {
      return initialCameras.find(c => c.id === id) || null;
    }
    const data = await apiClient.get(`/api/v1/devices/cameras/${id}`);
    return mapBackendCamera(data);
  },

  async toggleCamera(id) {
    if (isMockEnabled('cameras')) {
      const cam = initialCameras.find(c => c.id === id);
      if (cam) {
        const isOnline = cam.status === 'Online';
        cam.status = isOnline ? 'Disabled' : 'Online';
        cam.activeDetections = !isOnline;
      }
      return { success: true, id };
    }
    const data = await apiClient.post(`/api/v1/devices/cameras/${id}/toggle`);
    return mapBackendCamera(data);
  },

  async updateCamera(id, updatedFields) {
    if (isMockEnabled('cameras')) {
      const cam = initialCameras.find(c => c.id === id);
      if (cam) {
        Object.assign(cam, updatedFields);
      }
      return { success: true, ...cam };
    }
    const data = await apiClient.patch(`/api/v1/devices/cameras/${id}`, normalizeCameraPayload(updatedFields));
    return mapBackendCamera(data);
  },

  async addCamera(newCam) {
    if (isMockEnabled('cameras')) {
      initialCameras.push(newCam);
      return { success: true, ...newCam };
    }
    const payload = normalizeCameraPayload({
      camera_type: 'cctv',
      stream_url_ref: newCam.stream_url_ref || newCam.streamUrl || 'rtsp://placeholder.local/stream',
      is_active: true,
      ...newCam
    });
    const data = await apiClient.post('/api/v1/devices/cameras', payload);
    return mapBackendCamera(data);
  },

  async getStreamInfo(id) {
    return apiClient.get(`/api/v1/devices/cameras/${id}/stream-info`);
  },

  async testConnection(id) {
    return apiClient.post(`/api/v1/devices/cameras/${id}/test-connection`);
  }
};

export default cameraService;
