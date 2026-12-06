import React, { useState } from 'react';
import Navbar from '../../components/common/Navbar';
import MetricCard from '../../components/common/MetricCard';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import WorkforceDeptChart from '../../components/charts/WorkforceDeptChart';
import IdleTimeChart from '../../components/charts/IdleTimeChart';
import { Calendar, RefreshCw, AlertCircle, Info, Shield, Users, Activity, CheckCircle2, Camera } from 'lucide-react';
import { useAnalytics } from '../../hooks';
import { useAuth } from '../../context/AuthContext';

const PERIOD_OPTIONS = [
  { label: 'Last 24 hours', hours: 24 },
  { label: 'Last 7 days', hours: 168 },
  { label: 'Last 30 days', hours: 720 }
];

export default function WorkforceAnalyticsPage() {
  const [periodHours, setPeriodHours] = useState(168);
  const { summary, loading, error, reload } = useAnalytics(periodHours);
  const { hasPermission } = useAuth();
  const canViewPerWorker = hasPermission('analytics.per_worker');

  const overview = summary?.overview || (summary ? {
    active_workers: summary.active_workers ?? 0,
    total_users: summary.total_workers ?? 0,
    inactive_workers: Math.max(0, (summary.total_workers ?? 0) - (summary.active_workers ?? 0))
  } : {});
  const attendance = summary?.attendance || {};
  const incidents = summary?.incidents || (summary?.incidents_count !== undefined ? {
    total_incidents: summary.incidents_count,
    resolved_incidents: summary.resolved_incidents ?? 0,
    open_incidents: Math.max(0, summary.incidents_count - (summary.resolved_incidents ?? 0)),
    resolution_rate_pct: summary.incidents_count > 0
      ? ((summary.resolved_incidents ?? 0) / summary.incidents_count) * 100
      : 0
  } : {});
  const productivity = summary?.productivity || {};
  const cameraCov = summary?.camera_coverage || (summary?.camera_coverage_pct !== undefined ? {
    overall_coverage_pct: summary.camera_coverage_pct,
    active_cameras: 0,
    total_cameras: 0
  } : {});

  const perCamera = Array.isArray(cameraCov.per_camera) ? cameraCov.per_camera : [];
  const perWorker = Array.isArray(productivity.per_worker) ? productivity.per_worker : [];

  return (
    <>
      <Navbar
        title="Workforce & Safety Analytics"
        subtitle="Aggregated operational telemetry, incident resolution, and camera uptime"
        rightActions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
              <Calendar size={14} color="var(--text-muted)" />
              <select
                className="form-control form-select"
                style={{ width: '150px', padding: '0.4rem 0.75rem', fontSize: '12.5px' }}
                value={periodHours}
                aria-label="Analytics observation window"
                onChange={(e) => setPeriodHours(Number(e.target.value))}
              >
                {PERIOD_OPTIONS.map((opt) => (
                  <option key={opt.hours} value={opt.hours}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={reload}
              disabled={loading}
            >
              <RefreshCw size={14} className={loading ? 'spin-anim' : ''} />
              <span>Refresh</span>
            </button>
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="analytics"
          title="Workforce & Safety Analytics"
          description="Real-time safety event distribution, incident handling throughput, and camera uptime across shifts."
          badge={
            <LiveStatusIndicator
              label={PERIOD_OPTIONS.find((p) => p.hours === periodHours)?.label || 'Analytics'}
              tone="neutral"
              pulse={false}
            />
          }
        />

        {error && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span style={{ flex: 1 }}>{error}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={reload}>
              Retry
            </button>
          </div>
        )}

        {/* Top 4 KPI Metrics */}
        {loading && !summary ? (
          <div className="metrics-grid">
            {[1, 2, 3, 4].map((n) => (
              <div key={n} className="metric-card skeleton-card" style={{ height: '108px' }} />
            ))}
          </div>
        ) : (
          <div className="metrics-grid">
            <MetricCard
              label="Active team members"
              value={overview.active_workers ?? 0}
              subValue={`of ${overview.total_users ?? 0} total`}
              delta={overview.inactive_workers ? `${overview.inactive_workers} inactive` : 'All members active'}
              deltaType="subtle"
              icon={Users}
              accent="blue"
            />
            <MetricCard
              label="Member activity rate"
              value={attendance.activity_rate_pct != null ? `${Number(attendance.activity_rate_pct).toFixed(1)}%` : '0%'}
              delta={`${attendance.members_with_activity ?? 0} of ${attendance.total_members ?? 0} handled incidents`}
              deltaType="subtle"
              icon={Activity}
              accent="cyan"
            />
            <MetricCard
              label="Incident resolution rate"
              value={incidents.resolution_rate_pct != null ? `${Number(incidents.resolution_rate_pct).toFixed(1)}%` : '0%'}
              delta={`${incidents.resolved_incidents ?? 0} of ${incidents.total_incidents ?? 0} resolved`}
              deltaType="up"
              icon={CheckCircle2}
              accent="green"
            />
            <MetricCard
              label="Camera coverage"
              value={cameraCov.overall_coverage_pct != null ? `${Number(cameraCov.overall_coverage_pct).toFixed(1)}%` : '0%'}
              delta={`${cameraCov.active_cameras ?? 0} of ${cameraCov.total_cameras ?? 0} active`}
              deltaType="up"
              icon={Camera}
              accent="orange"
            />
          </div>
        )}

        {/* 2 Column Real Analytics Charts */}
        <div className="grid-2col-equal">
          <div className="operix-card">
            <h3 className="card-title">Incidents by category</h3>
            <p className="card-subtitle">Breakdown across safety event types</p>
            <WorkforceDeptChart byType={incidents.by_type} totalIncidents={incidents.total_incidents ?? 0} />
          </div>

          <div className="operix-card">
            <h3 className="card-title">Incidents by severity</h3>
            <p className="card-subtitle">Severity distribution in the selected window</p>
            <IdleTimeChart bySeverity={incidents.by_severity} totalIncidents={incidents.total_incidents ?? 0} />
          </div>
        </div>

        {/* Camera Uptime Breakdown Table */}
        <div className="operix-table-card">
          <div style={{ padding: '1.25rem 1.5rem', borderBottom: '1px solid var(--border-color)' }}>
            <h3 className="card-title">Camera coverage & downtime</h3>
            <p className="card-subtitle">Observed availability per registered camera</p>
          </div>
          {perCamera.length === 0 ? (
            <div className="empty-state-box" style={{ padding: '2.5rem' }}>
              <span>No cameras registered for uptime tracking.</span>
            </div>
          ) : (
            <div className="table-responsive">
              <table className="operix-table">
                <thead>
                  <tr>
                    <th>Camera</th>
                    <th>Department</th>
                    <th>Status</th>
                    <th>Downtime (hrs)</th>
                    <th>Gaps</th>
                  </tr>
                </thead>
                <tbody>
                  {perCamera.map((c) => (
                    <tr key={c.camera_id}>
                      <td style={{ fontWeight: 700 }}>{c.camera_name}</td>
                      <td style={{ color: 'var(--text-secondary)' }}>{c.department_name || 'General'}</td>
                      <td>
                        <span className={`status-pill ${c.is_active ? 'online' : 'disabled'}`}>
                          <span className="badge-dot" />
                          {c.is_active ? 'Active' : 'Inactive'}
                        </span>
                      </td>
                      <td className="font-mono">{Number(c.total_downtime_hrs ?? 0).toFixed(2)}</td>
                      <td className="font-mono">{c.gap_count ?? 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Per-Worker Breakdown (Admin Only — hidden from Manager/Supervisor/Viewer) */}
        {canViewPerWorker && (
          <div className="operix-table-card">
            <div style={{ padding: '1.25rem 1.5rem', borderBottom: '1px solid var(--border-color)', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
              <div>
                <h3 className="card-title">Supervisor & staff incident handling</h3>
                <p className="card-subtitle">Authorized Factory Admin view · incident review & resolution counts</p>
              </div>
              <span className="status-pill neutral" style={{ fontSize: '11px' }}>
                <Shield size={12} /> Admin Authorized
              </span>
            </div>

            {perWorker.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '2.25rem' }}>
                <span>No incident handling records in this period.</span>
              </div>
            ) : (
              <div className="table-responsive">
                <table className="operix-table">
                  <thead>
                    <tr>
                      <th>Member</th>
                      <th>Role</th>
                      <th>Reviewed</th>
                      <th>Resolved</th>
                      <th>Total Handled</th>
                    </tr>
                  </thead>
                  <tbody>
                    {perWorker.map((w) => (
                      <tr key={w.user_id}>
                        <td style={{ fontWeight: 700 }}>{w.full_name}</td>
                        <td style={{ color: 'var(--text-secondary)' }}>{w.role}</td>
                        <td className="font-mono">{w.incidents_reviewed}</td>
                        <td className="font-mono">{w.incidents_resolved}</td>
                        <td className="font-mono" style={{ fontWeight: 700 }}>{w.total_handled}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* Honest Backend Data Quality Note */}
        {attendance.data_quality_note && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '12px', color: 'var(--text-muted)', padding: '0 4px' }}>
            <Info size={14} style={{ flexShrink: 0 }} />
            <span>{attendance.data_quality_note}</span>
          </div>
        )}
      </div>
    </>
  );
}
