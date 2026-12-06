import React, { useEffect, useState } from 'react';
import Logo from './Logo';

const STATUS_STEPS = [
  'Authenticating workspace session...',
  'Syncing live camera & safety telemetry...',
  'Your smart safety command center is ready.'
];

export default function LoginSplash({ user, onDone }) {
  const [stepIdx, setStepIdx] = useState(0);
  const [exiting, setExiting] = useState(false);

  const fullName = user?.name || user?.full_name || 'Operator';
  const firstName = String(fullName).trim().split(/\s+/)[0] || 'Operator';
  const roleLabel = user?.role || 'Workspace Member';

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced) {
      const quickDone = setTimeout(() => onDone?.(), 350);
      return () => clearTimeout(quickDone);
    }

    const t1 = setTimeout(() => setStepIdx(1), 480);
    const t2 = setTimeout(() => setStepIdx(2), 1080);
    const tExit = setTimeout(() => setExiting(true), 1550);
    const tDone = setTimeout(() => onDone?.(), 1950);

    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(tExit);
      clearTimeout(tDone);
    };
  }, [onDone]);

  return (
    <div
      className={`operix-login-splash ${exiting ? 'exiting' : ''}`}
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

        <div className="operix-splash-eyebrow">WELCOME TO OPERIX</div>

        <div className="operix-splash-greeting">
          Welcome back, <strong>{firstName}</strong>
        </div>

        <p className="operix-splash-welcome-sub" style={{ marginBottom: '0.85rem' }}>
          Real-time vision analytics and factory safety controls initialized for your shift.
        </p>

        <div className="operix-splash-role-pill">{roleLabel}</div>

        <div className="operix-splash-progress-track">
          <div className="operix-splash-progress-fill" />
        </div>

        <div className="operix-splash-status">{STATUS_STEPS[stepIdx]}</div>
      </div>
    </div>
  );
}
