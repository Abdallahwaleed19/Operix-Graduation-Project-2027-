import React, { useState, useEffect, useCallback } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { Download, Plus, Check, AlertCircle, FileText, FileSpreadsheet, RefreshCw, X } from 'lucide-react';
import { reportService } from '../../services';

export default function ReportsPage() {
  const { hasPermission } = useAuth();
  const { t, isArabic } = useLanguage();
  const canGenerate = hasPermission('report.generate');

  const [reportsList, setReportsList] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [downloadingId, setDownloadingId] = useState(null);

  // Generation Form State
  const [reportType, setReportType] = useState('workforce');
  const [reportFormat, setReportFormat] = useState('pdf');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const loadReports = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const data = await reportService.getReports();
      setReportsList(Array.isArray(data) ? data : (data?.items || []));
    } catch (err) {
      setLoadError(err.message || 'Failed to load reports list.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleDownload = async (rep) => {
    const id = rep.id || rep.report_id;
    setDownloadingId(id);
    try {
      const fmt = String(rep.format || 'pdf').toLowerCase();
      const ext = fmt === 'excel' || fmt === 'xlsx' ? 'xlsx' : 'pdf';
      const rawName = rep.file_name || rep.title || `Operix_${rep.report_type || 'Safety'}_Report`;
      const cleanTitle = rawName.replace(/\.(pdf|xlsx)$/i, '').replace(/[^a-zA-Z0-9_-]/g, '_');
      await reportService.downloadReport(id, `${cleanTitle}.${ext}`);
      setFeedback({ type: 'success', text: `Downloaded ${cleanTitle}.${ext}` });
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Download failed.' });
    } finally {
      setDownloadingId(null);
      setTimeout(() => setFeedback(null), 4000);
    }
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    if (!canGenerate) return;
    setIsGenerating(true);
    setFeedback(null);

    const typeLabels = {
      workforce: 'Workforce Safety Compliance Report',
      incident: 'Incident Register Audit Report',
      camera_coverage: 'Camera Coverage & Uptime Report',
      comprehensive_safety: 'Comprehensive Plant Safety Report'
    };

    try {
      await reportService.generateReport({
        reportType,
        format: reportFormat,
        dateFrom: dateFrom || null,
        dateTo: dateTo || null,
        title: typeLabels[reportType] || 'Safety Compliance Report'
      });
      setModalOpen(false);
      setFeedback({ type: 'success', text: 'New report generated successfully and ready for download.' });
      await loadReports();
    } catch (err) {
      setFeedback({ type: 'error', text: err.message || 'Report generation failed.' });
    } finally {
      setIsGenerating(false);
      setTimeout(() => setFeedback(null), 5000);
    }
  };

  return (
    <>
      <Navbar
        title={t('reports.title')}
        subtitle={t('reports.subtitle')}
        rightActions={
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadReports} disabled={loading}>
              <RefreshCw size={14} className={loading ? 'spin-anim' : ''} />
              <span>{t('common.refresh')}</span>
            </button>
            {canGenerate && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => setModalOpen(true)}
              >
                <Plus size={15} />
                <span>{t('reports.generateReport')}</span>
              </button>
            )}
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="reports"
          title={t('reports.bannerTitle')}
          description={t('reports.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={t('reports.archivedBadge', { n: reportsList.length })}
              tone={reportsList.length > 0 ? 'online' : 'neutral'}
              pulse={false}
            />
          }
        />

        {feedback && (
          <div className={`inline-feedback-banner ${feedback.type === 'success' ? 'success' : 'error'}`}>
            {feedback.type === 'success' ? <Check size={16} /> : <AlertCircle size={16} />}
            <span>{feedback.text}</span>
          </div>
        )}

        {loadError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span style={{ flex: 1 }}>{loadError}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadReports}>
              {t('common.retry')}
            </button>
          </div>
        )}

        <div className="operix-table-card">
          <div style={{ padding: '1.25rem 1.5rem', borderBottom: '1px solid var(--border-color)' }}>
            <h3 className="card-title">{t('reports.libraryTitle')}</h3>
            <p className="card-subtitle">{t('reports.librarySub')}</p>
          </div>

          {loading ? (
            <div className="empty-state-box" style={{ padding: '3rem' }}>
              <span>{t('reports.loadingReports')}</span>
            </div>
          ) : reportsList.length === 0 ? (
            <div className="empty-state-box" style={{ padding: '3.25rem 1.5rem' }}>
              <FileText size={28} color="var(--text-light)" />
              <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                {t('reports.noReportsYet')}
              </span>
              {canGenerate && (
                <button type="button" className="btn btn-primary btn-sm" onClick={() => setModalOpen(true)}>
                  <Plus size={14} /> {t('reports.generateReport')}
                </button>
              )}
            </div>
          ) : (
            <div className="table-responsive">
              <table className="operix-table">
                <thead>
                  <tr>
                    <th>{t('reports.colTitle')}</th>
                    <th>{t('reports.colCreated')}</th>
                    <th>{t('reports.colFormat')}</th>
                    <th style={{ textAlign: 'end' }}>{t('common.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {reportsList.map((rep) => {
                    const id = rep.id || rep.report_id;
                    const fmt = String(rep.format || (String(rep.file_name || '').toLowerCase().endsWith('.xlsx') ? 'excel' : 'pdf')).toLowerCase();
                    const title = rep.title || rep.file_name || `${String(rep.report_type || 'Safety').replace(/_/g, ' ')} Report`;
                    const createdTs = rep.created_at || rep.generated_at;
                    const createdLabel = createdTs
                      ? new Date(createdTs).toLocaleString()
                      : (rep.period || rep.date || '—');

                    return (
                      <tr key={id}>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                            <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none', flexShrink: 0 }}>
                              {fmt === 'excel' || fmt === 'xlsx' ? (
                                <FileSpreadsheet size={16} color="#10B981" />
                              ) : (
                                <FileText size={16} color="var(--primary)" />
                              )}
                            </div>
                            <div>
                              <div style={{ fontWeight: 700, fontSize: '13.5px', color: 'var(--text-primary)' }}>
                                {title}
                              </div>
                              <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>
                                {rep.description || `${String(rep.report_type || 'safety').replace(/_/g, ' ')}`}
                              </div>
                            </div>
                          </div>
                        </td>
                        <td style={{ color: 'var(--text-secondary)', fontSize: '12.5px', whiteSpace: 'nowrap' }}>
                          {createdLabel}
                        </td>
                        <td>
                          <span className="status-pill neutral font-mono" style={{ fontSize: '11px', padding: '3px 8px', textTransform: 'uppercase' }}>
                            {rep.format || 'PDF'}
                          </span>
                        </td>
                        <td style={{ textAlign: 'end', whiteSpace: 'nowrap' }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            disabled={downloadingId === id}
                            onClick={() => handleDownload(rep)}
                          >
                            <Download size={13} />
                            <span>{downloadingId === id ? t('common.loading') : t('reports.download')}</span>
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          <div className="table-footer-meta">
            <span>{t('reports.archivedBadge', { n: reportsList.length })}</span>
            <span>{isArabic ? 'تتبع الصادرات صلاحيات RBAC لمصنعك.' : "Exports follow your factory's RBAC access permissions."}</span>
          </div>
        </div>
      </div>

      {/* Generate Report Modal */}
      {modalOpen && canGenerate && (
        <div className="modal-overlay" onClick={() => setModalOpen(false)}>
          <div className="modal-dialog" onClick={(e) => e.stopPropagation()} style={{ maxWidth: '460px' }}>
            <div className="modal-header">
              <h3 className="modal-title">{t('reports.modalTitle')}</h3>
              <button type="button" className="btn-icon" onClick={() => setModalOpen(false)} aria-label="Close modal">
                <X size={16} />
              </button>
            </div>
            <form onSubmit={handleGenerate}>
              <div className="modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                <div className="form-group" style={{ margin: 0 }}>
                  <label className="form-label">{t('reports.reportTypeLabel')}</label>
                  <select className="form-control form-select" value={reportType} onChange={(e) => setReportType(e.target.value)}>
                    <option value="workforce">{isArabic ? 'تقرير امتثال القوى العاملة' : 'Workforce Safety Compliance'}</option>
                    <option value="incident">{isArabic ? 'تدقيق سجل الحوادث' : 'Incident Register Audit'}</option>
                    <option value="camera_coverage">{isArabic ? 'تغطية وتوفر الكاميرات' : 'Camera Coverage & Uptime'}</option>
                    <option value="comprehensive_safety">{isArabic ? 'تقرير السلامة الشامل' : 'Comprehensive Safety Report'}</option>
                  </select>
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <label className="form-label">{t('reports.formatLabel')}</label>
                  <div style={{ display: 'flex', gap: '14px' }}>
                    <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '13px', cursor: 'pointer' }}>
                      <input type="radio" name="format" value="pdf" checked={reportFormat === 'pdf'} onChange={() => setReportFormat('pdf')} />
                      <span>PDF (.pdf)</span>
                    </label>
                    <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '13px', cursor: 'pointer' }}>
                      <input type="radio" name="format" value="excel" checked={reportFormat === 'excel'} onChange={() => setReportFormat('excel')} />
                      <span>Excel (.xlsx)</span>
                    </label>
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label className="form-label">{t('reports.dateFromLabel')}</label>
                    <input type="date" className="form-control" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
                  </div>
                  <div className="form-group" style={{ margin: 0 }}>
                    <label className="form-label">{t('reports.dateToLabel')}</label>
                    <input type="date" className="form-control" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
                  </div>
                </div>
              </div>

              <div className="modal-footer">
                <button type="button" className="btn btn-secondary" onClick={() => setModalOpen(false)}>
                  {t('common.cancel')}
                </button>
                <button type="submit" disabled={isGenerating} className="btn btn-primary">
                  {isGenerating ? t('reports.generating') : t('reports.createReportBtn')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
