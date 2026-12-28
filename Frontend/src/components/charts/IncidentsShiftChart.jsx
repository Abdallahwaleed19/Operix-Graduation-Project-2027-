import React, { useId, useMemo, useState } from 'react';
import { TrendingUp, BarChart3, Activity, Flame } from 'lucide-react';
import { useLanguage } from '../../context/LanguageContext';
import Factory3DIcon from '../common/Factory3DIcon';

/**
 * Computes a clean monotone cubic Bézier path through points while clamping
 * control points so the curve never undershoots below baselineY or overshoots peaks.
 */
function buildSmoothSplinePath(points, baselineY, topY) {
  if (!points || points.length === 0) return '';
  if (points.length === 1) return `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;

  const n = points.length;
  const dx = [];
  const dy = [];
  const slopes = [];
  for (let i = 0; i < n - 1; i++) {
    dx.push(points[i + 1].x - points[i].x);
    dy.push(points[i + 1].y - points[i].y);
    slopes.push(dx[i] === 0 ? 0 : dy[i] / dx[i]);
  }

  // Fritsch-Carlson monotone tangents (prevents dips below zero!)
  const tangents = new Array(n).fill(0);
  tangents[0] = slopes[0];
  tangents[n - 1] = slopes[n - 2];
  for (let i = 1; i < n - 1; i++) {
    if (slopes[i - 1] * slopes[i] <= 0) {
      tangents[i] = 0;
    } else {
      tangents[i] = (slopes[i - 1] + slopes[i]) / 2;
    }
  }

  for (let i = 0; i < n - 1; i++) {
    if (Math.abs(slopes[i]) < 1e-6) {
      tangents[i] = 0;
      tangents[i + 1] = 0;
    } else {
      const a = tangents[i] / slopes[i];
      const b = tangents[i + 1] / slopes[i];
      const h = Math.hypot(a, b);
      if (h > 3) {
        const scale = 3 / h;
        tangents[i] = scale * a * slopes[i];
        tangents[i + 1] = scale * b * slopes[i];
      }
    }
  }

  const clampY = (y) => Math.max(topY, Math.min(baselineY, y));
  let d = `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;
  for (let i = 0; i < n - 1; i++) {
    const segDx = dx[i] / 3;
    const cp1x = points[i].x + segDx;
    const cp1y = clampY(points[i].y + tangents[i] * segDx);
    const cp2x = points[i + 1].x - segDx;
    const cp2y = clampY(points[i + 1].y - tangents[i + 1] * segDx);
    d += ` C ${cp1x.toFixed(1)} ${cp1y.toFixed(1)}, ${cp2x.toFixed(1)} ${cp2y.toFixed(1)}, ${points[i + 1].x.toFixed(1)} ${points[i + 1].y.toFixed(1)}`;
  }
  return d;
}

/**
 * Picks clean rounded integer Y-axis max and 4 equal intervals (5 tick marks including 0).
 */
function computeNiceYAxis(maxCount) {
  const safeMax = Math.max(maxCount, 4);
  const rawStep = safeMax / 4;
  const niceSteps = [1, 2, 3, 4, 5, 10, 15, 20, 25, 50, 100, 200, 250, 500];
  const step = niceSteps.find((s) => s >= rawStep) || Math.ceil(rawStep / 100) * 100;
  const yMax = step * 4;
  return {
    yMax,
    ticks: [yMax, step * 3, step * 2, step, 0]
  };
}

/**
 * Animated Executive Incidents Timeline Chart
 * - Smooth progressive left-to-right spline draw-in + staggered spring-up columns
 * - Live continuous telemetry pulse orb gliding along the curve + flowing energy dash
 * - Breathing radar halo ripples on peak & active nodes + vertical shimmer on columns
 * - Switchable Trend / Bars view, clean integer Y-axis ticks, KPI micro-pills & glass tooltips
 */
