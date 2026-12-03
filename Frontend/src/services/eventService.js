import apiClient, { isMockEnabled } from './apiClient.js';

/**
 * Safety Events Service
 * Connects to FastAPI `/api/v1/events`
 */
export const eventService = {
  async getEvents(filters = {}) {
    if (isMockEnabled('incidents')) {
      return [];
    }

    const params = new URLSearchParams();
    if (filters.camera_id) params.set('camera_id', filters.camera_id);
    if (filters.event_type) params.set('event_type', filters.event_type);
    if (filters.limit) params.set('limit', String(filters.limit));
    if (filters.offset) params.set('offset', String(filters.offset));

    const data = await apiClient.get(`/api/v1/events${params.toString() ? `?${params}` : ''}`);
    return Array.isArray(data) ? data : (data?.items || []);
  },

  async getEventById(id) {
    if (isMockEnabled('incidents')) return null;
    return apiClient.get(`/api/v1/events/${id}`);
  }
};

export default eventService;
