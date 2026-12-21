import React from 'react';

/**
 * Animated Operix Brand Emblem Loader
 * - Outer precision industrial circuit-gear rotates smoothly around the center
 * - Inner Operix O-ring + ascending diagonal pulse arrow stay crisp and steady
 * - Uses currentColor so contrast adapts automatically across Light & Dark themes
 */
export default function OperixGearLoader({ size = 24, className = '' }) {
  return (
    <span
      className={`operix-gear-loader ${className}`}
      style={{ width: `${size}px`, height: `${size}px` }}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 64 64"
        width={size}
        height={size}
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="operix-gear-loader-svg"
      >
        {/* Outer rotating Operix gear + circuit pin nodes */}
        <g className="operix-gear-rotor">
          {/* 8 precision industrial gear teeth */}
          <path
            d="M28.5 3.5h7l1.3 5.2a22.5 22.5 0 0 1 5.4 2.2l4.7-2.8 5 5-2.8 4.7a22.5 22.5 0 0 1 2.2 5.4l5.2 1.3v7l-5.2 1.3a22.5 22.5 0 0 1-2.2 5.4l2.8 4.7-5 5-4.7-2.8a22.5 22.5 0 0 1-5.4 2.2l-1.3 5.2h-7l-1.3-5.2a22.5 22.5 0 0 1-5.4-2.2l-4.7 2.8-5-5 2.8-4.7a22.5 22.5 0 0 1-2.2-5.4L3.5 35.5v-7l5.2-1.3a22.5 22.5 0 0 1 2.2-5.4l-2.8-4.7 5-5 4.7 2.8a22.5 22.5 0 0 1 5.4-2.2l1.3-5.2Z"
            stroke="currentColor"
            strokeWidth="2.6"
            strokeLinejoin="round"
            fill="currentColor"
            fillOpacity="0.14"
          />
          {/* Circuit node pins mirroring the Operix gear mark */}
          <circle cx="32" cy="7.5" r="1.7" fill="currentColor" />
          <circle cx="56.5" cy="32" r="1.7" fill="currentColor" />
          <circle cx="32" cy="56.5" r="1.7" fill="currentColor" />
          <circle cx="7.5" cy="32" r="1.7" fill="currentColor" />
          <circle cx="15" cy="15" r="1.5" fill="currentColor" />
          <circle cx="49" cy="49" r="1.5" fill="currentColor" />
        </g>

        {/* Inner steady Operix O-ring & signature diagonal analytics/safety arrow */}
        <g className="operix-logo-core-mark">
          <circle
            cx="32"
            cy="32"
            r="14.5"
            stroke="currentColor"
            strokeWidth="4.2"
            strokeDasharray="68 24"
            strokeDashoffset="-10"
            strokeLinecap="round"
          />
          <path
            d="M17.5 46.5 L30.5 33.5 L35.5 38.5 L49.5 21.5"
            stroke="currentColor"
            strokeWidth="3.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M41.5 20.5 L51 19.5 L50 29"
            stroke="currentColor"
            strokeWidth="3.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      </svg>
    </span>
  );
}
