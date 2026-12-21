import apiClient, { isMockEnabled } from './apiClient.js';

/**
 * Alerts Service
 * Connects to FastAPI `/api/v1/alerts`
 */
export const alertService = {
  async getAlerts(filters = {}) {
    if (isMockEnabled('incidents')) {
      return { items: [], total: 0, unread_count: 0, limit: filters.limit || 50, offset: filters.offset || 0 };
    }

    const params = new URLSearchParams();
    if (filters.severity) params.set('severity', filters.severity);
    if (filters.status) params.set('status', filters.status);
    if (filters.lifecycle_state) params.set('lifecycle_state', filters.lifecycle_state);
    if (filters.is_read !== undefined && filters.is_read !== null && filters.is_read !== '') {
      params.set('is_read', String(filters.is_read));
    }
    if (filters.incident_id) params.set('incident_id', filters.incident_id);
    if (filters.camera_id) params.set('camera_id', filters.camera_id);
    if (filters.from_date) params.set('from_date', filters.from_date);
    if (filters.to_date) params.set('to_date', filters.to_date);
    if (filters.limit) params.set('limit', String(filters.limit));
    if (filters.offset !== undefined && filters.offset !== null) params.set('offset', String(filters.offset));

    const data = await apiClient.get(`/api/v1/alerts${params.toString() ? `?${params}` : ''}`);
    if (Array.isArray(data)) {
      return {
        items: data,
        total: data.length,
        unread_count: data.filter((a) => !a.is_read).length,
        limit: filters.limit || data.length,
        offset: filters.offset || 0,
      };
    }
    return {
      items: Array.isArray(data?.items) ? data.items : [],
      total: Number(data?.total ?? 0),
      unread_count: Number(data?.unread_count ?? 0),
      limit: Number(data?.limit ?? filters.limit ?? 50),
      offset: Number(data?.offset ?? filters.offset ?? 0),
    };
  },

  async getUnreadCount() {
    if (isMockEnabled('incidents')) return { unread_count: 0 };
    const data = await apiClient.get('/api/v1/alerts/unread-count');
    return { unread_count: Number(data?.unread_count ?? 0) };
  },

  async getAlertById(id) {
    if (isMockEnabled('incidents')) return null;
    return apiClient.get(`/api/v1/alerts/${id}`);
  },

  async markAlertRead(id) {
    if (isMockEnabled('incidents')) return { id, is_read: true };
    return apiClient.patch(`/api/v1/alerts/${id}/read`, {});
  },

  async markAllAlertsRead() {
    if (isMockEnabled('incidents')) return { marked_read: 0, unread_count: 0 };
    return apiClient.post('/api/v1/alerts/mark-all-read', {});
  },

  async acknowledgeAlert(id) {
    if (isMockEnabled('incidents')) return { id, lifecycle_state: 'acknowledged', is_read: true };
    return apiClient.patch(`/api/v1/alerts/${id}/acknowledge`, {});
  },

  async resolveAlert(id, resolutionNote = null) {
    if (isMockEnabled('incidents')) return { id, lifecycle_state: 'resolved', is_read: true, resolution_note: resolutionNote };
    return apiClient.patch(`/api/v1/alerts/${id}/resolve`, {
      resolution_note: resolutionNote || null,
    });
  },

  async dispatchAlert(id) {
    if (isMockEnabled('incidents')) return { processed: 0, sent: 0, failed: 0, abandoned: 0 };
    return apiClient.post(`/api/v1/alerts/${id}/dispatch`, {});
  }
};

export default alertService;
