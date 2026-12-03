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

/**
 * Factory Plant Configuration & Notification Targets Service
 * Connects to FastAPI `/api/v1/factories/current`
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
      return [...initialNotificationTargets];
    }
    // Notification target CRUD endpoints are not part of Phase 5 /factories/current
    return [];
  },

  async toggleNotificationTarget(id) {
    if (isMockEnabled('factory')) {
      const target = initialNotificationTargets.find(t => t.id === id);
      if (target) {
        target.enabled = !target.enabled;
      }
      return { success: true, id };
    }
    return { success: false, message: 'Notification target persistence endpoint pending backend support' };
  },

  async addNotificationTarget(targetPayload) {
    if (isMockEnabled('factory')) {
      const newTarget = {
        id: `notif-${Date.now()}`,
        ...targetPayload
      };
      initialNotificationTargets.push(newTarget);
      return { success: true, ...newTarget };
    }
    return { success: false, message: 'Notification target persistence endpoint pending backend support' };
  },

  async removeNotificationTarget(id) {
    if (isMockEnabled('factory')) {
      const idx = initialNotificationTargets.findIndex(t => t.id === id);
      if (idx !== -1) initialNotificationTargets.splice(idx, 1);
      return { success: true, id };
    }
    return { success: false, message: 'Notification target persistence endpoint pending backend support' };
  }
};

export default factoryService;
