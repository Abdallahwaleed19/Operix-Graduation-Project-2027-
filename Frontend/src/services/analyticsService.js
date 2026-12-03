import apiClient, { isMockEnabled } from './apiClient.js';
import {
  initialMetrics,
  initialWorkforceMetrics,
  initialWorkforceDepartments,
  initialIdleTimeZones,
  initialTrackedWorkers
} from '../data/mockData.js';

/**
 * Workforce Analytics & Platform Metrics Service
 * Connects directly to FastAPI endpoints under `/api/v1/analytics`
 */
export const analyticsService = {
  /**
   * GET /api/v1/analytics/overview
   * Returns worker totals and role distribution
   */
  async getOverview() {
    if (isMockEnabled('analytics')) {
      return {
        total_workers: 24,
        active_workers: 22,
        inactive_workers: 2,
        role_breakdown: { operator: 18, safety_supervisor: 4, factory_manager: 2 }
      };
    }
    return apiClient.get('/api/v1/analytics/overview');
  },

  /**
   * GET /api/v1/analytics/summary?period_hours=720
   * Consolidated dashboard summary payload
   */
  async getSummary(options = {}) {
    const periodHours = options.periodHours || options.period_hours || 720;
    if (isMockEnabled('analytics')) {
      return {
        period_hours: periodHours,
        total_workers: 24,
        active_workers: 22,
        incidents_count: 5,
        resolved_incidents: 4,
        camera_coverage_pct: 98.2,
        average_resolution_minutes: 14.5
      };
    }
    const q = new URLSearchParams({ period_hours: String(periodHours) });
    if (options.startDate || options.start_date) q.set('start_date', options.startDate || options.start_date);
    if (options.endDate || options.end_date) q.set('end_date', options.endDate || options.end_date);
    return apiClient.get(`/api/v1/analytics/summary?${q}`);
  },

  /**
   * GET /api/v1/analytics/attendance
   * Attendance and worker activity metrics
   */
  async getAttendance(options = {}) {
    if (isMockEnabled('analytics')) {
      return initialWorkforceDepartments;
    }
    const q = new URLSearchParams();
    if (options.startDate || options.start_date) q.set('start_date', options.startDate || options.start_date);
    if (options.endDate || options.end_date) q.set('end_date', options.endDate || options.end_date);
    return apiClient.get(`/api/v1/analytics/attendance${q.toString() ? `?${q}` : ''}`);
  },

  /**
   * GET /api/v1/analytics/incidents
   * Incident counts, resolution rates, severity/state distributions
   */
  async getIncidents(options = {}) {
    if (isMockEnabled('analytics')) {
      return initialWorkforceMetrics;
    }
    const q = new URLSearchParams();
    if (options.startDate || options.start_date) q.set('start_date', options.startDate || options.start_date);
    if (options.endDate || options.end_date) q.set('end_date', options.endDate || options.end_date);
    return apiClient.get(`/api/v1/analytics/incidents${q.toString() ? `?${q}` : ''}`);
  },

  /**
   * GET /api/v1/analytics/productivity
   * Worker resolution and productivity stats
   */
  async getProductivity(options = {}) {
    if (isMockEnabled('analytics')) {
      return initialIdleTimeZones;
    }
    const q = new URLSearchParams();
    if (options.lowThreshold !== undefined) q.set('low_threshold', String(options.lowThreshold));
    if (options.highThreshold !== undefined) q.set('high_threshold', String(options.highThreshold));
    return apiClient.get(`/api/v1/analytics/productivity${q.toString() ? `?${q}` : ''}`);
  },

  /**
   * GET /api/v1/analytics/camera-coverage?period_hours=720
   * Camera coverage and uptime metrics
   */
  async getCameraCoverage(periodHours = 720) {
    if (isMockEnabled('analytics')) {
      return { uptime_percentage: 98.5, active_cameras: 12, total_cameras: 12 };
    }
    return apiClient.get(`/api/v1/analytics/camera-coverage?period_hours=${periodHours}`);
  },

  // -------------------------------------------------------------
  // UI Helper Wrappers for existing dashboard components
  // -------------------------------------------------------------

  async getOverviewMetrics() {
    if (isMockEnabled('analytics')) return initialMetrics;
    const emptyMetrics = {
      activeIncidents: 0,
      activeIncidentsDelta: '',
      ppeCompliance: '0%',
      ppeComplianceDelta: '',
      resolutionRate: '0%',
      workersOnFloor: 0,
      workersScheduled: 0,
      avgResponse: '—',
      avgResponseDelta: '',
      workforce: { totalWorkers: 0, activeWorkers: 0, safetyCompliance: 0 },
      rawSummary: null
    };
    const summary = await this.getSummary();
    if (!summary) return emptyMetrics;

    // Backend WorkforceSummary returns nested { overview, attendance, incidents, productivity, camera_coverage }
    const inc = summary.incidents || {};
    const ov = summary.overview || {};
    const camCov = summary.camera_coverage || {};

    const activeInc =
      inc.open_incidents !== undefined
        ? inc.open_incidents
        : Math.max(0, (summary.incidents_count ?? 0) - (summary.resolved_incidents ?? 0));

    const totalInc = inc.total_incidents ?? summary.incidents_count ?? 0;
    const resolvedInc = inc.resolved_incidents ?? summary.resolved_incidents ?? 0;
    const covPct = camCov.overall_coverage_pct ?? summary.camera_coverage_pct;
    const resPct = inc.resolution_rate_pct;

    const activeWorkers = ov.active_workers ?? summary.active_workers ?? 0;
    const totalWorkers = ov.total_users ?? summary.total_workers ?? 0;

    let avgResponseStr = '—';
    if (inc.avg_time_to_resolve_hrs != null) {
      const hrs = Number(inc.avg_time_to_resolve_hrs);
      avgResponseStr = hrs < 1 ? `${Math.round(hrs * 60)}m` : `${hrs.toFixed(1)}h`;
    } else if (summary.average_resolution_minutes != null) {
      avgResponseStr = `${summary.average_resolution_minutes}m`;
    }

    return {
      activeIncidents: Math.max(0, activeInc),
      activeIncidentsDelta: totalInc > 0 ? `${resolvedInc} of ${totalInc} resolved` : 'No incidents yet',
      ppeCompliance: covPct != null ? `${Number(covPct).toFixed(1)}%` : '0%',
      ppeComplianceDelta:
        camCov.total_cameras != null
          ? `${camCov.active_cameras ?? 0}/${camCov.total_cameras} cameras active`
          : '',
      resolutionRate: resPct != null ? `${Number(resPct).toFixed(1)}%` : '0%',
      workersOnFloor: activeWorkers,
      workersScheduled: totalWorkers,
      avgResponse: avgResponseStr,
      avgResponseDelta:
        inc.avg_time_to_review_hrs != null
          ? `Avg review ${inc.avg_time_to_review_hrs < 1 ? `${Math.round(inc.avg_time_to_review_hrs * 60)}m` : `${Number(inc.avg_time_to_review_hrs).toFixed(1)}h`}`
          : '',
      workforce: {
        totalWorkers,
        activeWorkers,
        safetyCompliance: covPct ?? 0
      },
      rawSummary: summary
    };
  },

  async getWorkforceMetrics(timeRange = 'week') {
    if (isMockEnabled('analytics')) return initialWorkforceMetrics;
    return this.getSummary();
  },

  async getWorkforceDepartments() {
    if (isMockEnabled('analytics')) return initialWorkforceDepartments;
    return this.getAttendance();
  },

  async getIdleTimeZones() {
    if (isMockEnabled('analytics')) return initialIdleTimeZones;
    return this.getProductivity();
  },

  async getTrackedWorkers(timeRange = 'Last 4 hours') {
    if (isMockEnabled('analytics')) return initialTrackedWorkers;
    return [];
  }
};

export default analyticsService;
