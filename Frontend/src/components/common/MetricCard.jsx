import React from 'react';
import { AnimatedCounter } from './IndustrialUI';

/**
 * Modern Glassmorphic Industrial KPI Stat Card
 * Displays animated counter, glowing translucent icon capsule, corner aura, and pill delta badge.
 */
export function IndustrialStatCard({
  label,
  value,
  subValue,
  delta,
  deltaType = 'up',
  icon: Icon,
  accent = 'cyan'
}) {
  return (
    <div className={`metric-card accent-${accent}`}>
      <span className="metric-card-aura" aria-hidden="true" />
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '10px', position: 'relative', zIndex: 1 }}>
        <span className="metric-label">{label}</span>
        {Icon && (
          <span className={`metric-icon-capsule accent-${accent}`}>
            <Icon size={16} />
          </span>
        )}
      </div>

      <div className="metric-value-row" style={{ position: 'relative', zIndex: 1 }}>
        <span className="metric-value">
          <AnimatedCounter value={value} />
        </span>
        {subValue && <span className="metric-value-sub">{subValue}</span>}
      </div>

      {delta && (
        <span className={`metric-delta ${deltaType}`} style={{ position: 'relative', zIndex: 1 }}>
          {delta}
        </span>
      )}
    </div>
  );
}

export default IndustrialStatCard;
