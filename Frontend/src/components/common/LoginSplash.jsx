import React, { useEffect, useState } from 'react';
import { CheckCircle2, ShieldCheck, Radio, Sparkles, Building2 } from 'lucide-react';
import Logo from './Logo';
import { useLanguage } from '../../context/LanguageContext';

function getTimeGreeting(isArabic) {
  const hour = new Date().getHours();
  if (hour >= 5 && hour < 12) {
    return isArabic ? 'صباح الخير' : 'Good morning';
  }
  if (hour >= 12 && hour < 18) {
    return isArabic ? 'مساء الخير' : 'Good afternoon';
  }
  return isArabic ? 'مساء الخير' : 'Good evening';
}

export default function LoginSplash({ user, onDone }) {
  const { isArabic, tRole } = useLanguage();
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

  const fullName = String(user?.name || user?.full_name || '').trim() || (isArabic ? 'عضو Operix' : 'Operix Operator');
  const avatarUrl = user?.avatar_url || null;
  const initials =
    user?.initials ||
    fullName
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((p) => p[0])
      .join('')
      .toUpperCase() ||
    'OP';
  const roleLabel = user?.role ? tRole(user.role) : (isArabic ? 'عضو مساحة العمل' : 'Workspace Member');
  const factoryLabel = user?.factory || user?.factory_name || '';
  const jobTitle = user?.job_title || '';
  const timeGreeting = getTimeGreeting(isArabic);

  const dismissNow = () => {
    setExiting(true);
    setTimeout(() => onDone?.(), 260);
  };

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced) {
      const quickDone = setTimeout(() => onDone?.(), 450);
      return () => clearTimeout(quickDone);
    }

    const t1 = setTimeout(() => setStepIdx(1), 620);
    const t2 = setTimeout(() => setStepIdx(2), 1320);
    const tExit = setTimeout(() => setExiting(true), 2300);
    const tDone = setTimeout(() => onDone?.(), 2680);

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
      aria-label={isArabic ? `أهلاً بك يا ${fullName}` : `Welcome back, ${fullName}`}
      onClick={dismissNow}
    >
      <div className="operix-splash-bg-photo" aria-hidden="true" />
      <div className="operix-splash-aurora a1" aria-hidden="true" />
      <div className="operix-splash-aurora a2" aria-hidden="true" />
      <div className="operix-splash-grid" aria-hidden="true" />
      <div className="operix-splash-scanbeam" aria-hidden="true" />

      <div className="operix-splash-card" onClick={(e) => e.stopPropagation()}>
        <span className="splash-hud-corner tl" aria-hidden="true" />
        <span className="splash-hud-corner tr" aria-hidden="true" />
        <span className="splash-hud-corner bl" aria-hidden="true" />
        <span className="splash-hud-corner br" aria-hidden="true" />

        {/* Center Stage: User Profile Photo (or Stylized Initials) inside Animated HUD Ring + Operix Mini Badge */}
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
            <div className="operix-splash-avatar-ring">
              <div className="operix-splash-avatar-circle">
                {avatarUrl ? (
                  <img
                    src={avatarUrl}
                    alt={fullName}
                    className="operix-splash-avatar-img"
                  />
                ) : (
                  <span className="operix-splash-avatar-initials">{initials}</span>
                )}
              </div>
              <div className="operix-splash-brand-corner" title="Operix">
                <Logo size={24} showText={false} />
              </div>
            </div>
          </div>
        </div>

        <div className="operix-splash-eyebrow">
          <span className="splash-live-dot" />
          <span>{timeGreeting} · {isArabic ? 'مرحباً بك في أوبيريكس' : 'WELCOME TO OPERIX'}</span>
        </div>

        <div className="operix-splash-greeting">
          {isArabic ? (
            <>
              أهلاً بك يا <strong className="operix-splash-name-accent">{fullName}</strong>
            </>
          ) : (
            <>
              Welcome back, <strong className="operix-splash-name-accent">{fullName}</strong>
            </>
          )}
        </div>

        {jobTitle && <div className="operix-splash-jobtitle">{jobTitle}</div>}

        <div className="operix-splash-identity-pills">
          <div className="operix-splash-role-pill">{roleLabel}</div>
          {factoryLabel && (
            <div className="operix-splash-factory-pill">
              <Building2 size={12} />
              <span>{factoryLabel}</span>
            </div>
          )}
        </div>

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
          <div className="operix-splash-progress-fill operix-splash-progress-2300" />
        </div>

        <div className="operix-splash-status">{statusSteps[stepIdx]}</div>
      </div>
    </div>
  );
}
