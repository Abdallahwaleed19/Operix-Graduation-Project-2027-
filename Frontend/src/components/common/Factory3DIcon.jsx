import React from 'react';

/**
 * Isometric 3D Factory & Industrial AI Safety SVG Icon
 * Used in empty states on Dashboard (Incidents timeline & Recent incidents).
 */
export default function Factory3DIcon({ size = 56, variant = 'factory' }) {
  const accent = variant === 'safety' ? '#10B981' : '#06B6D4';
  const accentSoft = variant === 'safety' ? 'rgba(16, 185, 129, 0.22)' : 'rgba(6, 182, 212, 0.22)';

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 80 80"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      style={{
        filter: `drop-shadow(0 8px 14px ${accentSoft})`,
        flexShrink: 0
      }}
    >
      <defs>
        <linearGradient id={`f3d-left-${variant}`} x1="14" y1="30" x2="40" y2="66" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#334155" />
          <stop offset="100%" stopColor="#1E293B" />
        </linearGradient>
        <linearGradient id={`f3d-right-${variant}`} x1="40" y1="30" x2="66" y2="66" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#1E293B" />
          <stop offset="100%" stopColor="#0F172A" />
        </linearGradient>
        <linearGradient id={`f3d-roof-${variant}`} x1="16" y1="22" x2="64" y2="42" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor={accent} />
          <stop offset="100%" stopColor="#0284C7" />
        </linearGradient>
      </defs>

      {/* Soft Isometric Floor Shadow */}
      <ellipse cx="40" cy="68" rx="26" ry="6" fill={accentSoft} />

      {/* Rear Smokestacks (3D Cylinders) */}
      <rect x="21" y="13" width="6" height="18" rx="2" fill="#475569" />
      <ellipse cx="24" cy="13" rx="3" ry="1.3" fill="#94A3B8" />
      <rect x="31" y="16" width="5.5" height="15" rx="2" fill="#334155" />
      <ellipse cx="33.75" cy="16" rx="2.75" ry="1.2" fill="#64748B" />

      {/* Floating AI Signal Ring above stack */}
      <circle cx="24" cy="8.5" r="2.2" fill={accent} opacity="0.85" />
      <circle cx="24" cy="8.5" r="4.5" stroke={accent} strokeWidth="1" strokeDasharray="2 2" opacity="0.6" />

      {/* Left Isometric Wall */}
      <path d="M14 38 L40 50 L40 66 L14 54 Z" fill={`url(#f3d-left-${variant})`} stroke="rgba(148,163,184,0.28)" strokeWidth="0.9" />

      {/* Right Isometric Wall */}
      <path d="M40 50 L66 38 L66 54 L40 66 Z" fill={`url(#f3d-right-${variant})`} stroke="rgba(148,163,184,0.22)" strokeWidth="0.9" />

      {/* Sawtooth 3D Industrial Roof */}
      <path d="M14 38 L27 26 L40 36 L53 24 L66 38 L40 50 Z" fill={`url(#f3d-roof-${variant})`} stroke="rgba(255,255,255,0.25)" strokeWidth="0.9" strokeLinejoin="round" />
      <path d="M27 26 L27 38 L40 50 L40 36 Z" fill="rgba(255,255,255,0.12)" />

      {/* Glowing 3D Factory Windows (Left Wall) */}
      <polygon points="19,44 24,46.4 24,51 19,48.6" fill={accent} opacity="0.9" />
      <polygon points="28,48.3 33,50.7 33,55.3 28,52.9" fill={accent} opacity="0.9" />

      {/* Glowing 3D Bay Door & Windows (Right Wall) */}
      <polygon points="46,51.5 52,48.7 52,60.3 46,63.2" fill="#0EA5E9" opacity="0.35" stroke={accent} strokeWidth="0.8" />
      <polygon points="56,46.8 61,44.5 61,49.2 56,51.5" fill={accent} opacity="0.85" />
    </svg>
  );
}
