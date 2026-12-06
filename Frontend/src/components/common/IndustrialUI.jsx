import React, { useEffect, useRef, useState } from 'react';
import { X } from 'lucide-react';

/**
 * Smooth animated numeric counter for KPI metrics.
 * Handles integers, decimals, and formatted strings (e.g., "96.4%", "30m") seamlessly.
 */
export function AnimatedCounter({ value, duration = 450 }) {
  const numericMatch = typeof value === 'number'
    ? { num: value, suffix: '', decimals: Number.isInteger(value) ? 0 : 1 }
    : typeof value === 'string'
      ? (() => {
          const m = value.trim().match(/^(-?\d+(?:\.\d+)?)(.*)$/);
          if (!m) return null;
          const dec = m[1].includes('.') ? m[1].split('.')[1].length : 0;
          return { num: parseFloat(m[1]), suffix: m[2] || '', decimals: dec };
        })()
      : null;

  const [displayNum, setDisplayNum] = useState(numericMatch ? numericMatch.num : 0);
  const prevRef = useRef(numericMatch ? numericMatch.num : 0);

  useEffect(() => {
    if (!numericMatch) return undefined;
    const target = numericMatch.num;
    const start = prevRef.current;
    if (start === target) {
      setDisplayNum(target);
      return undefined;
    }

    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced) {
      prevRef.current = target;
      setDisplayNum(target);
      return undefined;
    }

    let rafId = null;
    const startTime = performance.now();

    const tick = (now) => {
      const progress = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      const next = start + (target - start) * eased;
      setDisplayNum(next);
      if (progress < 1) {
        rafId = requestAnimationFrame(tick);
      } else {
        prevRef.current = target;
        setDisplayNum(target);
      }
    };

    rafId = requestAnimationFrame(tick);
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
    };
  }, [numericMatch?.num, duration]);

  if (!numericMatch) {
    return <>{value ?? '—'}</>;
  }

  const formatted =
    numericMatch.decimals > 0
      ? displayNum.toFixed(numericMatch.decimals)
      : Math.round(displayNum);

  return <>{`${formatted}${numericMatch.suffix}`}</>;
}

/**
 * Live Status Indicator Badge with pulse dot
 */
export function LiveStatusIndicator({ label = 'LIVE', tone = 'online', pulse = true }) {
  return (
    <span className={`status-pill ${tone}`} style={{ fontSize: '11px', padding: '4px 10px' }}>
      <span className={`badge-dot ${pulse ? 'pulse' : ''}`} />
      <span>{label}</span>
    </span>
  );
}

/**
 * Consistent Status Badge wrapper
 */
export function StatusBadge({ status, tone }) {
  const normalized = String(status || 'neutral').toLowerCase().replace(/\s+/g, '-');
  return (
    <span className={`status-pill ${tone || normalized}`} style={{ whiteSpace: 'nowrap' }}>
      <span className="badge-dot" />
      <span>{status}</span>
    </span>
  );
}

/**
 * Industrial Section Header with eyebrow styling and optional action slot
 */
export function IndustrialSectionHeader({ title, icon: Icon, rightContent }) {
  return (
    <div className="industrial-section-header">
      <span className="industrial-section-title">
        {Icon && <Icon size={14} color="var(--accent-cyan)" />}
        <span>{title}</span>
      </span>
      {rightContent}
    </div>
  );
}

/**
 * Reusable Chart Card container
 */
export function ModernChartCard({ title, subtitle, headerRight, children, className = '' }) {
  return (
    <div className={`operix-card ${className}`}>
      <div className="card-header-flex">
        <div>
          <h3 className="card-title">{title}</h3>
          {subtitle && <p className="card-subtitle">{subtitle}</p>}
        </div>
        {headerRight}
      </div>
      {children}
    </div>
  );
}

/**
 * Reusable Empty State block
 */
export function EmptyState({ icon: Icon, title, description, action, height }) {
  return (
    <div className="empty-state-box" style={height ? { minHeight: height } : undefined}>
      {Icon && <Icon size={28} color="var(--text-light)" />}
      {title && (
        <span style={{ fontWeight: 700, fontSize: '14px', color: 'var(--text-primary)' }}>
          {title}
        </span>
      )}
      {description && (
        <span style={{ fontSize: '12.5px', color: 'var(--text-muted)', maxWidth: '420px' }}>
          {description}
        </span>
      )}
      {action}
    </div>
  );
}

/**
 * Reusable Loading Skeleton Grid
 */
export function LoadingSkeleton({ count = 4, height = '108px', gridClass = 'metrics-grid' }) {
  return (
    <div className={gridClass}>
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="metric-card skeleton-card" style={{ height }} />
      ))}
    </div>
  );
}

/**
 * Reusable Modal Dialog wrapper
 */
export function ModernModal({ isOpen, onClose, title, subtitle, children, footer, maxWidth = '560px' }) {
  if (!isOpen) return null;
  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" onClick={onClose}>
      <div className="modal-dialog" style={{ maxWidth }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <h3 className="modal-title">{title}</h3>
            {subtitle && <p className="card-subtitle">{subtitle}</p>}
          </div>
          <button type="button" className="btn-icon" onClick={onClose} aria-label="Close modal">
            <X size={16} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-footer">{footer}</div>}
      </div>
    </div>
  );
}
