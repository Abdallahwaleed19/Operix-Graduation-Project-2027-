import React, { useId } from 'react';

// Mathematically exact 12-tooth machined industrial gear (outer extruded rim & inner beveled face)
const OUTER_GEAR_PATH =
  'M 44.39 12.92 L 45.79 3.69 L 54.21 3.69 L 55.61 12.92 L 63.68 15.09 L 69.50 7.79 L 76.80 12.00 L 73.40 20.69 L 79.31 26.60 L 88.00 23.20 L 92.21 30.50 L 84.91 36.32 L 87.08 44.39 L 96.31 45.79 L 96.31 54.21 L 87.08 55.61 L 84.91 63.68 L 92.21 69.50 L 88.00 76.80 L 79.31 73.40 L 73.40 79.31 L 76.80 88.00 L 69.50 92.21 L 63.68 84.91 L 55.61 87.08 L 54.21 96.31 L 45.79 96.31 L 44.39 87.08 L 36.32 84.91 L 30.50 92.21 L 23.20 88.00 L 26.60 79.31 L 20.69 73.40 L 12.00 76.80 L 7.79 69.50 L 15.09 63.68 L 12.92 55.61 L 3.69 54.21 L 3.69 45.79 L 12.92 44.39 L 15.09 36.32 L 7.79 30.50 L 12.00 23.20 L 20.69 26.60 L 26.60 20.69 L 23.20 12.00 L 30.50 7.79 L 36.32 15.09 Z';

const INNER_GEAR_FACE_PATH =
  'M 45.27 14.51 L 46.60 5.83 L 53.40 5.83 L 54.73 14.51 L 63.64 16.90 L 69.14 10.05 L 75.03 13.45 L 71.84 21.64 L 78.36 28.16 L 86.55 24.97 L 89.95 30.86 L 83.10 36.36 L 85.49 45.27 L 94.17 46.60 L 94.17 53.40 L 85.49 54.73 L 83.10 63.64 L 89.95 69.14 L 86.55 75.03 L 78.36 71.84 L 71.84 78.36 L 75.03 86.55 L 69.14 89.95 L 63.64 83.10 L 54.73 85.49 L 53.40 94.17 L 46.60 94.17 L 45.27 85.49 L 36.36 83.10 L 30.86 89.95 L 24.97 86.55 L 28.16 78.36 L 21.64 71.84 L 13.45 75.03 L 10.05 69.14 L 16.90 63.64 L 14.51 54.73 L 5.83 53.40 L 5.83 46.60 L 14.51 45.27 L 16.90 36.36 L 10.05 30.86 L 13.45 24.97 L 21.64 28.16 L 28.16 21.64 L 24.97 13.45 L 30.86 10.05 L 36.36 16.90 Z';

const CIRCUIT_NODES = [
  { x1: 50, y1: 17.5, cx: 50, cy: 9.8 },
  { x1: 78.1, y1: 33.8, cx: 84.8, cy: 29.9 },
  { x1: 78.1, y1: 66.2, cx: 84.8, cy: 70.1 },
  { x1: 50, y1: 82.5, cx: 50, cy: 90.2 },
  { x1: 21.9, y1: 66.2, cx: 15.2, cy: 70.1 },
  { x1: 21.9, y1: 33.8, cx: 15.2, cy: 29.9 },
];

const BEARING_BALLS = [
  { cx: 50.0, cy: 23.0 },
  { cx: 69.1, cy: 30.9 },
  { cx: 77.0, cy: 50.0 },
  { cx: 69.1, cy: 69.1 },
  { cx: 50.0, cy: 77.0 },
  { cx: 30.9, cy: 69.1 },
  { cx: 23.0, cy: 50.0 },
  { cx: 30.9, cy: 30.9 },
];

/**
 * Photorealistic 3D Metallic Operix Gear Emblem Loader
 * - Luminous brushed silver-cyan-emerald 12-tooth machined industrial gear rotor
 * - Counter-rotating inner steel ball-bearing race for authentic mechanical motion
 * - Stationary 3D glossy Operix split O-ring + ascending chrome-mint safety pulse arrow
 * - Fixed top-left specular lighting highlight for realistic 3D metallic depth
 */
