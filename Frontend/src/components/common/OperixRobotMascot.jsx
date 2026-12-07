import React from 'react';

/**
 * Futuristic Industrial AI Safety Robot Mascot (SVG)
 * Animated floating hover + glowing cyan visor for the AI Assistant welcome stage.
 */
export default function OperixRobotMascot({ size = 112 }) {
  return (
    <div className="operix-robot-wrap" style={{ width: size, height: size }}>
      <div className="operix-robot-halo" aria-hidden="true" />
      <svg
        viewBox="0 0 120 120"
        width={size}
        height={size}
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="operix-robot-svg"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="botBodyGrad" x1="25" y1="20" x2="95" y2="105" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#334155" />
            <stop offset="55%" stopColor="#1E293B" />
            <stop offset="100%" stopColor="#0F172A" />
          </linearGradient>
          <linearGradient id="botVisorGrad" x1="34" y1="42" x2="86" y2="62" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#082F49" />
            <stop offset="100%" stopColor="#0F172A" />
          </linearGradient>
          <linearGradient id="botAccent" x1="30" y1="15" x2="90" y2="95" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#38BDF8" />
            <stop offset="100%" stopColor="#06B6D4" />
          </linearGradient>
        </defs>

        {/* Ground Shadow */}
        <ellipse cx="60" cy="111" rx="26" ry="5" fill="rgba(6, 182, 212, 0.2)" />

        {/* Antenna */}
        <line x1="60" y1="16" x2="60" y2="27" stroke="url(#botAccent)" strokeWidth="2.8" strokeLinecap="round" />
        <circle cx="60" cy="13" r="4.5" fill="#22D3EE" />
        <circle cx="60" cy="13" r="8" stroke="rgba(34, 211, 238, 0.45)" strokeWidth="1.2" strokeDasharray="2 2" />

        {/* Side Ear Pods / Sensors */}
        <rect x="21" y="45" width="8" height="20" rx="4" fill="#1E293B" stroke="#38BDF8" strokeWidth="1.6" />
        <rect x="91" y="45" width="8" height="20" rx="4" fill="#1E293B" stroke="#38BDF8" strokeWidth="1.6" />

        {/* Robot Head */}
        <rect
          x="28"
          y="27"
          width="64"
          height="46"
          rx="18"
          fill="url(#botBodyGrad)"
          stroke="rgba(56, 189, 248, 0.55)"
          strokeWidth="2"
        />

        {/* Metallic Highlight */}
        <path d="M40 31 H80" stroke="rgba(255, 255, 255, 0.22)" strokeWidth="2" strokeLinecap="round" />

        {/* Glowing Visor */}
        <rect
          x="35"
          y="39"
          width="50"
          height="24"
          rx="11"
          fill="url(#botVisorGrad)"
          stroke="rgba(34, 211, 238, 0.45)"
          strokeWidth="1.4"
        />

        {/* Expressive Glowing Cyan Eyes */}
        <rect x="45" y="46" width="8" height="10" rx="4" fill="#22D3EE" className="operix-robot-eye" />
        <rect x="67" y="46" width="8" height="10" rx="4" fill="#22D3EE" className="operix-robot-eye" />
        <circle cx="48" cy="49" r="1.6" fill="#FFFFFF" />
        <circle cx="70" cy="49" r="1.6" fill="#FFFFFF" />

        {/* Subtle AI Smile / Voice Wave */}
        <path d="M53 58 Q60 61 67 58" stroke="#38BDF8" strokeWidth="1.8" strokeLinecap="round" opacity="0.85" />

        {/* Neck Connector */}
        <rect x="52" y="73" width="16" height="6" rx="2" fill="#334155" />

        {/* Chest / Shoulders Chassis */}
        <path
          d="M34 83 C34 79 38 78 44 78 H76 C82 78 86 79 86 83 L89 98 C89 102 85 105 80 105 H40 C35 105 31 102 31 98 Z"
          fill="url(#botBodyGrad)"
          stroke="rgba(56, 189, 248, 0.45)"
          strokeWidth="1.8"
        />

        {/* Chest AI Core */}
        <circle cx="60" cy="91.5" r="7.5" fill="#082F49" stroke="#22D3EE" strokeWidth="1.6" />
        <circle cx="60" cy="91.5" r="3.2" fill="#22D3EE" />

        {/* Floating Left & Right Arms */}
        <rect x="19" y="81" width="9" height="18" rx="4.5" fill="#1E293B" stroke="rgba(56, 189, 248, 0.45)" strokeWidth="1.5" />
        <rect x="92" y="81" width="9" height="18" rx="4.5" fill="#1E293B" stroke="rgba(56, 189, 248, 0.45)" strokeWidth="1.5" />
      </svg>
    </div>
  );
}

/**
 * Compact Robot Avatar for Chat Message Headers & Typing Indicator
 */
export function OperixRobotAvatar({ size = 22 }) {
  return (
    <span
      style={{
        width: size,
        height: size,
        borderRadius: '8px',
        background: 'linear-gradient(135deg, #0E7490 0%, #0284C7 100%)',
        border: '1px solid rgba(34, 211, 238, 0.45)',
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
        boxShadow: '0 2px 8px rgba(6, 182, 212, 0.25)'
      }}
      aria-hidden="true"
    >
      <svg width={size * 0.68} height={size * 0.68} viewBox="0 0 24 24" fill="none">
        <rect x="4" y="6" width="16" height="12" rx="5" fill="#0F172A" stroke="#BAE6FD" strokeWidth="1.6" />
        <circle cx="9.5" cy="12" r="1.5" fill="#22D3EE" />
        <circle cx="14.5" cy="12" r="1.5" fill="#22D3EE" />
        <line x1="12" y1="3" x2="12" y2="6" stroke="#BAE6FD" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
    </span>
  );
}
