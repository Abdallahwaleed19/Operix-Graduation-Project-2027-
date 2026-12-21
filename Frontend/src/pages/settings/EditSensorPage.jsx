import React, { useState, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useParams, useNavigate } from 'react-router-dom';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { sensorService } from '../../services';
import { AlertCircle } from 'lucide-react';

export default function EditSensorPage() {
  const { id } = useParams();
  const isNew = id === 'new';
  const navigate = useNavigate();
  const { sensors, addSensor, updateSensor, toggleSensor, isLoading } = useData();
  const { t, isArabic } = useLanguage();

  const [fetchedSensor, setFetchedSensor] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);

  const storeSensor = !isNew ? sensors.find((s) => String(s.id) === String(id)) : null;
  const existingSensor = storeSensor || fetchedSensor;

  const [name, setName] = useState(existingSensor?.name || '');
  const [sensorType, setSensorType] = useState(existingSensor?.sensor_type || 'temperature');
  const [unit, setUnit] = useState(existingSensor?.unit || 'C');
  const [location, setLocation] = useState(existingSensor?.location_label || existingSensor?.location || '');
  const [samplingSeconds, setSamplingSeconds] = useState(existingSensor?.sampling_interval_s || 60);
  const [active, setActive] = useState(existingSensor?.is_active ?? true);
  const [latestReading, setLatestReading] = useState(null);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (isNew || storeSensor || isLoading || !id) return undefined;
    let mounted = true;
    setLookupLoading(true);
    sensorService
      .getSensorById(id)
      .then((sen) => {
        if (mounted && sen) setFetchedSensor(sen);
      })
      .catch(() => {})
      .finally(() => {
        if (mounted) setLookupLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [isNew, id, storeSensor, isLoading]);

  useEffect(() => {
    if (existingSensor) {
      setName(existingSensor.name || '');
      setSensorType(existingSensor.sensor_type || 'temperature');
      setUnit(existingSensor.unit || 'C');
      setLocation(existingSensor.location_label || existingSensor.location || '');
      setSamplingSeconds(existingSensor.sampling_interval_s || 60);
      setActive(existingSensor.is_active ?? true);

      sensorService
        .getSensorReadings(existingSensor.id, { limit: 1 })
        .then((items) => {
          if (Array.isArray(items) && items.length > 0) {
            setLatestReading(items[0]);
          }
        })
        .catch(() => {});
    }
  }, [existingSensor?.id]);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!isNew && !existingSensor) return;
    setErrorMsg('');
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        sensor_type: String(sensorType || 'temperature').toLowerCase(),
        unit: unit.trim() || 'C',
        location_label: location.trim() || null,
        sampling_interval_s: Math.max(1, parseInt(samplingSeconds, 10) || 60),
        is_active: Boolean(active)
      };
      if (isNew) {
        await addSensor(payload);
      } else {
        await updateSensor(existingSensor.id, payload);
      }
      navigate('/settings/sensors');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save sensor configuration.');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleDisable = async () => {
    if (!existingSensor) return;
    setErrorMsg('');
    try {
      await toggleSensor(existingSensor.id);
      navigate('/settings/sensors');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to toggle sensor.');
    }
  };

  if (!isNew && !existingSensor && (isLoading || lookupLoading)) {
    return (
      <>
        <Navbar title="Loading Sensor..." backTo="/settings/sensors" backLabel="Back to Sensors" />
        <div className="page-container">
          <div className="operix-card empty-state-box">
            <span>Loading sensor configuration...</span>
          </div>
        </div>
      </>
    );
  }

  if (!isNew && !existingSensor) {
    return (
      <>
        <Navbar title="Sensor Not Found" backTo="/settings/sensors" backLabel="Back to Sensors" />
        <div className="page-container">
          <div className="operix-card empty-state-box">
            <span>The requested sensor could not be found.</span>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <Navbar
        title={isNew ? (isArabic ? 'تسجيل مستشعر جديد' : 'Register Sensor') : `${isArabic ? 'تعديل مستشعر' : 'Edit sensor'} · ${existingSensor?.name || ''}`}
        subtitle={isArabic ? 'تحديث بيانات المستشعر ومعدل القياس' : 'Update sensor configuration and sampling interval'}
        backTo="/settings/sensors"
        backLabel={t('common.backToSensors')}
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="thermal"
          compact
          title={isNew ? (isArabic ? 'تسجيل مستشعر صناعي' : 'Register Industrial Sensor') : `${isArabic ? 'إعداد المستشعر' : 'Configure Sensor'} · ${existingSensor?.name || ''}`}
          description={isArabic ? 'ضبط وحدات القياس ومعدل أخذ العينات ومراقبة الحدود.' : 'Configure telemetry units, sampling interval, and threshold monitoring.'}
        />

        {errorMsg && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSave} className="grid-2col-settings">
          <div className="operix-card">
            <h3 className="card-title">Sensor details</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.5rem' }}>
              Identification and telemetry sampling rate
            </p>

            <div className="form-grid-2">
              <div className="form-group">
                <label className="form-label">Name</label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="e.g. TMP-01 · Boiler Core"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label">Sensor type</label>
                <select className="form-control form-select" value={sensorType} onChange={(e) => setSensorType(e.target.value)}>
                  <option value="temperature">Temperature</option>
                </select>
              </div>

              <div className="form-group">
                <label className="form-label">Unit</label>
                <input
                  type="text"
                  className="form-control font-mono"
                  maxLength={8}
                  value={unit}
                  onChange={(e) => setUnit(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label">Sampling interval (seconds)</label>
                <input
                  type="number"
                  min="1"
                  className="form-control font-mono"
                  value={samplingSeconds}
                  onChange={(e) => setSamplingSeconds(e.target.value)}
                  required
                />
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">Location label (optional)</label>
              <input
                type="text"
                className="form-control"
                placeholder="e.g. Furnace bay"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', margin: '1.5rem 0' }}>
              <label className="switch-wrapper">
                <input
                  type="checkbox"
                  className="switch-input"
                  checked={active}
                  onChange={(e) => setActive(e.target.checked)}
                />
                <span className="switch-slider" />
              </label>
              <span style={{ fontSize: '13px', fontWeight: 600 }}>
                Active · readings are accepted
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderTop: '1px solid var(--border-color)', paddingTop: '1.25rem', flexWrap: 'wrap', gap: '10px' }}>
              {!isNew && existingSensor ? (
                <button type="button" className="btn btn-danger-outline" onClick={handleToggleDisable}>
                  {existingSensor.is_active ? 'Disable sensor' : 'Enable sensor'}
                </button>
              ) : (
                <span />
              )}

              <div style={{ display: 'flex', gap: '10px' }}>
                <button type="button" className="btn btn-secondary" onClick={() => navigate('/settings/sensors')}>
                  Cancel
                </button>
                <button type="submit" disabled={saving} className="btn btn-primary">
                  {saving ? 'Saving...' : isNew ? 'Register sensor' : 'Save changes'}
                </button>
              </div>
            </div>
          </div>

          <div className="operix-card" style={{ height: 'fit-content' }}>
            <h3 className="card-title">Source status</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>
              Latest telemetry status
            </p>

            {isNew ? (
              <div style={{ fontSize: '13px', color: 'var(--text-muted)', lineHeight: 1.55 }}>
                Sensor status and incoming readings will appear here once registered.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', fontSize: '13px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ color: 'var(--text-muted)' }}>Status</span>
                  <span className={`status-pill ${String(existingSensor?.status || 'online').toLowerCase()}`}>
                    <span className="badge-dot" /> {existingSensor?.status || 'Configured'}
                  </span>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                  <span style={{ color: 'var(--text-muted)' }}>Status since</span>
                  <span style={{ fontWeight: 600, fontSize: '12px' }}>
                    {existingSensor?.status_since ? new Date(existingSensor.status_since).toLocaleString() : '—'}
                  </span>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                  <span style={{ color: 'var(--text-muted)' }}>Last reading</span>
                  <span className="font-mono" style={{ fontWeight: 700 }}>
                    {latestReading ? `${latestReading.value} ${unit}` : 'No readings yet'}
                  </span>
                </div>
              </div>
            )}
          </div>
        </form>
      </div>
    </>
  );
}