export default function IncidentsShiftChart({ incidents = [] }) {
  const { t, isArabic } = useLanguage();
  const uid = useId().replace(/:/g, '');
  const [chartMode, setChartMode] = useState('area'); // 'area' | 'bars'
  const [hoveredIdx, setHoveredIdx] = useState(null);

  const buckets = useMemo(() => {
    if (!Array.isArray(incidents) || incidents.length === 0) return [];

    const records = incidents
      .map((inc) => {
        const raw = inc.opened_at || inc.created_at;
        if (!raw) return null;
        const ts = new Date(raw).getTime();
        if (Number.isNaN(ts)) return null;
        const sev = String(inc.severity || '').toLowerCase();
        return { ts, sev };
      })
      .filter(Boolean)
      .sort((a, b) => a.ts - b.ts);

    if (records.length === 0) {
      return [
        {
          label: isArabic ? 'الإجمالي' : 'Total',
          fullLabel: isArabic ? 'إجمالي الحوادث المسجلة' : 'All recorded incidents',
          count: incidents.length,
          critical: 0
        }
      ];
    }

    const minTs = records[0].ts;
    const maxTs = records[records.length - 1].ts;
    const spanMs = Math.max(maxTs - minTs, 3600 * 1000);
    const numBuckets = 7;
    const stepMs = spanMs / numBuckets;
    const useDateLabel = spanMs > 36 * 3600 * 1000;
    const locale = isArabic ? 'ar-EG' : 'en-US';

    const result = Array.from({ length: numBuckets }, (_, i) => {
      const start = minTs + i * stepMs;
      const d = new Date(start);
      const label = useDateLabel
        ? d.toLocaleDateString(locale, { month: 'short', day: 'numeric' })
        : d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
      const fullLabel = useDateLabel
        ? d.toLocaleDateString(locale, { weekday: 'short', month: 'short', day: 'numeric' })
        : d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
      return { start, end: start + stepMs, label, fullLabel, count: 0, critical: 0 };
    });

    for (const rec of records) {
      let idx = Math.floor((rec.ts - minTs) / stepMs);
      if (idx >= numBuckets) idx = numBuckets - 1;
      if (idx < 0) idx = 0;
      result[idx].count += 1;
      if (rec.sev === 'critical' || rec.sev === 'high') {
        result[idx].critical += 1;
      }
    }

    return result;
  }, [incidents, isArabic]);

  const stats = useMemo(() => {
    const total = buckets.reduce((sum, b) => sum + b.count, 0);
    let peak = buckets[0] || { label: '—', count: 0 };
    let activeDays = 0;
    for (const b of buckets) {
      if (b.count > peak.count) peak = b;
      if (b.count > 0) activeDays += 1;
    }
    const avg = buckets.length > 0 ? total / buckets.length : 0;
    return { total, peak, activeDays, avg };
  }, [buckets]);

  if (!incidents || incidents.length === 0 || buckets.length === 0) {
    return (
      <div className="empty-state-box" style={{ height: '230px', marginTop: '0.5rem' }}>
        <Factory3DIcon size={58} variant="timeline" />
        <span>{t('dashboard.noIncidentsRecorded')}</span>
      </div>
    );
  }

  const maxCount = Math.max(...buckets.map((b) => b.count), 1);
  const { yMax, ticks } = computeNiceYAxis(maxCount);

  const viewW = 560;
  const viewH = 192;
  const padLeft = 40;
  const padRight = 18;
  const topY = 26;
  const bottomY = 160;
  const plotW = viewW - padLeft - padRight;
  const plotH = bottomY - topY;
  const slotW = plotW / buckets.length;

  const points = buckets.map((b, i) => {
    const x = buckets.length === 1 ? padLeft + plotW / 2 : padLeft + slotW * (i + 0.5);
    const ratio = b.count / yMax;
    const y = bottomY - ratio * plotH;
    const barW = Math.min(34, Math.max(18, slotW * 0.44));
    const barH = b.count > 0 ? Math.max(6, bottomY - y) : 0;
    return {
      ...b,
      index: i,
      x,
      y,
      barW,
      barH,
      barX: x - barW / 2,
      barY: bottomY - barH,
      isPeak: b.count > 0 && b.count === stats.peak.count
    };
  });

  const splinePath = buildSmoothSplinePath(points, bottomY, topY);
  const areaPath =
    points.length > 1
      ? `${splinePath} L ${points[points.length - 1].x.toFixed(1)} ${bottomY} L ${points[0].x.toFixed(1)} ${bottomY} Z`
      : '';

  const hovered = hoveredIdx !== null ? points[hoveredIdx] : null;
  const tooltipLeftPct = hovered ? Math.min(82, Math.max(18, (hovered.x / viewW) * 100)) : 50;
  const animKey = `${chartMode}-${stats.total}-${buckets.length}`;

  return (
    <div className="incident-chart-shell">
      {/* Executive Micro-KPI Strip + Mode Toggle */}
      <div className="incident-chart-toolbar">
        <div className="incident-chart-kpis">
          <div className="incident-kpi-chip peak">
            <Flame size={12} />
            <span className="kpi-k">{isArabic ? 'الذروة' : 'Peak'}</span>
            <strong className="kpi-v">
              {stats.peak.count} <small>({stats.peak.label})</small>
            </strong>
          </div>
          <div className="incident-kpi-chip">
            <Activity size={12} />
            <span className="kpi-k">{isArabic ? 'المتوسط' : 'Avg'}</span>
            <strong className="kpi-v">{stats.avg.toFixed(1)}</strong>
          </div>
          <div className="incident-kpi-chip">
            <span className="kpi-k">{isArabic ? 'فترات نشطة' : 'Active'}</span>
            <strong className="kpi-v">
              {stats.activeDays}/{buckets.length}
            </strong>
          </div>
        </div>

        <div className="incident-chart-toggle" role="tablist" aria-label={isArabic ? 'نمط الرسم البياني' : 'Chart view mode'}>
          <button
            type="button"
            role="tab"
            aria-selected={chartMode === 'area'}
            className={`incident-toggle-btn ${chartMode === 'area' ? 'active' : ''}`}
            onClick={() => setChartMode('area')}
            title={isArabic ? 'منحنى مساحي' : 'Smooth Trend'}
          >
            <TrendingUp size={13} />
            <span>{isArabic ? 'منحنى' : 'Trend'}</span>
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={chartMode === 'bars'}
            className={`incident-toggle-btn ${chartMode === 'bars' ? 'active' : ''}`}
            onClick={() => setChartMode('bars')}
            title={isArabic ? 'أعمدة بيانية' : 'Volume Bars'}
          >
            <BarChart3 size={13} />
            <span>{isArabic ? 'أعمدة' : 'Bars'}</span>
          </button>
        </div>
      </div>

      {/* Main Responsive Animated Chart Canvas */}
      <div
        className="incident-chart-canvas-wrap"
        onMouseLeave={() => setHoveredIdx(null)}
      >
        {/* Floating Glass Tooltip */}
        {hovered && (
          <div
            className="incident-chart-tooltip"
            style={{ left: `${tooltipLeftPct}%` }}
            role="status"
          >
            <div className="tooltip-date">{hovered.fullLabel}</div>
            <div className="tooltip-main">
              <span className="tooltip-dot" />
              <strong>{hovered.count}</strong>
              <span>{isArabic ? 'حادث' : hovered.count === 1 ? 'incident' : 'incidents'}</span>
              {stats.total > 0 && (
                <span className="tooltip-share">
                  {Math.round((hovered.count / stats.total) * 100)}%
                </span>
              )}
            </div>
            {hovered.critical > 0 && (
              <div className="tooltip-sub">
                {isArabic
                  ? `${hovered.critical} عالي / حرج`
                  : `${hovered.critical} high / critical`}
              </div>
            )}
          </div>
        )}

        <svg
          key={animKey}
          viewBox={`0 0 ${viewW} ${viewH}`}
          className="incident-chart-svg"
          role="img"
          aria-label={isArabic ? 'توزيع الحوادث عبر الزمن' : 'Incidents trend over time'}
        >
          <defs>
            <linearGradient id={`incArea-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#14D9A0" stopOpacity="0.34" />
              <stop offset="48%" stopColor="#22D3EE" stopOpacity="0.14" />
              <stop offset="100%" stopColor="#22D3EE" stopOpacity="0.01" />
            </linearGradient>

            <linearGradient id={`incStroke-${uid}`} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#22D3EE" />
              <stop offset="50%" stopColor="#14D9A0" />
              <stop offset="100%" stopColor="#34D399" />
            </linearGradient>

            <linearGradient id={`incFlow-${uid}`} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.1" />
              <stop offset="50%" stopColor="#A7F3D0" stopOpacity="0.95" />
              <stop offset="100%" stopColor="#22D3EE" stopOpacity="0.95" />
            </linearGradient>

            <linearGradient id={`incBar-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.96" />
              <stop offset="55%" stopColor="#14D9A0" stopOpacity="0.82" />
              <stop offset="100%" stopColor="#0E7490" stopOpacity="0.45" />
            </linearGradient>

            <linearGradient id={`incBarSoft-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#22D3EE" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#14D9A0" stopOpacity="0.04" />
            </linearGradient>

            <linearGradient id={`incBarPeak-${uid}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#34D399" stopOpacity="1" />
              <stop offset="55%" stopColor="#14D9A0" stopOpacity="0.9" />
              <stop offset="100%" stopColor="#0284C7" stopOpacity="0.58" />
            </linearGradient>

            <linearGradient id={`incBarSheen-${uid}`} x1="0" y1="1" x2="0" y2="0">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0" />
              <stop offset="50%" stopColor="#ECFDF5" stopOpacity="0.32" />
              <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
              <animateTransform
                attributeName="gradientTransform"
                type="translate"
                from="0 1"
                to="0 -1"
                dur="2.8s"
                repeatCount="indefinite"
              />
            </linearGradient>

            <filter id={`incGlow-${uid}`} x="-20%" y="-30%" width="140%" height="160%">
              <feGaussianBlur stdDeviation="2.6" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>

            <filter id={`incOrbGlow-${uid}`} x="-120%" y="-120%" width="340%" height="340%">
              <feGaussianBlur stdDeviation="3.4" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Horizontal dashed grid lines + clean integer Y ticks */}
          {ticks.map((val, idx) => {
            const y = topY + (idx / (ticks.length - 1)) * plotH;
            const isBase = val === 0;
            return (
              <g key={val}>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={viewW - padRight}
                  y2={y}
                  stroke={isBase ? 'var(--border-color)' : 'var(--border-subtle)'}
                  strokeWidth={isBase ? '1.2' : '1'}
                  strokeDasharray={isBase ? undefined : '4 4'}
                  opacity={isBase ? 0.9 : 0.72}
                />
                <text
                  x={padLeft - 10}
                  y={y + 4}
                  fontSize="11"
                  fontWeight={isBase ? '600' : '500'}
                  fill="var(--text-light)"
                  textAnchor="end"
                  style={{ fontVariantNumeric: 'tabular-nums' }}
                >
                  {val}
                </text>
              </g>
            );
          })}

          {/* Subtle background column tracks + hover spotlight */}
          {points.map((p) => {
            const isActive = hoveredIdx === p.index;
            return (
              <g key={`track-${p.index}`}>
                <rect
                  x={p.barX}
                  y={topY}
                  width={p.barW}
                  height={plotH}
                  rx="7"
                  fill={isActive ? 'rgba(34, 211, 238, 0.09)' : 'rgba(148, 163, 184, 0.035)'}
                  className="incident-slot-track"
                />
                {isActive && (
                  <line
                    x1={p.x}
                    y1={topY}
                    x2={p.x}
                    y2={bottomY}
                    stroke="#22D3EE"
                    strokeWidth="1.3"
                    strokeDasharray="3 3"
                    opacity="0.75"
                  />
                )}
              </g>
            );
          })}

          {/* MODE 1: Animated Hybrid Smooth Area Spline + Live Traveling Energy Pulse */}
          {chartMode === 'area' && (
            <>
              {points.map((p) =>
                p.barH > 0 ? (
                  <rect
                    key={`softbar-${p.index}`}
                    x={p.barX + 3}
                    y={p.barY}
                    width={Math.max(10, p.barW - 6)}
                    height={p.barH}
                    rx="6"
                    fill={`url(#incBarSoft-${uid})`}
                    opacity={hoveredIdx === p.index ? 0.95 : 0.65}
                    className="incident-bar-rise"
                    style={{
                      transformOrigin: `${p.x}px ${bottomY}px`,
                      animationDelay: `${p.index * 70}ms`
                    }}
                  />
                ) : null
              )}

              {areaPath && (
                <path
                  d={areaPath}
                  fill={`url(#incArea-${uid})`}
                  className="incident-area-rise"
                  style={{ transformOrigin: `50% ${bottomY}px` }}
                />
              )}

              {points.length > 1 && (
                <>
                  {/* Main spline with smooth draw-in animation */}
                  <path
                    d={splinePath}
                    pathLength="100"
                    fill="none"
                    stroke={`url(#incStroke-${uid})`}
                    strokeWidth="2.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    filter={`url(#incGlow-${uid})`}
                    className="incident-spline-draw"
                  />

                  {/* Continuous flowing telemetry energy highlight stream */}
                  <path
                    d={splinePath}
                    pathLength="100"
                    fill="none"
                    stroke={`url(#incFlow-${uid})`}
                    strokeWidth="2.8"
                    strokeLinecap="round"
                    strokeDasharray="14 86"
                    className="incident-spline-flow"
                  />

                  {/* Glowing live telemetry orb traveling smoothly along the timeline curve */}
                  <g className="incident-pulse-orb" filter={`url(#incOrbGlow-${uid})`}>
                    <circle r="4.2" fill="#FFFFFF" stroke="#14D9A0" strokeWidth="1.8">
                      <animateMotion
                        dur="3.6s"
                        repeatCount="indefinite"
                        path={splinePath}
                        calcMode="spline"
                        keySplines="0.42 0 0.58 1"
                        keyTimes="0;1"
                      />
                    </circle>
                  </g>
                </>
              )}

              {points.map((p) => {
                const isActive = hoveredIdx === p.index;
                const hasValue = p.count > 0;
                return (
                  <g
                    key={`pt-${p.index}`}
                    className="incident-node-pop"
                    style={{
                      transformOrigin: `${p.x}px ${p.y}px`,
                      animationDelay: `${220 + p.index * 70}ms`
                    }}
                  >
                    {/* Continuous breathing radar ripple on Peak & active non-zero nodes */}
                    {hasValue && (
                      <circle
                        cx={p.x}
                        cy={p.y}
                        r={p.isPeak ? 7 : 5.5}
                        fill="none"
                        stroke={p.isPeak ? '#14D9A0' : '#22D3EE'}
                        strokeWidth="1.6"
                        className="incident-radar-ping"
                        style={{
                          transformOrigin: `${p.x}px ${p.y}px`,
                          animationDelay: `${p.index * 320}ms`
                        }}
                      />
                    )}

                    {(isActive || p.isPeak) && (
                      <circle
                        cx={p.x}
                        cy={p.y}
                        r={isActive ? 10 : 8}
                        fill={p.isPeak ? 'rgba(20, 217, 160, 0.22)' : 'rgba(34, 211, 238, 0.2)'}
                      />
                    )}
                    <circle
                      cx={p.x}
                      cy={p.y}
                      r={isActive ? 5.6 : hasValue ? 4.8 : 3.4}
                      fill="var(--bg-card)"
                      stroke={p.isPeak ? '#14D9A0' : hasValue ? '#22D3EE' : 'var(--text-light)'}
                      strokeWidth={isActive ? '3' : hasValue ? '2.5' : '1.8'}
                    />
                    {hasValue && (
                      <text
                        x={p.x}
                        y={Math.max(14, p.y - 11)}
                        fontSize="11"
                        fontWeight="800"
                        fill={p.isPeak ? '#14D9A0' : '#22D3EE'}
                        textAnchor="middle"
                        className="incident-value-label"
                        style={{ fontVariantNumeric: 'tabular-nums' }}
                      >
                        {p.count}
                      </text>
                    )}
                  </g>
                );
              })}
            </>
          )}

          {/* MODE 2: Animated Executive Gradient Columns with Rising Shimmer */}
          {chartMode === 'bars' &&
            points.map((p) => {
              const isActive = hoveredIdx === p.index;
              const hasValue = p.count > 0;
              return (
                <g key={`bar-${p.index}`}>
                  {hasValue ? (
                    <g
                      className="incident-bar-rise"
                      style={{
                        transformOrigin: `${p.x}px ${bottomY}px`,
                        animationDelay: `${p.index * 75}ms`
                      }}
                    >
                      <rect
                        x={p.barX}
                        y={p.barY}
                        width={p.barW}
                        height={p.barH}
                        rx="7"
                        fill={p.isPeak ? `url(#incBarPeak-${uid})` : `url(#incBar-${uid})`}
                        filter={isActive || p.isPeak ? `url(#incGlow-${uid})` : undefined}
                        opacity={hoveredIdx === null || isActive ? 1 : 0.65}
                      />
                      {/* Live upward shimmer sheen inside active bar */}
                      <rect
                        x={p.barX}
                        y={p.barY}
                        width={p.barW}
                        height={p.barH}
                        rx="7"
                        fill={`url(#incBarSheen-${uid})`}
                        pointerEvents="none"
                      />
                      <rect
                        x={p.barX + 2}
                        y={p.barY + 1}
                        width={Math.max(4, p.barW - 4)}
                        height="3"
                        rx="1.5"
                        fill="#ECFDF5"
                        opacity="0.78"
                      />
                      <text
                        x={p.x}
                        y={Math.max(14, p.barY - 8)}
                        fontSize="11"
                        fontWeight="800"
                        fill={p.isPeak ? '#14D9A0' : 'var(--text-primary)'}
                        textAnchor="middle"
                        style={{ fontVariantNumeric: 'tabular-nums' }}
                      >
                        {p.count}
                      </text>
                    </g>
                  ) : (
                    <rect
                      x={p.barX + 4}
                      y={bottomY - 3}
                      width={Math.max(8, p.barW - 8)}
                      height="3"
                      rx="1.5"
                      fill="var(--border-color)"
                      opacity={isActive ? 0.9 : 0.45}
                    />
                  )}
                </g>
              );
            })}

          {/* X-Axis labels cleanly aligned to every slot center */}
          {points.map((p) => {
            const isActive = hoveredIdx === p.index;
            return (
              <text
                key={`lbl-${p.index}`}
                x={p.x}
                y={viewH - 8}
                fontSize="11"
                fontWeight={isActive || p.isPeak ? '700' : '500'}
                fill={isActive ? 'var(--primary)' : p.count > 0 ? 'var(--text-secondary)' : 'var(--text-light)'}
                textAnchor="middle"
              >
                {p.label}
              </text>
            );
          })}

          {/* Invisible generous hover hit targets per slot */}
          {points.map((p) => (
            <rect
              key={`hit-${p.index}`}
              x={p.x - slotW / 2}
              y={0}
              width={slotW}
              height={viewH}
              fill="transparent"
              style={{ cursor: 'pointer' }}
              onMouseEnter={() => setHoveredIdx(p.index)}
              onClick={() => setHoveredIdx((prev) => (prev === p.index ? null : p.index))}
            />
          ))}
        </svg>
      </div>
    </div>
  );
}
