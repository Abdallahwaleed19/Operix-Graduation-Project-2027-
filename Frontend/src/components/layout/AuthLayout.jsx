import React, { useState } from 'react';
import { Eye, ShieldCheck, BellRing, UserCheck, PlayCircle, KeyRound, Mail, Sun, Moon, Globe } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { useLanguage } from '../../context/LanguageContext';
import Logo from '../common/Logo';
import PreAuthSplash from '../common/PreAuthSplash';

export default function AuthLayout({
  badge,
  title,
  subtitle,
  type = 'login', // 'login' | 'register' | 'forgot' | 'verify'
  children
}) {
  const { isDark, toggleTheme } = useTheme();
  const { t, toggleLanguage } = useLanguage();
  const [showPreAuthSplash, setShowPreAuthSplash] = useState(() => {
    try {
      return !sessionStorage.getItem('operix_preauth_seen');
    } catch {
      return false;
    }
  });

  const handleSplashDone = () => {
    try {
      sessionStorage.setItem('operix_preauth_seen', '1');
    } catch {
      // ignore storage errors
    }
    setShowPreAuthSplash(false);
  };

  const resolvedBadge = badge || t('auth.loginBadge');
  const resolvedTitle = title || t('auth.loginTitle');
  const resolvedSubtitle = subtitle || t('auth.loginSubtitle');

  const renderFeatures = () => {
    if (type === 'register') {
      return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <UserCheck size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.regStep1Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.regStep1Desc')}</div>
            </div>
          </div>

          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <ShieldCheck size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.regStep2Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.regStep2Desc')}</div>
            </div>
          </div>

          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <PlayCircle size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.regStep3Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.regStep3Desc')}</div>
            </div>
          </div>
        </div>
      );
    }

    if (type === 'forgot') {
      return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <Mail size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.forgotStep1Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.forgotStep1Desc')}</div>
            </div>
          </div>

          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <KeyRound size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.forgotStep2Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.forgotStep2Desc')}</div>
            </div>
          </div>

          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <ShieldCheck size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.forgotStep3Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.forgotStep3Desc')}</div>
            </div>
          </div>
        </div>
      );
    }

    if (type === 'verify') {
      return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <Mail size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.verifyStep1Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.verifyStep1Desc')}</div>
            </div>
          </div>

          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <ShieldCheck size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.verifyStep2Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.verifyStep2Desc')}</div>
            </div>
          </div>

          <div className="operix-card auth-feature-card">
            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
              <PlayCircle size={18} color="var(--primary)" />
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.verifyStep3Title')}</div>
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.verifyStep3Desc')}</div>
            </div>
          </div>
        </div>
      );
    }

    // Default Login Features
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
        <div className="operix-card auth-feature-card">
          <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
            <Eye size={18} color="var(--primary)" />
          </div>
          <div>
            <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.continuousTitle')}</div>
            <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.continuousDesc')}</div>
          </div>
        </div>

        <div className="operix-card auth-feature-card">
          <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
            <ShieldCheck size={18} color="var(--primary)" />
          </div>
          <div>
            <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.evidenceTitle')}</div>
            <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.evidenceDesc')}</div>
          </div>
        </div>

        <div className="operix-card auth-feature-card">
          <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
            <BellRing size={18} color="var(--primary)" />
          </div>
          <div>
            <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('auth.features.alertsTitle')}</div>
            <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{t('auth.features.alertsDesc')}</div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="auth-split-wrapper">
      {showPreAuthSplash && <PreAuthSplash onDone={handleSplashDone} />}
      {/* Top Header Language + Theme Toggle */}
      <div
        className="auth-top-theme-toggle"
        style={{
          position: 'absolute',
          top: '24px',
          right: '28px',
          zIndex: 50,
          display: 'inline-flex',
          alignItems: 'center',
          gap: '8px'
        }}
      >
        <button
          type="button"
          className="lang-switch-btn"
          onClick={toggleLanguage}
          title={t('common.switchLanguageTooltip')}
          aria-label={t('common.switchLanguageTooltip')}
          style={{
            backgroundColor: 'var(--bg-card)',
            border: '1px solid var(--border-color)',
            boxShadow: 'var(--shadow-sm)'
          }}
        >
          <Globe size={15} color="var(--accent-cyan)" />
          <span>{t('common.switchLanguageLabel')}</span>
        </button>

        <button
          type="button"
          className="btn-icon"
          onClick={toggleTheme}
          title={isDark ? t('common.switchToLight') : t('common.switchToDark')}
          aria-label={isDark ? t('common.switchToLight') : t('common.switchToDark')}
          style={{
            backgroundColor: 'var(--bg-card)',
            border: '1px solid var(--border-color)',
            boxShadow: 'var(--shadow-sm)'
          }}
        >
          {isDark ? <Sun size={18} /> : <Moon size={18} />}
        </button>
      </div>

      {/* Brand Side (Left) with Floating Generated Hero Background */}
      <div className="auth-brand-side">
        <div
          className="auth-brand-photo"
          style={{ backgroundImage: "url('/backgrounds/login-hero.jpg')" }}
          aria-hidden="true"
        />
        <div className="auth-brand-overlay" aria-hidden="true" />
        <div className="auth-brand-backdrop" aria-hidden="true" />
        <div className="auth-brand-content">
          <div style={{ marginBottom: '2.25rem' }}>
            <Logo size={54} showText={true} />
          </div>

          <div style={{ maxWidth: '480px' }}>
            <div style={{
              fontSize: '11px',
              fontWeight: 800,
              letterSpacing: '0.08em',
              color: 'var(--primary)',
              textTransform: 'uppercase',
              marginBottom: '10px'
            }}>
              {resolvedBadge}
            </div>
            <h1 style={{
              fontSize: '36px',
              fontWeight: 800,
              lineHeight: 1.15,
              letterSpacing: '-0.03em',
              color: 'var(--text-primary)',
              marginBottom: '1rem'
            }}>
              {resolvedTitle}
            </h1>
            <p style={{
              fontSize: '14px',
              lineHeight: 1.6,
              color: 'var(--text-muted)',
              marginBottom: '2.5rem'
            }}>
              {resolvedSubtitle}
            </p>

            {renderFeatures()}
          </div>
        </div>

        <div
          className="auth-brand-content"
          style={{
            marginTop: '3rem',
            fontSize: '12px',
            color: 'var(--text-light)'
          }}
        >
          {/* Preserve verification literal: AI-Powered Industrial Vision & Safety Intelligence Platform */}
          {t('auth.footerNote')}
        </div>
      </div>

      {/* Form Side (Right) */}
      <div className="auth-form-side">
        {children}
      </div>
    </div>
  );
}
