import React from 'react';
import {
  Cpu,
  Video,
  AlertTriangle,
  Bot,
  BarChart2,
  Thermometer,
  FileText,
  Sliders,
  Settings,
  User,
  ShieldAlert
} from 'lucide-react';

const THEME_CONFIG = {
  dashboard: {
    eyebrow: 'SMART FACTORY COMMAND',
    icon: Cpu,
    title: 'Industrial AI Safety Overview',
    description: 'Real-time safety telemetry, computer vision surveillance, and operational health across the plant floor.'
  },
  monitoring: {
    eyebrow: 'SURVEILLANCE CONTROL ROOM',
    icon: Video,
    title: 'Live Vision & WebRTC Streams',
    description: 'Low-latency CCTV and thermal camera feeds with live AI event detection and stream health tracking.'
  },
  incidents: {
    eyebrow: 'SAFETY RESPONSE CONSOLE',
    icon: AlertTriangle,
    title: 'Incidents & Evidence Register',
    description: 'Triage safety violations, verify cryptographic evidence integrity, and document corrective actions.'
  },
  assistant: {
    eyebrow: 'HYBRID RAG INTELLIGENCE',
    icon: Bot,
    title: 'Operix AI Safety Assistant',
    description: 'Grounded safety insights, citation-backed incident diagnostics, and role-authorized operational actions.'
  },
  analytics: {
    eyebrow: 'WORKFORCE & SAFETY TELEMETRY',
    icon: BarChart2,
    title: 'Workforce & Coverage Analytics',
    description: 'Operational incident trends, camera uptime ratios, and role-authorized performance summaries.'
  },
  thermal: {
    eyebrow: 'THERMAL & ENVIRONMENTAL SENSORS',
    icon: Thermometer,
    title: 'Thermal & Hazard Monitoring',
    description: 'Real-time infrared zone telemetry and connected environmental sensor readings.'
  },
  reports: {
    eyebrow: 'EXECUTIVE AUDIT & COMPLIANCE',
    icon: FileText,
    title: 'Automated Safety Reports',
    description: 'Generate and export verified PDF and Excel safety compliance and uptime dossiers.'
  },
  rules: {
    eyebrow: 'AUTOMATION & GEOFENCE ENGINE',
    icon: Sliders,
    title: 'Safety Rules & Policies',
    description: 'Configure real-time AI detection policies, severity thresholds, and automated alerting triggers.'
  },
  settings: {
    eyebrow: 'PLATFORM ADMINISTRATION',
    icon: Settings,
    title: 'Workspace & Hardware Config',
    description: 'Manage edge agents, cameras, environmental sensors, factory policies, and RBAC memberships.'
  },
  profile: {
    eyebrow: 'IDENTITY & AUTHORIZATION',
    icon: User,
    title: 'Operator Profile & Permissions',
    description: 'Active factory assignment, security credentials, and backend-enforced role capabilities.'
  },
  security: {
    eyebrow: 'ACCESS CONTROL GUARD',
    icon: ShieldAlert,
    title: 'Restricted Administrative Area',
    description: 'Role-based security boundaries protect sensitive plant configurations and audit logs.'
  }
};

