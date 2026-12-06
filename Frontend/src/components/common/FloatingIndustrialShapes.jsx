import React from 'react';

function GearSvg({ teeth = 10, className = '' }) {
  return (
    <svg viewBox="0 0 120 120" fill="none" className={className} aria-hidden="true">
      <g stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
        {/* Outer Gear Rim */}
        <circle cx="60" cy="60" r="42" strokeDasharray={teeth >= 12 ? '11 11' : '14 12'} strokeWidth="9" />
        {/* Precision Inner Ring */}
        <circle cx="60" cy="60" r="32" fill="none" strokeWidth="1.6" />
        <circle cx="60" cy="60" r="18" fill="none" strokeWidth="1.4" strokeDasharray="4 4" />
        {/* Spokes */}
        <line x1="60" y1="28" x2="60" y2="42" />
        <line x1="60" y1="78" x2="60" y2="92" />
        <line x1="28" y1="60" x2="42" y2="60" />
        <line x1="78" y1="60" x2="92" y2="60" />
        {/* Center Hub */}
        <circle cx="60" cy="60" r="7" fill="currentColor" fillOpacity="0.18" />
        <circle cx="60" cy="60" r="2.5" fill="currentColor" />
      </g>
    </svg>
  );
}

/**
 * Aesthetic Floating Industrial Gears & Telemetry Rings
 * Strictly positioned in the background layer (pointer-events: none; z-index: 0)
 * so it never covers or obstructs foreground page content.
 */
export default function FloatingIndustrialShapes({ variant = 'app' }) {
  return (
    <div className={`floating-industrial-layer variant-${variant}`} aria-hidden="true">
      {/* Top-End Large Precision Gear */}
      <div className="floating-gear gear-top-end">
        <GearSvg teeth={12} className="floating-gear-svg spin-cw-slow" />
      </div>

      {/* Mid-End Interlocking Smaller Cog */}
      <div className="floating-gear gear-mid-end">
        <GearSvg teeth={8} className="floating-gear-svg spin-ccw-medium" />
      </div>

      {/* Bottom-Start Medium Circuit Gear */}
      <div className="floating-gear gear-bottom-start">
        <GearSvg teeth={10} className="floating-gear-svg spin-ccw-slow" />
      </div>

      {/* Subtle Floating Telemetry Ring */}
      <svg className="floating-gear gear-telemetry-ring" viewBox="0 0 160 160" fill="none">
        <circle cx="80" cy="80" r="68" stroke="currentColor" strokeWidth="1.2" strokeDasharray="6 8" />
        <circle cx="80" cy="80" r="52" stroke="currentColor" strokeWidth="1" strokeDasharray="2 6" />
        <circle cx="148" cy="80" r="3" fill="currentColor" />
        <circle cx="12" cy="80" r="2.5" fill="currentColor" />
      </svg>
    </div>
  );
}
