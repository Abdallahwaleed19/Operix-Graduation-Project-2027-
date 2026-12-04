import apiClient from './apiClient.js';

export const discoveryService = {
  async listAgents() {
    const data = await apiClient.get('/api/v1/edge/agents');
    return data?.items || [];
  },

  async registerAgent({ name, hostname, version = '1.0.0', network_cidrs = null }) {
    return apiClient.post('/api/v1/edge/agents', {
      name,
      hostname: hostname || null,
      version,
      network_cidrs,
    });
  },

  async pairAgent({ pairing_code, name = null }) {
    return apiClient.post('/api/v1/edge/agents/pair', {
      pairing_code,
      name: name || null,
    });
  },

  async rotateAgentKey(agentId) {
    return apiClient.post(`/api/v1/edge/agents/${agentId}/rotate-key`);
  },

  async startDiscoverySession({ agent_id = null, target_cidrs = null } = {}) {
    return apiClient.post('/api/v1/edge/discovery/sessions', {
      agent_id: agent_id || null,
      target_cidrs: target_cidrs && target_cidrs.length > 0 ? target_cidrs : null,
    });
  },

  async listDiscoverySessions(limit = 10, offset = 0) {
    const data = await apiClient.get(`/api/v1/edge/discovery/sessions?limit=${limit}&offset=${offset}`);
    return data?.items || [];
  },

  async getDiscoverySession(sessionId) {
    return apiClient.get(`/api/v1/edge/discovery/sessions/${sessionId}`);
  },

  async confirmDiscoveredCamera(discoveredId, payload) {
    return apiClient.post(`/api/v1/edge/discovery/cameras/${discoveredId}/confirm`, payload);
  },

  async rejectDiscoveredCamera(discoveredId, reason = null) {
    return apiClient.post(`/api/v1/edge/discovery/cameras/${discoveredId}/reject`, { reason });
  },

  async deleteAgent(agentId) {
    return apiClient.delete(`/api/v1/edge/agents/${agentId}`);
  },

  async deleteDiscoverySession(sessionId) {
    return apiClient.delete(`/api/v1/edge/discovery/sessions/${sessionId}`);
  },
};

export default discoveryService;
