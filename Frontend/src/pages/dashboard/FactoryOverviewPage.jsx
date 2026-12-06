import React from 'react';
import Navbar from '../../components/common/Navbar';
import MetricCard from '../../components/common/MetricCard';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator, IndustrialSectionHeader, LoadingSkeleton, EmptyState } from '../../components/common/IndustrialUI';
import IncidentsShiftChart from '../../components/charts/IncidentsShiftChart';
import CameraFeedCard from '../../components/common/CameraFeedCard';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Download, RefreshCw, AlertCircle, Camera, AlertTriangle, Users, Clock } from 'lucide-react';

export default function FactoryOverviewPage() {
  const { factory, metrics, incidents, cameras, sensors, isLoading, syncError, refreshData } = useData();
  const { hasPermission } = useAuth();
  const navigate = useNavigate();

  const totalSources = (cameras?.length || 0) + (sensors?.length || 0);
  const onlineSources =
    (cameras?.filter(c => c.status === 'Online' || c.raw_status === 'available')?.length || 0) +
    (sensors?.filter(s => s.status === 'Online' || s.raw_status === 'available')?.length || 0);

  const recentIncidents = (incidents || []).slice(0, 5);
  const featuredCameras = (cameras || []).slice(0, 3);
  const showSkeleton = isLoading && incidents.length === 0 && cameras.length === 0;

  return (
    <>
      <Navbar
        title="Factory Overview"
        subtitle={`${factory.name || 'Operix Plant'} · ${factory.timezone || 'UTC'}`}
        rightActions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <span className="header-pill-info">
              <span
                className="badge-dot"
                style={{ backgroundColor: totalSources > 0 && onlineSources > 0 ? '#10B981' : '#94A3B8' }}
              />
              {totalSources > 0 ? `${onlineSources} of ${totalSources} sources online` : '0 sources configured'}
            </span>

            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => refreshData()}
              disabled={isLoading}
              title="Refresh dashboard telemetry"
            >
              <RefreshCw size={14} className={isLoading ? 'spin-anim' : ''} />
              <span>Refresh</span>
            </button>

            {hasPermission('report.view') && (
              <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/reports')}>
                <Download size={14} />
                <span>Reports</span>
              </button>
            )}
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="dashboard"
          title={`${factory.name || 'Operix Plant'} · Command Overview`}
          description="Real-time AI vision safety telemetry, incident response velocity, and live camera stream coverage."
          badge={
            <LiveStatusIndicator
              label={totalSources > 0 && onlineSources > 0 ? `${onlineSources}/${totalSources} Sources Online` : 'Awaiting Sources'}
              tone={totalSources > 0 && onlineSources > 0 ? 'online' : 'neutral'}
              pulse={onlineSources > 0}
            />
          }
          actions={
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => navigate('/monitoring')}
            >
              <Camera size={14} />
              <span>Open Live Feeds</span>
            </button>
          }
        />

        {syncError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span style={{ flex: 1 }}>{syncError}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => refreshData()}>
              Retry
            </button>
          </div>
        )}

        {/* Top 4 KPI Metrics */}
        {showSkeleton ? (
          <LoadingSkeleton count={4} height="108px" />
        ) : (
          <div className="metrics-grid">
            <MetricCard
              label="Open incidents"
              value={metrics.activeIncidents}
              delta={metrics.activeIncidentsDelta}
              deltaType={metrics.activeIncidents > 0 ? 'danger' : 'subtle'}
              icon={AlertTriangle}
              accent={metrics.activeIncidents > 0 ? 'red' : 'green'}
            />
            <MetricCard
              label="Camera coverage"
              value={metrics.ppeCompliance}
              delta={metrics.ppeComplianceDelta}
              deltaType="up"
              icon={Camera}
              accent="cyan"
            />
            <MetricCard
              label="Active team members"
              value={metrics.workersOnFloor}
              subValue={`of ${metrics.workersScheduled} total`}
              delta=""
              icon={Users}
              accent="blue"
            />
            <MetricCard
              label="Avg. resolution time"
              value={metrics.avgResponse}
              delta={metrics.avgResponseDelta}
              deltaType="subtle"
              icon={Clock}
              accent="orange"
            />
          </div>
        )}

        {/* Trends & Latest Incidents */}
        <div className="grid-2col-dashboard">
          {/* Incidents trend chart */}
          <div className="operix-card">
            <div className="card-header-flex">
              <div>
                <h3 className="card-title">Incidents timeline</h3>
                <span className="card-subtitle">Distribution across recorded incidents</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: 'var(--text-muted)' }}>
                <span className="badge-dot" style={{ backgroundColor: '#22D3EE' }} />
                <span>Incidents ({incidents.length})</span>
              </div>
            </div>

            <IncidentsShiftChart incidents={incidents} />
          </div>

          {/* Latest Alerts / Incidents */}
          <div className="operix-card">
            <div className="card-header-flex">
              <h3 className="card-title">Latest incidents</h3>
              <Link
                to="/incidents"
                style={{
                  fontSize: '12px',
                  fontWeight: 600,
                  color: 'var(--primary)',
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '4px'
                }}
              >
                View all <ArrowRight size={13} />
              </Link>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem', marginTop: '0.25rem' }}>
              {recentIncidents.length === 0 ? (
                <div className="empty-state-box" style={{ padding: '2rem 1rem' }}>
                  <span>No incidents recorded in database yet.</span>
                </div>
              ) : (
                recentIncidents.map((inc) => {
                  const sev = String(inc.severity || '').toLowerCase();
                  const color = sev === 'critical' || sev === 'high' ? '#EF4444' : sev === 'medium' ? '#F59E0B' : '#10B981';
                  return (
                    <div
                      key={inc.id}
                      onClick={() => navigate('/incidents')}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '12px',
                        padding: '8px 10px',
                        borderRadius: '8px',
                        cursor: 'pointer',
                        transition: 'background-color 0.15s ease'
                      }}
                      className="hover-row-subtle"
                    >
                      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '10px', minWidth: 0 }}>
                        <span className="badge-dot" style={{ backgroundColor: color, marginTop: '6px', flexShrink: 0 }} />
                        <div style={{ minWidth: 0 }}>
                          <div style={{ fontWeight: 700, fontSize: '13.5px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {inc.type || inc.event || inc.incident_type}
                          </div>
                          <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                            {inc.zone || inc.location || 'Factory Floor'} · {inc.time || inc.timestamp || ''}
                          </div>
                        </div>
                      </div>
                      <span className={`status-pill ${String(inc.status || '').toLowerCase().replace(/\s+/g, '-')}`} style={{ flexShrink: 0 }}>
                        {inc.status}
                      </span>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>

        {/* Live Operations Section */}
        <div>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '1rem', flexWrap: 'wrap', gap: '8px' }}>
            <span style={{ fontSize: '11px', fontWeight: 800, letterSpacing: '0.08em', color: 'var(--text-muted)', textTransform: 'uppercase' }}>
              Configured Camera Sources
            </span>
            <Link to="/monitoring" style={{ fontSize: '12px', fontWeight: 600, color: 'var(--primary)' }}>
              Open Live Monitoring ({cameras.length}) &rarr;
            </Link>
          </div>

          {featuredCameras.length === 0 ? (
            <div className="operix-card empty-state-box" style={{ padding: '2.25rem' }}>
              <Camera size={26} color="var(--text-light)" />
              <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                No cameras configured in database yet.
              </span>
              {hasPermission('device.manage') && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => navigate('/settings/cameras')}
                >
                  Configure Cameras
                </button>
              )}
            </div>
          ) : (
            <div className="responsive-grid-3">
              {featuredCameras.map((cam) => (
                <CameraFeedCard
                  key={cam.id}
                  cameraUuid={cam.id}
                  isActive={Boolean(cam.is_active)}
                  camId={cam.type || 'CCTV'}
                  title={cam.name}
                  isLive={cam.status === 'Online'}
                  isThermal={cam.type === 'Thermal'}
                  timestamp={`${cam.location || 'Factory Floor'} · ${cam.status}`}
                  detections={[]}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
