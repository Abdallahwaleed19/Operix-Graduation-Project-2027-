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
import { useLanguage } from '../../context/LanguageContext';

export default function WorkforceAnalyticsPage() {
  const [periodHours, setPeriodHours] = useState(168);
  const { summary, loading, error, reload } = useAnalytics(periodHours);
  const { hasPermission } = useAuth();
  const { t, tRole } = useLanguage();
  const canViewPerWorker = hasPermission('analytics.per_worker');

  const periodOptions = [
    { label: t('analytics.last24h'), hours: 24 },
    { label: t('analytics.last7d'), hours: 168 },
    { label: t('analytics.last30d'), hours: 720 }
  ];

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
        title={t('analytics.title')}
        subtitle={t('analytics.subtitle')}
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
                {periodOptions.map((opt) => (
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
              <span>{t('common.refresh')}</span>
            </button>
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="analytics"
          title={t('analytics.bannerTitle')}
          description={t('analytics.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={periodOptions.find((p) => p.hours === periodHours)?.label || t('analytics.title')}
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
              {t('common.retry')}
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
              label={t('analytics.activeMembers')}
              value={overview.active_workers ?? 0}
              subValue={t('dashboard.totalMembersSub', { n: overview.total_users ?? 0 })}
              delta={overview.inactive_workers ? t('analytics.inactiveMembers', { n: overview.inactive_workers }) : t('analytics.allMembersActive')}
              deltaType="subtle"
              icon={Users}
              accent="blue"
            />
            <MetricCard
              label={t('analytics.activityRate')}
              value={attendance.activity_rate_pct != null ? `${Number(attendance.activity_rate_pct).toFixed(1)}%` : '0%'}
              delta={t('analytics.handledIncidentsDesc', { handled: attendance.members_with_activity ?? 0, total: attendance.total_members ?? 0 })}
              deltaType="subtle"
              icon={Activity}
              accent="cyan"
            />
            <MetricCard
              label={t('analytics.resolutionRate')}
              value={incidents.resolution_rate_pct != null ? `${Number(incidents.resolution_rate_pct).toFixed(1)}%` : '0%'}
              delta={t('analytics.resolvedDesc', { resolved: incidents.resolved_incidents ?? 0, total: incidents.total_incidents ?? 0 })}
              deltaType="up"
              icon={CheckCircle2}
              accent="green"
            />
            <MetricCard
              label={t('analytics.cameraCoverage')}
              value={cameraCov.overall_coverage_pct != null ? `${Number(cameraCov.overall_coverage_pct).toFixed(1)}%` : '0%'}
              delta={t('analytics.activeCamsDesc', { active: cameraCov.active_cameras ?? 0, total: cameraCov.total_cameras ?? 0 })}
              deltaType="up"
              icon={Camera}
              accent="orange"
            />
          </div>
        )}

        {/* 2 Column Real Analytics Charts */}
        <div className="grid-2col-equal">
          <div className="operix-card">
            <h3 className="card-title">{t('analytics.byCategory')}</h3>
            <p className="card-subtitle">{t('analytics.byCategorySub')}</p>
            <WorkforceDeptChart byType={incidents.by_type} totalIncidents={incidents.total_incidents ?? 0} />
          </div>

          <div className="operix-card">
            <h3 className="card-title">{t('analytics.bySeverity')}</h3>
            <p className="card-subtitle">{t('analytics.bySeveritySub')}</p>
            <IdleTimeChart bySeverity={incidents.by_severity} totalIncidents={incidents.total_incidents ?? 0} />
          </div>
        </div>

        {/* Camera Uptime Breakdown Table */}
        <div className="operix-table-card">
          <div style={{ padding: '1.25rem 1.5rem', borderBottom: '1px solid var(--border-color)' }}>
            <h3 className="card-title">{t('analytics.cameraUptime')}</h3>
            <p className="card-subtitle">{t('analytics.cameraUptimeSub')}</p>
          </div>
          {perCamera.length === 0 ? (
            <div className="empty-state-box" style={{ padding: '2.5rem' }}>
              <span>{t('analytics.noCamsUptime')}</span>
            </div>
          ) : (
            <div className="table-responsive">
              <table className="operix-table">
                <thead>
                  <tr>
                    <th>{t('analytics.colCamera')}</th>
                    <th>{t('analytics.colDepartment')}</th>
                    <th>{t('analytics.colStatus')}</th>
                    <th>{t('analytics.colDowntime')}</th>
                    <th>{t('analytics.colGaps')}</th>
                  </tr>
                </thead>
                <tbody>
                  {perCamera.map((c) => (
                    <tr key={c.camera_id}>
                      <td style={{ fontWeight: 700 }}>{c.camera_name}</td>
                      <td style={{ color: 'var(--text-secondary)' }}>{c.department_name || t('common.general')}</td>
                      <td>
                        <span className={`status-pill ${c.is_active ? 'online' : 'disabled'}`}>
                          <span className="badge-dot" />
                          {c.is_active ? t('common.active') : t('common.inactive')}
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
                <h3 className="card-title">{t('analytics.staffHandling')}</h3>
                <p className="card-subtitle">{t('analytics.staffHandlingSub')}</p>
              </div>
              <span className="status-pill neutral" style={{ fontSize: '11px' }}>
                <Shield size={12} /> {t('analytics.adminAuthorized')}
              </span>
            </div>

            {perWorker.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '2.25rem' }}>
                <span>{t('analytics.noHandlingRecords')}</span>
              </div>
            ) : (
              <div className="table-responsive">
                <table className="operix-table">
                  <thead>
                    <tr>
                      <th>{t('analytics.colMember')}</th>
                      <th>{t('analytics.colRole')}</th>
                      <th>{t('analytics.colReviewed')}</th>
                      <th>{t('analytics.colResolved')}</th>
                      <th>{t('analytics.colTotalHandled')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {perWorker.map((w) => (
                      <tr key={w.user_id}>
                        <td style={{ fontWeight: 700 }}>{w.full_name}</td>
                        <td style={{ color: 'var(--text-secondary)' }}>{tRole(w.role)}</td>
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
