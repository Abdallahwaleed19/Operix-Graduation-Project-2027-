import React, { useEffect, useState } from 'react';
import { CheckCircle2, Cpu, ShieldCheck, Radio, ArrowRight } from 'lucide-react';
import Logo from './Logo';
import { useLanguage } from '../../context/LanguageContext';

export default function PreAuthSplash({ onDone }) {
  const { isArabic } = useLanguage();
  const [exiting, setExiting] = useState(false);
  const [bootStage, setBootStage] = useState(0);

  const dismiss = () => {
    setExiting(true);
    setTimeout(() => onDone?.(), 340);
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

    const t1 = setTimeout(() => setBootStage(1), 320);
    const t2 = setTimeout(() => setBootStage(2), 780);
    const t3 = setTimeout(() => setBootStage(3), 1240);
    const tExit = setTimeout(() => setExiting(true), 1900);
    const tDone = setTimeout(() => onDone?.(), 2260);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(t3);
      clearTimeout(tExit);
      clearTimeout(tDone);
    };
  }, [onDone]);

  const modules = [
    { icon: Cpu, label: isArabic ? 'رؤية GPU الفورية' : 'GPU Vision AI' },
    { icon: ShieldCheck, label: isArabic ? 'عزل RLS الآمن' : 'Zero-Trust RLS' },
    { icon: Radio, label: isArabic ? 'بث WebRTC حي' : 'Live WebRTC' },
  ];

  return (
    <div
      className={`operix-login-splash preauth ${exiting ? 'exiting' : ''}`}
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
            <circle cx="80" cy="80" r="74" fill="none" stroke="url(#opxHudGrad)" strokeWidth="1.6" strokeDasharray="36 14 8 14" strokeLinecap="round" />
            <defs>
              <linearGradient id="opxHudGrad" x1="0%" y1="0%" x2="100%" y2="100%">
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
          <span>{isArabic ? 'منصة السلامة الصناعية الذكية' : 'INDUSTRIAL AI SAFETY COMMAND'}</span>
        </div>

        <h1 className="operix-splash-welcome-heading">
          {isArabic ? 'مرحباً بك في أوبيريكس' : 'OPERIX'}
        </h1>

        <p className="operix-splash-welcome-sub">
          {isArabic
            ? 'رؤية حاسوبية لحظية، كشف المخاطر الفوري، وإدارة موحدة لسلامة المصانع.'
            : 'Real-time computer vision, instant hazard intelligence, and unified plant safety.'}
        </p>

        <div className="operix-splash-modules">
          {modules.map((mod, idx) => {
            const Icon = mod.icon;
            const ready = bootStage >= idx + 1;
            return (
              <div key={mod.label} className={`operix-splash-chip ${ready ? 'ready' : ''}`}>
                {ready ? <CheckCircle2 size={13} /> : <Icon size={13} />}
                <span>{mod.label}</span>
              </div>
            );
          })}
        </div>

        <div className="operix-splash-progress-track">
          <div className="operix-splash-progress-fill" />
        </div>

        <button
          type="button"
          className="operix-splash-skip-btn"
          onClick={dismiss}
        >
          <span>{isArabic ? 'الدخول إلى مساحة العمل' : 'Enter Workspace'}</span>
          <ArrowRight size={14} className="rtl-flip-icon" />
        </button>
      </div>
    </div>
  );
}
