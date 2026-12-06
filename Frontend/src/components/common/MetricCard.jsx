import React from 'react';
import { AnimatedCounter } from './IndustrialUI';

/**
 * Industrial KPI Stat Card (MetricCard / IndustrialStatCard)
 * Displays animated counter, optional icon badge, and semantic delta status.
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
  const accentColorMap = {
    cyan: 'var(--accent-cyan)',
    orange: 'var(--accent-orange)',
    green: 'var(--success)',
    red: 'var(--danger)',
    blue: 'var(--info)'
  };
  const accentColor = accentColorMap[accent] || 'var(--accent-cyan)';

  return (
    <div className="metric-card">
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
        <span className="metric-label">{label}</span>
        {Icon && (
          <span
            style={{
              width: '28px',
              height: '28px',
              borderRadius: '8px',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              backgroundColor: 'var(--primary-light)',
              color: accentColor,
              flexShrink: 0
            }}
          >
            <Icon size={15} />
          </span>
        )}
      </div>

      <div className="metric-value-row">
        <span className="metric-value">
          <AnimatedCounter value={value} />
        </span>
        {subValue && <span className="metric-value-sub">{subValue}</span>}
      </div>

      {delta && (
        <span className={`metric-delta ${deltaType}`}>
          {delta}
        </span>
      )}
    </div>
  );
}

export default IndustrialStatCard;
