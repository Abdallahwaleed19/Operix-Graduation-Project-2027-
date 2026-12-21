import React, { useCallback, useEffect, useMemo, useState } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import {
  ZONE_CANVAS_HEIGHT,
  ZONE_CANVAS_WIDTH,
  canvasPointsToNormalized,
  normalizedToCanvasPoints,
  zoneService,
} from '../../services/zoneService';
import { AlertCircle, CheckCircle2, Plus, RefreshCw, Save, Trash2 } from 'lucide-react';

const DEFAULT_CANVAS_POINTS = [
  { x: 120, y: 140 },
  { x: 270, y: 110 },
  { x: 380, y: 180 },
  { x: 345, y: 320 },
  { x: 140, y: 310 },
];

const ZONE_TYPE_STYLE = {
  restricted: { fill: 'rgba(220, 38, 38, 0.35)', stroke: '#DC2626', badge: 'badge-danger' },
  ppe_required: { fill: 'rgba(217, 119, 6, 0.35)', stroke: '#D97706', badge: 'badge-warning' },
  monitored: { fill: 'rgba(13, 148, 136, 0.30)', stroke: '#0D9488', badge: 'badge-info' },
};

export default function ZoneEditorPage() {
  const { cameras } = useData();
  const { hasPermission } = useAuth();
  const { t, isArabic } = useLanguage();

  const canManageZones = hasPermission('rule.manage') || hasPermission('device.manage');

  const [zones, setZones] = useState([]);
  const [loadingZones, setLoadingZones] = useState(true);
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [errorMessage, setErrorMessage] = useState('');
  const [feedbackMessage, setFeedbackMessage] = useState('');

  const [activeTool, setActiveTool] = useState('Draw polygon');
  const [editingZoneId, setEditingZoneId] = useState(null);
  const [selectedCameraId, setSelectedCameraId] = useState('');
  const [zoneName, setZoneName] = useState('Restricted Zone');
  const [zoneType, setZoneType] = useState('restricted');
  const [isActive, setIsActive] = useState(true);
  const [points, setPoints] = useState(DEFAULT_CANVAS_POINTS);
  const [draggingPointIndex, setDraggingPointIndex] = useState(null);

  useEffect(() => {
    if (!selectedCameraId && cameras.length > 0) {
      setSelectedCameraId(cameras[0].id);
    }
  }, [cameras, selectedCameraId]);

  const loadZones = useCallback(async () => {
    setLoadingZones(true);
    setErrorMessage('');
    try {
      const list = await zoneService.getZones();
      setZones(list);
    } catch (err) {
      setErrorMessage(
        err?.message ||
          (isArabic ? 'تعذر تحميل المناطق المحفوظة من الخادم.' : 'Failed to load monitoring zones from backend.')
      );
    } finally {
      setLoadingZones(false);
    }
  }, [isArabic]);

  useEffect(() => {
    loadZones();
  }, [loadZones]);

  const cameraLookup = useMemo(() => {
    const map = {};
    cameras.forEach((c) => {
      map[c.id] = c.name;
    });
    return map;
  }, [cameras]);

  const activeStyle = ZONE_TYPE_STYLE[zoneType] || ZONE_TYPE_STYLE.restricted;

  const startNewZone = () => {
    setEditingZoneId(null);
    setZoneName(isArabic ? 'منطقة محظورة جديدة' : 'Restricted Zone');
    setZoneType('restricted');
    setIsActive(true);
    setPoints(DEFAULT_CANVAS_POINTS);
    setFeedbackMessage('');
    setErrorMessage('');
  };

  const selectZoneForEdit = (zone) => {
    setEditingZoneId(zone.id);
    setSelectedCameraId(zone.camera_id || cameras[0]?.id || '');
    setZoneName(zone.name || '');
    setZoneType(zone.zone_type || 'restricted');
    setIsActive(zone.is_active !== false);
    const canvasPts = normalizedToCanvasPoints(zone.polygon, ZONE_CANVAS_WIDTH, ZONE_CANVAS_HEIGHT);
    setPoints(canvasPts.length >= 3 ? canvasPts : DEFAULT_CANVAS_POINTS);
    setFeedbackMessage('');
    setErrorMessage('');
  };

  const handleMouseDown = (index, e) => {
    e.stopPropagation();
    if (!canManageZones) return;
    if (activeTool === 'Delete point') {
      if (points.length > 3) {
        setPoints(points.filter((_, i) => i !== index));
      }
      return;
    }
    setDraggingPointIndex(index);
  };

  const handleMouseMove = (e) => {
    if (draggingPointIndex === null || !canManageZones) return;
    const svgRect = e.currentTarget.getBoundingClientRect();
    const x = Math.max(
      10,
      Math.min(ZONE_CANVAS_WIDTH - 10, ((e.clientX - svgRect.left) / svgRect.width) * ZONE_CANVAS_WIDTH)
    );
    const y = Math.max(
      10,
      Math.min(ZONE_CANVAS_HEIGHT - 10, ((e.clientY - svgRect.top) / svgRect.height) * ZONE_CANVAS_HEIGHT)
    );
    setPoints((prev) => prev.map((pt, i) => (i === draggingPointIndex ? { x, y } : pt)));
  };

  const handleMouseUp = () => setDraggingPointIndex(null);

  const handleSvgClick = (e) => {
    if (!canManageZones) return;
    if (activeTool === 'Draw polygon' && points.length < 16) {
      const svgRect = e.currentTarget.getBoundingClientRect();
      const x = ((e.clientX - svgRect.left) / svgRect.width) * ZONE_CANVAS_WIDTH;
      const y = ((e.clientY - svgRect.top) / svgRect.height) * ZONE_CANVAS_HEIGHT;
      setPoints([...points, { x, y }]);
    }
  };

  const handleSaveZone = async (e) => {
    e.preventDefault();
    if (!canManageZones) return;
    setErrorMessage('');
    setFeedbackMessage('');

    const trimmedName = zoneName.trim();
    if (!trimmedName) {
      setErrorMessage(isArabic ? 'يرجى إدخال اسم المنطقة.' : 'Zone name is required.');
      return;
    }
    if (!selectedCameraId) {
      setErrorMessage(isArabic ? 'يرجى اختيار كاميرا مرتبطة بهذه المنطقة.' : 'Please select a camera for this zone.');
      return;
    }
    if (points.length < 3) {
      setErrorMessage(isArabic ? 'يجب أن يحتوي المضلع على 3 نقاط على الأقل.' : 'Polygon must contain at least 3 vertices.');
      return;
    }

    const normalizedPolygon = canvasPointsToNormalized(points, ZONE_CANVAS_WIDTH, ZONE_CANVAS_HEIGHT);
    setSaving(true);
    try {
      if (editingZoneId) {
        const updated = await zoneService.updateZone(editingZoneId, {
          name: trimmedName,
          camera_id: selectedCameraId,
          zone_type: zoneType,
          polygon: normalizedPolygon,
          is_active: isActive,
        });
        setZones((prev) => prev.map((z) => (z.id === updated.id ? updated : z)));
        setFeedbackMessage(
          isArabic
            ? `تم تحديث المنطقة "${updated.name}" (الإصدار ${updated.version}).`
            : `Updated zone "${updated.name}" (v${updated.version}).`
        );
      } else {
        const created = await zoneService.createZone({
          name: trimmedName,
          camera_id: selectedCameraId,
          zone_type: zoneType,
          polygon: normalizedPolygon,
          is_active: isActive,
        });
        setZones((prev) => [created, ...prev]);
        setEditingZoneId(created.id);
        setFeedbackMessage(
          isArabic ? `تم حفظ المنطقة "${created.name}" بنجاح.` : `Saved zone "${created.name}" to backend.`
        );
      }
    } catch (err) {
      setErrorMessage(
        err?.message || (isArabic ? 'فشل حفظ المنطقة في الخادم.' : 'Failed to save monitoring zone.')
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteZone = async (zoneId) => {
    if (!canManageZones || !zoneId) return;
    setErrorMessage('');
    setFeedbackMessage('');
    setDeletingId(zoneId);
    try {
      await zoneService.deleteZone(zoneId);
      setZones((prev) => prev.filter((z) => z.id !== zoneId));
      if (editingZoneId === zoneId) {
        startNewZone();
      }
      setFeedbackMessage(isArabic ? 'تم حذف المنطقة بنجاح.' : 'Monitoring zone deleted.');
    } catch (err) {
      setErrorMessage(
        err?.message || (isArabic ? 'تعذر حذف المنطقة.' : 'Failed to delete monitoring zone.')
      );
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <>
      <Navbar
        title={t('rules.zonesPage.title')}
        subtitle={t('rules.zonesPage.subtitle')}
        backTo="/rules"
        backLabel={t('common.backToRules')}
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="rules"
          compact
          title={t('rules.zonesPage.bannerTitle')}
          description={t('rules.zonesPage.bannerDesc')}
        />

        {errorMessage && (
          <div
            className="inline-feedback-banner"
            style={{
              backgroundColor: 'var(--danger-bg, rgba(220,38,38,0.12))',
              borderColor: 'var(--danger-border, rgba(220,38,38,0.4))',
              color: 'var(--danger-text, #ef4444)',
              justifyContent: 'space-between',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <AlertCircle size={16} />
              <span>{errorMessage}</span>
            </div>
            <button type="button" className="btn btn-sm btn-secondary" onClick={loadZones}>
              <RefreshCw size={13} /> {isArabic ? 'إعادة المحاولة' : 'Retry'}
            </button>
          </div>
        )}

        {feedbackMessage && (
          <div
            className="inline-feedback-banner"
            style={{
              backgroundColor: 'var(--success-bg, rgba(16,185,129,0.12))',
              borderColor: 'var(--success-border, rgba(16,185,129,0.4))',
              color: 'var(--success-text, #10b981)',
            }}
          >
            <CheckCircle2 size={16} />
            <span>{feedbackMessage}</span>
          </div>
        )}

        <div className="grid-2col-settings">
          <div className="operix-card">
            <h3 className="card-title">{t('rules.zonesPage.canvasTitle')}</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>
              {t('rules.zonesPage.canvasSub')}
            </p>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '8px' }}>
              <div className="tab-pills">
                {[
                  { key: 'Draw polygon', label: isArabic ? 'رسم مضلع' : 'Draw polygon' },
                  { key: 'Move point', label: isArabic ? 'تحريك نقطة' : 'Move point' },
                  { key: 'Delete point', label: isArabic ? 'حذف نقطة' : 'Delete point' },
                ].map((tool) => (
                  <button
                    key={tool.key}
                    type="button"
                    className={`tab-pill-btn ${activeTool === tool.key ? 'active' : ''}`}
                    onClick={() => setActiveTool(tool.key)}
                    disabled={!canManageZones}
                  >
                    {tool.label}
                  </button>
                ))}
              </div>

              <select
                className="form-control form-select"
                style={{ width: '240px', padding: '0.45rem 0.8rem', fontSize: '12.5px' }}
                value={selectedCameraId}
                onChange={(e) => setSelectedCameraId(e.target.value)}
                aria-label="Select camera"
              >
                {cameras.length === 0 ? (
                  <option value="">{isArabic ? 'لا توجد كاميرات مسجلة' : 'No cameras registered'}</option>
                ) : (
                  cameras.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))
                )}
              </select>
            </div>

            <div style={{ width: '100%', height: '380px', backgroundColor: 'var(--bg-card-subtle)', borderRadius: '8px', border: '1px solid var(--border-color)', position: 'relative', overflow: 'hidden', userSelect: 'none' }}>
              <svg
                width="100%"
                height="100%"
                viewBox={`0 0 ${ZONE_CANVAS_WIDTH} ${ZONE_CANVAS_HEIGHT}`}
                onMouseMove={handleMouseMove}
                onMouseUp={handleMouseUp}
                onClick={handleSvgClick}
                style={{ cursor: !canManageZones ? 'default' : activeTool === 'Draw polygon' ? 'crosshair' : 'move' }}
              >
                <defs>
                  <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                    <path d="M 40 0 L 0 0 0 40" fill="none" stroke="var(--border-subtle)" strokeWidth="1" />
                  </pattern>
                </defs>
                <rect width="100%" height="100%" fill="url(#grid)" />

                <polygon
                  points={points.map((p) => `${p.x},${p.y}`).join(' ')}
                  fill={activeStyle.fill}
                  stroke={activeStyle.stroke}
                  strokeWidth="2"
                />

                {points.map((pt, i) => (
                  <circle
                    key={i}
                    cx={pt.x}
                    cy={pt.y}
                    r={6}
                    fill="#FFFFFF"
                    stroke={activeStyle.stroke}
                    strokeWidth="2.5"
                    style={{ cursor: canManageZones ? 'pointer' : 'default' }}
                    onMouseDown={(e) => handleMouseDown(i, e)}
                  />
                ))}
              </svg>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <form className="operix-card" style={{ height: 'fit-content' }} onSubmit={handleSaveZone}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.25rem' }}>
                <h3 className="card-title">{t('rules.zonesPage.zonePropsTitle')}</h3>
                {canManageZones && editingZoneId && (
                  <button type="button" className="btn btn-sm btn-secondary" onClick={startNewZone}>
                    <Plus size={14} /> {isArabic ? 'منطقة جديدة' : 'New Zone'}
                  </button>
                )}
              </div>
              <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>{t('rules.zonesPage.zonePropsSub')}</p>

              <div className="form-group">
                <label className="form-label">{t('rules.zonesPage.zoneName')}</label>
                <input
                  type="text"
                  className="form-control"
                  value={zoneName}
                  onChange={(e) => setZoneName(e.target.value)}
                  disabled={!canManageZones || saving}
                  maxLength={100}
                />
              </div>

              <div className="form-group">
                <label className="form-label">{t('rules.zonesPage.zoneType')}</label>
                <select
                  className="form-control form-select"
                  value={zoneType}
                  onChange={(e) => setZoneType(e.target.value)}
                  disabled={!canManageZones || saving}
                >
                  <option value="restricted">{isArabic ? 'منطقة مقيدة' : 'Restricted'}</option>
                  <option value="ppe_required">{isArabic ? 'تتطلب معدات الوقاية' : 'PPE Required'}</option>
                  <option value="monitored">{isArabic ? 'منطقة مراقبة' : 'Monitored'}</option>
                </select>
              </div>

              <div className="form-group" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <label className="form-label" style={{ marginBottom: 0 }}>
                  {isArabic ? 'الحالة النشطة' : 'Zone Active'}
                </label>
                <input
                  type="checkbox"
                  checked={isActive}
                  onChange={(e) => setIsActive(e.target.checked)}
                  disabled={!canManageZones || saving}
                />
              </div>

              <div style={{ fontSize: '13px', display: 'flex', justifyContent: 'space-between', paddingTop: '0.75rem', marginBottom: '1rem', borderTop: '1px solid var(--border-subtle)' }}>
                <span style={{ color: 'var(--text-muted)' }}>{t('rules.zonesPage.vertices')}</span>
                <strong>{t('rules.zonesPage.pointsCount', { n: points.length })}</strong>
              </div>

              {canManageZones ? (
                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={saving || cameras.length === 0}
                    style={{ flex: 1 }}
                  >
                    <Save size={15} />{' '}
                    {saving
                      ? (isArabic ? 'جارٍ الحفظ...' : 'Saving...')
                      : editingZoneId
                        ? (isArabic ? 'تحديث المنطقة' : 'Update Zone')
                        : (isArabic ? 'حفظ المنطقة' : 'Save Zone')}
                  </button>
                  {editingZoneId && (
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => handleDeleteZone(editingZoneId)}
                      disabled={deletingId === editingZoneId}
                      style={{ color: '#ef4444' }}
                    >
                      <Trash2 size={15} /> {isArabic ? 'حذف' : 'Delete'}
                    </button>
                  )}
                </div>
              ) : (
                <p style={{ fontSize: '12.5px', color: 'var(--text-muted)', margin: 0 }}>
                  {isArabic
                    ? 'لديك صلاحية عرض فقط. تعديل المناطق يتطلب صلاحية مشرف أو مدير.'
                    : 'Read-only access. Creating or editing zones requires supervisor or administrator permissions.'}
                </p>
              )}
            </form>

            <div className="operix-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                <h3 className="card-title" style={{ marginBottom: 0 }}>
                  {isArabic ? `المناطق المحفوظة (${zones.length})` : `Saved Monitoring Zones (${zones.length})`}
                </h3>
                <button type="button" className="btn btn-sm btn-secondary" onClick={loadZones} disabled={loadingZones}>
                  <RefreshCw size={13} />
                </button>
              </div>

              {loadingZones ? (
                <p style={{ fontSize: '13px', color: 'var(--text-muted)', margin: 0 }}>
                  {isArabic ? 'جارٍ تحميل المناطق...' : 'Loading zones...'}
                </p>
              ) : zones.length === 0 ? (
                <p style={{ fontSize: '13px', color: 'var(--text-muted)', margin: 0 }}>
                  {isArabic
                    ? 'لا توجد مناطق مراقبة محفوظة بعد. ارسم مضلعاً واحفظه للبدء.'
                    : 'No monitoring zones saved yet. Draw a polygon and click Save Zone to persist it.'}
                </p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {zones.map((z) => {
                    const isSelected = editingZoneId === z.id;
                    const camLabel = z.camera_name || cameraLookup[z.camera_id] || String(z.camera_id).slice(0, 8);
                    return (
                      <div
                        key={z.id}
                        onClick={() => selectZoneForEdit(z)}
                        style={{
                          padding: '10px 12px',
                          borderRadius: '8px',
                          border: `1px solid ${isSelected ? 'var(--primary)' : 'var(--border-color)'}`,
                          backgroundColor: isSelected ? 'var(--bg-card-subtle)' : 'transparent',
                          cursor: 'pointer',
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          gap: '8px',
                        }}
                      >
                        <div>
                          <div style={{ fontWeight: 600, fontSize: '13.5px' }}>{z.name}</div>
                          <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                            {camLabel} · {z.zone_type} · {z.polygon?.length || 0} pts · v{z.version}
                          </div>
                        </div>
                        {canManageZones && (
                          <button
                            type="button"
                            className="btn btn-sm btn-secondary"
                            onClick={(ev) => {
                              ev.stopPropagation();
                              handleDeleteZone(z.id);
                            }}
                            disabled={deletingId === z.id}
                            aria-label={`Delete ${z.name}`}
                            style={{ color: '#ef4444' }}
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
