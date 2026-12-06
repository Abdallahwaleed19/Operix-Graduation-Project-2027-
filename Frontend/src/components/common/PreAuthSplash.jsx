import React, { useEffect, useState } from 'react';
import Logo from './Logo';

export default function PreAuthSplash({ onDone }) {
  const [exiting, setExiting] = useState(false);

  const dismiss = () => {
    setExiting(true);
    setTimeout(() => onDone?.(), 380);
  };

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced) {
      const quick = setTimeout(() => onDone?.(), 350);
      return () => clearTimeout(quick);
    }

    const tExit = setTimeout(() => setExiting(true), 1750);
    const tDone = setTimeout(() => onDone?.(), 2150);
    return () => {
      clearTimeout(tExit);
      clearTimeout(tDone);
    };
  }, [onDone]);

  return (
    <div
      className={`operix-login-splash preauth ${exiting ? 'exiting' : ''}`}
      role="status"
      aria-live="polite"
      aria-label="Welcome to Operix"
    >
      <div className="operix-splash-bg-photo" aria-hidden="true" />
      <div className="operix-splash-grid" aria-hidden="true" />
      <div className="operix-splash-glow" aria-hidden="true" />
      <div className="operix-splash-glow secondary" aria-hidden="true" />

      <div className="operix-splash-card">
        <div className="operix-splash-logo-stage">
          <div className="operix-splash-ring outer" aria-hidden="true" />
          <div className="operix-splash-ring inner" aria-hidden="true" />
          <div className="operix-splash-logo-core">
            <Logo size={72} showText={false} />
          </div>
        </div>

        <div className="operix-splash-eyebrow">INDUSTRIAL AI SAFETY PLATFORM</div>

        <h1 className="operix-splash-welcome-heading">Welcome to Operix</h1>

        <p className="operix-splash-welcome-sub">
          Intelligent factory vision, real-time hazard detection, and unified safety operations.
        </p>

        <div className="operix-splash-progress-track">
          <div className="operix-splash-progress-fill" />
        </div>

        <button
          type="button"
          className="operix-splash-skip-btn"
          onClick={dismiss}
        >
          Continue to Workspace →
        </button>
      </div>
    </div>
  );
}