function BannerSvgArt({ theme }) {
  switch (theme) {
    case 'monitoring':
      return (
        <svg viewBox="0 0 340 130" width="100%" height="100%" fill="none" aria-hidden="true">
          {/* Surveillance Control Room Reticle & Camera Array */}
          <rect x="24" y="18" width="118" height="72" rx="8" stroke="rgba(34,211,238,0.4)" strokeWidth="1.2" fill="rgba(15,23,42,0.55)" />
          <rect x="154" y="18" width="118" height="72" rx="8" stroke="rgba(34,197,94,0.4)" strokeWidth="1.2" fill="rgba(15,23,42,0.55)" />
          <path d="M40 72 L64 48 L88 60 L122 36" stroke="#22D3EE" strokeWidth="1.8" strokeLinecap="round" />
          <circle cx="176" cy="54" r="18" stroke="#22D3EE" strokeWidth="1.2" strokeDasharray="4 4" />
          <circle cx="176" cy="54" r="7" fill="rgba(34,211,238,0.28)" stroke="#22D3EE" strokeWidth="1.4" />
          <path d="M214 34 H254 M214 48 H246 M214 62 H258" stroke="rgba(148,163,184,0.45)" strokeWidth="2" strokeLinecap="round" />
          <circle cx="304" cy="40" r="18" className="banner-float-node" stroke="rgba(34,211,238,0.45)" strokeWidth="1.2" fill="rgba(34,211,238,0.08)" />
          <circle cx="304" cy="40" r="5" fill="#22C55E" />
          <path d="M20 108 H320" className="banner-conveyor-track" stroke="rgba(34,211,238,0.45)" strokeWidth="2" strokeLinecap="round" />
        </svg>
      );

    case 'incidents':
      return (
        <svg viewBox="0 0 340 130" width="100%" height="100%" fill="none" aria-hidden="true">
          {/* Warning Beacon & Incident Triage Pulse */}
          <path d="M22 92 H112 L134 50 L158 102 L182 28 L206 86 L228 62 L248 92 H324" stroke="#F59E0B" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          <polygon points="274,24 314,94 234,94" fill="rgba(239,68,68,0.14)" stroke="#EF4444" strokeWidth="1.6" strokeLinejoin="round" className="banner-float-node" />
          <line x1="274" y1="48" x2="274" y2="68" stroke="#FBBF24" strokeWidth="2.4" strokeLinecap="round" />
          <circle cx="274" cy="80" r="2.5" fill="#FBBF24" />
          <circle cx="72" cy="44" r="22" stroke="rgba(245,158,11,0.3)" strokeWidth="1.2" strokeDasharray="5 5" />
          <circle cx="72" cy="44" r="8" fill="rgba(239,68,68,0.28)" stroke="#EF4444" strokeWidth="1.2" />
        </svg>
      );

    case 'assistant':
      return (
        <svg viewBox="0 0 340 130" width="100%" height="100%" fill="none" aria-hidden="true">
          {/* Neural Network Graph & Cyan Synapses */}
          <line x1="58" y1="36" x2="148" y2="66" stroke="rgba(34,211,238,0.45)" strokeWidth="1.4" />
          <line x1="58" y1="96" x2="148" y2="66" stroke="rgba(34,211,238,0.45)" strokeWidth="1.4" />
          <line x1="148" y1="66" x2="236" y2="34" stroke="rgba(59,130,246,0.55)" strokeWidth="1.5" />
          <line x1="148" y1="66" x2="246" y2="92" stroke="rgba(34,211,238,0.55)" strokeWidth="1.5" />
          <line x1="236" y1="34" x2="302" y2="64" stroke="rgba(34,211,238,0.6)" strokeWidth="1.5" />
          <line x1="246" y1="92" x2="302" y2="64" stroke="rgba(59,130,246,0.6)" strokeWidth="1.5" />
          <circle cx="58" cy="36" r="9" fill="rgba(34,211,238,0.16)" stroke="#22D3EE" strokeWidth="1.5" />
          <circle cx="58" cy="96" r="9" fill="rgba(59,130,246,0.18)" stroke="#3B82F6" strokeWidth="1.5" />
          <circle cx="148" cy="66" r="18" className="banner-float-node" fill="rgba(6,182,212,0.2)" stroke="#22D3EE" strokeWidth="1.8" />
          <circle cx="148" cy="66" r="6" fill="#22D3EE" />
          <circle cx="236" cy="34" r="11" fill="rgba(59,130,246,0.2)" stroke="#3B82F6" strokeWidth="1.5" />
          <circle cx="246" cy="92" r="10" fill="rgba(34,211,238,0.18)" stroke="#22D3EE" strokeWidth="1.5" />
          <circle cx="302" cy="64" r="13" className="banner-float-node" fill="rgba(34,211,238,0.22)" stroke="#22D3EE" strokeWidth="1.6" />
        </svg>
      );

    case 'analytics':
    case 'reports':
      return (
        <svg viewBox="0 0 340 130" width="100%" height="100%" fill="none" aria-hidden="true">
          {/* Glowing Telemetry Bar & Trend Architecture */}
          <rect x="44" y="68" width="22" height="38" rx="4" fill="rgba(34,211,238,0.25)" stroke="#22D3EE" strokeWidth="1.2" />
          <rect x="82" y="48" width="22" height="58" rx="4" fill="rgba(59,130,246,0.28)" stroke="#3B82F6" strokeWidth="1.2" />
          <rect x="120" y="56" width="22" height="50" rx="4" fill="rgba(34,211,238,0.3)" stroke="#22D3EE" strokeWidth="1.2" />
          <rect x="158" y="30" width="22" height="76" rx="4" fill="rgba(34,211,238,0.42)" stroke="#22D3EE" strokeWidth="1.4" />
          <path d="M40 44 L94 28 L142 38 L208 18 L296 34" stroke="#F59E0B" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx="208" cy="18" r="5" fill="#FBBF24" className="banner-float-node" />
          <rect x="220" y="50" width="92" height="56" rx="8" fill="rgba(15,23,42,0.55)" stroke="rgba(148,163,184,0.28)" strokeWidth="1.2" />
          <path d="M236 68 H294 M236 80 H282 M236 92 H270" stroke="rgba(34,211,238,0.6)" strokeWidth="2" strokeLinecap="round" />
        </svg>
      );

    case 'thermal':
      return (
        <svg viewBox="0 0 340 130" width="100%" height="100%" fill="none" aria-hidden="true">
          {/* Infrared Concentric Thermal Signature */}
          <circle cx="220" cy="65" r="46" stroke="rgba(239,68,68,0.35)" strokeWidth="1.4" strokeDasharray="6 4" />
          <circle cx="220" cy="65" r="30" fill="rgba(245,158,11,0.16)" stroke="#F59E0B" strokeWidth="1.5" />
          <circle cx="220" cy="65" r="14" className="banner-float-node" fill="rgba(239,68,68,0.35)" stroke="#EF4444" strokeWidth="1.6" />
          <path d="M36 92 Q 74 36, 114 70 T 174 44" stroke="#FBBF24" strokeWidth="2.2" strokeLinecap="round" />
          <rect x="34" y="104" width="130" height="8" rx="4" fill="url(#thermalGrad)" />
          <defs>
            <linearGradient id="thermalGrad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#06B6D4" />
              <stop offset="50%" stopColor="#F59E0B" />
              <stop offset="100%" stopColor="#EF4444" />
            </linearGradient>
          </defs>
        </svg>
      );

    case 'rules':
    case 'settings':
    case 'profile':
    case 'security':
      return (
        <svg viewBox="0 0 340 130" width="100%" height="100%" fill="none" aria-hidden="true">
          {/* Geometric Precision Circuit & Node Architecture */}
          <path d="M38 38 H120 L144 62 H214" stroke="rgba(34,211,238,0.45)" strokeWidth="1.5" strokeLinecap="round" />
          <path d="M62 94 H146 L172 68 H248" stroke="rgba(148,163,184,0.35)" strokeWidth="1.5" strokeLinecap="round" />
          <rect x="228" y="34" width="64" height="64" rx="14" className="banner-float-node" fill="rgba(34,211,238,0.1)" stroke="#22D3EE" strokeWidth="1.5" />
          <circle cx="260" cy="66" r="14" stroke="#F59E0B" strokeWidth="1.6" strokeDasharray="4 3" />
          <circle cx="260" cy="66" r="5" fill="#22D3EE" />
          <circle cx="38" cy="38" r="5" fill="#22D3EE" />
          <circle cx="62" cy="94" r="5" fill="#F59E0B" />
        </svg>
      );

    case 'dashboard':
    default:
      return (
        <svg viewBox="0 0 340 130" width="100%" height="100%" fill="none" aria-hidden="true">
          {/* Smart Factory Production Line & AI Telemetry Nodes */}
          <rect x="34" y="26" width="54" height="58" rx="6" fill="rgba(23,34,53,0.85)" stroke="rgba(34,211,238,0.42)" strokeWidth="1.4" />
          <rect x="116" y="18" width="68" height="66" rx="6" fill="rgba(23,34,53,0.85)" stroke="rgba(34,211,238,0.6)" strokeWidth="1.5" />
          <rect x="212" y="32" width="58" height="52" rx="6" fill="rgba(23,34,53,0.85)" stroke="rgba(245,158,11,0.5)" strokeWidth="1.4" />
          <path d="M46 42 H76 M46 54 H70" stroke="rgba(34,211,238,0.65)" strokeWidth="2" strokeLinecap="round" />
          <path d="M130 38 L146 52 L170 32" stroke="#22C55E" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          <circle cx="298" cy="40" r="16" className="banner-float-node" fill="rgba(34,211,238,0.14)" stroke="#22D3EE" strokeWidth="1.4" />
          <circle cx="298" cy="40" r="5" fill="#22D3EE" />
          {/* Animated Conveyor Line */}
          <path d="M18 102 H322" stroke="rgba(148,163,184,0.28)" strokeWidth="6" strokeLinecap="round" />
          <path d="M18 102 H322" className="banner-conveyor-track" stroke="#22D3EE" strokeWidth="2" strokeLinecap="round" />
        </svg>
      );
  }
}

