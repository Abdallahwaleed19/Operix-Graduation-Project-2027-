import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, AlertCircle, RefreshCw, ShieldAlert } from 'lucide-react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { eventService } from '../../services';

const PAGE_SIZE = 20;

const EVENT_TYPES = [
  { value: '', label: 'All Event Types' },
  { value: 'ppe_violation', label: 'PPE Violation' },
  { value: 'fall', label: 'Fall' },
  { value: 'restricted_zone_intrusion', label: 'Restricted Zone' },
  { value: 'potential_fatigue', label: 'Potential Fatigue' },
  { value: 'fire', label: 'Fire' },
  { value: 'smoke', label: 'Smoke' },
  { value: 'temperature_anomaly', label: 'Temperature Anomaly' },
  { value: 'source_failure', label: 'Source Failure' },
];

export default function EventsPage() {
  const { cameras, events: liveEvents } = useData();
  const { isArabic } = useLanguage();

  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [cameraFilter, setCameraFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [page, setPage] = useState(1);

  const cameraNameById = useMemo(() => {
    const map = new Map();
    for (const c of cameras || []) {
      map.set(c.id, c.name || c.id);
    }
    return map;
  }, [cameras]);

  const fetchPage = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const filters = {
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      };
      if (cameraFilter) filters.camera_id = cameraFilter;
      if (typeFilter) filters.event_type = typeFilter;
      const rows = await eventService.getEvents(filters);
      setItems(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setError(err?.message || 'Failed to load safety events from backend.');
      setItems([]);
    } finally {
      setLoading(false);
    }
  }, [page, cameraFilter, typeFilter]);

  useEffect(() => {
    fetchPage();
  }, [fetchPage]);

  // Reflect new WebSocket safety_events arriving in DataContext on page 1
  const displayedItems = useMemo(() => {
    if (page !== 1) return items;
    const seen = new Set();
    const merged = [];
    for (const ev of liveEvents || []) {
      if (cameraFilter && ev.camera_id !== cameraFilter) continue;
      if (typeFilter && ev.event_type !== typeFilter) continue;
      if (!seen.has(ev.id)) {
        seen.add(ev.id);
        merged.push(ev);
      }
    }
    for (const ev of items) {
      if (!seen.has(ev.id)) {
        seen.add(ev.id);
        merged.push(ev);
      }
    }
    return merged.slice(0, PAGE_SIZE);
  }, [page, items, liveEvents, cameraFilter, typeFilter]);

  return (
    <>
      <Navbar
        title={isArabic ? 'سجل الأحداث' : 'Safety Events'}
        subtitle={isArabic ? 'أحداث الرؤية الحاسوبية المباشرة والتاريخية للمصنع' : 'Real-time and historical CV safety events for this factory'}
        rightActions={
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={fetchPage}
            disabled={loading}
          >
            <RefreshCw size={14} className={loading ? 'spin-anim' : ''} />
            <span>{isArabic ? 'تحديث' : 'Refresh'}</span>
          </button>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="monitoring"
          title={isArabic ? 'تدفق أحداث السلامة' : 'Safety Event Stream'}
          description={
            isArabic
              ? 'عرض الأحداث المسجلة عبر GET /api/v1/events وتحديثات WebSocket اللحظية.'
              : 'Events persisted via /api/v1/events and updated live via safety_event WebSocket broadcasts.'
          }
        />

        <div className="operix-card" style={{ padding: '1rem', marginBottom: '1rem', display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
          <select
            aria-label="Filter by camera"
            className="form-control form-select"
            style={{ maxWidth: '240px' }}
            value={cameraFilter}
            onChange={(e) => {
              setPage(1);
              setCameraFilter(e.target.value);
            }}
          >
            <option value="">{isArabic ? 'كل الكاميرات' : 'All Cameras'}</option>
            {(cameras || []).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>

          <select
            aria-label="Filter by event type"
            className="form-control form-select"
            style={{ maxWidth: '240px' }}
            value={typeFilter}
            onChange={(e) => {
              setPage(1);
              setTypeFilter(e.target.value);
            }}
          >
            {EVENT_TYPES.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </div>

        {error && (
          <div className="operix-card" style={{ padding: '1rem', marginBottom: '1rem', borderColor: 'var(--danger-color, #ef4444)', display: 'flex', alignItems: 'center', gap: '10px', color: 'var(--danger-color, #ef4444)' }}>
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        <div className="operix-card" style={{ overflowX: 'auto' }}>
          {loading ? (
            <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>
              {isArabic ? 'جاري تحميل الأحداث...' : 'Loading events...'}
            </div>
          ) : displayedItems.length === 0 ? (
            <div className="empty-state-box" style={{ padding: '2.5rem' }}>
              <Activity size={26} color="var(--text-light)" />
              <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                {isArabic ? 'لا توجد أحداث مطابقة' : 'No safety events found for the selected filters.'}
              </span>
            </div>
          ) : (
            <table className="operix-table" style={{ width: '100%' }}>
              <thead>
                <tr>
                  <th>{isArabic ? 'النوع' : 'Event Type'}</th>
                  <th>{isArabic ? 'الحالة' : 'State'}</th>
                  <th>{isArabic ? 'الكاميرا' : 'Camera'}</th>
                  <th>{isArabic ? 'الخطورة' : 'Severity'}</th>
                  <th>{isArabic ? 'الثقة' : 'Confidence'}</th>
                  <th>{isArabic ? 'الحادث' : 'Incident'}</th>
                  <th>{isArabic ? 'الوقت' : 'Detected At'}</th>
                </tr>
              </thead>
              <tbody>
                {displayedItems.map((ev) => {
                  const state = ev?.details?.event_state || 'started';
                  const severity = ev?.details?.rule_evaluation?.highest_severity || '—';
                  const camName = (ev.camera_id && cameraNameById.get(ev.camera_id)) || ev.camera_id || '—';
                  return (
                    <tr key={ev.id}>
                      <td style={{ fontWeight: 600 }}>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                          <ShieldAlert size={14} />
                          {String(ev.event_type || '').replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td>
                        <span className="status-pill neutral">{state}</span>
                      </td>
                      <td>
                        {ev.camera_id ? (
                          <Link
                            to={`/monitoring?camera=${encodeURIComponent(ev.camera_id)}`}
                            className="text-link"
                          >
                            {camName}
                          </Link>
                        ) : camName}
                      </td>
                      <td>
                        <span className={`status-pill ${severity === 'critical' || severity === 'high' ? 'danger' : severity === '—' ? 'neutral' : 'warning'}`}>
                          {severity}
                        </span>
                      </td>
                      <td>{ev.confidence != null ? `${Math.round(Number(ev.confidence) * 100)}%` : '—'}</td>
                      <td>
                        {ev.incident_id ? (
                          <Link to={`/incidents?incident=${encodeURIComponent(ev.incident_id)}`} className="text-link">
                            {String(ev.incident_id).slice(0, 8)}…
                          </Link>
                        ) : '—'}
                      </td>
                      <td>{ev.detected_at ? new Date(ev.detected_at).toLocaleString() : '—'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '1rem' }}>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={page <= 1 || loading}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            {isArabic ? 'السابق' : 'Previous'}
          </button>
          <span style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            {isArabic ? `صفحة ${page}` : `Page ${page}`}
          </span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={items.length < PAGE_SIZE || loading}
            onClick={() => setPage((p) => p + 1)}
          >
            {isArabic ? 'التالي' : 'Next'}
          </button>
        </div>
      </div>
    </>
  );
}
