import React, { useState, useMemo, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import CameraFeedCard from '../../components/common/CameraFeedCard';
import { buildLiveOverlayDetections } from '../../utils/detectionGeometry';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator, IndustrialSectionHeader } from '../../components/common/IndustrialUI';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Camera, RefreshCw, AlertCircle, Video } from 'lucide-react';

export default function LiveMonitoringPage() {
  const { cameras, sensors, events, liveDetectionsByCamera, isLoading, syncError, refreshData } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus } = useLanguage();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedCameraId = searchParams.get('camera');
  const [activeFilter, setActiveFilter] = useState('All');
  const [overlayNowMs, setOverlayNowMs] = useState(() => Date.now());

  const hasActiveOverlays = Object.keys(liveDetectionsByCamera || {}).length > 0;
  useEffect(() => {
    if (!hasActiveOverlays) return undefined;
    const id = setInterval(() => setOverlayNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, [hasActiveOverlays]);

  const filteredCameras = useMemo(() => {
    return (cameras || []).filter((cam) => {
      if (requestedCameraId && String(cam.id) !== String(requestedCameraId)) return false;
      if (activeFilter === 'All') return true;
      if (activeFilter === 'Online') return cam.status === 'Online';
      if (activeFilter === 'CCTV') return cam.type === 'CCTV';
      if (activeFilter === 'Thermal') return cam.type === 'Thermal';
      return true;
    });
  }, [cameras, activeFilter, requestedCameraId]);

  const cctvList = (cameras || []).filter((c) => c.type !== 'Thermal');
  const thermalList = (cameras || []).filter((c) => c.type === 'Thermal');
  const onlineCctv = cctvList.filter((c) => c.status === 'Online').length;
  const onlineThermal = thermalList.filter((c) => c.status === 'Online').length;
  const onlineSensors = (sensors || []).filter((s) => s.status === 'Online').length;

  const eventsByCamera = useMemo(() => {
    const map = new Map();
    for (const ev of events || []) {
      if (!ev.camera_id) continue;
      if (!map.has(ev.camera_id)) map.set(ev.camera_id, []);
      map.get(ev.camera_id).push(ev);
    }
    return map;
  }, [events]);

  const filterTabs = [
    { key: 'All', label: t('monitoring.filterAll') },
    { key: 'Online', label: t('monitoring.filterOnline') },
    { key: 'CCTV', label: t('monitoring.filterCctv') },
    { key: 'Thermal', label: t('monitoring.filterThermal') }
  ];

  return (
    <>
      <Navbar
        title={t('monitoring.title')}
        subtitle={t('monitoring.subtitle')}
        rightActions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <div className="tab-pills">
              {filterTabs.map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  className={`tab-pill-btn ${activeFilter === tab.key ? 'active' : ''}`}
                  onClick={() => setActiveFilter(tab.key)}
                >
                  {tab.label}
                </button>
              ))}
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => refreshData()}
              disabled={isLoading}
            >
              <RefreshCw size={14} className={isLoading ? 'spin-anim' : ''} />
              <span>{t('common.sync')}</span>
            </button>
            {hasPermission('device.manage') && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => navigate('/settings/cameras')}
              >
                <span>{t('monitoring.discoveryAgents')}</span>
              </button>
            )}
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="monitoring"
          title={t('monitoring.bannerTitle')}
          description={t('monitoring.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={t('monitoring.camerasLiveBadge', { online: onlineCctv + onlineThermal, total: cameras.length })}
              tone={onlineCctv + onlineThermal > 0 ? 'online' : 'neutral'}
              pulse={onlineCctv + onlineThermal > 0}
            />
          }
        />

        {syncError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{syncError}</span>
          </div>
        )}

        {requestedCameraId && (
          <div className="inline-feedback-banner" style={{ marginBottom: '1rem', justifyContent: 'space-between' }}>
            <span>Filtering live feeds for camera {String(requestedCameraId).slice(0, 8)}…</span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                const next = new URLSearchParams(searchParams);
                next.delete('camera');
                setSearchParams(next);
              }}
            >
              Show All Cameras
            </button>
          </div>
        )}

        {/* Camera Grid */}
        {filteredCameras.length === 0 ? (
          <div className="operix-card empty-state-box" style={{ padding: '3rem 1.5rem' }}>
            <Camera size={32} color="var(--text-light)" />
            <div style={{ fontWeight: 700, fontSize: '15px', color: 'var(--text-primary)' }}>
              {cameras.length === 0
                ? t('monitoring.noCamerasYet')
                : t('monitoring.noCamerasFilter', { filter: activeFilter })}
            </div>
            <p style={{ fontSize: '13px', color: 'var(--text-muted)', maxWidth: '420px', textAlign: 'center' }}>
              {cameras.length === 0
                ? t('monitoring.noCamerasHint')
                : t('monitoring.tryAllHint')}
            </p>
            {cameras.length === 0 && hasPermission('device.manage') && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => navigate('/settings/cameras/edit/new')}
              >
                {t('monitoring.registerCamera')}
              </button>
            )}
          </div>
        ) : (
          <div className="responsive-grid-3">
            {filteredCameras.map((cam) => {
              const camEvents = eventsByCamera.get(cam.id) || [];
              const liveFrame = liveDetectionsByCamera?.[String(cam.id)] || null;
              const detections = buildLiveOverlayDetections(liveFrame, camEvents, Math.max(overlayNowMs, liveFrame?.receivedAtMs || 0));

              return (
                <CameraFeedCard
                  key={cam.id}
                  cameraUuid={cam.id}
                  isActive={Boolean(cam.is_active)}
                  camId={cam.type || 'CCTV'}
                  title={cam.name}
                  isLive={cam.status === 'Online'}
                  isThermal={cam.type === 'Thermal'}
                  temperature="—"
                  minTemp="—"
                  maxTemp="—"
                  timestamp={`${cam.location || t('common.factoryFloor')} · ${tStatus(cam.status)}`}
                  detections={detections}
                />
              );
            })}
          </div>
        )}

        {/* Source Health Summary Card (100% real counts from DB) */}
        <div className="operix-card">
          <div className="card-header-flex" style={{ marginBottom: '1rem' }}>
            <h3 className="card-title">{t('monitoring.sourceHealth')}</h3>
            <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
              {t('monitoring.liveInventory')}
            </span>
          </div>

          <div className="metrics-grid">
            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>{t('monitoring.cctvCameras')}</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {onlineCctv} / {cctvList.length}
                </span>
                <span className={`status-pill ${cctvList.length > 0 && onlineCctv === cctvList.length ? 'online' : 'neutral'}`} style={{ padding: '2px 8px', fontSize: '11px' }}>
                  <span className="badge-dot" />
                  {cctvList.length === 0 ? t('monitoring.noneRegistered') : onlineCctv === cctvList.length ? t('monitoring.allOnline') : t('monitoring.inactiveCount', { n: cctvList.length - onlineCctv })}
                </span>
              </div>
            </div>

            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>{t('monitoring.thermalCameras')}</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {onlineThermal} / {thermalList.length}
                </span>
                <span className={`status-pill ${thermalList.length > 0 && onlineThermal === thermalList.length ? 'online' : 'neutral'}`} style={{ padding: '2px 8px', fontSize: '11px' }}>
                  <span className="badge-dot" />
                  {thermalList.length === 0 ? t('monitoring.noneRegistered') : onlineThermal === thermalList.length ? t('monitoring.allOnline') : t('monitoring.inactiveCount', { n: thermalList.length - onlineThermal })}
                </span>
              </div>
            </div>

            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>{t('monitoring.sensorsLabel')}</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {onlineSensors} / {sensors.length}
                </span>
                <span className={`status-pill ${sensors.length > 0 && onlineSensors === sensors.length ? 'online' : sensors.length > 0 ? 'warning' : 'neutral'}`} style={{ padding: '2px 8px', fontSize: '11px' }}>
                  <span className="badge-dot" />
                  {sensors.length === 0 ? t('monitoring.noneRegistered') : onlineSensors === sensors.length ? t('monitoring.allOnline') : t('monitoring.inactiveCount', { n: sensors.length - onlineSensors })}
                </span>
              </div>
            </div>

            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>{t('monitoring.recentCvEvents')}</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {events.length}
                </span>
                <span className="status-pill neutral" style={{ padding: '2px 8px', fontSize: '11px' }}>
                  {t('monitoring.ingestedFeed')}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