/**
 * Reusable Atmospheric Industrial Page Banner
 * Renders a floating glassmorphic hero header at the top of major pages
 * with page-specific industrial telemetry SVG art, soft edge fades, and motion accessibility.
 */
export default function IndustrialPageBanner({
  theme = 'dashboard',
  eyebrow,
  title,
  description,
  badge,
  actions,
  compact = false,
  variant = 'hero',
  className = ''
}) {
  const cfg = THEME_CONFIG[theme] || THEME_CONFIG.dashboard;
  const Icon = cfg.icon;

  return (
    <section
      className={`industrial-banner theme-${theme} variant-${variant} ${compact ? 'compact' : ''} ${className}`}
      aria-label={title || cfg.title}
    >
      {/* Atmospheric Layers */}
      <div className="industrial-banner-grid" aria-hidden="true" />
      <div className="industrial-banner-orb" aria-hidden="true" />
      <div className="industrial-banner-orb secondary" aria-hidden="true" />
      <div className="industrial-banner-scanline" aria-hidden="true" />
      <div className="industrial-banner-fade" aria-hidden="true" />

      {/* Left/Start Content */}
      <div className="industrial-banner-content">
        <div className="industrial-banner-eyebrow">
          <Icon size={14} />
          <span>{eyebrow || cfg.eyebrow}</span>
        </div>

        <h2 className="industrial-banner-title">{title || cfg.title}</h2>

        {(description || cfg.description) && (
          <p className="industrial-banner-desc">{description || cfg.description}</p>
        )}

        {(badge || actions) && (
          <div className="industrial-banner-meta-row">
            {badge}
            {actions}
          </div>
        )}
      </div>

      {/* Right/End Integrated Industrial Visual */}
      <div className="industrial-banner-visual" aria-hidden="true">
        <BannerSvgArt theme={theme} />
      </div>
    </section>
  );
}
