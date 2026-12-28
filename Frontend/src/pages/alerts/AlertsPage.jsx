import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertCircle, Bell, Check, CheckCheck, RefreshCw, ShieldCheck } from 'lucide-react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { alertService } from '../../services';

const PAGE_SIZE = 20;

export default function AlertsPage() {
  const { cameras, alerts: liveAlerts, unreadAlertsCount, refreshUnreadAlerts, markAlertAsRead, markAllAlertsAsRead } = useData();
  const { hasPermission } = useAuth();
  const { isArabic } = useLanguage();
  const canManageAlertLifecycle = hasPermission('incident.resolve');

  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [unreadCount, setUnreadCount] = useState(unreadAlertsCount || 0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionBusy, setActionBusy] = useState(false);
  const [actionFeedback, setActionFeedback] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [lifecycleFilter, setLifecycleFilter] = useState('');
  const [readFilter, setReadFilter] = useState('');
  const [cameraFilter, setCameraFilter] = useState('');
  const [page, setPage] = useState(1);

  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [resolutionNote, setResolutionNote] = useState('');

  const cameraNameById = useMemo(() => {
    const map = new Map();
    for (const c of cameras || []) {
      map.set(c.id, c.name || c.id);
    }
    return map;
  }, [cameras]);

  const fetchAlerts = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const filters = {
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      };
      if (severityFilter) filters.severity = severityFilter;
      if (statusFilter) filters.status = statusFilter;
      if (lifecycleFilter) filters.lifecycle_state = lifecycleFilter;
      if (readFilter === 'unread') filters.is_read = false;
      if (readFilter === 'read') filters.is_read = true;
      if (cameraFilter) filters.camera_id = cameraFilter;

      const res = await alertService.getAlerts(filters);
      setItems(res.items || []);
      setTotal(res.total || 0);
      if (typeof res.unread_count === 'number') {
        setUnreadCount(res.unread_count);
      }
    } catch (err) {
      setError(err?.message || 'Failed to load alerts.');
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }, [page, severityFilter, statusFilter, lifecycleFilter, readFilter, cameraFilter]);

  useEffect(() => {
    fetchAlerts();
  }, [fetchAlerts]);

  useEffect(() => {
    if (typeof unreadAlertsCount === 'number') {
      setUnreadCount(unreadAlertsCount);
    }
  }, [unreadAlertsCount]);

  // Merge live WebSocket alert_created/alert_updated items into page 1 without duplicates
  const displayedItems = useMemo(() => {
    if (page !== 1) return items;
    const seen = new Set();
    const merged = [];
    for (const al of liveAlerts || []) {
      if (severityFilter && al.severity !== severityFilter) continue;
      if (statusFilter && al.status !== statusFilter) continue;
      if (lifecycleFilter && (al.lifecycle_state || 'open') !== lifecycleFilter) continue;
      if (readFilter === 'unread' && al.is_read) continue;
      if (readFilter === 'read' && !al.is_read) continue;
      if (cameraFilter && al.camera_id !== cameraFilter) continue;
      if (!seen.has(al.id)) {
        seen.add(al.id);
        merged.push(al);
      }
    }
    for (const al of items) {
      if (!seen.has(al.id)) {
        seen.add(al.id);
        merged.push(al);
      }
    }
    return merged.slice(0, PAGE_SIZE);
  }, [page, items, liveAlerts, severityFilter, statusFilter, lifecycleFilter, readFilter, cameraFilter]);

  const handleSelectAlert = async (alertId) => {
    setSelectedId(alertId);
    setDetailLoading(true);
    setDetailError('');
    setActionFeedback('');
    setResolutionNote('');
    try {
      const data = await alertService.getAlertById(alertId);
      setDetail(data);
    } catch (err) {
      setDetailError(err?.message || 'Failed to load alert details.');
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  };

  const applyAlertUpdate = (updated) => {
    if (!updated?.id) return;
    setItems((prev) => prev.map((al) => (al.id === updated.id ? { ...al, ...updated } : al)));
    setDetail((prev) => (prev && prev.id === updated.id ? { ...prev, ...updated } : prev));
  };

  const handleMarkRead = async (alertId) => {
    setActionBusy(true);
    setDetailError('');
    setActionFeedback('');
    try {
      const updated = markAlertAsRead
        ? await markAlertAsRead(alertId)
        : await alertService.markAlertRead(alertId);
      applyAlertUpdate(updated || { id: alertId, is_read: true, read_at: new Date().toISOString() });
      await refreshUnreadAlerts();
      await fetchAlerts();
      setActionFeedback(isArabic ? 'تم تحديد التنبيه كمقروء ✓' : 'Alert marked as read ✓');
    } catch (err) {
      setDetailError(err?.message || 'Failed to mark alert as read.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleMarkAllRead = async () => {
    setActionBusy(true);
    setError('');
    setActionFeedback('');
    try {
      if (markAllAlertsAsRead) {
        await markAllAlertsAsRead();
      } else {
        await alertService.markAllAlertsRead();
      }
      await refreshUnreadAlerts();
      await fetchAlerts();
      if (selectedId) {
        const refreshed = await alertService.getAlertById(selectedId);
        setDetail(refreshed);
      }
      setActionFeedback(isArabic ? 'تم تحديد جميع التنبيهات كمقروءة ✓' : 'All factory alerts marked as read ✓');
    } catch (err) {
      setError(err?.message || 'Failed to mark all alerts as read.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleAcknowledgeAlert = async (alertId) => {
    setActionBusy(true);
    setDetailError('');
    setActionFeedback('');
    try {
      const updated = await alertService.acknowledgeAlert(alertId);
      applyAlertUpdate(updated);
      await refreshUnreadAlerts();
      await fetchAlerts();
      setActionFeedback('Alert acknowledged.');
    } catch (err) {
      setDetailError(err?.message || 'Failed to acknowledge alert.');
    } finally {
      setActionBusy(false);
    }
  };

  const handleResolveAlert = async (alertId) => {
    setActionBusy(true);
    setDetailError('');
    setActionFeedback('');
    try {
      const updated = await alertService.resolveAlert(alertId, resolutionNote.trim() || null);
      applyAlertUpdate(updated);
      await refreshUnreadAlerts();
      await fetchAlerts();
      setResolutionNote('');
      setActionFeedback('Alert resolved.');
    } catch (err) {
      setDetailError(err?.message || 'Failed to resolve alert.');
    } finally {
      setActionBusy(false);
    }
  };

  return (
    <>
      <Navbar
        title={isArabic ? 'التنبيهات' : 'Alerts'}
        subtitle={
          isArabic
            ? `تنبيهات السلامة المسجلة عبر /api/v1/alerts (${unreadCount} غير مقروء)`
            : `Persisted factory alerts via /api/v1/alerts (${unreadCount} unread)`
        }
        rightActions={
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={handleMarkAllRead}
              disabled={actionBusy || unreadCount === 0}
            >
              <CheckCheck size={14} />
              <span>{isArabic ? 'تحديد الكل كمقروء' : 'Mark All Read'}</span>
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={fetchAlerts}
              disabled={loading}
            >
              <RefreshCw size={14} className={loading ? 'spin-anim' : ''} />
              <span>{isArabic ? 'تحديث' : 'Refresh'}</span>
            </button>
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="incidents"
          title={isArabic ? 'مركز التنبيهات' : 'Alert Center'}
          description={
            isArabic
              ? 'استعراض التنبيهات المسجلة وتفاصيل الإرسال وإدارة حالة التنبيه والحوادث المرتبطة.'
              : 'Manage unread factory alerts, operator acknowledgment/resolution lifecycle, delivery records, and linked incidents.'
          }
        />

        {actionFeedback && (
          <div className="operix-card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem', borderLeft: '4px solid var(--success-color, #10b981)', fontSize: '0.85rem' }}>
            {actionFeedback}
          </div>
        )}

        <div className="operix-card" style={{ padding: '1rem', marginBottom: '1rem', display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
          <select
            aria-label="Filter by severity"
            className="form-control form-select"
            style={{ maxWidth: '175px' }}
            value={severityFilter}
            onChange={(e) => { setPage(1); setSeverityFilter(e.target.value); }}
          >
            <option value="">All Severities</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>

          <select
            aria-label="Filter by status"
            className="form-control form-select"
            style={{ maxWidth: '190px' }}
            value={statusFilter}
            onChange={(e) => { setPage(1); setStatusFilter(e.target.value); }}
          >
            <option value="">All Delivery Statuses</option>
            <option value="pending">Pending</option>
            <option value="dispatched">Dispatched</option>
            <option value="failed">Failed</option>
          </select>

          <select
            aria-label="Filter by alert lifecycle"
            className="form-control form-select"
            style={{ maxWidth: '180px' }}
            value={lifecycleFilter}
            onChange={(e) => { setPage(1); setLifecycleFilter(e.target.value); }}
          >
            <option value="">All Alert States</option>
            <option value="open">Open</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="resolved">Resolved</option>
          </select>

          <select
            aria-label="Filter by read state"
            className="form-control form-select"
            style={{ maxWidth: '165px' }}
            value={readFilter}
            onChange={(e) => { setPage(1); setReadFilter(e.target.value); }}
          >
            <option value="">All Read States</option>
            <option value="unread">Unread</option>
            <option value="read">Read</option>
          </select>

          <select
            aria-label="Filter by camera"
            className="form-control form-select"
            style={{ maxWidth: '215px' }}
            value={cameraFilter}
            onChange={(e) => { setPage(1); setCameraFilter(e.target.value); }}
          >
            <option value="">All Cameras</option>
            {(cameras || []).map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </div>

        {error && (
          <div className="operix-card" style={{ padding: '1rem', marginBottom: '1rem', borderColor: 'var(--danger-color, #ef4444)', display: 'flex', alignItems: 'center', gap: '10px', color: 'var(--danger-color, #ef4444)' }}>
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        <div style={{ display: 'grid', gridTemplateColumns: selectedId ? '1.4fr 1fr' : '1fr', gap: '1rem', alignItems: 'start' }}>
          <div className="operix-card" style={{ overflowX: 'auto' }}>
            {loading ? (
              <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-secondary)' }}>
                Loading alerts...
              </div>
            ) : displayedItems.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '2.5rem' }}>
                <Bell size={24} color="var(--text-light)" />
                <span style={{ color: 'var(--text-secondary)' }}>
                  No alerts found for the selected filters.
                </span>
              </div>
            ) : (
              <table className="operix-table" style={{ width: '100%' }}>
                <thead>
                  <tr>
                    <th>{isArabic ? 'الخطورة' : 'Severity'}</th>
                    <th>{isArabic ? 'الحالة' : 'Lifecycle'}</th>
                    <th>{isArabic ? 'الرسالة' : 'Message'}</th>
                    <th>{isArabic ? 'الكاميرا' : 'Camera'}</th>
                    <th>{isArabic ? 'الوقت' : 'Created At'}</th>
                    <th>{isArabic ? 'القراءة' : 'Read Status'}</th>
                  </tr>
                </thead>
                <tbody>
                  {displayedItems.map((al) => {
                    const camLabel = (al.camera_id && cameraNameById.get(al.camera_id)) || al.camera_id || '—';
                    const lifecycle = al.lifecycle_state || 'open';
                    const isUnread = !al.is_read;
                    return (
                      <tr
                        key={al.id}
                        onClick={() => handleSelectAlert(al.id)}
                        className={isUnread ? 'alert-row-unread' : 'alert-row-read'}
                        style={{
                          cursor: 'pointer',
                          backgroundColor: selectedId === al.id ? 'var(--bg-active-nav)' : undefined,
                          fontWeight: isUnread ? 600 : 400,
                        }}
                      >
                        <td>
                          <span className={`status-pill ${al.severity === 'critical' || al.severity === 'high' ? 'danger' : 'warning'}`}>
                            <span className="badge-dot" />
                            {al.severity}
                          </span>
                        </td>
                        <td>
                          <span className={`status-pill ${lifecycle === 'resolved' ? 'online' : lifecycle === 'acknowledged' ? 'warning' : 'neutral'}`}>
                            {lifecycle}
                          </span>
                        </td>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                            {isUnread ? (
                              <span className="status-pill warning" style={{ fontSize: '10px', padding: '2px 7px' }}>
                                {isArabic ? 'جديد' : 'New'}
                              </span>
                            ) : (
                              <span className="notif-inline-check" title={isArabic ? 'تمت القراءة' : 'Read'}>
                                <CheckCheck size={14} />
                              </span>
                            )}
                            <span>{al.message}</span>
                          </div>
                        </td>
                        <td>{camLabel}</td>
                        <td style={{ fontSize: '12px', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                          {al.created_at ? new Date(al.created_at).toLocaleString() : '—'}
                        </td>
                        <td onClick={(e) => e.stopPropagation()} style={{ whiteSpace: 'nowrap' }}>
                          {isUnread ? (
                            <button
                              type="button"
                              className="notif-mark-read-btn"
                              disabled={actionBusy}
                              onClick={() => handleMarkRead(al.id)}
                            >
                              <Check size={12} />
                              <span>{isArabic ? 'تحديد كمقروء' : 'Mark as read'}</span>
                            </button>
                          ) : (
                            <span className="notif-read-check-badge">
                              <CheckCheck size={13} />
                              <span>{isArabic ? 'تمت القراءة' : 'Read'}</span>
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>

          {selectedId && (
            <div className="operix-card" style={{ padding: '1rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                <h3 style={{ margin: 0, fontSize: '1rem' }}>Alert Details</h3>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => { setSelectedId(null); setDetail(null); }}>
                  Close
                </button>
              </div>
              {detailLoading ? (
                <div style={{ color: 'var(--text-secondary)' }}>Loading details...</div>
              ) : detailError ? (
                <div style={{ color: 'var(--danger-color, #ef4444)' }}>{detailError}</div>
              ) : detail ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem', fontSize: '0.875rem' }}>
                  <div><strong>ID:</strong> {detail.id}</div>
                  <div><strong>Severity:</strong> {detail.severity}</div>
                  <div><strong>Delivery Status:</strong> {detail.status}</div>
                  <div><strong>Alert Lifecycle:</strong> {detail.lifecycle_state || 'open'}</div>
                  <div><strong>Read State:</strong> {detail.is_read ? `Read (${detail.read_at ? new Date(detail.read_at).toLocaleString() : 'yes'})` : 'Unread'}</div>
                  {detail.resolution_note && (
                    <div><strong>Resolution Note:</strong> {detail.resolution_note}</div>
                  )}
                  <div><strong>Message:</strong> {detail.message}</div>

                  {/* Operator Alert Actions */}
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', padding: '10px', borderRadius: '8px', backgroundColor: 'var(--bg-card-subtle)', border: '1px solid var(--border-color)' }}>
                    <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                      {!detail.is_read && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={actionBusy}
                          onClick={() => handleMarkRead(detail.id)}
                        >
                          <Check size={14} />
                          <span>Mark Read</span>
                        </button>
                      )}
                      {canManageAlertLifecycle && (detail.lifecycle_state || 'open') === 'open' && (
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          disabled={actionBusy}
                          onClick={() => handleAcknowledgeAlert(detail.id)}
                        >
                          <ShieldCheck size={14} />
                          <span>Acknowledge Alert</span>
                        </button>
                      )}
                    </div>

                    {canManageAlertLifecycle && (detail.lifecycle_state || 'open') !== 'resolved' && (
                      <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap', alignItems: 'center' }}>
                        <input
                          type="text"
                          className="form-control"
                          placeholder="Optional resolution note..."
                          value={resolutionNote}
                          onChange={(e) => setResolutionNote(e.target.value)}
                          style={{ flex: 1, minWidth: '150px', fontSize: '0.8rem' }}
                        />
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={actionBusy}
                          onClick={() => handleResolveAlert(detail.id)}
                        >
                          <span>Resolve Alert</span>
                        </button>
                      </div>
                    )}
                  </div>

                  <div>
                    <strong>Linked Incident:</strong>{' '}
                    {detail.incident_id ? (
                      <Link to={`/incidents?incident=${encodeURIComponent(detail.incident_id)}`} className="text-link">
                        {detail.incident_id}
                      </Link>
                    ) : '—'}
                    {detail.incident ? ` (${detail.incident.state})` : ''}
                  </div>
                  <div>
                    <strong>Linked Events ({detail.events?.length || 0}):</strong>
                    {(detail.events || []).map((ev) => (
                      <div key={ev.id} style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                        • {ev.event_type} (
                        {ev.camera_id ? (
                          <Link to={`/monitoring?camera=${encodeURIComponent(ev.camera_id)}`} className="text-link">
                            {(ev.camera_id && cameraNameById.get(ev.camera_id)) || ev.camera_id}
                          </Link>
                        ) : 'no camera'}
                        )
                      </div>
                    ))}
                  </div>
                  <div>
                    <strong>Deliveries ({detail.deliveries?.length || 0}):</strong>
                    {(detail.deliveries || []).map((d) => (
                      <div key={d.id} style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                        • {d.channel}: {d.status} (attempts: {d.attempt_count})
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '1rem' }}>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={page <= 1 || loading}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            Previous
          </button>
          <span style={{ fontSize: '0.875rem', color: 'var(--text-secondary)' }}>
            Page {page} · Total {total} · Unread {unreadCount}
          </span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={page * PAGE_SIZE >= total || loading}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </div>
      </div>
    </>
  );
}
