import React, { useMemo } from 'react';
import { useLanguage } from '../../context/LanguageContext';
import Factory3DIcon from '../common/Factory3DIcon';

/**
 * Renders an area/line trend chart computed directly from actual incident timestamps.
 * Groups incidents into 8 chronological time buckets across their observed window.
 */
export default function IncidentsShiftChart({ incidents = [] }) {
  const { t, isArabic } = useLanguage();
  const buckets = useMemo(() => {
    if (!Array.isArray(incidents) || incidents.length === 0) return [];

    // Extract valid timestamps
    const timestamps = incidents
      .map((inc) => {
        const raw = inc.opened_at || inc.created_at;
        if (!raw) return null;
        const t = new Date(raw).getTime();
        return Number.isNaN(t) ? null : t;
      })
      .filter((t) => t !== null)
      .sort((a, b) => a - b);

    if (timestamps.length === 0) {
      // Mock mode items may only have HH:MM:SS strings without full ISO dates
      return [
        { label: isArabic ? 'الإجمالي' : 'Total', count: incidents.length }
      ];
    }

    const minTs = timestamps[0];
    const maxTs = timestamps[timestamps.length - 1];
    const spanMs = Math.max(maxTs - minTs, 3600 * 1000); // At least 1 hour window
    const numBuckets = 7;
    const stepMs = spanMs / numBuckets;
    const useDateLabel = spanMs > 36 * 3600 * 1000;

    const result = Array.from({ length: numBuckets }, (_, i) => {
      const start = minTs + i * stepMs;
      const d = new Date(start);
      const label = useDateLabel
        ? d.toLocaleDateString([], { month: 'short', day: 'numeric' })
        : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
      return { start, end: start + stepMs, label, count: 0 };
    });

    for (const ts of timestamps) {
      let idx = Math.floor((ts - minTs) / stepMs);
      if (idx >= numBuckets) idx = numBuckets - 1;
      if (idx < 0) idx = 0;
      result[idx].count += 1;
    }

    return result;
  }, [incidents]);

  if (!incidents || incidents.length === 0 || buckets.length === 0) {
    return (
      <div className="empty-state-box" style={{ height: '210px', marginTop: '0.5rem' }}>
        <Factory3DIcon size={58} variant="timeline" />
        <span>{t('dashboard.noIncidentsRecorded')}</span>
      </div>
    );
  }

  const maxCount = Math.max(...buckets.map((b) => b.count), 4);
  const yMax = Math.ceil(maxCount / 4) * 4;
  const startX = 38;
  const endX = 528;
  const topY = 20;
  const bottomY = 140;
  const height = bottomY - topY;
  const stepX = buckets.length > 1 ? (endX - startX) / (buckets.length - 1) : 0;

  const points = buckets.map((b, i) => {
    const x = buckets.length === 1 ? (startX + endX) / 2 : startX + i * stepX;
    const y = bottomY - (b.count / yMax) * height;
    return { x, y, ...b };
  });

  const linePath = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
    .join(' ');

  const areaPath =
    points.length > 1
      ? `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${bottomY} L ${points[0].x.toFixed(1)} ${bottomY} Z`
      : '';

  return (
    <div style={{ width: '100%', height: '210px', position: 'relative', marginTop: '0.5rem' }}>
      <svg
        viewBox="0 0 540 165"
        style={{ width: '100%', height: '165px', overflow: 'visible' }}
        preserveAspectRatio="none"
        role="img"
        aria-label="Incidents trend over time"
      >
        <defs>
          <linearGradient id="incidentGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.35" />
            <stop offset="100%" stopColor="#06B6D4" stopOpacity="0.02" />
          </linearGradient>
        </defs>

        {/* Horizontal grid lines */}
        {[0, 0.333, 0.666, 1].map((ratio, idx) => {
          const y = topY + ratio * height;
          const val = Math.round(yMax * (1 - ratio));
          return (
            <g key={idx}>
              <line x1={startX - 6} y1={y} x2={endX} y2={y} stroke="var(--border-subtle)" strokeWidth="1" />
              <text x={startX - 12} y={y + 4} fontSize="11" fill="var(--text-light)" textAnchor="end">
                {val}
              </text>
            </g>
          );
        })}

        {areaPath && <path d={areaPath} fill="url(#incidentGradient)" />}
        {points.length > 1 && (
          <path
            d={linePath}
            fill="none"
            stroke="#22D3EE"
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}

        {points.map((p, i) => (
          <g key={i}>
            <circle cx={p.x} cy={p.y} r="4.5" fill="var(--bg-card)" stroke="#22D3EE" strokeWidth="2.5">
              <title>{`${p.label}: ${p.count} incident(s)`}</title>
            </circle>
          </g>
        ))}
      </svg>

      {/* X Axis Labels */}
      <div
        style={{
          display: 'flex',
          justifyContent: buckets.length === 1 ? 'center' : 'space-between',
          paddingInlineStart: '34px',
          paddingInlineEnd: '10px',
          marginTop: '6px',
          fontSize: '11px',
          color: 'var(--text-light)'
        }}
      >
        {buckets.map((b, i) => (
          <span key={i}>{b.label}</span>
        ))}
      </div>
    </div>
  );
}
