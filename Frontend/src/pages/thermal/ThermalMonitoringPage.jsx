import React, { useState, useEffect, useMemo } from 'react';
import Navbar from '../../components/common/Navbar';
import CameraFeedCard from '../../components/common/CameraFeedCard';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { LiveStatusIndicator } from '../../components/common/IndustrialUI';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, Thermometer, RefreshCw } from 'lucide-react';
import { sensorService } from '../../services';

export default function ThermalMonitoringPage() {
  const { cameras, sensors, factory } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus } = useLanguage();
  const navigate = useNavigate();

  const thermalCameras = useMemo(
    () => (cameras || []).filter((c) => c.type === 'Thermal' || c.camera_type === 'thermal'),
    [cameras]
  );

  const [selectedSensorId, setSelectedSensorId] = useState('');
  const [readings, setReadings] = useState([]);
  const [loadingReadings, setLoadingReadings] = useState(false);
  const [readingsError, setReadingsError] = useState('');

  useEffect(() => {
    if (!selectedSensorId && sensors && sensors.length > 0) {
      setSelectedSensorId(sensors[0].id);
    }
  }, [sensors, selectedSensorId]);

  const selectedSensor = (sensors || []).find((s) => s.id === selectedSensorId) || sensors?.[0] || null;

  const loadReadings = async (sensorId) => {
    if (!sensorId) {
      setReadings([]);
      return;
    }
    setLoadingReadings(true);
    setReadingsError('');
    try {
      const data = await sensorService.getSensorReadings(sensorId, { limit: 20 });
      setReadings(Array.isArray(data) ? data : []);
    } catch (err) {
      setReadings([]);
      setReadingsError(err.message || 'Unable to load sensor readings.');
    } finally {
      setLoadingReadings(false);
    }
  };

  useEffect(() => {
    if (selectedSensor?.id) {
      loadReadings(selectedSensor.id);
    } else {
      setReadings([]);
    }
  }, [selectedSensor?.id]);

  const numericValues = readings
    .map((r) => Number(r.value !== undefined ? r.value : parseFloat(String(r.temp || ''))))
    .filter((v) => !Number.isNaN(v));
  const latestValue = numericValues.length > 0 ? numericValues[0] : null;
  const minValue = numericValues.length > 0 ? Math.min(...numericValues) : null;
  const maxValue = numericValues.length > 0 ? Math.max(...numericValues) : null;
  const unitLabel = selectedSensor?.unit || '°C';
  const primaryThermalCam = thermalCameras[0] || null;

  return (
    <>
      <Navbar
        title={t('thermal.title')}
        subtitle={t('thermal.subtitle')}
        rightActions={
          selectedSensor && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={loadingReadings}
              onClick={() => loadReadings(selectedSensor.id)}
            >
              <RefreshCw size={14} className={loadingReadings ? 'spin-anim' : ''} />
              <span>{t('thermal.refreshReadings')}</span>
            </button>
          )
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="thermal"
          title={t('thermal.bannerTitle')}
          description={t('thermal.bannerDesc')}
          badge={
            <LiveStatusIndicator
              label={t('thermal.badgeText', { sensors: sensors.length, cams: thermalCameras.length })}
              tone={sensors.length > 0 || thermalCameras.length > 0 ? 'online' : 'neutral'}
              pulse={sensors.length > 0}
            />
          }
        />

        {readingsError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{readingsError}</span>
          </div>
        )}

        <div className="grid-2col-settings">
          {/* Left Thermal Camera / Telemetry Card */}
          <div className="operix-card">
            <div style={{ marginBottom: '1rem' }}>
              <h3 className="card-title">
                {primaryThermalCam ? primaryThermalCam.name : t('thermal.camOverview')}
              </h3>
              <p className="card-subtitle">
                {primaryThermalCam
                  ? `${primaryThermalCam.location || factory?.name || t('common.factoryFloor')} · ${tStatus(primaryThermalCam.status)}`
                  : t('thermal.noCamInDb')}
              </p>
            </div>

            {primaryThermalCam ? (
              <CameraFeedCard
                camId="Thermal"
                title={primaryThermalCam.name}
                isLive={primaryThermalCam.status === 'Online'}
                isThermal={true}
                temperature={latestValue !== null ? `${latestValue}${unitLabel}` : '—'}
                minTemp={minValue !== null ? `${minValue}${unitLabel}` : '—'}
                maxTemp={maxValue !== null ? `${maxValue}${unitLabel}` : '—'}
                height={260}
              />
            ) : (
              <div className="empty-state-box" style={{ height: '260px' }}>
                <Thermometer size={28} color="var(--text-light)" />
                <span>{t('thermal.noCamsYet')}</span>
                {hasPermission('device.manage') && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => navigate('/settings/cameras/edit/new')}
                  >
                    {t('thermal.addThermalCam')}
                  </button>
                )}
              </div>
            )}

            <div style={{ marginTop: '1.5rem' }}>
              <span style={{ fontSize: '12px', fontWeight: 600, color: 'var(--text-muted)' }}>
                {t('thermal.observedRange')} ({selectedSensor?.name || t('thermal.noSensorSelected')})
              </span>
              <div className="thermal-gradient-bar" />
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', color: 'var(--text-muted)' }}>
                <span>{t('thermal.min')}: {minValue !== null ? `${minValue} ${unitLabel}` : '—'}</span>
                <span style={{ fontWeight: 700, color: 'var(--text-primary)' }}>
                  {t('thermal.latest')}: {latestValue !== null ? `${latestValue} ${unitLabel}` : '—'}
                </span>
                <span>{t('thermal.max')}: {maxValue !== null ? `${maxValue} ${unitLabel}` : '—'}</span>
              </div>
            </div>
          </div>

          {/* Right Sensor Readings Panel */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div className="operix-card">
              <div className="card-header-flex" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '8px' }}>
                <div>
                  <h3 className="card-title">{t('thermal.sensorReadings')}</h3>
                  <p className="card-subtitle">
                    {factory?.name || t('common.operixPlant')} · {t('thermal.registeredSensors', { n: sensors.length })}
                  </p>
                </div>

                {sensors.length > 0 && (
                  <select
                    className="form-control form-select"
                    style={{ width: '180px', padding: '0.4rem 0.75rem', fontSize: '12px' }}
                    value={selectedSensor?.id || ''}
                    onChange={(e) => setSelectedSensorId(e.target.value)}
                    aria-label="Select sensor"
                  >
                    {sensors.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {sensors.length === 0 ? (
                <div className="empty-state-box" style={{ padding: '2rem 1rem' }}>
                  <span>{t('thermal.noSensorsInDb')}</span>
                  {hasPermission('device.manage') && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => navigate('/settings/sensors/edit/new')}
                    >
                      {t('thermal.addSensor')}
                    </button>
                  )}
                </div>
              ) : loadingReadings ? (
                <div className="empty-state-box" style={{ padding: '2rem 1rem' }}>
                  <span>{t('thermal.loadingReadings')}</span>
                </div>
              ) : readings.length === 0 ? (
                <div className="empty-state-box" style={{ padding: '2rem 1rem' }}>
                  <span>{t('thermal.noReadingsYet', { name: selectedSensor?.name })}</span>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                  {readings.slice(0, 6).map((r, idx) => {
                    const isLegacyReading = r.value === undefined && r.label;
                    const val = isLegacyReading ? parseFloat(String(r.temp || 0)) : Number(r.value ?? 0);
                    const pct = isLegacyReading
                      ? (r.percent ?? 50)
                      : (maxValue && maxValue > 0 ? Math.min(100, Math.max(8, Math.round((val / maxValue) * 100))) : 50);
                    const barColor = isLegacyReading
                      ? (r.color || '#F59E0B')
                      : (val >= 75 ? '#EF4444' : val >= 50 ? '#F59E0B' : '#10B981');
                    const timeStr = isLegacyReading
                      ? r.label
                      : (r.recorded_at ? new Date(r.recorded_at).toLocaleString() : `Reading #${idx + 1}`);
                    const displayVal = isLegacyReading ? r.temp : `${val} ${unitLabel}`;
                    return (
                      <div key={r.recorded_at || r.label || idx}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12.5px', fontWeight: 600, marginBottom: '5px' }}>
                          <span style={{ color: 'var(--text-secondary)' }}>{timeStr}</span>
                          <span className="font-mono" style={{ color: barColor, fontWeight: 700 }}>
                            {displayVal}
                          </span>
                        </div>
                        <div style={{ height: '7px', backgroundColor: 'var(--border-subtle)', borderRadius: '9999px', overflow: 'hidden' }}>
                          <div style={{ width: `${pct}%`, height: '100%', backgroundColor: barColor, borderRadius: '9999px' }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {selectedSensor && selectedSensor.status !== 'Online' && (
              <div className="inline-feedback-banner error" style={{ flexDirection: 'column', alignItems: 'flex-start', gap: '4px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 700 }}>
                  <AlertCircle size={16} />
                  <span>Sensor {selectedSensor.status}</span>
                </div>
                <span style={{ fontSize: '12.5px' }}>
                  {selectedSensor.name} is currently {selectedSensor.status.toLowerCase()}. Check sensor connectivity in Settings.
                </span>
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
