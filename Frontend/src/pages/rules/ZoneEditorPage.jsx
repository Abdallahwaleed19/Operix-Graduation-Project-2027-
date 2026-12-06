import React, { useState } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useData } from '../../context/DataContext';
import { Info } from 'lucide-react';

export default function ZoneEditorPage() {
  const { cameras } = useData();
  const [activeTool, setActiveTool] = useState('Draw polygon');
  const [selectedCamera, setSelectedCamera] = useState(cameras[0]?.name || '');
  const [zoneName, setZoneName] = useState('Restricted Zone');
  const [zoneType, setZoneType] = useState('restricted');
  const [points, setPoints] = useState([
    { x: 120, y: 140 },
    { x: 270, y: 110 },
    { x: 380, y: 180 },
    { x: 345, y: 320 },
    { x: 140, y: 310 }
  ]);
  const [draggingPointIndex, setDraggingPointIndex] = useState(null);

  const handleMouseDown = (index, e) => {
    e.stopPropagation();
    if (activeTool === 'Delete point') {
      if (points.length > 3) {
        setPoints(points.filter((_, i) => i !== index));
      }
      return;
    }
    setDraggingPointIndex(index);
  };

  const handleMouseMove = (e) => {
    if (draggingPointIndex === null) return;
    const svgRect = e.currentTarget.getBoundingClientRect();
    const x = Math.max(10, Math.min(590, ((e.clientX - svgRect.left) / svgRect.width) * 600));
    const y = Math.max(10, Math.min(390, ((e.clientY - svgRect.top) / svgRect.height) * 400));
    setPoints((prev) => prev.map((pt, i) => (i === draggingPointIndex ? { x, y } : pt)));
  };

  const handleMouseUp = () => setDraggingPointIndex(null);

  const handleSvgClick = (e) => {
    if (activeTool === 'Draw polygon' && points.length < 8) {
      const svgRect = e.currentTarget.getBoundingClientRect();
      const x = ((e.clientX - svgRect.left) / svgRect.width) * 600;
      const y = ((e.clientY - svgRect.top) / svgRect.height) * 400;
      setPoints([...points, { x, y }]);
    }
  };

  return (
    <>
      <Navbar
        title="Zone Editor"
        subtitle="Camera geofence polygon calibration preview"
        backTo="/rules"
        backLabel="Back to Rules"
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="rules"
          compact
          title="Geofence Zone Calibration"
          description="Interactive camera polygon boundary preview for restricted plant zones."
        />

        <div className="inline-feedback-banner" style={{ backgroundColor: 'var(--warning-bg)', borderColor: 'var(--warning-border)', color: 'var(--warning-text)' }}>
          <Info size={16} />
          <span>
            Monitoring zone persistence API (<code>/api/v1/zones</code>) is not yet available on the backend. Polygon calibration here is a local preview only.
          </span>
        </div>

        <div className="grid-2col-settings">
          <div className="operix-card">
            <h3 className="card-title">Camera frame canvas</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>
              Draw or adjust polygon vertices
            </p>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '8px' }}>
              <div className="tab-pills">
                {['Draw polygon', 'Move point', 'Delete point'].map((tool) => (
                  <button
                    key={tool}
                    type="button"
                    className={`tab-pill-btn ${activeTool === tool ? 'active' : ''}`}
                    onClick={() => setActiveTool(tool)}
                  >
                    {tool}
                  </button>
                ))}
              </div>

              <select
                className="form-control form-select"
                style={{ width: '220px', padding: '0.45rem 0.8rem', fontSize: '12.5px' }}
                value={selectedCamera}
                onChange={(e) => setSelectedCamera(e.target.value)}
                aria-label="Select camera"
              >
                {cameras.length === 0 ? (
                  <option value="">No cameras registered</option>
                ) : (
                  cameras.map((c) => (
                    <option key={c.id} value={c.name}>{c.name}</option>
                  ))
                )}
              </select>
            </div>

            <div style={{ width: '100%', height: '380px', backgroundColor: 'var(--bg-card-subtle)', borderRadius: '8px', border: '1px solid var(--border-color)', position: 'relative', overflow: 'hidden', userSelect: 'none' }}>
              <svg
                width="100%"
                height="100%"
                viewBox="0 0 600 400"
                onMouseMove={handleMouseMove}
                onMouseUp={handleMouseUp}
                onClick={handleSvgClick}
                style={{ cursor: activeTool === 'Draw polygon' ? 'crosshair' : 'move' }}
              >
                <defs>
                  <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                    <path d="M 40 0 L 0 0 0 40" fill="none" stroke="var(--border-subtle)" strokeWidth="1" />
                  </pattern>
                </defs>
                <rect width="100%" height="100%" fill="url(#grid)" />

                <polygon
                  points={points.map((p) => `${p.x},${p.y}`).join(' ')}
                  fill="rgba(220, 38, 38, 0.4)"
                  stroke="#DC2626"
                  strokeWidth="2"
                />

                {points.map((pt, i) => (
                  <circle
                    key={i}
                    cx={pt.x}
                    cy={pt.y}
                    r={6}
                    fill="#FFFFFF"
                    stroke="#DC2626"
                    strokeWidth="2.5"
                    style={{ cursor: 'pointer' }}
                    onMouseDown={(e) => handleMouseDown(i, e)}
                  />
                ))}
              </svg>
            </div>
          </div>

          <div className="operix-card" style={{ height: 'fit-content' }}>
            <h3 className="card-title">Zone properties</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>Polygon metadata</p>

            <div className="form-group">
              <label className="form-label">Zone name</label>
              <input type="text" className="form-control" value={zoneName} onChange={(e) => setZoneName(e.target.value)} />
            </div>

            <div className="form-group">
              <label className="form-label">Zone type</label>
              <select className="form-control form-select" value={zoneType} onChange={(e) => setZoneType(e.target.value)}>
                <option value="restricted">Restricted</option>
                <option value="ppe_required">PPE Required</option>
                <option value="monitored">Monitored</option>
              </select>
            </div>

            <div style={{ fontSize: '13px', display: 'flex', justifyContent: 'space-between', paddingTop: '0.75rem', borderTop: '1px solid var(--border-subtle)' }}>
              <span style={{ color: 'var(--text-muted)' }}>Vertices</span>
              <strong>{points.length} points</strong>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
