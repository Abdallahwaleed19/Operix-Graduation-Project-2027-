import React, { useEffect, useState } from 'react';
import Logo from './Logo';
import { useLanguage } from '../../context/LanguageContext';

export default function LoginSplash({ user, onDone }) {
  const [stepIdx, setStepIdx] = useState(0);
  const [exiting, setExiting] = useState(false);
  const { isArabic, tRole } = useLanguage();

  const statusSteps = isArabic
    ? [
        'جارٍ توثيق جلسة مساحة العمل...',
        'جارٍ مزامنة الكاميرات الحية وقياسات السلامة...',
        'مساحة العمل جاهزة'
      ]
    : [
        'Authenticating workspace session...',
        'Syncing live camera & safety telemetry...',
        'Workspace ready'
      ];

  const fullName = user?.name || user?.full_name || 'Operator';
  const firstName = String(fullName).trim().split(/\s+/)[0] || 'Operator';
  const roleLabel = tRole(user?.role || 'Workspace Member');

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced) {
      const quickDone = setTimeout(() => onDone?.(), 350);
      return () => clearTimeout(quickDone);
    }

    const t1 = setTimeout(() => setStepIdx(1), 450);
    const t2 = setTimeout(() => setStepIdx(2), 1050);
    const tExit = setTimeout(() => setExiting(true), 1450);
    const tDone = setTimeout(() => onDone?.(), 1820);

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
      aria-label="Loading Operix workspace"
    >
      <div className="operix-splash-grid" aria-hidden="true" />
      <div className="operix-splash-glow" aria-hidden="true" />

      <div className="operix-splash-card">
        <div className="operix-splash-logo-stage">
          <div className="operix-splash-ring outer" aria-hidden="true" />
          <div className="operix-splash-ring inner" aria-hidden="true" />
          <div className="operix-splash-logo-core">
            <Logo size={64} showText={false} />
          </div>
        </div>

        <div className="operix-splash-brand">
          <span className="operix-splash-title">{isArabic ? 'أوبيريكس' : 'Operix'}</span>
          <span className="operix-splash-badge">{isArabic ? 'ذكاء صناعي' : 'INDUSTRIAL AI'}</span>
        </div>

        <div className="operix-splash-greeting">
          {isArabic ? 'مرحبًا بعودتك، ' : 'Welcome back, '}<strong>{firstName}</strong>
        </div>

        <div className="operix-splash-role-pill">{roleLabel}</div>

        <div className="operix-splash-progress-track">
          <div className="operix-splash-progress-fill" />
        </div>

        <div className="operix-splash-status">{statusSteps[stepIdx]}</div>
      </div>
    </div>
  );
}
