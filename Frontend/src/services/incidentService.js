import apiClient, { isMockEnabled } from './apiClient.js';
import { initialIncidents, initialShiftIncidents } from '../data/mockData.js';

function formatIncidentLabel(val) {
  if (!val) return 'Unknown';
  return String(val)
    .split('_')
    .map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
    .join(' ');
}

export function mapBackendIncident(inc) {
  if (!inc) return null;
  const stateLower = String(inc.state || '').toLowerCase();
  let status = 'Open';
  if (stateLower === 'resolved') status = 'Resolved';
  else if (stateLower === 'under_review') status = 'Under Review';

  const severity = inc.severity
    ? inc.severity.charAt(0).toUpperCase() + inc.severity.slice(1).toLowerCase()
    : 'Medium';

  const auditTrail = [];
  if (inc.opened_at) {
    auditTrail.push({
      time: new Date(inc.opened_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      text: 'Incident opened',
      detail: `${formatIncidentLabel(inc.incident_type)} (${severity})`
    });
  }
  if (inc.reviewed_at) {
    auditTrail.push({
      time: new Date(inc.reviewed_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      text: 'Acknowledged / Under review',
      detail: inc.reviewed_by ? `By ${String(inc.reviewed_by).slice(0, 8)}` : 'Safety team review'
    });
  }
  if (inc.resolved_at) {
    auditTrail.push({
      time: new Date(inc.resolved_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      text: 'Resolved',
      detail: inc.resolution_note || 'Marked as resolved'
    });
  }

  return {
    id: inc.id,
    factory_id: inc.factory_id,
    incident_type: inc.incident_type,
    type: formatIncidentLabel(inc.incident_type),
    severity,
    state: inc.state,
    status,
    opened_at: inc.opened_at,
    reviewed_at: inc.reviewed_at || null,
    resolved_at: inc.resolved_at || null,
    last_event_at: inc.last_event_at,
    time: inc.opened_at ? new Date(inc.opened_at).toLocaleString() : '—',
    zone: 'Monitored Zone',
    camera: 'Factory Vision',
    resolution_note: inc.resolution_note || '',
    reviewed_by: inc.reviewed_by,
    resolved_by: inc.resolved_by,
    updated_at: inc.updated_at,
    auditTrail
  };
}

/**
 * Incidents & Vision Evidence Service
 * Connects to FastAPI `/api/v1/incidents` and `/api/v1/evidence`
 */
export const incidentService = {
  /**
   * GET /api/v1/incidents
   * Fetch incidents list with optional state/severity/incident_type/pagination filters
   */
  async getIncidents(filters = {}) {
    if (isMockEnabled('incidents')) {
      let result = [...initialIncidents];
      if (filters.status && filters.status !== 'All') {
        result = result.filter(i => i.status.toLowerCase() === filters.status.toLowerCase());
      }
      if (filters.severity && filters.severity !== 'All') {
        result = result.filter(i => i.severity.toLowerCase() === filters.severity.toLowerCase());
      }
      return result;
    }

    const params = new URLSearchParams();
    if (filters.state) params.set('state', filters.state.toLowerCase());
    else if (filters.status && filters.status !== 'All') {
      const s = filters.status.toLowerCase();
      if (s === 'resolved') params.set('state', 'resolved');
      else if (s === 'under review') params.set('state', 'under_review');
    }
    if (filters.severity && filters.severity !== 'All') params.set('severity', filters.severity.toLowerCase());
    if (filters.incident_type) params.set('incident_type', filters.incident_type);
    if (filters.limit) params.set('limit', String(filters.limit));
    if (filters.offset) params.set('offset', String(filters.offset));

    const data = await apiClient.get(`/api/v1/incidents${params.toString() ? `?${params}` : ''}`);
    const items = data?.items || (Array.isArray(data) ? data : []);
    return items.map(mapBackendIncident);
  },

  /**
   * GET /api/v1/incidents/{incident_id}
   * Fetch single incident details
   */
  async getIncidentById(id) {
    if (isMockEnabled('incidents')) {
      return initialIncidents.find(i => i.id === id) || null;
    }
    const data = await apiClient.get(`/api/v1/incidents/${id}`);
    return mapBackendIncident(data);
  },

  /**
   * POST /api/v1/incidents
   * Create a new incident
   */
  async createIncident({ incident_type, severity = 'medium' }) {
    if (isMockEnabled('incidents')) {
      const created = {
        id: `INC-${Date.now()}`,
        type: formatIncidentLabel(incident_type),
        severity: formatIncidentLabel(severity),
        status: 'Open',
        time: new Date().toLocaleTimeString(),
        auditTrail: [{ time: 'Now', text: 'Incident created', detail: incident_type }]
      };
      initialIncidents.unshift(created);
      return created;
    }
    const data = await apiClient.post('/api/v1/incidents', {
      incident_type,
      severity: String(severity).toLowerCase()
    });
    return mapBackendIncident(data);
  },

  /**
   * PATCH /api/v1/incidents/{incident_id}
   * Update incident severity or resolution note
   */
  async updateIncident(id, { severity, resolution_note } = {}) {
    if (isMockEnabled('incidents')) {
      const inc = initialIncidents.find(i => i.id === id);
      if (inc) {
        if (severity) inc.severity = severity;
        if (resolution_note !== undefined) inc.resolution_note = resolution_note;
      }
      return inc;
    }
    const body = {};
    if (severity) body.severity = String(severity).toLowerCase();
    if (resolution_note !== undefined) body.resolution_note = resolution_note;
    const data = await apiClient.patch(`/api/v1/incidents/${id}`, body);
    return mapBackendIncident(data);
  },

  /**
   * PATCH /api/v1/incidents/{incident_id}/acknowledge
   * Acknowledge incident (transitions to under_review)
   */
  async acknowledgeIncident(id) {
    if (isMockEnabled('incidents')) {
      const inc = initialIncidents.find(i => i.id === id);
      if (inc) inc.status = 'Under Review';
      return { success: true, id };
    }
    const data = await apiClient.patch(`/api/v1/incidents/${id}/acknowledge`);
    return mapBackendIncident(data);
  },

  /**
   * PATCH /api/v1/incidents/{incident_id}/resolve
   * Mark incident as resolved
   */
  async resolveIncident(id, resolution_note = null) {
    if (isMockEnabled('incidents')) {
      const inc = initialIncidents.find(i => i.id === id);
      if (inc) {
        inc.status = 'Resolved';
        inc.auditTrail.push({
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          text: 'Resolved by user',
          detail: resolution_note || 'Marked as resolved in dashboard'
        });
      }
      return { success: true, id };
    }
    const body = resolution_note ? { resolution_note } : {};
    const data = await apiClient.patch(`/api/v1/incidents/${id}/resolve`, body);
    return mapBackendIncident(data);
  },

  /**
   * Fetch shift incident distribution (via /api/v1/analytics/incidents)
   */
  async getShiftIncidents() {
    if (isMockEnabled('incidents')) {
      return initialShiftIncidents;
    }
    return apiClient.get('/api/v1/analytics/incidents');
  },

  // -------------------------------------------------------------
  // Evidence API Endpoints (/api/v1/evidence)
  // -------------------------------------------------------------

  /**
   * POST /api/v1/evidence/upload
   * Upload incident snapshot image or video clip
   */
  async uploadEvidence({ eventId, kind = 'snapshot', fileBase64, contentType = 'image/jpeg', durationS = null }) {
    if (isMockEnabled('evidence')) {
      const evidenceRecord = {
        evidence_id: `ev-${Date.now()}`,
        event_id: eventId || '11111111-1111-1111-1111-111111111111',
        kind,
        content_type: contentType,
        sha256: 'a1b2c3d4e5f67890abcdef1234567890abcdef1234567890abcdef1234567890',
        size_bytes: fileBase64 ? Math.round(fileBase64.length * 0.75) : 102400,
        uploaded_at: new Date().toISOString()
      };
      return evidenceRecord;
    }

    return apiClient.post('/api/v1/evidence/upload', {
      event_id: eventId,
      kind,
      file_base64: fileBase64,
      content_type: contentType,
      duration_s: durationS
    });
  },

  /**
   * GET /api/v1/evidence
   * List evidence records for an event or factory
   */
  async listEvidence(params = {}) {
    if (isMockEnabled('evidence')) {
      return [
        {
          evidence_id: 'ev-001',
          event_id: 'INC-2041',
          kind: 'snapshot',
          content_type: 'image/jpeg',
          filename: 'press_line_helmet_violation.jpg',
          sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
          size_bytes: 245120,
          captured_at: new Date().toISOString()
        }
      ];
    }

    const q = new URLSearchParams();
    if (params.eventId) q.set('event_id', params.eventId);
    if (params.incidentId) q.set('incident_id', params.incidentId);
    if (params.kind) q.set('kind', params.kind);
    if (params.page) q.set('page', String(params.page));
    if (params.pageSize) q.set('page_size', String(params.pageSize));

    return apiClient.get(`/api/v1/evidence${q.toString() ? `?${q}` : ''}`);
  },

  /**
   * GET /api/v1/evidence/{evidence_id}
   */
  async getEvidenceMetadata(evidenceId) {
    if (isMockEnabled('evidence')) {
      return {
        evidence_id: evidenceId,
        sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
        status: 'verified'
      };
    }
    return apiClient.get(`/api/v1/evidence/${evidenceId}`);
  },

  /**
   * GET /api/v1/evidence/{evidence_id}/download
   * Downloads evidence snapshot or video clip with Bearer token
   */
  async downloadEvidence(evidenceId, filename = 'evidence_file.jpg') {
    if (isMockEnabled('evidence')) {
      alert(`[Mock Mode] Evidence file "${filename}" downloaded.`);
      return true;
    }
    return apiClient.downloadBlob(`/api/v1/evidence/${evidenceId}/download`, filename);
  },

  /**
   * POST /api/v1/evidence/{evidence_id}/verify-integrity
   * Recomputes SHA-256 on disk and compares with database checksum
   */
  async verifyEvidenceIntegrity(evidenceId) {
    if (isMockEnabled('evidence')) {
      return {
        evidence_id: evidenceId,
        integrity_status: 'valid',
        sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
        verified_at: new Date().toISOString(),
        message: 'SHA-256 checksum matches stored evidence record exactly.'
      };
    }
    return apiClient.post(`/api/v1/evidence/${evidenceId}/verify-integrity`);
  },

  async submitFeedback(incidentId, { verdict, notes = null, snapshotRef = null }) {
    return apiClient.post(`/api/v1/incidents/${incidentId}/feedback`, {
      verdict,
      notes,
      snapshot_ref: snapshotRef
    });
  },

  async getFeedback(incidentId) {
    return apiClient.get(`/api/v1/incidents/${incidentId}/feedback`);
  }
};

export default incidentService;
