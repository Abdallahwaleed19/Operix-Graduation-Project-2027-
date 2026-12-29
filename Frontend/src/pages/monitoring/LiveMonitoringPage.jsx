import React, { useState, useMemo, useEffect, useRef } from 'react';
import Navbar from '../../components/common/Navbar';
import CameraFeedCard from '../../components/common/CameraFeedCard';
import WebRTCPlayer from '../../components/common/WebRTCPlayer';
import { buildLiveOverlayDetections, mapNormalizedBboxToViewport } from '../../utils/detectionGeometry';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { aiModelService } from '../../services';
import { Camera, RefreshCw, AlertCircle, Maximize2, Minimize2, X, ShieldCheck, ShieldAlert, Cpu } from 'lucide-react';

const _CINEMA_STATE_EN = {
  live: 'LIVE',
  connecting: 'CONNECTING',
  reconnecting: 'RECONNECTING',
  offline: 'OFFLINE',
  error: 'STREAM ERROR',
};

const _CINEMA_STATE_AR = {
  live: 'مباشر',
  connecting: 'جارٍ الاتصال',
  reconnecting: 'إعادة اتصال',
  offline: 'غير متصل',
  error: 'خطأ بالبث',
};

function ExpandedCameraModal({ camera, detections, onClose, t, tStatus, isArabic }) {
  const stageRef = useRef(null);
  const [streamState, setStreamState] = useState(camera?.status === 'Online' && camera?.is_active ? 'connecting' : 'offline');
  const [containerSize, setContainerSize] = useState(null);
  const [videoSize, setVideoSize] = useState(null);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [camModels, setCamModels] = useState([]);
  const [savingModels, setSavingModels] = useState(false);

  useEffect(() => {
    if (!camera?.id) return;
    aiModelService
      .getCameraAssignments(camera.id)
      .then((res) => setCamModels(res?.items || []))
      .catch(() => setCamModels([]));
  }, [camera?.id]);

  const handleToggleLiveModel = async (modelId) => {
    const next = camModels.map((m) => (m.model_id === modelId ? { ...m, assigned: !m.assigned } : m));
    setCamModels(next);
    setSavingModels(true);
    try {
      await aiModelService.saveCameraAssignments(
        camera.id,
        next.map((m) => ({ model_id: m.model_id, is_enabled: Boolean(m.assigned) }))
      );
    } catch {
      // Revert if user is viewer or request failed
      setCamModels(camModels);
    } finally {
      setSavingModels(false);
    }
  };

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && !document.fullscreenElement) {
        onClose();
      }
    };
    const onFsChange = () => {
      setIsFullscreen(Boolean(document.fullscreenElement));
    };
    document.addEventListener('keydown', onKeyDown);
    document.addEventListener('fullscreenchange', onFsChange);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('fullscreenchange', onFsChange);
    };
  }, [onClose]);

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return undefined;
    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setContainerSize({ width: rect.width, height: rect.height });
      }
    };
    updateSize();
    if (typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(updateSize);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  if (!camera) return null;

  const isLive = camera.status === 'Online';
  const isThermal = camera.type === 'Thermal';
  const labels = isArabic ? _CINEMA_STATE_AR : _CINEMA_STATE_EN;
  const badgeText = labels[streamState] || labels.connecting;
  const isBadgeActive = streamState === 'live';

  const violationCount = detections.filter((d) => !d.isSubBox && d.type === 'danger').length;
  const compliantCount = detections.filter((d) => !d.isSubBox && d.type === 'success').length;

  const toggleBrowserFullscreen = async () => {
    try {
      if (document.fullscreenElement) {
        await document.exitFullscreen();
      } else if (stageRef.current?.requestFullscreen) {
        await stageRef.current.requestFullscreen();
      }
    } catch {
      // Fullscreen API rejected or unavailable
    }
  };

  return (
    <div
      className="camera-cinema-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      role="dialog"
      aria-modal="true"
      aria-label={camera.name}
    >
      <div className="camera-cinema-modal">
        <div className="camera-cinema-header">
          <div className="camera-cinema-title-group">
            <span className={`camera-feed-lens-dot ${isBadgeActive ? 'live' : ''}`} />
            <div>
              <div className="camera-cinema-title">
                {camera.type || 'CCTV'} · {camera.name}
              </div>
              <div className="camera-cinema-sub">
                {camera.location || t('common.factoryFloor')} · {tStatus(camera.status)}
              </div>
            </div>
          </div>

          <div className="camera-cinema-actions">
            {violationCount > 0 && (
              <span className="camera-cinema-pill danger">
                <ShieldAlert size={13} />
                {isArabic ? `${violationCount} مخالفة` : `${violationCount} Violation`}
              </span>
            )}
            {compliantCount > 0 && (
              <span className="camera-cinema-pill success">
                <ShieldCheck size={13} />
                {isArabic ? `${compliantCount} ملتزم` : `${compliantCount} Compliant`}
              </span>
            )}
            <span className={`camera-live-badge ${isBadgeActive ? 'active' : ''}`}>
              <span
                className={`badge-dot ${isBadgeActive ? 'pulse' : ''}`}
                style={
                  !isBadgeActive
                    ? { backgroundColor: streamState === 'reconnecting' || streamState === 'connecting' ? '#F59E0B' : '#94A3B8' }
                    : undefined
                }
              />
              {badgeText}
            </span>

            <button
              type="button"
              className="camera-cinema-icon-btn"
              onClick={toggleBrowserFullscreen}
              title={isFullscreen ? (isArabic ? 'تصغير' : 'Exit Fullscreen') : (isArabic ? 'ملء الشاشة' : 'Fullscreen')}
              aria-label={isFullscreen ? 'Exit Fullscreen' : 'Fullscreen'}
            >
              {isFullscreen ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
            </button>

            <button
              type="button"
              className="camera-cinema-icon-btn close"
              onClick={onClose}
              title={isArabic ? 'إغلاق (Esc)' : 'Close (Esc)'}
              aria-label="Close expanded camera view"
            >
              <X size={17} />
            </button>
          </div>
        </div>

        <div
          ref={stageRef}
          className={`camera-cinema-stage ${isThermal ? 'thermal-viewport' : ''}`}
          onDoubleClick={toggleBrowserFullscreen}
        >
          <span className="camera-hud-corner tl" aria-hidden="true" />
          <span className="camera-hud-corner tr" aria-hidden="true" />
          <span className="camera-hud-corner bl" aria-hidden="true" />
          <span className="camera-hud-corner br" aria-hidden="true" />

          {!isThermal && (
            <WebRTCPlayer
              cameraId={camera.id}
              isActive={Boolean(camera.is_active && isLive)}
              onStateChange={setStreamState}
              onVideoDimensions={setVideoSize}
              objectFit="contain"
            />
          )}

          {!isThermal &&
            detections.map((d, i) => {
              const coords =
                d.bbox_x != null
                  ? mapNormalizedBboxToViewport(d, containerSize, videoSize, 'contain')
                  : d.left && d.top && d.width && d.height
                    ? { left: d.left, top: d.top, width: d.width, height: d.height }
                    : null;
              if (!coords) return null;
              const topNum = parseFloat(coords.top);
              const tagInside = Number.isFinite(topNum) && (String(coords.top).endsWith('px') ? topNum < 24 : topNum < 12);
              const tone = d.type || 'danger';
              return (
                <div
                  key={d.id || i}
                  className={`detection-box ${tone}${d.isSubBox ? ' sub-box' : ''}`}
                  style={{
                    left: coords.left,
                    top: coords.top,
                    width: coords.width,
                    height: coords.height,
                    zIndex: d.isSubBox ? 4 : 3
                  }}
                >
                  <span className={`detection-tag ${tone}${tagInside ? ' inside' : ''}${d.isSubBox ? ' sub-tag' : ''}`}>
                    {d.label}
                  </span>
                </div>
              );
            })}

          {streamState !== 'live' && !isThermal && (
            <div className="camera-cinema-placeholder">
              <Camera size={38} color="var(--text-light)" />
              <span>{badgeText}</span>
            </div>
          )}
        </div>

        <div className="camera-cinema-footer" style={{ flexWrap: 'wrap', gap: '10px' }}>
          <span>
            {isArabic
              ? 'اضغط مرتين على الفيديو لملء الشاشة بالكامل · Esc للإغلاق'
              : 'Double-click video for full screen · Press Esc to close'}
          </span>
          {camModels.length > 0 && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <Cpu size={13} color="var(--primary)" />
              {camModels.map((m) => (
                <label
                  key={m.model_id}
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '5px',
                    fontSize: '11.5px',
                    padding: '2px 8px',
                    borderRadius: '999px',
                    border: '1px solid var(--border-color)',
                    backgroundColor: m.assigned ? 'var(--bg-active-nav)' : 'transparent',
                    cursor: savingModels ? 'wait' : 'pointer'
                  }}
                >
                  <input
                    type="checkbox"
                    checked={Boolean(m.assigned)}
                    disabled={savingModels}
                    onChange={() => handleToggleLiveModel(m.model_id)}
                  />
                  <span>{m.name}</span>
                </label>
              ))}
            </div>
          )}
          {videoSize && (
            <span>
              {videoSize.width}×{videoSize.height} · WebRTC Live AI
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

export default function LiveMonitoringPage() {
  const { cameras, sensors, events, liveDetectionsByCamera, isLoading, syncError, refreshData } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus, isArabic } = useLanguage();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedCameraId = searchParams.get('camera');
  const [activeFilter, setActiveFilter] = useState('All');
  const [overlayNowMs, setOverlayNowMs] = useState(() => Date.now());
  const [expandedCameraId, setExpandedCameraId] = useState(null);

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

  const expandedCamera = useMemo(
    () => (expandedCameraId ? (cameras || []).find((c) => String(c.id) === String(expandedCameraId)) || null : null),
    [cameras, expandedCameraId]
  );

  const expandedDetections = useMemo(() => {
    if (!expandedCamera) return [];
    const camEvents = eventsByCamera.get(expandedCamera.id) || [];
    const liveFrame = liveDetectionsByCamera?.[String(expandedCamera.id)] || null;
    return buildLiveOverlayDetections(liveFrame, camEvents, Math.max(overlayNowMs, liveFrame?.receivedAtMs || 0));
  }, [expandedCamera, eventsByCamera, liveDetectionsByCamera, overlayNowMs]);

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
              const isExpandedNow = expandedCameraId && String(expandedCameraId) === String(cam.id);

              return (
                <CameraFeedCard
                  key={cam.id}
                  cameraUuid={cam.id}
                  isActive={Boolean(cam.is_active) && !isExpandedNow}
                  camId={cam.type || 'CCTV'}
                  title={cam.name}
                  isLive={cam.status === 'Online'}
                  isThermal={cam.type === 'Thermal'}
                  temperature="—"
                  minTemp="—"
                  maxTemp="—"
                  timestamp={`${cam.location || t('common.factoryFloor')} · ${tStatus(cam.status)}`}
                  detections={detections}
                  onCardClick={() => setExpandedCameraId(cam.id)}
                  actionIcon="expand"
                  actionHint={isArabic ? 'اضغط لتكبير الشاشة' : 'Click to Expand'}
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

      {/* Expanded Cinema Live Camera Viewer */}
      {expandedCamera && (
        <ExpandedCameraModal
          camera={expandedCamera}
          detections={expandedDetections}
          onClose={() => setExpandedCameraId(null)}
          t={t}
          tStatus={tStatus}
          isArabic={isArabic}
        />
      )}
    </>
  );
}
