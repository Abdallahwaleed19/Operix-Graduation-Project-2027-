import React from 'react';
import operixLogoGear from '../../assets/operix-logo-gear.png';
import operixLogoCore from '../../assets/operix-logo-core.png';

/**
 * Official Animated Frameless Operix Emblem
 * - Uses the exact official cyan-to-emerald 3D Operix emblem (transparent PNG, zero frame)
 * - Outer machined gear rotates continuously behind the stationary glossy O-ring & rising arrow
 * - Identical vibrant cyan-emerald appearance in BOTH Light and Dark modes
 * - variant="brand": smooth calm rotation for Sidebar / Auth / Splash branding
 * - variant="loader": energetic smooth rotation for Sign-In / Register submit loading states
 */
export default function OperixGearLoader({
  size = 30,
  variant = 'loader',
  className = '',
  alt = '',
}) {
  const isBrand = variant === 'brand';
  const dim = typeof size === 'number' ? `${size}px` : size;

  return (
    <span
      className={`operix-gear-loader ${isBrand ? 'operix-gear-brand' : 'operix-gear-active'} ${className}`.trim()}
      style={{ width: dim, height: dim }}
      role={isBrand && alt ? 'img' : undefined}
      aria-label={isBrand && alt ? alt : undefined}
      aria-hidden={isBrand && alt ? undefined : 'true'}
    >
      <img
        src={operixLogoGear}
        alt=""
        draggable={false}
        className="operix-official-gear-layer"
      />
      <img
        src={operixLogoCore}
        alt=""
        draggable={false}
        className="operix-official-core-layer"
      />
    </span>
  );
}
