import React, { useState, useEffect, useCallback } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { userService } from '../../services';
import { useLanguage } from '../../context/LanguageContext';
import { Check, Minus, Star, AlertCircle, RefreshCw } from 'lucide-react';

export default function RoleMatrixPage() {
  const { t, isArabic } = useLanguage();
  const [matrix, setMatrix] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadMatrix = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const rows = await userService.getRoleMatrix();
      setMatrix(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setError(err.message || 'Unable to load role permissions matrix.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadMatrix();
  }, [loadMatrix]);

  return (
    <>
      <Navbar
        title={t('settings.roleMatrixTitle')}
        subtitle={t('settings.roleMatrixBannerDesc')}
        backTo="/settings"
        backLabel={t('common.backToSettings')}
        rightActions={
          <button type="button" className="btn btn-secondary btn-sm" onClick={loadMatrix} disabled={loading}>
            <RefreshCw size={14} className={loading ? 'spin-anim' : ''} />
            <span>{t('common.refresh')}</span>
          </button>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="settings"
          compact
          title={t('settings.roleMatrixBannerTitle')}
          description={t('settings.roleMatrixBannerDesc')}
        />

        {error && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span style={{ flex: 1 }}>{error}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={loadMatrix}>
              Retry
            </button>
          </div>
        )}

        <div className="grid-2col-settings">
          {/* Left Table Panel */}
          <div className="operix-table-card">
            <div style={{ padding: '1.25rem 1.5rem', borderBottom: '1px solid var(--border-color)' }}>
              <h3 className="card-title">Role ⇄ Permission</h3>
              <p className="card-subtitle">Synchronized from /api/v1/roles & /api/v1/roles/permissions</p>
            </div>

            {loading ? (
              <div className="empty-state-box" style={{ padding: '3rem' }}>
                <span>Loading permissions matrix...</span>
              </div>
            ) : matrix.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '3rem' }}>
                <span>No permissions returned by the backend.</span>
              </div>
            ) : (
              <div className="table-responsive">
                <table className="operix-table">
                  <thead>
                    <tr>
                      <th>Code</th>
                      <th>Description</th>
                      <th style={{ textAlign: 'center' }}>Admin</th>
                      <th style={{ textAlign: 'center' }}>Manager</th>
                      <th style={{ textAlign: 'center' }}>Supervisor</th>
                      <th style={{ textAlign: 'center' }}>Viewer</th>
                    </tr>
                  </thead>
                  <tbody>
                    {matrix.map((perm) => (
                      <tr key={perm.code}>
                        <td className="font-mono" style={{ fontSize: '12px', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                          {perm.code}
                        </td>
                        <td style={{ fontWeight: 600 }}>
                          {perm.description}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {perm.admin ? <Check size={16} color="#10B981" /> : <Minus size={14} color="var(--text-light)" />}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {perm.manager ? <Check size={16} color="#10B981" /> : <Minus size={14} color="var(--text-light)" />}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {perm.supervisor ? <Check size={16} color="#10B981" /> : <Minus size={14} color="var(--text-light)" />}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          {perm.viewer ? <Check size={16} color="#10B981" /> : <Minus size={14} color="var(--text-light)" />}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Right Card: How access is resolved */}
          <div className="operix-card" style={{ height: 'fit-content' }}>
            <h3 className="card-title">How access is resolved</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.5rem' }}>
              Server-side RBAC enforcement
            </p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              {[
                'A user belongs to a factory through factory_memberships (is_active).',
                'The membership assigns one role_id (factory_admin, factory_manager, safety_supervisor, or viewer).',
                'FastAPI endpoints and Row-Level Security enforce role_permissions on every request.'
              ].map((txt, idx) => (
                <div key={idx} style={{ display: 'flex', gap: '12px' }}>
                  <div style={{ width: '26px', height: '26px', borderRadius: '50%', backgroundColor: 'var(--bg-active-nav)', color: 'var(--primary)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 800, fontSize: '12px', flexShrink: 0 }}>
                    {idx + 1}
                  </div>
                  <div style={{ fontSize: '13px', color: 'var(--text-primary)', lineHeight: 1.5 }}>{txt}</div>
                </div>
              ))}

              <div style={{ display: 'flex', gap: '12px', marginTop: '0.25rem', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)' }}>
                <div style={{ width: '26px', height: '26px', borderRadius: '50%', backgroundColor: 'var(--bg-card-subtle)', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                  <Star size={13} />
                </div>
                <div style={{ fontSize: '12.5px', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
                  Frontend visibility mirrors backend authorization, while FastAPI remains the security source of truth.
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
