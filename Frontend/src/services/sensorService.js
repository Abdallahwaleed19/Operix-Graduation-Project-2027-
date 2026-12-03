import apiClient, { isMockEnabled } from './apiClient.js';
import { initialSensors, initialThermalReadings } from '../data/mockData.js';

export function mapBackendSensor(s) {
  if (!s) return null;
  const isOnline = s.is_active && String(s.status || '').toLowerCase() !== 'unavailable';
  return {
    id: s.id,
    factory_id: s.factory_id,
    department_id: s.department_id,
    name: s.name,
    type: s.sensor_type || 'temperature',
    sensor_type: s.sensor_type,
    unit: s.unit || 'C',
    location: s.location_label || 'Factory Floor',
    location_label: s.location_label || '',
    department: s.department_id ? `Dept ${String(s.department_id).slice(0, 8)}` : 'General',
    sampling_interval_s: s.sampling_interval_s || 60,
    samplingSeconds: s.sampling_interval_s || 60,
    sampling: `every ${s.sampling_interval_s || 60} s`,
    status: s.is_active ? (isOnline ? 'Online' : 'Recovering') : 'Disabled',
    raw_status: s.status,
    status_since: s.status_since || s.updated_at || null,
    is_active: Boolean(s.is_active),
    active: Boolean(s.is_active),
    created_at: s.created_at,
    updated_at: s.updated_at
  };
}

function normalizeSensorPayload(payload) {
  const body = {};
  if (payload.name !== undefined) body.name = payload.name;
  if (payload.sensor_type !== undefined) body.sensor_type = String(payload.sensor_type).toLowerCase();
  else if (payload.type !== undefined) body.sensor_type = String(payload.type).toLowerCase();
  if (payload.unit !== undefined) body.unit = payload.unit;
  if (payload.location_label !== undefined) body.location_label = payload.location_label;
  else if (payload.location !== undefined) body.location_label = payload.location;
  if (payload.department_id !== undefined && payload.department_id) body.department_id = payload.department_id;
  if (payload.sampling_interval_s !== undefined) body.sampling_interval_s = parseInt(payload.sampling_interval_s, 10);
  else if (payload.samplingSeconds !== undefined) body.sampling_interval_s = parseInt(payload.samplingSeconds, 10);
  if (payload.is_active !== undefined) body.is_active = Boolean(payload.is_active);
  else if (payload.active !== undefined) body.is_active = Boolean(payload.active);
  return body;
}

/**
 * Environmental & Thermal Sensors Service
 * Connects to FastAPI endpoint `/api/v1/devices/sensors`
 */
export const sensorService = {
  async getSensors(filters = {}) {
    if (isMockEnabled('sensors')) {
      let result = [...initialSensors];
      if (filters.type && filters.type !== 'All') {
        result = result.filter(s => s.type.toLowerCase().includes(filters.type.toLowerCase()));
      }
      return result;
    }

    const params = new URLSearchParams();
    if (filters.status && filters.status !== 'All') params.set('status', filters.status.toLowerCase());
    if (filters.is_active !== undefined) params.set('is_active', String(filters.is_active));
    if (filters.department_id) params.set('department_id', filters.department_id);
    if (filters.limit) params.set('limit', String(filters.limit));
    if (filters.offset) params.set('offset', String(filters.offset));

    const data = await apiClient.get(`/api/v1/devices/sensors${params.toString() ? `?${params}` : ''}`);
    const items = data?.items || (Array.isArray(data) ? data : []);
    return items.map(mapBackendSensor);
  },

  async getSensorById(id) {
    if (isMockEnabled('sensors')) {
      return initialSensors.find(s => s.id === id) || null;
    }
    const data = await apiClient.get(`/api/v1/devices/sensors/${id}`);
    return mapBackendSensor(data);
  },

  async addSensor(newSensor) {
    if (isMockEnabled('sensors')) {
      const created = { id: `SEN-${Date.now()}`, ...newSensor };
      initialSensors.push(created);
      return created;
    }
    const payload = normalizeSensorPayload({
      sensor_type: 'temperature',
      unit: 'C',
      sampling_interval_s: 60,
      is_active: true,
      ...newSensor
    });
    const data = await apiClient.post('/api/v1/devices/sensors', payload);
    return mapBackendSensor(data);
  },

  async toggleSensor(id) {
    if (isMockEnabled('sensors')) {
      const sensor = initialSensors.find(s => s.id === id);
      if (sensor) {
        const isOnline = sensor.status === 'Online';
        sensor.status = isOnline ? 'Disabled' : 'Online';
        sensor.active = !isOnline;
      }
      return { success: true, id };
    }
    const data = await apiClient.post(`/api/v1/devices/sensors/${id}/toggle`);
    return mapBackendSensor(data);
  },

  async updateSensor(id, updatedFields) {
    if (isMockEnabled('sensors')) {
      const sensor = initialSensors.find(s => s.id === id);
      if (sensor) {
        Object.assign(sensor, updatedFields);
      }
      return { success: true, ...sensor };
    }
    const data = await apiClient.patch(`/api/v1/devices/sensors/${id}`, normalizeSensorPayload(updatedFields));
    return mapBackendSensor(data);
  },

  /**
   * GET /api/v1/devices/sensors/{sensor_id}/readings
   */
  async getSensorReadings(sensorId, { limit = 50, offset = 0 } = {}) {
    if (isMockEnabled('sensors')) {
      return initialThermalReadings;
    }
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    const data = await apiClient.get(`/api/v1/devices/sensors/${sensorId}/readings?${params}`);
    return data?.items || (Array.isArray(data) ? data : []);
  },

  async getThermalReadings() {
    if (isMockEnabled('sensors')) {
      return initialThermalReadings;
    }
    const sensors = await this.getSensors({ limit: 10 });
    if (!sensors || sensors.length === 0) {
      return [];
    }
    return this.getSensorReadings(sensors[0].id, { limit: 30 });
  }
};

export default sensorService;