export default function OperixGearLoader({ size = 30, className = '' }) {
  const uid = useId().replace(/:/g, '');
  const id = (name) => `opx-${uid}-${name}`;

  return (
    <span
      className={`operix-gear-loader ${className}`}
      style={{ width: `${size}px`, height: `${size}px` }}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 100 100"
        width={size}
        height={size}
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="operix-gear-loader-svg"
      >
        <defs>
          {/* Chamfered 3D extruded dark-steel outer rim */}
          <linearGradient id={id('steelRim')} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#38BDF8" />
            <stop offset="35%" stopColor="#0E3A5C" />
            <stop offset="100%" stopColor="#061629" />
          </linearGradient>

          {/* Bright brushed metallic chrome → electric cyan → emerald gear face */}
          <linearGradient id={id('gearMetal')} x1="8%" y1="6%" x2="92%" y2="94%">
            <stop offset="0%" stopColor="#F0F9FF" />
            <stop offset="20%" stopColor="#7DD3FC" />
            <stop offset="48%" stopColor="#22D3EE" />
            <stop offset="76%" stopColor="#34D399" />
            <stop offset="100%" stopColor="#059669" />
          </linearGradient>

          {/* Recessed sapphire-gunmetal bearing chamber */}
          <radialGradient id={id('housing')} cx="38%" cy="34%" r="68%">
            <stop offset="0%" stopColor="#1E4B78" />
            <stop offset="58%" stopColor="#0C2340" />
            <stop offset="100%" stopColor="#061326" />
          </radialGradient>

          {/* Luminous 3D Cyan O-ring arc */}
          <linearGradient id={id('cyanArc')} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#F0F9FF" />
            <stop offset="35%" stopColor="#38BDF8" />
            <stop offset="100%" stopColor="#0284C7" />
          </linearGradient>

          {/* Luminous 3D Emerald O-ring arc */}
          <linearGradient id={id('emeraldArc')} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#A7F3D0" />
            <stop offset="45%" stopColor="#34D399" />
            <stop offset="100%" stopColor="#059669" />
          </linearGradient>

          {/* Bright chrome-mint rising safety/analytics arrow */}
          <linearGradient id={id('arrowFace')} x1="0%" y1="100%" x2="100%" y2="0%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="45%" stopColor="#A5F3FC" />
            <stop offset="100%" stopColor="#6EE7B7" />
          </linearGradient>

          {/* Polished steel ball bearing */}
          <radialGradient id={id('ball')} cx="32%" cy="28%" r="70%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="50%" stopColor="#BAE6FD" />
            <stop offset="100%" stopColor="#0E3A5C" />
          </radialGradient>

          {/* Stationary top-left metallic glass sheen */}
          <linearGradient id={id('specular')} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.85" />
            <stop offset="55%" stopColor="#E0F2FE" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
          </linearGradient>
        </defs>

        {/* Layer 1: Rotating 12-tooth precision machined metallic gear */}
        <g className="operix-gear-rotor">
          {/* Extruded chamfered steel edge */}
          <path
            d={OUTER_GEAR_PATH}
            fill={`url(#${id('steelRim')})`}
            stroke="#061629"
            strokeWidth="1.6"
            strokeLinejoin="round"
          />
          {/* Brushed metallic cyan-emerald face */}
          <path
            d={INNER_GEAR_FACE_PATH}
            fill={`url(#${id('gearMetal')})`}
            stroke="#FFFFFF"
            strokeOpacity="0.55"
            strokeWidth="0.9"
            strokeLinejoin="round"
          />
          {/* Machined circular flange recess */}
          <circle
            cx="50"
            cy="50"
            r="33.4"
            stroke="#082038"
            strokeOpacity="0.72"
            strokeWidth="2.0"
          />
          <circle
            cx="50"
            cy="50"
            r="31.6"
            stroke="#FFFFFF"
            strokeOpacity="0.5"
            strokeWidth="0.9"
          />
          {/* Circuit trace pins on alternating teeth (signature Operix gear detail) */}
          {CIRCUIT_NODES.map((n, idx) => (
            <g key={idx}>
              <line
                x1={n.x1}
                y1={n.y1}
                x2={n.cx}
                y2={n.cy}
                stroke="#0B2545"
                strokeWidth="1.9"
                strokeLinecap="round"
              />
              <circle
                cx={n.cx}
                cy={n.cy}
                r="2.3"
                fill="#FFFFFF"
                stroke="#0B2545"
                strokeWidth="1.1"
              />
            </g>
          ))}
        </g>

        {/* Deep sapphire recessed bearing housing */}
        <circle
          cx="50"
          cy="50"
          r="30.0"
          fill={`url(#${id('housing')})`}
          stroke="#061629"
          strokeWidth="1.5"
        />

        {/* Layer 2: Counter-rotating micro steel ball-bearing race */}
        <g className="operix-gear-bearing">
          <circle
            cx="50"
            cy="50"
            r="27.0"
            stroke="#7DD3FC"
            strokeOpacity="0.4"
            strokeWidth="1.2"
            strokeDasharray="6 4.5"
          />
          {BEARING_BALLS.map((b, idx) => (
            <circle
              key={idx}
              cx={b.cx}
              cy={b.cy}
              r="1.9"
              fill={`url(#${id('ball')})`}
              stroke="#071B30"
              strokeWidth="0.6"
            />
          ))}
        </g>

        {/* Layer 3: Stationary 3D Operix Core Emblem (Glossy Split O-Ring + Rising Arrow) */}
        <g className="operix-logo-core-mark">
          <circle
            cx="50"
            cy="50"
            r="22.4"
            fill="#071A30"
            stroke="#38BDF8"
            strokeOpacity="0.42"
            strokeWidth="1.1"
          />

          {/* Upper-left 3D glossy Cyan arc */}
          <path
            d="M 35.5 62.5 A 18.5 18.5 0 0 1 64.5 37.5"
            stroke="#04101F"
            strokeWidth="8.6"
            strokeLinecap="round"
          />
          <path
            d="M 35.5 62.5 A 18.5 18.5 0 0 1 64.5 37.5"
            stroke={`url(#${id('cyanArc')})`}
            strokeWidth="6.0"
            strokeLinecap="round"
          />
          <path
            d="M 36.8 53.5 A 18.5 18.5 0 0 1 56.5 33.0"
            stroke="#FFFFFF"
            strokeOpacity="0.82"
            strokeWidth="1.8"
            strokeLinecap="round"
          />

          {/* Lower-right 3D glossy Emerald arc */}
          <path
            d="M 67.2 46.8 A 18.5 18.5 0 0 1 42.8 67.2"
            stroke="#04101F"
            strokeWidth="8.6"
            strokeLinecap="round"
          />
          <path
            d="M 67.2 46.8 A 18.5 18.5 0 0 1 42.8 67.2"
            stroke={`url(#${id('emeraldArc')})`}
            strokeWidth="6.0"
            strokeLinecap="round"
          />
          <path
            d="M 64.2 55.8 A 18.5 18.5 0 0 1 52.8 66.2"
            stroke="#ECFDF5"
            strokeOpacity="0.65"
            strokeWidth="1.5"
            strokeLinecap="round"
          />

          {/* Signature Operix rising diagonal safety pulse arrow */}
          <path
            d="M 26.5 72.5 L 45.0 54.0 L 52.2 61.0 L 75.5 29.0"
            stroke="#04101F"
            strokeWidth="8.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M 62.0 27.8 L 77.5 26.8 L 76.5 42.2"
            stroke="#04101F"
            strokeWidth="7.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M 26.5 72.5 L 45.0 54.0 L 52.2 61.0 L 75.5 29.0"
            stroke={`url(#${id('arrowFace')})`}
            strokeWidth="4.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M 62.0 27.8 L 77.5 26.8 L 76.5 42.2"
            stroke={`url(#${id('arrowFace')})`}
            strokeWidth="4.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>

        {/* Layer 4: Fixed top-left glass-metal specular highlight (stays stationary while gear spins) */}
        <path
          d="M 20.5 36.5 A 33.5 33.5 0 0 1 64.5 18.5"
          stroke={`url(#${id('specular')})`}
          strokeWidth="3.4"
          strokeLinecap="round"
          pointerEvents="none"
        />
      </svg>
    </span>
  );
}
