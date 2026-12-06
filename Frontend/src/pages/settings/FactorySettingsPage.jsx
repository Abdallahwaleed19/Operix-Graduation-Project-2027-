import React, { useState, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { Check, AlertCircle, Info } from 'lucide-react';

const TIMEZONE_OPTIONS = [
  'Africa/Cairo',
  'UTC',
  'Europe/London',
  'Asia/Dubai',
  'Asia/Riyadh',
  'America/New_York'
];

export default function FactorySettingsPage() {
  const { factory, updateFactorySettings } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus } = useLanguage();
  const canManageFactory = hasPermission('factory.manage');

  const [factoryName, setFactoryName] = useState(factory.name || '');
  const [timezone, setTimezone] = useState(factory.timezone || 'UTC');
  const [retentionDays, setRetentionDays] = useState(factory.evidenceRetentionDays || 90);
  const [saving, setSaving] = useState(false);
  const [isSaved, setIsSaved] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    setFactoryName(factory.name || '');
    setTimezone(factory.timezone || 'UTC');
    setRetentionDays(factory.evidenceRetentionDays || 90);
  }, [factory?.name, factory?.timezone, factory?.evidenceRetentionDays]);

  const handleSaveChanges = async (e) => {
    if (e) e.preventDefault();
    if (!canManageFactory) return;
    setSaving(true);
    setErrorMsg('');
    setIsSaved(false);
    try {
      await updateFactorySettings({
        name: factoryName.trim(),
        timezone,
        evidenceRetentionDays: Math.max(1, parseInt(retentionDays, 10) || 90)
      });
      setIsSaved(true);
      setTimeout(() => setIsSaved(false), 3500);
    } catch (err) {
      setErrorMsg(err.message || 'Failed to update factory settings.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <>
      <Navbar
        title={t('settings.factorySettingsTitle')}
        subtitle={t('settings.factoryBannerDesc')}
        backTo="/settings"
        backLabel={t('common.backToSettings')}
        rightActions={
          canManageFactory && (
            <button type="button" disabled={saving} className="btn btn-primary btn-sm" onClick={handleSaveChanges}>
              <Check size={14} />
              <span>{saving ? t('common.saving') : t('common.saveChanges')}</span>
            </button>
          )
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="settings"
          compact
          title={t('settings.factoryBannerTitle')}
          description={t('settings.factoryBannerDesc')}
        />

        {isSaved && (
          <div className="inline-feedback-banner success">
            <Check size={16} />
            <span>{t('settings.configUpdated')}</span>
          </div>
        )}
        {errorMsg && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}

        <div className="grid-2col-settings">
          {/* Plant Profile */}
          <form onSubmit={handleSaveChanges} className="operix-card">
            <h3 className="card-title">{t('settings.plantProfile')}</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.5rem' }}>
              Persisted via /api/v1/factories/current
            </p>

            <div className="form-grid-2">
              <div className="form-group">
                <label className="form-label">{t('settings.factoryName')}</label>
                <input
                  type="text"
                  className="form-control"
                  value={factoryName}
                  disabled={!canManageFactory}
                  onChange={(e) => setFactoryName(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label">{t('settings.slugReadOnly')}</label>
                <input
                  type="text"
                  className="form-control font-mono"
                  value={factory.slug || '—'}
                  disabled
                />
              </div>

              <div className="form-group">
                <label className="form-label">{t('settings.timezone')}</label>
                <select
                  className="form-control form-select"
                  value={TIMEZONE_OPTIONS.includes(timezone) ? timezone : 'UTC'}
                  disabled={!canManageFactory}
                  onChange={(e) => setTimezone(e.target.value)}
                >
                  {TIMEZONE_OPTIONS.map((tz) => (
                    <option key={tz} value={tz}>{tz}</option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">{t('settings.retentionDays')}</label>
                <input
                  type="number"
                  min="1"
                  className="form-control font-mono"
                  value={retentionDays}
                  disabled={!canManageFactory}
                  onChange={(e) => setRetentionDays(e.target.value)}
                  required
                />
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '0.75rem', flexWrap: 'wrap', gap: '10px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <span style={{ fontSize: '13px', color: 'var(--text-muted)' }}>{t('settings.factoryStatus')}</span>
                <span className="status-pill online">
                  <span className="badge-dot" /> {tStatus(factory.status || 'Active')}
                </span>
              </div>
              {!canManageFactory && (
                <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                  Read-only: Factory Manager or Admin role required to edit.
                </span>
              )}
            </div>
          </form>

          {/* Pending Backend Endpoints Info */}
          <div className="operix-card" style={{ height: 'fit-content' }}>
            <h3 className="card-title">Departments & alert targets</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>
              Backend integration status
            </p>

            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
              <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: 'var(--bg-card-subtle)', border: '1px solid var(--border-color)', display: 'flex', gap: '10px', alignItems: 'flex-start' }}>
                <Info size={16} color="var(--primary)" style={{ flexShrink: 0, marginTop: '2px' }} />
                <div>
                  <strong>Notification Targets & Departments</strong>
                  <p style={{ margin: '4px 0 0', fontSize: '12.5px', color: 'var(--text-muted)' }}>
                    CRUD endpoints for factory departments and alert notification targets (<code>/api/v1/factories/current/notification-targets</code>) are pending backend implementation.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
