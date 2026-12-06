import React, { useState } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import { useData } from '../../context/DataContext';
import { useNavigate } from 'react-router-dom';
import { Plus, Edit2, Sliders, AlertCircle, Info } from 'lucide-react';

export default function RuleBuilderPage() {
  const { rules, toggleRule, factory } = useData();
  const navigate = useNavigate();
  const [errorMsg, setErrorMsg] = useState('');

  const handleToggle = async (id) => {
    setErrorMsg('');
    try {
      await toggleRule(id);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to update rule status.');
    }
  };

  return (
    <>
      <Navbar
        title="No-Code Rule Builder"
        subtitle="Define detection policies, thresholds, and alert actions"
        rightActions={
          <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/rules/edit/new')}>
            <Plus size={15} />
            <span>Create rule</span>
          </button>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="rules"
          title="No-Code Safety Rule Engine"
          description="Automate AI vision hazard detection policies, confidence thresholds, and real-time alert triggers."
          badge={
            <LiveStatusIndicator
              label={`${rules.filter((r) => r.enabled).length} Active Policy(s)`}
              tone={rules.some((r) => r.enabled) ? 'online' : 'neutral'}
              pulse={rules.some((r) => r.enabled)}
            />
          }
        />

        {errorMsg && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}

        <div className="grid-2col-settings">
          {/* Safety Rules Policies List */}
          <div className="operix-card">
            <div className="card-header-flex">
              <div>
                <h3 className="card-title">Safety rules</h3>
                <p className="card-subtitle">
                  {rules.length} policies · {rules.filter((r) => r.enabled).length} active
                </p>
              </div>
            </div>

            {rules.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '2.75rem 1.5rem' }}>
                <Sliders size={28} color="var(--text-light)" />
                <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                  No safety rules configured in database yet.
                </span>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/rules/edit/new')}>
                  <Plus size={14} /> Create first rule
                </button>
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                {rules.map((rule) => (
                  <div
                    key={rule.id}
                    style={{
                      backgroundColor: 'var(--bg-card-subtle)',
                      border: '1px solid var(--border-color)',
                      borderRadius: 'var(--radius-md)',
                      padding: '1.25rem'
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.85rem', gap: '8px' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', minWidth: 0 }}>
                        <span style={{ fontSize: '15px', fontWeight: 700, color: 'var(--text-primary)' }}>
                          {rule.name}
                        </span>
                        <button
                          type="button"
                          className="btn-icon"
                          style={{ width: '28px', height: '28px' }}
                          title="Edit rule logic"
                          aria-label={`Edit rule ${rule.name}`}
                          onClick={() => navigate(`/rules/edit/${rule.id}`)}
                        >
                          <Edit2 size={13} />
                        </button>
                      </div>

                      <label className="switch-wrapper">
                        <input
                          type="checkbox"
                          className="switch-input"
                          checked={Boolean(rule.enabled)}
                          onChange={() => handleToggle(rule.id)}
                          aria-label={`Toggle ${rule.name}`}
                        />
                        <span className="switch-slider" />
                      </label>
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: '55px 1fr', rowGap: '6px', fontSize: '13px' }}>
                      <span style={{ fontWeight: 800, color: 'var(--primary)' }}>IF</span>
                      <span>
                        {String(rule.event_type || rule.ifDetection?.eventType || '').replace(/_/g, ' ')}
                        {rule.min_confidence != null ? ` · conf ≥ ${rule.min_confidence}` : ''}
                      </span>

                      <span style={{ fontWeight: 800, color: 'var(--primary)' }}>IN</span>
                      <span>{rule.inScope?.zone || 'Factory Wide'}</span>

                      <span style={{ fontWeight: 800, color: 'var(--primary)' }}>THEN</span>
                      <span>
                        {String(rule.severity || rule.ifDetection?.severity || 'medium').toUpperCase()} · {rule.notify ? 'Dispatch alerts' : 'Log only'}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Right Rule Scope & Zone Status Card */}
          <div className="operix-card" style={{ height: 'fit-content' }}>
            <div className="card-header-flex">
              <div>
                <h3 className="card-title">Rule evaluation & zones</h3>
                <span className="card-subtitle">{factory?.name || 'Active Factory'}</span>
              </div>
              <button type="button" className="btn btn-outline btn-sm" onClick={() => navigate('/rules/zones')}>
                Zone Editor
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
              <p style={{ margin: 0 }}>
                Safety rules are evaluated automatically by the backend engine whenever Computer Vision events or sensor anomalies are ingested.
              </p>
              <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: 'var(--bg-card-subtle)', border: '1px solid var(--border-color)', display: 'flex', gap: '8px', alignItems: 'flex-start', fontSize: '12px' }}>
                <Info size={15} color="var(--primary)" style={{ flexShrink: 0, marginTop: '2px' }} />
                <span>
                  Rules can target the entire factory, a specific sensor, or a monitoring zone UUID. Dedicated zone CRUD endpoints are not yet exposed by the backend API.
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
