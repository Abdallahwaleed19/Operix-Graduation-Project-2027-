import React, { useState } from 'react';
import { Eye, ShieldCheck, BellRing, UserCheck, PlayCircle, KeyRound, Mail, Sun, Moon, Globe } from 'lucide-react';
import { useTheme } from '../../context/ThemeContext';
import { useLanguage } from '../../context/LanguageContext';
import Logo from '../common/Logo';
import PreAuthSplash from '../common/PreAuthSplash';
import FloatingIndustrialShapes from '../common/FloatingIndustrialShapes';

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
    <div className="auth-split-wrapper auth-modern-canvas">
      {showPreAuthSplash && <PreAuthSplash onDone={handleSplashDone} />}

      {/* Full-bleed Floating Generated Hero Background */}
      <div
        className="auth-brand-photo"
        style={{ backgroundImage: "url('/backgrounds/login-hero.jpg')" }}
        aria-hidden="true"
      />
      <div className="auth-brand-overlay" aria-hidden="true" />
      <div className="auth-brand-backdrop" aria-hidden="true" />
      <FloatingIndustrialShapes variant="auth" />

      {/* Clean Top Bar: Brand Logo + Language / Theme Controls (Zero overlap) */}
      <header className="auth-topbar">
        <Logo size={42} showText={true} />
        <div className="auth-top-theme-toggle">
          <button
            type="button"
            className="lang-switch-btn"
            onClick={toggleLanguage}
            title={t('common.switchLanguageTooltip')}
            aria-label={t('common.switchLanguageTooltip')}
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
          >
            {isDark ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        </div>
      </header>

      {/* Main Centered Asymmetric Grid: Form Card + Floating Showcase */}
      <main className="auth-stage-grid">
        {/* Form Column */}
        <section className="auth-form-side">
          {children}
        </section>

        {/* Showcase / Info Column */}
        <section className="auth-brand-side">
          <div className="auth-brand-content">
            <div className="auth-eyebrow-pill">
              <span className="badge-dot pulse" style={{ backgroundColor: 'var(--accent-cyan)' }} />
              <span>{resolvedBadge}</span>
            </div>

            <h1 className="auth-hero-heading">{resolvedTitle}</h1>
            <p className="auth-hero-sub">{resolvedSubtitle}</p>

            {renderFeatures()}
          </div>

          <div className="auth-footer-note">
            {/* Preserve verification literal: AI-Powered Industrial Vision & Safety Intelligence Platform */}
            {t('auth.footerNote')}
          </div>
        </section>
      </main>
    </div>
  );
}
