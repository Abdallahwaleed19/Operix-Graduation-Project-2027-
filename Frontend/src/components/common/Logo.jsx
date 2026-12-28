import React from 'react';
import { useLanguage } from '../../context/LanguageContext';
import OperixGearLoader from './OperixGearLoader';

/**
 * Operix Unified Frameless Animated Brand Logo Component
 * - Frameless (no box, border, or square backdrop)
 * - Consistent Emerald-Green 3D rotating gear emblem in BOTH Light & Dark modes
 * - Smooth continuous gear rotation with stationary upright Operix core & arrow
 */
export default function Logo({
  size = 40,
  showText = true,
  subtitle,
  className = '',
  style = {},
  alt = 'Operix Industrial AI'
}) {
  const { t, isArabic } = useLanguage();
  const numericSize = typeof size === 'number' ? size : parseInt(size, 10) || 40;
  const resolvedSubtitle = subtitle !== undefined ? subtitle : t('nav.brandTagline');

  return (
    <div
      className={`operix-brand-unit ${className}`.trim()}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: numericSize >= 48 ? '14px' : '11px',
        textDecoration: 'none',
        ...style
      }}
    >
      <OperixGearLoader
        size={numericSize}
        variant="brand"
        alt={alt}
      />

      {showText && (
        <div className="brand-title-group" style={{ display: 'flex', flexDirection: 'column' }}>
          <span
            className="brand-name"
            style={{
              fontSize: numericSize >= 48 ? '24px' : '19px',
              fontWeight: 800,
              letterSpacing: '-0.02em',
              color: 'var(--text-primary)',
              lineHeight: 1.15
            }}
          >
            {isArabic ? 'أوبيريكس' : 'Operix'}
          </span>
          {resolvedSubtitle && (
            <span
              className="brand-sub"
              style={{
                fontSize: numericSize >= 48 ? '11px' : '10px',
                fontWeight: 700,
                letterSpacing: isArabic ? '0' : '0.1em',
                color: 'var(--text-muted)',
                textTransform: 'uppercase',
                marginTop: '1px'
              }}
            >
              {resolvedSubtitle}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
