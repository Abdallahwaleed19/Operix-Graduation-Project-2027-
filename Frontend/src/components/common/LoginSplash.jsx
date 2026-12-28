import React, { useEffect, useState } from 'react';
import { CheckCircle2, ShieldCheck, Radio, Sparkles } from 'lucide-react';
import Logo from './Logo';
import { useLanguage } from '../../context/LanguageContext';

export default function LoginSplash({ user, onDone }) {
  const { isArabic } = useLanguage();
  const [stepIdx, setStepIdx] = useState(0);
  const [exiting, setExiting] = useState(false);

  const statusSteps = isArabic
    ? [
        'جاري التحقق من جلسة المصنع الآمنة...',
        'مزامنة البث المباشر وقياسات السلامة...',
        'مركز التحكم الذكي جاهز للعمل.'
      ]
    : [
        'Authenticating workspace session...',
        'Syncing live camera & safety telemetry...',
        'Smart safety command center ready.'
      ];

  const fullName = user?.name || user?.full_name || (isArabic ? 'المشغل' : 'Operator');
  const firstName = String(fullName).trim().split(/\s+/)[0] || (isArabic ? 'المشغل' : 'Operator');
  const roleLabel = user?.role || (isArabic ? 'عضو مساحة العمل' : 'Workspace Member');

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced) {
      const quickDone = setTimeout(() => onDone?.(), 350);
      return () => clearTimeout(quickDone);
    }

    const t1 = setTimeout(() => setStepIdx(1), 460);
    const t2 = setTimeout(() => setStepIdx(2), 1020);
    const tExit = setTimeout(() => setExiting(true), 1600);
    const tDone = setTimeout(() => onDone?.(), 1960);

    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(tExit);
      clearTimeout(tDone);
    };
  }, [onDone]);

  const checks = [
    { icon: ShieldCheck, label: isArabic ? 'جلسة موثقة' : 'Session Verified' },
    { icon: Radio, label: isArabic ? 'بث مباشر' : 'Live Telemetry' },
    { icon: Sparkles, label: isArabic ? 'جاهز' : 'AI Ready' },
  ];

  return (
    <div
      className={`operix-login-splash ${exiting ? 'exiting' : ''}`}
      role="status"
      aria-live="polite"
      aria-label="Welcome to Operix"
    >
      <div className="operix-splash-bg-photo" aria-hidden="true" />
      <div className="operix-splash-aurora a1" aria-hidden="true" />
      <div className="operix-splash-aurora a2" aria-hidden="true" />
      <div className="operix-splash-grid" aria-hidden="true" />
      <div className="operix-splash-scanbeam" aria-hidden="true" />

      <div className="operix-splash-card">
        <span className="splash-hud-corner tl" aria-hidden="true" />
        <span className="splash-hud-corner tr" aria-hidden="true" />
        <span className="splash-hud-corner bl" aria-hidden="true" />
        <span className="splash-hud-corner br" aria-hidden="true" />

        <div className="operix-splash-logo-stage">
          <div className="operix-splash-halo" aria-hidden="true" />
          <svg className="operix-splash-hud-svg outer" viewBox="0 0 160 160" aria-hidden="true">
            <circle cx="80" cy="80" r="74" fill="none" stroke="url(#opxLoginHud)" strokeWidth="1.6" strokeDasharray="36 14 8 14" strokeLinecap="round" />
            <defs>
              <linearGradient id="opxLoginHud" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="#22D3EE" />
                <stop offset="50%" stopColor="#14D9A0" />
                <stop offset="100%" stopColor="#0EA5E9" stopOpacity="0.25" />
              </linearGradient>
            </defs>
          </svg>
          <svg className="operix-splash-hud-svg inner" viewBox="0 0 160 160" aria-hidden="true">
            <circle cx="80" cy="80" r="61" fill="none" stroke="#14D9A0" strokeOpacity="0.52" strokeWidth="1.4" strokeDasharray="18 28 4 16" strokeLinecap="round" />
          </svg>
          <div className="operix-splash-logo-core">
            <Logo size={88} showText={false} />
          </div>
        </div>

        <div className="operix-splash-eyebrow">
          <span className="splash-live-dot" />
          <span>{isArabic ? 'مرحباً بعودتك إلى أوبيريكس' : 'WELCOME TO OPERIX'}</span>
        </div>

        <div className="operix-splash-greeting">
          {isArabic ? (
            <>
              أهلاً بعودتك، <strong>{firstName}</strong>
            </>
          ) : (
            <>
              Welcome back, <strong>{firstName}</strong>
            </>
          )}
        </div>

        <div className="operix-splash-role-pill">{roleLabel}</div>

        <div className="operix-splash-modules">
          {checks.map((chk, idx) => {
            const Icon = chk.icon;
            const ready = stepIdx >= idx;
            return (
              <div key={chk.label} className={`operix-splash-chip ${ready ? 'ready' : ''}`}>
                {ready ? <CheckCircle2 size={13} /> : <Icon size={13} />}
                <span>{chk.label}</span>
              </div>
            );
          })}
        </div>

        <div className="operix-splash-progress-track">
          <div className="operix-splash-progress-fill" />
        </div>

        <div className="operix-splash-status">{statusSteps[stepIdx]}</div>
      </div>
    </div>
  );
}
