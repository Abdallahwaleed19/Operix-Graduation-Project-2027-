import React, { useCallback, useState } from 'react';
import Logo from '../common/Logo';
import PreAuthSplash from '../common/PreAuthSplash';
import FloatingIndustrialShapes from '../common/FloatingIndustrialShapes';

export default function AuthLayout({
  type = 'login', // 'login' | 'register' | 'forgot' | 'verify'
  children
}) {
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

  // Subtle interactive spotlight that follows the pointer across the centered auth stage
  const handleStageMouseMove = useCallback((e) => {
    const el = e.currentTarget;
    const rect = el.getBoundingClientRect();
    const xPct = (((e.clientX - rect.left) / Math.max(rect.width, 1)) * 100).toFixed(1);
    const yPct = (((e.clientY - rect.top) / Math.max(rect.height, 1)) * 100).toFixed(1);
    el.style.setProperty('--auth-mx', `${xPct}%`);
    el.style.setProperty('--auth-my', `${yPct}%`);
  }, []);

  return (
    <div
      className={`auth-split-wrapper auth-modern-canvas auth-mode-${type}`}
      onMouseMove={handleStageMouseMove}
    >
      {showPreAuthSplash && <PreAuthSplash onDone={handleSplashDone} />}

      {/* Full-bleed Floating Generated Hero Background + Dynamic Ambient Orbs */}
      <div
        className="auth-brand-photo"
        style={{ backgroundImage: "url('/backgrounds/login-hero.jpg')" }}
        aria-hidden="true"
      />
      <div className="auth-brand-overlay" aria-hidden="true" />
      <div className="auth-brand-backdrop" aria-hidden="true" />
      <div className="auth-interactive-spotlight" aria-hidden="true" />
      <div className="auth-ambient-orb orb-cyan" aria-hidden="true" />
      <div className="auth-ambient-orb orb-emerald" aria-hidden="true" />
      <FloatingIndustrialShapes variant="auth" />

      {/* Minimal Top Brand Header (Zero distracting corner buttons) */}
      <header className="auth-topbar auth-topbar-minimal">
        <Logo size={42} showText={true} />
      </header>

      {/* Centered Cinematic Single-Stage Auth Form Canvas */}
      <main className="auth-stage-grid auth-stage-centered">
        <section className="auth-form-side">
          {children}
        </section>
      </main>
    </div>
  );
}
