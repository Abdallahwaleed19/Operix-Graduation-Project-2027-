import React, { useState, useEffect, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import {
  Download, CheckCircle, ExternalLink, ShieldCheck, CheckCircle2,
  AlertCircle, Eye, FileImage, AlertTriangle, RefreshCw, X, Search
} from 'lucide-react';
import { incidentService } from '../../services';
import { isMockEnabled } from '../../services/apiClient';

const PAGE_SIZE = 8;

function formatShortId(id) {
  const s = String(id || '');
  return s.length > 14 ? `${s.slice(0, 8)}…` : s;
}

export default function IncidentsPage() {
  const { incidents, events, alerts, acknowledgeIncident, resolveIncident, isLoading, refreshData } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus, tSeverity, isArabic } = useLanguage();
  const [searchParams] = useSearchParams();
  const requestedIncidentId = searchParams.get('incident');

  const [selectedIncidentId, setSelectedIncidentId] = useState(requestedIncidentId || null);
  const [statusFilter, setStatusFilter] = useState('All');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [evidenceModalOpen, setEvidenceModalOpen] = useState(false);

  // Action states
  const [actionLoading, setActionLoading] = useState(false);
  const [resolutionNote, setResolutionNote] = useState('');
  const [actionFeedback, setActionFeedback] = useState(null);
  const [feedbackBusy, setFeedbackBusy] = useState(false);

  const handleIncidentFeedback = async (verdict) => {
    if (!selectedIncident || !canResolve) return;
    setFeedbackBusy(true);
    setActionFeedback(null);
    try {
      const res = await incidentService.submitFeedback(selectedIncident.id, {
        verdict,
        notes: resolutionNote.trim() || null
      });
      setActionFeedback({
        type: 'success',
        message:
          verdict === 'false_alarm'
            ? (isArabic
                ? 'تم تسجيل الإنذار الخاطئ وحفظه تلقائياً كـ Hard Negative في استوديو المعايرة!'
                : `Marked as False Alarm${res?.hard_negative_saved ? ' — saved as Hard Negative in Calibration Studio!' : '.'}`)
            : (isArabic ? 'تم تأكيد المخالفة كمخالفة صحيحة (Valid Violation).' : 'Confirmed as Valid Violation for AI precision tracking.')
      });
    } catch (err) {
      setActionFeedback({ type: 'error', message: err.message || 'Failed to submit feedback.' });
    } finally {
      setFeedbackBusy(false);
    }
  };

  // Evidence states
  const [evidenceList, setEvidenceList] = useState([]);
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [evidenceError, setEvidenceError] = useState('');
  const [verifyingId, setVerifyingId] = useState(null);
  const [integrityById, setIntegrityById] = useState({});
  const [downloadingId, setDownloadingId] = useState(null);

  const canResolve = hasPermission('incident.resolve');
  const canViewEvidence = hasPermission('evidence.view');

  const openIncidentsCount = (incidents || []).filter(
    (i) => String(i.status || '').toLowerCase() !== 'resolved'
  ).length;

  const filteredIncidents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return (incidents || []).filter((i) => {
      const statusMatch =
        statusFilter === 'All' ||
        String(i.status || '').toLowerCase().includes(statusFilter.toLowerCase());
      const sevMatch =
        severityFilter === 'All' ||
        String(i.severity || '').toLowerCase() === severityFilter.toLowerCase();
      const queryMatch =
        !q ||
        String(i.id || '').toLowerCase().includes(q) ||
        String(i.type || i.event || i.incident_type || '').toLowerCase().includes(q) ||
        String(i.zone || i.location || '').toLowerCase().includes(q);
      return statusMatch && sevMatch && queryMatch;
    });
  }, [incidents, statusFilter, severityFilter, searchQuery]);

  const totalPages = Math.max(1, Math.ceil(filteredIncidents.length / PAGE_SIZE));
  const safePage = Math.min(currentPage, totalPages);
  const pagedIncidents = filteredIncidents.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  useEffect(() => {
    if (requestedIncidentId && (incidents || []).some((i) => String(i.id) === String(requestedIncidentId))) {
      setSelectedIncidentId(requestedIncidentId);
      return;
    }
    if (!selectedIncidentId && filteredIncidents.length > 0) {
      setSelectedIncidentId(filteredIncidents[0].id);
    }
  }, [requestedIncidentId, incidents, filteredIncidents, selectedIncidentId]);

  const selectedIncident =
    (incidents || []).find((i) => i.id === selectedIncidentId) || filteredIncidents[0] || null;

  const loadEvidenceForIncident = async (incidentId) => {
    if (!incidentId || !canViewEvidence) {
      setEvidenceList([]);
      return;
    }
    setEvidenceLoading(true);
    setEvidenceError('');
    try {
      const data = await incidentService.listEvidence({ incidentId });
      const items = Array.isArray(data) ? data : (data?.items || []);
      setEvidenceList(items);
    } catch (err) {
      setEvidenceList([]);
      setEvidenceError(err.message || 'Unable to load evidence records.');
    } finally {
      setEvidenceLoading(false);
    }
  };

  useEffect(() => {
    if (evidenceModalOpen && selectedIncident?.id) {
      loadEvidenceForIncident(selectedIncident.id);
    }
  }, [evidenceModalOpen, selectedIncident?.id]);

  const handleAcknowledge = async () => {
    if (!selectedIncident || !canResolve) return;
    setActionLoading(true);
    setActionFeedback(null);
    try {
      await acknowledgeIncident(selectedIncident.id);
      setActionFeedback({ type: 'success', message: 'Incident acknowledged and moved to Under Review.' });
    } catch (err) {
      setActionFeedback({ type: 'error', message: err.message || 'Failed to acknowledge incident.' });
    } finally {
      setActionLoading(false);
    }
  };

  const handleResolve = async () => {
    if (!selectedIncident || !canResolve) return;
    setActionLoading(true);
    setActionFeedback(null);
    try {
      await resolveIncident(selectedIncident.id, resolutionNote.trim() || null);
      setResolutionNote('');
      setActionFeedback({ type: 'success', message: 'Incident marked as resolved.' });
    } catch (err) {
      setActionFeedback({ type: 'error', message: err.message || 'Failed to resolve incident.' });
    } finally {
      setActionLoading(false);
    }
  };

  const handleVerifyIntegrity = async (evId) => {
    setVerifyingId(evId);
    try {
      const res = await incidentService.verifyEvidenceIntegrity(evId);
      const valid = res.integrity_status === 'valid' || res.status === 'valid' || res.is_valid === true;
      setIntegrityById((prev) => ({
        ...prev,
        [evId]: {
          valid,
          sha256: res.sha256 || res.computed_sha256,
          message: res.message || (valid ? 'SHA-256 checksum matches stored evidence record.' : 'Integrity mismatch detected.')
        }
      }));
    } catch (err) {
      setIntegrityById((prev) => ({
        ...prev,
        [evId]: { valid: false, message: err.message || 'Verification failed.' }
      }));
    } finally {
      setVerifyingId(null);
    }
  };

  const handleDownloadEvidence = async (ev) => {
    const evId = ev.evidence_id || ev.id;
    setDownloadingId(evId);
    try {
      const ext = ev.content_type?.includes('video') ? 'mp4' : 'jpg';
      const filename = ev.filename || `Operix_Evidence_${formatShortId(evId)}.${ext}`;
      await incidentService.downloadEvidence(evId, filename);
    } catch (err) {
      setEvidenceError(err.message || 'Failed to download evidence file.');
    } finally {
      setDownloadingId(null);
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file || !selectedIncident) return;

    const reader = new FileReader();
    reader.onload = async () => {
      const base64Data = String(reader.result).replace(/^data:[^;]+;base64,/, '');
      try {
        await incidentService.uploadEvidence({
          eventId: selectedIncident.id,
          kind: file.type.startsWith('video') ? 'clip' : 'snapshot',
          fileBase64: base64Data,
          contentType: file.type || 'image/jpeg'
        });
        await loadEvidenceForIncident(selectedIncident.id);
      } catch (err) {
        setEvidenceError(err.message || 'Upload requires a valid associated event UUID.');
      }
    };
    reader.readAsDataURL(file);
  };

  const handleExportCsv = () => {
    if (filteredIncidents.length === 0) return;
    const headers = ['ID', 'Type', 'Zone', 'Severity', 'Status', 'Timestamp', 'Resolution Note'];
    const escapeCell = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const rows = filteredIncidents.map((i) =>
      [
        i.id,
        i.type || i.event || i.incident_type,
        i.zone || i.location || 'Factory Floor',
        i.severity,
        i.status,
        i.opened_at || i.time || i.timestamp || '',
        i.resolution_note || ''
      ]
        .map(escapeCell)
        .join(',')
    );
    const csv = [headers.join(','), ...rows].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `operix_incidents_${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return (
    <>
      <Navbar
        title={t('incidents.title')}
        subtitle={t('incidents.subtitle')}
        rightActions={
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => refreshData()}
              disabled={isLoading}
            >
              <RefreshCw size={14} className={isLoading ? 'spin-anim' : ''} />
              <span>{t('common.refresh')}</span>
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={filteredIncidents.length === 0}
              onClick={handleExportCsv}
            >
              <Download size={14} />
              <span>{t('incidents.exportCsv')}</span>
            </button>
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="incidents"
          title={t('incidents.bannerTitle')}
          description={t('incidents.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={openIncidentsCount > 0 ? t('incidents.openAlertsBadge', { n: openIncidentsCount }) : t('incidents.allClear')}
              tone={openIncidentsCount > 0 ? 'warning' : 'online'}
              pulse={openIncidentsCount > 0}
            />
          }
        />

        {actionFeedback && (
          <div className={`inline-feedback-banner ${actionFeedback.type === 'success' ? 'success' : 'error'}`}>
            {actionFeedback.type === 'success' ? <CheckCircle2 size={16} /> : <AlertCircle size={16} />}
            <span style={{ flex: 1 }}>{actionFeedback.message}</span>
          </div>
        )}

        <div className="grid-2col-settings">
          {/* Left Table Panel */}
          <div className="operix-table-card">
            <div style={{ padding: '1.25rem 1.5rem', display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderBottom: '1px solid var(--border-color)', flexWrap: 'wrap', gap: '10px' }}>
              <div>
                <h3 className="card-title">{t('incidents.registerTitle')}</h3>
                <span className="card-subtitle">{t('incidents.matchingCount', { n: filteredIncidents.length })}</span>
              </div>

              <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
                <div className="input-with-icon" style={{ width: '190px' }}>
                  <Search size={14} />
                  <input
                    type="text"
                    className="form-control"
                    style={{ paddingTop: '0.4rem', paddingBottom: '0.4rem', fontSize: '12px' }}
                    placeholder={t('incidents.searchPlaceholder')}
                    aria-label={t('incidents.searchPlaceholder')}
                    value={searchQuery}
                    onChange={(e) => {
                      setSearchQuery(e.target.value);
                      setCurrentPage(1);
                    }}
                  />
                </div>

                <select
                  className="form-control form-select"
                  style={{ width: '135px', padding: '0.4rem 0.75rem', fontSize: '12px' }}
                  value={severityFilter}
                  aria-label="Filter by severity"
                  onChange={(e) => {
                    setSeverityFilter(e.target.value);
                    setCurrentPage(1);
                  }}
                >
                  <option value="All">{isArabic ? 'كل درجات الخطورة' : 'All severities'}</option>
                  <option value="Critical">{tSeverity('Critical')}</option>
                  <option value="High">{tSeverity('High')}</option>
                  <option value="Medium">{tSeverity('Medium')}</option>
                  <option value="Low">{tSeverity('Low')}</option>
                </select>

                <select
                  className="form-control form-select"
                  style={{ width: '140px', padding: '0.4rem 0.75rem', fontSize: '12px' }}
                  value={statusFilter}
                  aria-label="Filter by status"
                  onChange={(e) => {
                    setStatusFilter(e.target.value);
                    setCurrentPage(1);
                  }}
                >
                  <option value="All">{isArabic ? 'كل الحالات' : 'All statuses'}</option>
                  <option value="Open">{t('common.open')}</option>
                  <option value="Review">{t('common.underReview')}</option>
                  <option value="Resolved">{t('common.resolved')}</option>
                </select>
              </div>
            </div>

            {filteredIncidents.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '3.5rem 1.5rem' }}>
                <AlertTriangle size={28} color="var(--text-light)" />
                <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                  {incidents.length === 0 ? t('dashboard.noSafetyIncidents') : t('incidents.noMatching')}
                </span>
              </div>
            ) : (
              <>
                <div className="table-responsive">
                  <table className="operix-table">
                    <thead>
                      <tr>
                        <th>ID</th>
                        <th>{t('incidents.colIncident')}</th>
                        <th>{t('incidents.colTime')}</th>
                        <th>{t('incidents.colSeverity')}</th>
                        <th>{t('incidents.colStatus')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {pagedIncidents.map((inc) => {
                        const isSelected = selectedIncident?.id === inc.id;
                        const sev = String(inc.severity || 'Medium').toLowerCase();
                        const dotColor = sev === 'critical' || sev === 'high' ? '#EF4444' : sev === 'medium' ? '#F59E0B' : '#10B981';

                        return (
                          <tr
                            key={inc.id}
                            onClick={() => {
                              setSelectedIncidentId(inc.id);
                              setActionFeedback(null);
                            }}
                            style={{
                              cursor: 'pointer',
                              backgroundColor: isSelected ? 'var(--bg-active-nav)' : undefined
                            }}
                          >
                            <td className="font-mono" style={{ fontWeight: 600, fontSize: '12px', whiteSpace: 'nowrap' }} title={inc.id}>
                              {formatShortId(inc.id)}
                            </td>
                            <td style={{ fontWeight: 700, whiteSpace: 'nowrap' }}>
                              {inc.type || inc.event || inc.incident_type}
                            </td>
                            <td style={{ color: 'var(--text-muted)', whiteSpace: 'nowrap', fontSize: '12px' }}>
                              {inc.time || inc.timestamp || '—'}
                            </td>
                            <td style={{ whiteSpace: 'nowrap' }}>
                              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                                <span className="badge-dot" style={{ backgroundColor: dotColor }} />
                                <span style={{ fontSize: '12.5px' }}>{tSeverity(inc.severity)}</span>
                              </span>
                            </td>
                            <td style={{ whiteSpace: 'nowrap' }}>
                              <span className={`status-pill ${String(inc.status || 'open').toLowerCase().replace(/\s+/g, '-')}`}>
                                {tStatus(inc.status)}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="table-footer-meta">
                  <span>
                    {isArabic
                      ? `عرض ${(safePage - 1) * PAGE_SIZE + 1}–${Math.min(safePage * PAGE_SIZE, filteredIncidents.length)} من ${filteredIncidents.length}`
                      : `Showing ${(safePage - 1) * PAGE_SIZE + 1}–${Math.min(safePage * PAGE_SIZE, filteredIncidents.length)} of ${filteredIncidents.length}`}
                  </span>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      disabled={safePage <= 1}
                      onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                    >
                      {isArabic ? 'السابق' : 'Prev'}
                    </button>
                    <span style={{ fontWeight: 700, fontSize: '12px' }}>
                      {isArabic ? `صفحة ${safePage} / ${totalPages}` : `Page ${safePage} / ${totalPages}`}
                    </span>
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      disabled={safePage >= totalPages}
                      onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                    >
                      {isArabic ? 'التالي' : 'Next'}
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>

          {/* Right Incident Detail & Audit Inspector */}
          {selectedIncident ? (
            <div className="operix-card">
              <div style={{ marginBottom: '1.25rem' }}>
                <div style={{ fontSize: '11.5px', fontFamily: 'JetBrains Mono', color: 'var(--text-muted)', marginBottom: '4px' }}>
                  {selectedIncident.id}
                </div>
                <h3 className="card-title" style={{ fontSize: '18px' }}>
                  {selectedIncident.type || selectedIncident.event || selectedIncident.incident_type}
                </h3>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginTop: '8px', fontSize: '12.5px', flexWrap: 'wrap' }}>
                  <span className={`status-pill ${String(selectedIncident.severity || '').toLowerCase() === 'high' || String(selectedIncident.severity || '').toLowerCase() === 'critical' ? 'danger' : 'warning'}`}>
                    <span className="badge-dot" />
                    {tSeverity(selectedIncident.severity)}
                  </span>
                  <span className={`status-pill ${String(selectedIncident.status || '').toLowerCase() === 'resolved' ? 'resolved' : 'review'}`}>
                    {tStatus(selectedIncident.status)}
                  </span>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px', padding: '12px', backgroundColor: 'var(--bg-card-subtle)', borderRadius: '8px', border: '1px solid var(--border-subtle)', marginBottom: '1.25rem', fontSize: '12.5px' }}>
                <div>
                  <span style={{ color: 'var(--text-muted)', display: 'block', fontSize: '11px' }}>{isArabic ? 'وقت الفتح' : 'Opened'}</span>
                  <strong>{selectedIncident.time || (selectedIncident.opened_at ? new Date(selectedIncident.opened_at).toLocaleString() : '—')}</strong>
                </div>
                {selectedIncident.resolved_at && (
                  <div>
                    <span style={{ color: 'var(--text-muted)', display: 'block', fontSize: '11px' }}>{isArabic ? 'وقت الحل' : 'Resolved'}</span>
                    <strong>{new Date(selectedIncident.resolved_at).toLocaleString()}</strong>
                  </div>
                )}
                <div>
                  <span style={{ color: 'var(--text-muted)', display: 'block', fontSize: '11px' }}>{isArabic ? 'المصدر' : 'Source'}</span>
                  <strong>{selectedIncident.camera || selectedIncident.zone || 'Factory Vision'}</strong>
                </div>
                <div>
                  <span style={{ color: 'var(--text-muted)', display: 'block', fontSize: '11px' }}>{isArabic ? 'المدة' : 'Duration'}</span>
                  <strong>
                    {(() => {
                      const startMs = selectedIncident.opened_at ? new Date(selectedIncident.opened_at).getTime() : NaN;
                      const endIso = selectedIncident.resolved_at || selectedIncident.last_event_at;
                      const endMs = endIso ? new Date(endIso).getTime() : NaN;
                      if (!Number.isFinite(startMs) || !Number.isFinite(endMs) || endMs < startMs) return '—';
                      const sec = Math.round((endMs - startMs) / 1000);
                      return sec >= 60 ? `${Math.floor(sec / 60)}m ${sec % 60}s` : `${sec}s`;
                    })()}
                  </strong>
                </div>
                <div>
                  <span style={{ color: 'var(--text-muted)', display: 'block', fontSize: '11px' }}>{isArabic ? 'الأحداث والتنبيهات المرتبطة' : 'Linked Events / Alerts'}</span>
                  <strong>
                    {(events || []).filter((e) => e.incident_id === selectedIncident.id).length} events ·{' '}
                    {(alerts || []).filter((a) => a.incident_id === selectedIncident.id).length} alerts
                  </strong>
                </div>
              </div>

              {selectedIncident.resolution_note && (
                <div style={{ padding: '10px 12px', borderRadius: '8px', backgroundColor: 'var(--success-bg)', border: '1px solid var(--success-border)', color: 'var(--success-text)', fontSize: '12.5px', marginBottom: '1.25rem' }}>
                  <strong>{isArabic ? 'ملاحظة الحل:' : 'Resolution Note:'}</strong> {selectedIncident.resolution_note}
                </div>
              )}

              {/* Audit Trail */}
              <div>
                <h4 style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '0.75rem' }}>
                  {isArabic ? 'سجل التدقيق' : 'Audit trail'}
                </h4>
                {(selectedIncident.auditTrail || []).length === 0 ? (
                  <div style={{ fontSize: '12.5px', color: 'var(--text-muted)' }}>
                    {isArabic ? 'لا توجد قيود تدقيق مسجلة.' : 'No audit entries recorded.'}
                  </div>
                ) : (
                  <div className="audit-trail-timeline">
                    {selectedIncident.auditTrail.map((step, idx) => (
                      <div key={idx} className="audit-step">
                        <div className="audit-step-title">{step.text}</div>
                        <div className="audit-step-meta">{step.time} · {step.detail}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Resolution Note Input for Authorized Roles */}
              {canResolve && selectedIncident.status !== 'Resolved' && (
                <div className="form-group" style={{ marginTop: '1.25rem', marginBottom: '0.75rem' }}>
                  <label className="form-label" style={{ fontSize: '12px' }}>{t('incidents.resolutionPlaceholder')}</label>
                  <input
                    type="text"
                    className="form-control"
                    placeholder={t('incidents.resolutionPlaceholder')}
                    value={resolutionNote}
                    onChange={(e) => setResolutionNote(e.target.value)}
                  />
                </div>
              )}

              {/* Action Buttons */}
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', marginTop: '1rem' }}>
                {canResolve && selectedIncident.status === 'Open' && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    style={{ flex: 1 }}
                    disabled={actionLoading}
                    onClick={handleAcknowledge}
                  >
                    <Eye size={15} />
                    <span>{t('incidents.acknowledgeBtn')}</span>
                  </button>
                )}

                {canResolve && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ flex: 1 }}
                    disabled={selectedIncident.status === 'Resolved' || actionLoading}
                    onClick={handleResolve}
                  >
                    <CheckCircle size={15} />
                    <span>{selectedIncident.status === 'Resolved' ? t('common.resolved') : t('incidents.resolveBtn')}</span>
                  </button>
                )}

                {canViewEvidence && (
                  <button
                    type="button"
                    className="btn btn-outline"
                    style={{ flex: 1 }}
                    onClick={() => setEvidenceModalOpen(true)}
                  >
                    <ExternalLink size={15} />
                    <span>{t('incidents.viewEvidenceBtn')}</span>
                  </button>
                )}
              </div>

              {/* Item 8: Human Feedback Loop (Valid Violation vs False Alarm -> Hard Negative) */}
              {canResolve && (
                <div style={{ marginTop: '1rem', paddingTop: '0.9rem', borderTop: '1px solid var(--border-subtle)' }}>
                  <div style={{ fontSize: '12px', fontWeight: 700, color: 'var(--text-secondary)', marginBottom: '8px' }}>
                    {isArabic ? 'تقييم دقة الذكاء الاصطناعي (Human Feedback Loop)' : 'AI Accuracy Feedback (Active Learning)'}
                  </div>
                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      style={{ flex: 1, borderColor: 'rgba(16, 185, 129, 0.45)', color: '#10B981' }}
                      disabled={feedbackBusy}
                      onClick={() => handleIncidentFeedback('valid_violation')}
                    >
                      <CheckCircle2 size={14} />
                      <span>{isArabic ? '✓ مخالفة صحيحة (Valid)' : '✓ Valid Violation'}</span>
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger-outline btn-sm"
                      style={{ flex: 1 }}
                      disabled={feedbackBusy}
                      onClick={() => handleIncidentFeedback('false_alarm')}
                    >
                      <AlertTriangle size={14} />
                      <span>{isArabic ? '✕ إنذار خاطئ (False Alarm)' : '✕ False Alarm'}</span>
                    </button>
                  </div>
                </div>
              )}

              {!canResolve && (
                <div style={{ marginTop: '1rem', fontSize: '12px', color: 'var(--text-muted)' }}>
                  {t('incidents.readOnlyNotice')}
                </div>
              )}
            </div>
          ) : (
            <div className="operix-card empty-state-box">
              <span>{t('incidents.selectHint')}</span>
            </div>
          )}
        </div>
      </div>

      {/* Evidence Modal */}
      {evidenceModalOpen && selectedIncident && (
        <div className="modal-overlay" onClick={() => setEvidenceModalOpen(false)}>
          <div className="modal-dialog" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '580px' }}>
            <div className="modal-header">
              <h3 className="modal-title">{t('incidents.evidenceModalTitle')} · {formatShortId(selectedIncident.id)}</h3>
              <button type="button" className="btn-icon" onClick={() => setEvidenceModalOpen(false)} aria-label="Close modal">
                <X size={16} />
              </button>
            </div>

            <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {evidenceError && (
                <div className="inline-feedback-banner error">
                  <AlertCircle size={15} />
                  <span>{evidenceError}</span>
                </div>
              )}

              {evidenceLoading ? (
                <div className="empty-state-box" style={{ padding: '2rem' }}>
                  <span>{t('common.loading')}</span>
                </div>
              ) : evidenceList.length === 0 ? (
                <div className="empty-state-box" style={{ padding: '2rem' }}>
                  <FileImage size={26} color="var(--text-light)" />
                  <span>{t('incidents.noEvidence')}</span>
                </div>
              ) : (
                evidenceList.map((ev) => {
                  const evId = ev.evidence_id || ev.id;
                  const integrity = integrityById[evId];
                  return (
                    <div
                      key={evId}
                      style={{
                        padding: '1rem',
                        backgroundColor: 'var(--bg-card-subtle)',
                        borderRadius: '10px',
                        border: '1px solid var(--border-color)',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '8px'
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                        <strong style={{ fontSize: '13px', textTransform: 'uppercase' }}>
                          {ev.kind || 'Snapshot'} · {ev.content_type || 'image/jpeg'}
                        </strong>
                        <span className="status-pill neutral font-mono" style={{ fontSize: '11px' }}>
                          {ev.size_bytes ? `${Math.round(ev.size_bytes / 1024)} KB` : 'File'}
                        </span>
                      </div>

                      <div style={{ fontSize: '11.5px', fontFamily: 'JetBrains Mono', color: 'var(--text-secondary)', wordBreak: 'break-all' }}>
                        <strong>SHA-256:</strong> {ev.sha256 || '—'}
                      </div>

                      {integrity && (
                        <div className={`inline-feedback-banner ${integrity.valid ? 'success' : 'error'}`} style={{ marginBottom: 0 }}>
                          {integrity.valid ? <CheckCircle2 size={15} /> : <AlertCircle size={15} />}
                          <span>{integrity.message}</span>
                        </div>
                      )}

                      <div style={{ display: 'flex', gap: '8px', marginTop: '4px' }}>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          disabled={verifyingId === evId}
                          onClick={() => handleVerifyIntegrity(evId)}
                        >
                          <ShieldCheck size={14} />
                          <span>{verifyingId === evId ? t('incidents.verifying') : t('incidents.verifyChecksum')}</span>
                        </button>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={downloadingId === evId}
                          onClick={() => handleDownloadEvidence(ev)}
                        >
                          <Download size={14} />
                          <span>{downloadingId === evId ? t('common.loading') : t('incidents.downloadEvidence')}</span>
                        </button>
                      </div>
                    </div>
                  );
                })
              )}

              {canResolve && isMockEnabled('evidence') && (
                <div style={{ borderTop: '1px solid var(--border-color)', paddingTop: '10px' }}>
                  <label style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-secondary)', display: 'block', marginBottom: '6px' }}>
                    {t('incidents.uploadEvidence')}
                  </label>
                  <input type="file" accept="image/*,video/*" onChange={handleFileUpload} style={{ fontSize: '12px' }} />
                </div>
              )}
            </div>

            <div className="modal-footer">
              <button type="button" className="btn btn-primary btn-sm" onClick={() => setEvidenceModalOpen(false)}>
                {isArabic ? 'إغلاق' : 'Close'}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
