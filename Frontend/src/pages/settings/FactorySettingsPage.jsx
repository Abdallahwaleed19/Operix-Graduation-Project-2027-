import React, { useState, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { Check, AlertCircle, Plus, Trash2, Bell } from 'lucide-react';

const TIMEZONE_OPTIONS = [
  'Africa/Cairo',
  'UTC',
  'Europe/London',
  'Asia/Dubai',
  'Asia/Riyadh',
  'America/New_York'
];

export default function FactorySettingsPage() {
  const {
    factory,
    updateFactorySettings,
    notificationTargets,
    addNotificationTarget,
    toggleNotificationTarget,
    removeNotificationTarget
  } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus } = useLanguage();
  const canManageFactory = hasPermission('factory.manage');

  const [factoryName, setFactoryName] = useState(factory.name || '');
  const [timezone, setTimezone] = useState(factory.timezone || 'UTC');
  const [retentionDays, setRetentionDays] = useState(factory.evidenceRetentionDays || 90);
  const [saving, setSaving] = useState(false);
  const [isSaved, setIsSaved] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const [targetLabel, setTargetLabel] = useState('');
  const [targetChannel, setTargetChannel] = useState('email');
  const [targetAddress, setTargetAddress] = useState('');
  const [targetMinSeverity, setTargetMinSeverity] = useState('high');
  const [targetBusy, setTargetBusy] = useState(false);
  const [targetError, setTargetError] = useState('');

  const timezoneOptions =
    timezone && !TIMEZONE_OPTIONS.includes(timezone)
      ? [timezone, ...TIMEZONE_OPTIONS]
      : TIMEZONE_OPTIONS;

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

  const handleAddTarget = async (e) => {
    e.preventDefault();
    if (!canManageFactory) return;
    if (!targetLabel.trim() || !targetAddress.trim()) {
      setTargetError('Label and destination address are required.');
      return;
    }
    setTargetBusy(true);
    setTargetError('');
    try {
      await addNotificationTarget({
        label: targetLabel.trim(),
        channel: targetChannel,
        address: targetAddress.trim(),
        min_severity: targetMinSeverity,
        is_enabled: true,
      });
      setTargetLabel('');
      setTargetAddress('');
    } catch (err) {
      setTargetError(err?.message || 'Failed to add notification target.');
    } finally {
      setTargetBusy(false);
    }
  };

  const handleToggleTarget = async (id) => {
    if (!canManageFactory) return;
    setTargetBusy(true);
    setTargetError('');
    try {
      await toggleNotificationTarget(id);
    } catch (err) {
      setTargetError(err?.message || 'Failed to update notification target.');
    } finally {
      setTargetBusy(false);
    }
  };

  const handleRemoveTarget = async (id) => {
    if (!canManageFactory) return;
    setTargetBusy(true);
    setTargetError('');
    try {
      await removeNotificationTarget(id);
    } catch (err) {
      setTargetError(err?.message || 'Failed to delete notification target.');
    } finally {
      setTargetBusy(false);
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
                  value={timezone || 'UTC'}
                  disabled={!canManageFactory}
                  onChange={(e) => setTimezone(e.target.value)}
                >
                  {timezoneOptions.map((tz) => (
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

          {/* Alert Notification Targets CRUD */}
          <div className="operix-card" style={{ height: 'fit-content' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '0.25rem' }}>
              <h3 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: '8px', margin: 0 }}>
                <Bell size={16} />
                <span>Notification Targets</span>
              </h3>
              <span className="status-pill neutral" style={{ fontSize: '11px' }}>
                {(notificationTargets || []).length} configured
              </span>
            </div>
            <p className="card-subtitle" style={{ marginBottom: '1rem' }}>
              Persisted via /api/v1/factories/current/notification-targets
            </p>

            {targetError && (
              <div className="inline-feedback-banner error" style={{ marginBottom: '0.75rem' }}>
                <AlertCircle size={15} />
                <span>{targetError}</span>
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '1rem' }}>
              {(notificationTargets || []).length === 0 ? (
                <div style={{ padding: '12px', borderRadius: '8px', backgroundColor: 'var(--bg-card-subtle)', fontSize: '12.5px', color: 'var(--text-muted)' }}>
                  No notification targets configured for this factory yet.
                </div>
              ) : (
                (notificationTargets || []).map((target) => {
                  const isEnabled = Boolean(target.is_enabled ?? target.enabled);
                  return (
                    <div
                      key={target.id}
                      style={{
                        padding: '10px 12px',
                        borderRadius: '8px',
                        backgroundColor: 'var(--bg-card-subtle)',
                        border: '1px solid var(--border-color)',
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: '10px',
                        flexWrap: 'wrap',
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontWeight: 600, fontSize: '13px', color: 'var(--text-primary)' }}>
                          {target.label}
                        </div>
                        <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                          {target.channel} · {target.address} · min: {target.min_severity}
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span className={`status-pill ${isEnabled ? 'online' : 'neutral'}`}>
                          {isEnabled ? 'Enabled' : 'Disabled'}
                        </span>
                        {canManageFactory && (
                          <>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              disabled={targetBusy}
                              onClick={() => handleToggleTarget(target.id)}
                            >
                              {isEnabled ? 'Disable' : 'Enable'}
                            </button>
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              aria-label={`Delete target ${target.label}`}
                              disabled={targetBusy}
                              onClick={() => handleRemoveTarget(target.id)}
                            >
                              <Trash2 size={13} />
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            {canManageFactory ? (
              <form onSubmit={handleAddTarget} style={{ display: 'flex', flexDirection: 'column', gap: '10px', paddingTop: '0.75rem', borderTop: '1px solid var(--border-color)' }}>
                <div style={{ fontSize: '12.5px', fontWeight: 600, color: 'var(--text-primary)' }}>
                  Add Notification Target
                </div>
                <div className="form-grid-2">
                  <div className="form-group">
                    <label className="form-label">Label</label>
                    <input
                      type="text"
                      aria-label="Target label"
                      className="form-control"
                      placeholder="e.g. Shift Lead Email"
                      value={targetLabel}
                      onChange={(e) => setTargetLabel(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Channel</label>
                    <select
                      aria-label="Target channel"
                      className="form-control form-select"
                      value={targetChannel}
                      onChange={(e) => setTargetChannel(e.target.value)}
                    >
                      <option value="email">Email</option>
                      <option value="telegram">Telegram</option>
                      <option value="dashboard">Dashboard</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label">Destination Address</label>
                    <input
                      type="text"
                      aria-label="Target address"
                      className="form-control"
                      placeholder="ops@plant.io or chat_id"
                      value={targetAddress}
                      onChange={(e) => setTargetAddress(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label">Minimum Severity</label>
                    <select
                      aria-label="Target minimum severity"
                      className="form-control form-select"
                      value={targetMinSeverity}
                      onChange={(e) => setTargetMinSeverity(e.target.value)}
                    >
                      <option value="low">Low</option>
                      <option value="medium">Medium</option>
                      <option value="high">High</option>
                      <option value="critical">Critical</option>
                    </select>
                  </div>
                </div>
                <div>
                  <button type="submit" className="btn btn-primary btn-sm" disabled={targetBusy}>
                    <Plus size={14} />
                    <span>Add Target</span>
                  </button>
                </div>
              </form>
            ) : (
              <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                Read-only: Factory Manager or Admin role required to manage notification targets.
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
