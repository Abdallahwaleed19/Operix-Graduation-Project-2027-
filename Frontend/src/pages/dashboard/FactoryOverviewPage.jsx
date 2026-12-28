import React, { useEffect, useState } from 'react';
import Navbar from '../../components/common/Navbar';
import MetricCard from '../../components/common/MetricCard';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator, IndustrialSectionHeader, LoadingSkeleton, EmptyState } from '../../components/common/IndustrialUI';
import IncidentsShiftChart from '../../components/charts/IncidentsShiftChart';
import CameraFeedCard from '../../components/common/CameraFeedCard';
import Factory3DIcon from '../../components/common/Factory3DIcon';
import { useData } from '../../context/DataContext';
import { buildLiveOverlayDetections } from '../../utils/detectionGeometry';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Download, RefreshCw, AlertCircle, Camera, AlertTriangle, Users, Clock } from 'lucide-react';

export default function FactoryOverviewPage() {
  const { factory, metrics, incidents, cameras, sensors, events, liveDetectionsByCamera, isLoading, syncError, refreshData } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus, isArabic } = useLanguage();
  const navigate = useNavigate();
  const [overlayNowMs, setOverlayNowMs] = useState(() => Date.now());

  const hasActiveOverlays = Object.keys(liveDetectionsByCamera || {}).length > 0;
  useEffect(() => {
    if (!hasActiveOverlays) return undefined;
    const id = setInterval(() => setOverlayNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, [hasActiveOverlays]);

  const totalSources = (cameras?.length || 0) + (sensors?.length || 0);
  const onlineSources =
    (cameras?.filter(c => c.status === 'Online' || c.raw_status === 'available')?.length || 0) +
    (sensors?.filter(s => s.status === 'Online' || s.raw_status === 'available')?.length || 0);

  const recentIncidents = (incidents || []).slice(0, 5);
  const featuredCameras = (cameras || []).slice(0, 3);
  const showSkeleton = isLoading && incidents.length === 0 && cameras.length === 0;

  const plantName = factory.name || t('common.operixPlant');

  return (
    <>
      <Navbar
        title={t('dashboard.title')}
        subtitle={`${plantName} · ${factory.timezone || 'UTC'}`}
        rightActions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => refreshData()}
              disabled={isLoading}
              title={t('common.refresh')}
            >
              <RefreshCw size={14} className={isLoading ? 'spin-anim' : ''} />
              <span>{t('common.refresh')}</span>
            </button>

            {hasPermission('report.view') && (
              <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/reports')}>
                <Download size={14} />
                <span>{t('nav.reports')}</span>
              </button>
            )}
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="dashboard"
          title={t('dashboard.bannerTitle', { factory: plantName })}
          description={t('dashboard.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={
                totalSources > 0 && onlineSources > 0
                  ? t('dashboard.badgeOnline', { online: onlineSources, total: totalSources })
                  : t('dashboard.awaitingSources')
              }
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
              <span>{t('dashboard.openLiveFeeds')}</span>
            </button>
          }
        />

        {syncError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span style={{ flex: 1 }}>{syncError}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => refreshData()}>
              {t('common.retry')}
            </button>
          </div>
        )}

        {/* Top 4 KPI Metrics */}
        {showSkeleton ? (
          <LoadingSkeleton count={4} height="108px" />
        ) : (
          <div className="metrics-grid">
            <MetricCard
              label={t('dashboard.openIncidents')}
              value={metrics.activeIncidents}
              delta={metrics.activeIncidentsDelta}
              deltaType={metrics.activeIncidents > 0 ? 'danger' : 'subtle'}
              icon={AlertTriangle}
              accent={metrics.activeIncidents > 0 ? 'red' : 'green'}
            />
            <MetricCard
              label={t('dashboard.cameraCoverage')}
              value={metrics.ppeCompliance}
              delta={metrics.ppeComplianceDelta}
              deltaType="up"
              icon={Camera}
              accent="cyan"
            />
            <MetricCard
              label={t('dashboard.activeMembers')}
              value={metrics.workersOnFloor}
              subValue={t('dashboard.totalMembersSub', { n: metrics.workersScheduled })}
              delta=""
              icon={Users}
              accent="blue"
            />
            <MetricCard
              label={t('dashboard.avgResolution')}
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
                <h3 className="card-title">{isArabic ? 'الخط الزمني للحوادث' : 'Incidents timeline'}</h3>
                <span className="card-subtitle">{isArabic ? 'التوزيع عبر الحوادث المسجلة' : 'Distribution across recorded incidents'}</span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', color: 'var(--text-muted)' }}>
                <span className="badge-dot" style={{ backgroundColor: '#10B981' }} />
                <span>{t('nav.incidents')} ({incidents.length})</span>
              </div>
            </div>

            <IncidentsShiftChart incidents={incidents} />
          </div>

          {/* Latest Alerts / Incidents */}
          <div className="operix-card">
            <div className="card-header-flex">
              <h3 className="card-title">{t('dashboard.recentIncidents')}</h3>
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
                {t('common.viewAll')} <ArrowRight size={13} className="rtl-flip-icon" />
              </Link>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.9rem', marginTop: '0.25rem' }}>
              {recentIncidents.length === 0 ? (
                <div className="empty-state-box" style={{ padding: '2rem 1rem' }}>
                  <Factory3DIcon size={54} variant="safety" />
                  <span>{t('dashboard.noSafetyIncidents')}</span>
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
                            {inc.zone || inc.location || t('common.factoryFloor')} · {inc.time || inc.timestamp || ''}
                          </div>
                        </div>
                      </div>
                      <span className={`status-pill ${String(inc.status || '').toLowerCase().replace(/\s+/g, '-')}`} style={{ flexShrink: 0 }}>
                        {tStatus(inc.status)}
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
              {t('dashboard.cameraGrid')}
            </span>
            <Link to="/monitoring" style={{ fontSize: '12px', fontWeight: 600, color: 'var(--primary)' }}>
              {t('dashboard.openLiveFeeds')} ({cameras.length}) &rarr;
            </Link>
          </div>

          {featuredCameras.length === 0 ? (
            <div className="operix-card empty-state-box" style={{ padding: '2.25rem' }}>
              <Camera size={26} color="var(--text-light)" />
              <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                {t('dashboard.noCamerasConfigured')}
              </span>
              {hasPermission('device.manage') && (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => navigate('/settings/cameras')}
                >
                  {t('dashboard.manageCameras')}
                </button>
              )}
            </div>
          ) : (
            <div className="responsive-grid-3">
              {featuredCameras.map((cam) => {
                const camEvents = (events || []).filter((ev) => ev.camera_id === cam.id);
                const liveFrame = liveDetectionsByCamera?.[String(cam.id)] || null;
                return (
                  <CameraFeedCard
                    key={cam.id}
                    cameraUuid={cam.id}
                    isActive={Boolean(cam.is_active)}
                    camId={cam.type || 'CCTV'}
                    title={cam.name}
                    isLive={cam.status === 'Online'}
                    isThermal={cam.type === 'Thermal'}
                    timestamp={`${cam.location || t('common.factoryFloor')} · ${tStatus(cam.status)}`}
                    detections={buildLiveOverlayDetections(liveFrame, camEvents, Math.max(overlayNowMs, liveFrame?.receivedAtMs || 0))}
                    onCardClick={() => navigate('/monitoring')}
                    actionIcon="monitor"
                    actionHint={isArabic ? 'فتح البث المباشر' : 'Open Live Monitor'}
                  />
                );
              })}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
