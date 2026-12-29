import React, { useState } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { useNavigate } from 'react-router-dom';
import { ruleService } from '../../services';
import { Plus, Edit2, Sliders, AlertCircle, Info, Sparkles, Check } from 'lucide-react';

export default function RuleBuilderPage() {
  const { rules, toggleRule, createRule, factory } = useData();
  const { t, tSeverity, isArabic } = useLanguage();
  const navigate = useNavigate();
  const [errorMsg, setErrorMsg] = useState('');
  const [nlPrompt, setNlPrompt] = useState('');
  const [nlBusy, setNlBusy] = useState(false);
  const [nlResult, setNlResult] = useState(null);

  const handleCompileNL = async (e) => {
    e.preventDefault();
    if (!nlPrompt.trim()) return;
    setNlBusy(true);
    setErrorMsg('');
    try {
      const res = await ruleService.compileNaturalLanguageRule(nlPrompt.trim(), false);
      setNlResult(res);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to compile natural-language rule.');
    } finally {
      setNlBusy(false);
    }
  };

  const handleApproveNL = async () => {
    if (!nlResult?.rule_preview) return;
    setNlBusy(true);
    setErrorMsg('');
    try {
      await createRule(nlResult.rule_preview);
      setNlPrompt('');
      setNlResult(null);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save compiled rule.');
    } finally {
      setNlBusy(false);
    }
  };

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
        title={t('rules.title')}
        subtitle={t('rules.subtitle')}
        rightActions={
          <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/rules/edit/new')}>
            <Plus size={15} />
            <span>{t('rules.createRule')}</span>
          </button>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="rules"
          title={t('rules.bannerTitle')}
          description={t('rules.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={t('rules.activeBadge', { n: rules.filter((r) => r.enabled).length })}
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

        {/* Item 3: Natural Language -> Rules AI Compiler */}
        <div className="operix-card" style={{ marginBottom: '1.25rem' }}>
          <div className="card-header-flex" style={{ marginBottom: '0.75rem' }}>
            <div>
              <h3 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Sparkles size={16} color="var(--primary)" />
                <span>{isArabic ? 'إنشاء قاعدة ذكية باللغة الطبيعية (عربي / إنجليزي)' : 'Natural Language → Safety Rule Compiler'}</span>
              </h3>
              <p className="card-subtitle">
                {isArabic
                  ? 'اكتب القاعدة بالكلام العادي (مثال: "لو عامل بدون جوانتي لأكتر من 5 ثواني ابعت تنبيه عاجل") وسيحولها النظام لقاعدة ديناميكية للمراجعة.'
                  : 'Describe any operational rule in plain Arabic or English (e.g. "If no gloves detected for more than 5 seconds trigger critical alert") and approve in 1 click.'}
              </p>
            </div>
          </div>

          <form onSubmit={handleCompileNL} style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            <input
              type="text"
              className="form-control"
              style={{ flex: 1, minWidth: '240px' }}
              placeholder={isArabic ? 'مثال: لو فوركلفت دخل منطقة التحميل لأكتر من 6 ثواني بثقة 75% ابعت تنبيه حرج' : 'e.g. If a forklift is detected for more than 6 seconds at 75% confidence trigger a critical alert'}
              value={nlPrompt}
              onChange={(e) => setNlPrompt(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" disabled={nlBusy || !nlPrompt.trim()}>
              <Sparkles size={14} />
              <span>{nlBusy ? '...' : (isArabic ? 'تحويل لقاعدة JSON' : 'Compile Rule')}</span>
            </button>
          </form>

          {nlResult?.rule_preview && (
            <div style={{ marginTop: '12px', padding: '12px 14px', borderRadius: '10px', backgroundColor: 'var(--bg-card-subtle)', border: '1px solid var(--primary)' }}>
              <div style={{ fontSize: '12.5px', marginBottom: '8px', color: 'var(--text-primary)' }}>
                <strong>{nlResult.rule_preview.name}</strong> · <span style={{ color: 'var(--text-muted)' }}>{nlResult.explanation}</span>
              </div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', fontSize: '12px', marginBottom: '10px' }}>
                <span className="status-pill online">event: {nlResult.rule_preview.event_type}</span>
                {nlResult.rule_preview.custom_class_name && (
                  <span className="status-pill warning">class: {nlResult.rule_preview.custom_class_name}</span>
                )}
                <span className="status-pill danger">severity: {nlResult.rule_preview.severity}</span>
                {nlResult.rule_preview.min_duration_s != null && (
                  <span className="status-pill neutral">duration ≥ {nlResult.rule_preview.min_duration_s}s</span>
                )}
              </div>
              <div style={{ display: 'flex', gap: '8px' }}>
                <button type="button" className="btn btn-primary btn-sm" disabled={nlBusy} onClick={handleApproveNL}>
                  <Check size={14} />
                  <span>{isArabic ? 'اعتماد وحفظ القاعدة' : 'Approve & Save Rule'}</span>
                </button>
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => setNlResult(null)}>
                  {isArabic ? 'إلغاء' : 'Dismiss'}
                </button>
              </div>
            </div>
          )}
        </div>

        <div className="grid-2col-settings">
          {/* Safety Rules Policies List */}
          <div className="operix-card">
            <div className="card-header-flex">
              <div>
                <h3 className="card-title">{t('rules.safetyRules')}</h3>
                <p className="card-subtitle">
                  {t('rules.policiesCount', { total: rules.length, active: rules.filter((r) => r.enabled).length })}
                </p>
              </div>
            </div>

            {rules.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '2.75rem 1.5rem' }}>
                <Sliders size={28} color="var(--text-light)" />
                <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                  {t('rules.noRulesYet')}
                </span>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/rules/edit/new')}>
                  <Plus size={14} /> {t('rules.createFirstRule')}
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
                          title={t('rules.editRuleTitle')}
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
                        {rule.custom_class_name ? ` · class == "${rule.custom_class_name}"` : ''}
                        {rule.min_duration_s > 0 ? ` · > ${rule.min_duration_s}s` : ''}
                        {rule.min_confidence != null ? ` · conf ≥ ${rule.min_confidence}` : ''}
                      </span>

                      <span style={{ fontWeight: 800, color: 'var(--primary)' }}>IN</span>
                      <span>
                        {rule.zone_id
                          ? rule.inScope?.zone
                          : rule.department_id
                            ? rule.inScope?.department
                            : rule.sensor_id
                              ? rule.inScope?.sensor
                              : (rule.inScope?.zone || t('common.operixPlant'))}
                      </span>

                      <span style={{ fontWeight: 800, color: 'var(--primary)' }}>THEN</span>
                      <span>
                        {tSeverity(rule.severity || rule.ifDetection?.severity || 'medium')} · {rule.notify ? t('rules.dispatchAlerts') : t('rules.logOnly')}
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
                <h3 className="card-title">{t('rules.evalAndZones')}</h3>
                <span className="card-subtitle">{factory?.name || t('common.operixPlant')}</span>
              </div>
              <button type="button" className="btn btn-outline btn-sm" onClick={() => navigate('/rules/zones')}>
                {t('rules.zoneEditor')}
              </button>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
              <p style={{ margin: 0 }}>
                {t('rules.evalDesc')}
              </p>
              <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: 'var(--bg-card-subtle)', border: '1px solid var(--border-color)', display: 'flex', gap: '8px', alignItems: 'flex-start', fontSize: '12px' }}>
                <Info size={15} color="var(--primary)" style={{ flexShrink: 0, marginTop: '2px' }} />
                <span>
                  {t('rules.zoneNote')}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
