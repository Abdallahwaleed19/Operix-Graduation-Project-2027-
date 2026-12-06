import React from 'react';
import { useTheme } from '../../context/ThemeContext';
import { useLanguage } from '../../context/LanguageContext';
import logoLight from '../../assets/logo-light.jpg';
import logoDark from '../../assets/logo-dark.jpg';

/**
 * Operix Unified Brand Logo Component
 * - Automatically switches between Light and Dark mode logo assets
 * - Preserves aspect ratio (1:1) and crisp resolution
 * - Provides optional brand typography label
 */
export default function Logo({
  size = 40,
  showText = true,
  subtitle,
  className = '',
  style = {},
  alt = 'Operix Industrial AI'
}) {
  const { isDark } = useTheme();
  const { t, isArabic } = useLanguage();
  const currentLogo = isDark ? logoDark : logoLight;
  const resolvedSubtitle = subtitle !== undefined ? subtitle : t('nav.brandTagline');

  return (
    <div
      className={`operix-brand-unit ${className}`}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '12px',
        textDecoration: 'none',
        ...style
      }}
    >
      <div
        className="operix-logo-img-wrapper"
        style={{
          width: typeof size === 'number' ? `${size}px` : size,
          height: typeof size === 'number' ? `${size}px` : size,
          borderRadius: typeof size === 'number' && size >= 48 ? '12px' : '9px',
          overflow: 'hidden',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          boxShadow: isDark
            ? '0 0 16px rgba(34, 211, 238, 0.24), 0 2px 6px rgba(0, 0, 0, 0.5)'
            : '0 2px 6px rgba(15, 23, 42, 0.08)',
          border: isDark
            ? '1px solid rgba(34, 211, 238, 0.35)'
            : '1px solid rgba(226, 232, 240, 0.9)',
          backgroundColor: isDark ? '#0B1220' : '#F1F5F9',
          flexShrink: 0,
          transition: 'border-color 0.2s ease, box-shadow 0.2s ease'
        }}
      >
        <img
          src={currentLogo}
          alt={alt}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'contain',
            aspectRatio: '1 / 1',
            display: 'block'
          }}
        />
      </div>

      {showText && (
        <div className="brand-title-group" style={{ display: 'flex', flexDirection: 'column' }}>
          <span
            className="brand-name"
            style={{
              fontSize: typeof size === 'number' && size >= 48 ? '24px' : '19px',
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
                fontSize: typeof size === 'number' && size >= 48 ? '11px' : '10px',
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
