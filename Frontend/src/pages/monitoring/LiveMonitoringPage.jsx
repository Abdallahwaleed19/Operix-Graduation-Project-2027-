import React, { useState, useMemo } from 'react';
import Navbar from '../../components/common/Navbar';
import CameraFeedCard from '../../components/common/CameraFeedCard';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator, IndustrialSectionHeader } from '../../components/common/IndustrialUI';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { Camera, RefreshCw, AlertCircle, Video } from 'lucide-react';

export default function LiveMonitoringPage() {
  const { cameras, sensors, events, isLoading, syncError, refreshData } = useData();
  const { hasPermission } = useAuth();
  const navigate = useNavigate();
  const [activeFilter, setActiveFilter] = useState('All');

  const filteredCameras = useMemo(() => {
    return (cameras || []).filter((cam) => {
      if (activeFilter === 'All') return true;
      if (activeFilter === 'Online') return cam.status === 'Online';
      if (activeFilter === 'CCTV') return cam.type === 'CCTV';
      if (activeFilter === 'Thermal') return cam.type === 'Thermal';
      return true;
    });
  }, [cameras, activeFilter]);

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

  return (
    <>
      <Navbar
        title="Live Monitoring"
        subtitle="Real-time status and detections from registered CCTV and thermal sources"
        rightActions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <div className="tab-pills">
              {['All', 'Online', 'CCTV', 'Thermal'].map((tab) => (
                <button
                  key={tab}
                  type="button"
                  className={`tab-pill-btn ${activeFilter === tab ? 'active' : ''}`}
                  onClick={() => setActiveFilter(tab)}
                >
                  {tab}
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
              <span>Sync</span>
            </button>
            {hasPermission('device.manage') && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => navigate('/settings/cameras')}
              >
                <span>Discovery &amp; Agents</span>
              </button>
            )}
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="monitoring"
          title="Surveillance Control Room"
          description="Monitor active CCTV & thermal WebRTC streams with real-time AI event bounding overlays."
          badge={
            <LiveStatusIndicator
              label={`${onlineCctv + onlineThermal} / ${cameras.length} Cameras Live`}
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

        {/* Camera Grid */}
        {filteredCameras.length === 0 ? (
          <div className="operix-card empty-state-box" style={{ padding: '3rem 1.5rem' }}>
            <Camera size={32} color="var(--text-light)" />
            <div style={{ fontWeight: 700, fontSize: '15px', color: 'var(--text-primary)' }}>
              {cameras.length === 0
                ? 'No cameras registered in this factory yet'
                : `No cameras match the "${activeFilter}" filter`}
            </div>
            <p style={{ fontSize: '13px', color: 'var(--text-muted)', maxWidth: '420px', textAlign: 'center' }}>
              {cameras.length === 0
                ? 'Register CCTV or thermal cameras in Settings to monitor live streams and AI vision detections.'
                : 'Try selecting "All" to view all registered sources.'}
            </p>
            {cameras.length === 0 && hasPermission('device.manage') && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => navigate('/settings/cameras/edit/new')}
              >
                Register Camera
              </button>
            )}
          </div>
        ) : (
          <div className="responsive-grid-3">
            {filteredCameras.map((cam) => {
              const camEvents = eventsByCamera.get(cam.id) || [];
              const latestEvent = camEvents[0];
              const detections = latestEvent
                ? [
                    {
                      label: `${String(latestEvent.event_type || 'event').replace(/_/g, ' ')} (${Math.round((latestEvent.confidence || 0.9) * 100)}%)`,
                      type: latestEvent.severity === 'high' || latestEvent.severity === 'critical' ? 'danger' : 'warning',
                      left: '22%',
                      top: '28%',
                      width: '120px',
                      height: '95px'
                    }
                  ]
                : [];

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
                  timestamp={`${cam.location || 'Factory Floor'} · ${cam.status}`}
                  detections={detections}
                />
              );
            })}
          </div>
        )}

        {/* Source Health Summary Card (100% real counts from DB) */}
        <div className="operix-card">
          <div className="card-header-flex" style={{ marginBottom: '1rem' }}>
            <h3 className="card-title">Source health</h3>
            <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
              Live inventory from database
            </span>
          </div>

          <div className="metrics-grid">
            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>CCTV cameras</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {onlineCctv} / {cctvList.length}
                </span>
                <span className={`status-pill ${cctvList.length > 0 && onlineCctv === cctvList.length ? 'online' : 'neutral'}`} style={{ padding: '2px 8px', fontSize: '11px' }}>
                  <span className="badge-dot" />
                  {cctvList.length === 0 ? 'None registered' : onlineCctv === cctvList.length ? 'All online' : `${cctvList.length - onlineCctv} inactive`}
                </span>
              </div>
            </div>

            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>Thermal cameras</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {onlineThermal} / {thermalList.length}
                </span>
                <span className={`status-pill ${thermalList.length > 0 && onlineThermal === thermalList.length ? 'online' : 'neutral'}`} style={{ padding: '2px 8px', fontSize: '11px' }}>
                  <span className="badge-dot" />
                  {thermalList.length === 0 ? 'None registered' : onlineThermal === thermalList.length ? 'All online' : `${thermalList.length - onlineThermal} inactive`}
                </span>
              </div>
            </div>

            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>Sensors</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {onlineSensors} / {sensors.length}
                </span>
                <span className={`status-pill ${sensors.length > 0 && onlineSensors === sensors.length ? 'online' : sensors.length > 0 ? 'warning' : 'neutral'}`} style={{ padding: '2px 8px', fontSize: '11px' }}>
                  <span className="badge-dot" />
                  {sensors.length === 0 ? 'None registered' : onlineSensors === sensors.length ? 'All online' : `${sensors.length - onlineSensors} inactive`}
                </span>
              </div>
            </div>

            <div>
              <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginBottom: '4px' }}>Recent CV events</div>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: '8px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)' }}>
                  {events.length}
                </span>
                <span className="status-pill neutral" style={{ padding: '2px 8px', fontSize: '11px' }}>
                  Ingested feed
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
