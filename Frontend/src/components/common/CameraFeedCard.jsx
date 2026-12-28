import React, { useEffect, useRef, useState } from 'react';
import { Maximize2, ArrowUpRight } from 'lucide-react';
import WebRTCPlayer from './WebRTCPlayer';
import { useLanguage } from '../../context/LanguageContext';
import { mapNormalizedBboxToViewport } from '../../utils/detectionGeometry';

const _STATE_LABEL_EN = {
  live: 'LIVE',
  connecting: 'CONNECTING',
  reconnecting: 'RECONNECTING',
  offline: 'OFFLINE',
  error: 'STREAM ERROR',
};

const _STATE_LABEL_AR = {
  live: 'مباشر',
  connecting: 'جارٍ الاتصال',
  reconnecting: 'إعادة اتصال',
  offline: 'غير متصل',
  error: 'خطأ بالبث',
};

export default function CameraFeedCard({
  cameraUuid = null,
  isActive = true,
  camId = 'CAM',
  title = 'Camera Source',
  isLive = true,
  timestamp = 'Standby',
  isThermal = false,
  temperature = '—',
  minTemp = '—',
  maxTemp = '—',
  detections = [],
  height = 180,
  objectFit = 'cover',
  onCardClick = null,
  actionIcon = null, // 'monitor' | 'expand' | null
  actionHint = '',
}) {
  const { isArabic } = useLanguage();
  const [streamState, setStreamState] = useState(isActive && isLive ? 'connecting' : 'offline');
  const [containerSize, setContainerSize] = useState(null);
  const [videoSize, setVideoSize] = useState(null);
  const viewportRef = useRef(null);

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return;
    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        setContainerSize({ width: rect.width, height: rect.height });
      }
    };
    updateSize();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(updateSize);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const labels = isArabic ? _STATE_LABEL_AR : _STATE_LABEL_EN;
  const badgeText = cameraUuid
    ? (labels[streamState] || labels.connecting)
    : (isLive ? (isArabic ? 'متصل' : 'ONLINE') : (isArabic ? 'غير متصل' : 'OFFLINE'));
  const isBadgeActive = streamState === 'live' || (!cameraUuid && isLive);
  const isInteractive = typeof onCardClick === 'function';

  const handleKeyDown = (e) => {
    if (!isInteractive) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onCardClick();
    }
  };

  return (
    <div
      className={`camera-feed-card ${isInteractive ? 'clickable' : ''}`}
      onClick={isInteractive ? onCardClick : undefined}
      onKeyDown={isInteractive ? handleKeyDown : undefined}
      role={isInteractive ? 'button' : undefined}
      tabIndex={isInteractive ? 0 : undefined}
      aria-label={isInteractive ? `${title} — ${actionHint || (isArabic ? 'فتح العرض' : 'Open view')}` : undefined}
      title={isInteractive ? (actionHint || title) : undefined}
    >
      <div className="camera-feed-header">
        <span className="camera-feed-title">
          <span className={`camera-feed-lens-dot ${isBadgeActive ? 'live' : ''}`} />
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {camId} · {title}
          </span>
        </span>
        <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
          {isBadgeActive ? (
            <span className="camera-live-badge active">
              <span className="badge-dot pulse" />
              {badgeText}
            </span>
          ) : (
            <span className="camera-live-badge">
              <span
                className="badge-dot"
                style={{
                  backgroundColor: streamState === 'reconnecting' || streamState === 'connecting' ? '#F59E0B' : '#94A3B8'
                }}
              />
              {badgeText}
            </span>
          )}
          {isInteractive && (
            <span className="camera-header-action-icon" aria-hidden="true">
              {actionIcon === 'expand' ? <Maximize2 size={13} /> : <ArrowUpRight size={14} />}
            </span>
          )}
        </div>
      </div>

      <div
        ref={viewportRef}
        className={`camera-feed-viewport ${isThermal ? 'thermal-viewport' : ''}`}
        style={{ height: `${height}px`, opacity: isLive ? 1 : 0.68 }}
      >
        <span className="camera-hud-corner tl" aria-hidden="true" />
        <span className="camera-hud-corner tr" aria-hidden="true" />
        <span className="camera-hud-corner bl" aria-hidden="true" />
        <span className="camera-hud-corner br" aria-hidden="true" />
        {isLive && <div className="camera-hud-scan" aria-hidden="true" />}
        {cameraUuid && !isThermal && (
          <WebRTCPlayer
            cameraId={cameraUuid}
            isActive={Boolean(isActive && isLive)}
            onStateChange={setStreamState}
            onVideoDimensions={setVideoSize}
            objectFit={objectFit}
          />
        )}
        {!isThermal ? (
          <>
            <div className="camera-floor-grid" />
            <div className="camera-silhouettes">
              <div className="machine-block" />
              <div className="machine-block" />
              <div className="machine-block" />
            </div>

            <svg className="camera-truss" viewBox="0 0 400 200" preserveAspectRatio="none">
              <line x1="0" y1="180" x2="200" y2="40" />
              <line x1="400" y1="180" x2="200" y2="40" />
              <line x1="0" y1="40" x2="400" y2="40" />
            </svg>

            {detections.map((d, i) => {
              const coords =
                d.bbox_x != null
                  ? mapNormalizedBboxToViewport(d, containerSize, videoSize, objectFit)
                  : d.left && d.top && d.width && d.height
                    ? { left: d.left, top: d.top, width: d.width, height: d.height }
                    : null;
              if (!coords) return null;
              const topNum = parseFloat(coords.top);
              const tagInside = Number.isFinite(topNum) && (String(coords.top).endsWith('px') ? topNum < 22 : topNum < 12);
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
                    zIndex: d.isSubBox ? 3 : 2
                  }}
                >
                  <span className={`detection-tag ${tone}${tagInside ? ' inside' : ''}${d.isSubBox ? ' sub-tag' : ''}`}>
                    {d.label}
                  </span>
                </div>
              );
            })}
          </>
        ) : (
          <>
            <div
              style={{
                display: 'flex',
                width: '100%',
                height: '100%',
                justifyContent: 'space-around',
                alignItems: 'center',
                padding: '0 20px',
                opacity: 0.45
              }}
            >
              <div style={{ width: '40px', height: '80%', background: '#4A1224', borderRadius: '4px' }} />
              <div style={{ width: '40px', height: '80%', background: '#66162B', borderRadius: '4px' }} />
              <div style={{ width: '40px', height: '80%', background: '#A11D25', borderRadius: '4px' }} />
              <div style={{ width: '40px', height: '80%', background: '#66162B', borderRadius: '4px' }} />
            </div>

            <div
              style={{
                position: 'absolute',
                width: '120px',
                height: '120px',
                borderRadius: '50%',
                background: 'radial-gradient(circle, rgba(254, 240, 138, 0.95) 0%, rgba(245, 158, 11, 0.7) 40%, transparent 80%)',
                filter: 'blur(10px)',
                pointerEvents: 'none'
              }}
            />

            <div className="thermal-temp-display">{temperature}</div>
          </>
        )}

        {isInteractive && actionHint && (
          <div className="camera-click-hint" aria-hidden="true">
            {actionIcon === 'expand' ? <Maximize2 size={12} /> : <ArrowUpRight size={13} />}
            <span>{actionHint}</span>
          </div>
        )}
      </div>

      <div className="camera-feed-footer">
        {isThermal ? (
          <>
            <span>MAX {maxTemp}</span>
            <span>MIN {minTemp}</span>
          </>
        ) : (
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{timestamp}</span>
        )}
      </div>
    </div>
  );
}
