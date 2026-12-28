import React, { useState } from 'react';
import operixLogoGear from '../../assets/operix-logo-gear.png';
import operixLogoCore from '../../assets/operix-logo-core.png';

/**
 * True 3D Animated Frameless Official Operix Emblem
 * - Real CSS 3D perspective stage with multi-layer Z-axis metallic extrusion
 * - Spinning 3D-extruded outer gear + elevated floating O-ring & rising arrow (true Z-parallax)
 * - Masked holographic specular sheen (zero frame, zero box) + interactive 3D cursor tilt
 * - Identical vibrant official cyan-to-emerald 3D finish in BOTH Light and Dark modes
 */
export default function OperixGearLoader({
  size = 30,
  variant = 'loader',
  className = '',
  alt = '',
}) {
  const isBrand = variant === 'brand';
  const numericSize = typeof size === 'number' ? size : parseInt(size, 10) || 30;
  const dim = typeof size === 'number' ? `${size}px` : size;
  const [tilt, setTilt] = useState(null);

  // Scale 3D extrusion depth proportionally to icon size so 30px, 42px, and 72px all look razor-sharp
  const depthScale = Math.max(0.7, Math.min(1.65, numericSize / 42));

  const handleMouseMove = (e) => {
    if (!isBrand) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const nx = ((e.clientX - rect.left) / rect.width - 0.5) * 2; // -1..1
    const ny = ((e.clientY - rect.top) / rect.height - 0.5) * 2; // -1..1
    setTilt({
      rx: (-ny * 20).toFixed(1),
      ry: (nx * 22).toFixed(1),
    });
  };

  const handleMouseLeave = () => {
    if (tilt) setTilt(null);
  };

  const stageStyle = {
    '--opx-depth': depthScale,
    ...(tilt
      ? {
          animation: 'none',
          transform: `rotateX(${tilt.rx}deg) rotateY(${tilt.ry}deg) scale3d(1.06, 1.06, 1.06)`,
        }
      : null),
  };

  return (
    <span
      className={`operix-gear-loader operix-3d-viewport ${isBrand ? 'operix-gear-brand' : 'operix-gear-active'} ${className}`.trim()}
      style={{ width: dim, height: dim }}
      role={isBrand && alt ? 'img' : undefined}
      aria-label={isBrand && alt ? alt : undefined}
      aria-hidden={isBrand && alt ? undefined : 'true'}
      onMouseMove={isBrand ? handleMouseMove : undefined}
      onMouseLeave={isBrand ? handleMouseLeave : undefined}
    >
      <span className="operix-3d-stage" style={stageStyle}>
        {/* Layer 0: Deep floating 3D ambient shadow */}
        <img
          src={operixLogoGear}
          alt=""
          draggable={false}
          className="operix-official-gear-layer operix-3d-shadow-layer"
        />

        {/* Layer 1: 3D Extruded metallic gear thickness slices (back -> mid) */}
        <img
          src={operixLogoGear}
          alt=""
          draggable={false}
          className="operix-official-gear-layer operix-3d-gear-depth-2"
        />
        <img
          src={operixLogoGear}
          alt=""
          draggable={false}
          className="operix-official-gear-layer operix-3d-gear-depth-1"
        />

        {/* Layer 2: Front official cyan-to-emerald rotating gear */}
        <img
          src={operixLogoGear}
          alt=""
          draggable={false}
          className="operix-official-gear-layer operix-3d-gear-front"
        />

        {/* Layer 3: 3D Extruded core bevel thickness slices floating above gear */}
        <img
          src={operixLogoCore}
          alt=""
          draggable={false}
          className="operix-official-core-layer operix-3d-core-depth-2"
        />
        <img
          src={operixLogoCore}
          alt=""
          draggable={false}
          className="operix-official-core-layer operix-3d-core-depth-1"
        />

        {/* Layer 4: Elevated glossy 3D official O-ring & rising arrow */}
        <img
          src={operixLogoCore}
          alt=""
          draggable={false}
          className="operix-official-core-layer operix-3d-core-front"
        />

        {/* Layer 5: Frameless silhouette-masked 3D specular light glint */}
        <span
          className="operix-3d-specular-glint"
          style={{
            WebkitMaskImage: `url(${operixLogoCore})`,
            maskImage: `url(${operixLogoCore})`,
          }}
        />
      </span>
    </span>
  );
}
