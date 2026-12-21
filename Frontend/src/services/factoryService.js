import apiClient, { isMockEnabled } from './apiClient.js';
import { initialFactory, initialNotificationTargets } from '../data/mockData.js';

export function mapBackendFactory(f) {
  if (!f) return null;
  return {
    id: f.id,
    name: f.name,
    slug: f.slug,
    shift: f.shift || 'Day Shift',
    location: f.slug || 'Factory Plant',
    status: f.status,
    timezone: f.timezone || 'UTC',
    evidenceRetentionDays: f.evidence_retention_days || 90,
    evidence_retention_days: f.evidence_retention_days || 90,
    retentionDays: f.evidence_retention_days || 90,
    created_at: f.created_at,
    updated_at: f.updated_at,
    departments: []
  };
}

export function mapNotificationTarget(t) {
  if (!t) return null;
  const enabled = Boolean(t.is_enabled ?? t.enabled ?? true);
  return {
    id: t.id,
    factory_id: t.factory_id,
    label: t.label || '',
    channel: t.channel || 'dashboard',
    address: t.address || '',
    min_severity: t.min_severity || 'high',
    is_enabled: enabled,
    enabled,
    created_at: t.created_at || null,
  };
}

/**
 * Factory Plant Configuration & Notification Targets Service
 * Connects to FastAPI `/api/v1/factories/current` and `/api/v1/factories/current/notification-targets`
 */
export const factoryService = {
  async getFactorySettings() {
    if (isMockEnabled('factory')) {
      return { ...initialFactory };
    }
    const data = await apiClient.get('/api/v1/factories/current');
    return mapBackendFactory(data);
  },

  async updateFactorySettings(settings) {
    if (isMockEnabled('factory')) {
      Object.assign(initialFactory, settings);
      return { success: true, ...initialFactory };
    }
    const body = {};
    if (settings.name !== undefined) body.name = settings.name;
    if (settings.timezone !== undefined) body.timezone = settings.timezone;
    const retention = settings.evidence_retention_days ?? settings.evidenceRetentionDays ?? settings.retentionDays;
    if (retention !== undefined) body.evidence_retention_days = parseInt(retention, 10);

    const data = await apiClient.patch('/api/v1/factories/current', body);
    return mapBackendFactory(data);
  },

  async getNotificationTargets() {
    if (isMockEnabled('factory')) {
      return [...initialNotificationTargets].map(mapNotificationTarget);
    }
    const data = await apiClient.get('/api/v1/factories/current/notification-targets');
    const list = Array.isArray(data) ? data : (data?.items || []);
    return list.map(mapNotificationTarget);
  },

  async updateNotificationTarget(id, updates) {
    if (isMockEnabled('factory')) {
      const target = initialNotificationTargets.find(t => t.id === id);
      if (target) {
        Object.assign(target, updates);
        if (updates.is_enabled !== undefined) target.enabled = updates.is_enabled;
      }
      return { success: true, ...(target ? mapNotificationTarget(target) : { id }) };
    }
    const body = {};
    if (updates.label !== undefined) body.label = updates.label;
    if (updates.channel !== undefined) body.channel = updates.channel;
    if (updates.address !== undefined) body.address = updates.address;
    if (updates.min_severity !== undefined) body.min_severity = updates.min_severity;
    if (updates.is_enabled !== undefined) body.is_enabled = Boolean(updates.is_enabled);
    else if (updates.enabled !== undefined) body.is_enabled = Boolean(updates.enabled);

    const data = await apiClient.patch(`/api/v1/factories/current/notification-targets/${id}`, body);
    return { success: true, ...mapNotificationTarget(data) };
  },

  async toggleNotificationTarget(id, currentEnabled = undefined) {
    if (isMockEnabled('factory')) {
      const target = initialNotificationTargets.find(t => t.id === id);
      if (target) {
        target.enabled = !target.enabled;
        target.is_enabled = target.enabled;
      }
      return { success: true, ...(target ? mapNotificationTarget(target) : { id }) };
    }
    const nextEnabled = currentEnabled === undefined ? false : !Boolean(currentEnabled);
    return this.updateNotificationTarget(id, { is_enabled: nextEnabled });
  },

  async addNotificationTarget(targetPayload) {
    if (isMockEnabled('factory')) {
      const newTarget = mapNotificationTarget({
        id: `notif-${Date.now()}`,
        is_enabled: true,
        ...targetPayload
      });
      initialNotificationTargets.push(newTarget);
      return { success: true, ...newTarget };
    }
    const body = {
      label: String(targetPayload.label || '').trim(),
      channel: String(targetPayload.channel || 'dashboard').toLowerCase(),
      address: String(targetPayload.address || '').trim(),
      min_severity: String(targetPayload.min_severity || 'high').toLowerCase(),
      is_enabled: targetPayload.is_enabled !== undefined ? Boolean(targetPayload.is_enabled) : true,
    };
    const data = await apiClient.post('/api/v1/factories/current/notification-targets', body);
    return { success: true, ...mapNotificationTarget(data) };
  },

  async removeNotificationTarget(id) {
    if (isMockEnabled('factory')) {
      const idx = initialNotificationTargets.findIndex(t => t.id === id);
      if (idx !== -1) initialNotificationTargets.splice(idx, 1);
      return { success: true, id };
    }
    const data = await apiClient.delete(`/api/v1/factories/current/notification-targets/${id}`);
    return { success: true, id: data?.id || id };
  }
};

export default factoryService;
