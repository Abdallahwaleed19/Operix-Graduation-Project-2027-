import React, { useState, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useParams, useNavigate } from 'react-router-dom';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { useFeedback } from '../../context/FeedbackContext';
import { ruleService } from '../../services';
import { AlertCircle } from 'lucide-react';

const EVENT_TYPE_OPTIONS = [
  { value: 'ppe_violation', label: 'PPE Violation (Helmet / Vest)' },
  { value: 'restricted_zone_intrusion', label: 'Restricted Zone Intrusion' },
  { value: 'potential_fatigue', label: 'Potential Fatigue' },
  { value: 'fall', label: 'Fall Detected' },
  { value: 'fire', label: 'Fire Detected' },
  { value: 'smoke', label: 'Smoke Detected' },
  { value: 'temperature_anomaly', label: 'Temperature Anomaly' },
  { value: 'source_failure', label: 'Source Failure' }
];

export default function EditRulePage() {
  const { id } = useParams();
  const isNew = id === 'new';
  const navigate = useNavigate();
  const { rules, sensors, createRule, updateRule, deleteRule, isLoading } = useData();
  const { t, isArabic } = useLanguage();

  const [fetchedRule, setFetchedRule] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);

  const storeRule = !isNew ? rules.find((r) => String(r.id) === String(id)) : null;
  const existingRule = storeRule || fetchedRule;

  const [name, setName] = useState(existingRule?.name || '');
  const [eventType, setEventType] = useState(existingRule?.event_type || 'ppe_violation');
  const [severity, setSeverity] = useState(String(existingRule?.severity || 'high').toLowerCase());
  const [minConfidence, setMinConfidence] = useState(existingRule?.min_confidence ?? 0.8);
  const [minDuration, setMinDuration] = useState(existingRule?.min_duration_s ?? 0);
  const [customClassName, setCustomClassName] = useState(existingRule?.custom_class_name || '');
  const [sensorId, setSensorId] = useState(existingRule?.sensor_id || '');
  const [notify, setNotify] = useState(existingRule?.notify ?? true);
  const [enabled, setEnabled] = useState(existingRule?.enabled ?? true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (isNew || storeRule || isLoading || !id) return undefined;
    let mounted = true;
    setLookupLoading(true);
    ruleService
      .getRuleById(id)
      .then((rule) => {
        if (mounted && rule) setFetchedRule(rule);
      })
      .catch(() => {})
      .finally(() => {
        if (mounted) setLookupLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [isNew, id, storeRule, isLoading]);

  useEffect(() => {
    if (existingRule) {
      setName(existingRule.name || '');
      setEventType(existingRule.event_type || 'ppe_violation');
      setSeverity(String(existingRule.severity || 'high').toLowerCase());
      setMinConfidence(existingRule.min_confidence ?? 0.8);
      setMinDuration(existingRule.min_duration_s ?? 0);
      setCustomClassName(existingRule.custom_class_name || '');
      setSensorId(existingRule.sensor_id || '');
      setNotify(existingRule.notify ?? true);
      setEnabled(existingRule.enabled ?? true);
    }
  }, [existingRule?.id]);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!isNew && !existingRule) return;
    setErrorMsg('');
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        event_type: eventType,
        severity: severity.toLowerCase(),
        min_confidence: minConfidence !== '' ? parseFloat(minConfidence) : undefined,
        min_duration_s: minDuration !== '' ? parseInt(minDuration, 10) : 0,
        custom_class_name: customClassName.trim() || null,
        notify,
        is_enabled: enabled,
        ...(sensorId ? { sensor_id: sensorId } : (!isNew ? { clear_scope: true } : {}))
      };
      if (isNew) {
        await createRule(payload);
      } else {
        await updateRule(existingRule.id, payload);
      }
      navigate('/rules');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save safety rule.');
    } finally {
      setSaving(false);
    }
  };

  const { confirmAction, showToast } = useFeedback();

  const handleDelete = async () => {
    if (!existingRule) return;
    const confirmed = await confirmAction({
      title: 'Delete Safety Rule',
      message: `Are you sure you want to delete rule "${existingRule.name}"?`,
      confirmLabel: 'Delete Rule',
      tone: 'danger'
    });
    if (!confirmed) return;
    setErrorMsg('');
    try {
      await deleteRule(existingRule.id);
      showToast({ type: 'success', title: 'Rule Deleted', message: `Removed "${existingRule.name}".` });
      navigate('/rules');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to delete rule.');
      showToast({ type: 'error', title: 'Delete Failed', message: err.message || 'Failed to delete rule.' });
    }
  };

  if (!isNew && !existingRule && (isLoading || lookupLoading)) {
    return (
      <>
        <Navbar title="Loading Rule..." backTo="/rules" backLabel="Back to Rules" />
        <div className="page-container">
          <div className="operix-card empty-state-box">
            <span>Loading safety rule...</span>
          </div>
        </div>
      </>
    );
  }

  if (!isNew && !existingRule) {
    return (
      <>
        <Navbar title="Rule Not Found" backTo="/rules" backLabel="Back to Rules" />
        <div className="page-container">
          <div className="operix-card empty-state-box">
            <span>The requested safety rule could not be found.</span>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <Navbar
        title={isNew ? t('rules.editPage.createTitle') : `${t('rules.editPage.editTitle')} · ${existingRule?.name || ''}`}
        subtitle={t('rules.subtitle')}
        backTo="/rules"
        backLabel={t('common.backToRules')}
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="rules"
          compact
          title={isNew ? t('rules.editPage.bannerCreate') : `${t('rules.editPage.bannerEdit')} · ${existingRule?.name || ''}`}
          description={t('rules.editPage.bannerDesc')}
        />

        {errorMsg && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSave} className="grid-2col-settings">
          {/* Left: Rule Logic Fields */}
          <div className="operix-card">
            <h3 className="card-title">{t('rules.editPage.ruleLogic')}</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.5rem' }}>
              {t('rules.editPage.ruleLogicSub')}
            </p>

            <div className="form-group">
              <label className="form-label">{t('rules.editPage.ruleName')}</label>
              <input
                type="text"
                className="form-control"
                placeholder={isArabic ? 'مثال: الالتزام بالخوذة - خط الإنتاج' : 'e.g. Hardhat Compliance Press Line'}
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>

            <div className="form-grid-2">
              <div className="form-group">
                <label className="form-label">{t('rules.editPage.eventType')}</label>
                <select className="form-control form-select" value={eventType} onChange={(e) => setEventType(e.target.value)}>
                  {EVENT_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>{opt.label}</option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">{t('rules.editPage.severity')}</label>
                <select className="form-control form-select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
              </div>
            </div>

            <div className="form-grid-3">
              <div className="form-group">
                <label className="form-label">Min. confidence (0–1)</label>
                <input
                  type="number"
                  step="0.05"
                  max="1.0"
                  min="0.0"
                  className="form-control font-mono"
                  value={minConfidence}
                  onChange={(e) => setMinConfidence(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Min. duration (s)</label>
                <input
                  type="number"
                  min="0"
                  className="form-control font-mono"
                  value={minDuration}
                  onChange={(e) => setMinDuration(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">Target sensor (optional)</label>
                <select className="form-control form-select" value={sensorId} onChange={(e) => setSensorId(e.target.value)}>
                  <option value="">Factory-wide (all)</option>
                  {sensors.map((s) => (
                    <option key={s.id} value={s.id}>{s.name}</option>
                  ))}
                </select>
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">{isArabic ? 'اسم كلاس AI مخصص (اختياري — Dynamic Class)' : 'Custom AI Class Name (optional — Dynamic Rules Engine)'}</label>
              <input
                type="text"
                className="form-control font-mono"
                placeholder="e.g. no_gloves, forklift, scratch_defect"
                value={customClassName}
                onChange={(e) => setCustomClassName(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginTop: '0.5rem' }}>
              <label className="switch-wrapper">
                <input type="checkbox" className="switch-input" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
                <span className="switch-slider" />
              </label>
              <span style={{ fontSize: '13px', fontWeight: 600 }}>
                Notify · dispatch alerts when rule fires
              </span>
            </div>
          </div>

          {/* Right Column: Summary & Actions */}
          <div className="operix-card" style={{ height: 'fit-content' }}>
            <h3 className="card-title">Summary</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>Rule preview</p>

            <div style={{ backgroundColor: 'var(--bg-active-nav)', border: '1px solid var(--border-color)', borderRadius: '10px', padding: '1.25rem', marginBottom: '1.5rem' }}>
              <div style={{ fontWeight: 800, fontSize: '14.5px', marginBottom: '1rem', color: 'var(--text-primary)' }}>
                {name || 'Untitled Rule'}
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '55px 1fr', rowGap: '8px', fontSize: '13px' }}>
                <span style={{ fontWeight: 800, color: 'var(--primary)' }}>IF</span>
                <span>{eventType.replace(/_/g, ' ')} · conf ≥ {minConfidence} · {minDuration}s</span>

                <span style={{ fontWeight: 800, color: 'var(--primary)' }}>IN</span>
                <span>{sensorId ? (sensors.find((s) => s.id === sensorId)?.name || 'Sensor') : 'Factory Wide'}</span>

                <span style={{ fontWeight: 800, color: 'var(--primary)' }}>THEN</span>
                <span>{severity.toUpperCase()} severity · {notify ? 'notify' : 'log only'}</span>
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.25rem' }}>
              <span style={{ fontWeight: 600, fontSize: '13.5px' }}>Enabled</span>
              <label className="switch-wrapper">
                <input type="checkbox" className="switch-input" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                <span className="switch-slider" />
              </label>
            </div>

            {!isNew && existingRule && (
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem', fontSize: '13px', color: 'var(--text-muted)' }}>
                <span>Version</span>
                <span style={{ fontWeight: 700, color: 'var(--text-primary)' }}>v{existingRule.version || 1}</span>
              </div>
            )}

            <div style={{ display: 'flex', gap: '10px', marginBottom: '0.75rem' }}>
              <button type="submit" disabled={saving} className="btn btn-primary" style={{ flex: 1 }}>
                {saving ? 'Saving...' : isNew ? 'Create rule' : 'Save rule'}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => navigate('/rules')}>
                Cancel
              </button>
            </div>

            {!isNew && existingRule && (
              <button type="button" className="btn btn-danger-outline" style={{ width: '100%' }} onClick={handleDelete}>
                Delete rule
              </button>
            )}
          </div>
        </form>
      </div>
    </>
  );
}
