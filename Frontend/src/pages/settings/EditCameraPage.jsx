import React, { useState, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useParams, useNavigate } from 'react-router-dom';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { cameraService } from '../../services';
import { AlertCircle } from 'lucide-react';

export default function EditCameraPage() {
  const { id } = useParams();
  const isNew = id === 'new';
  const navigate = useNavigate();
  const { cameras, addCamera, updateCamera, toggleCamera, isLoading } = useData();
  const { t, isArabic } = useLanguage();

  const [fetchedCam, setFetchedCam] = useState(null);
  const [lookupLoading, setLookupLoading] = useState(false);

  const storeCam = !isNew ? cameras.find((c) => String(c.id) === String(id)) : null;
  const existingCam = storeCam || fetchedCam;

  const [name, setName] = useState(existingCam?.name || '');
  const [type, setType] = useState(existingCam?.type || 'CCTV');
  const [location, setLocation] = useState(existingCam?.location_label || existingCam?.location || '');
  const [streamUrl, setStreamUrl] = useState(existingCam?.streamUrl || '');
  const [activeDetections, setActiveDetections] = useState(existingCam?.is_active ?? true);
  const [saving, setSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (isNew || storeCam || isLoading || !id) return undefined;
    let active = true;
    setLookupLoading(true);
    cameraService
      .getCameraById(id)
      .then((cam) => {
        if (active && cam) setFetchedCam(cam);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setLookupLoading(false);
      });
    return () => {
      active = false;
    };
  }, [isNew, id, storeCam, isLoading]);

  useEffect(() => {
    if (existingCam) {
      setName(existingCam.name || '');
      setType(existingCam.type || 'CCTV');
      setLocation(existingCam.location_label || existingCam.location || '');
      setStreamUrl(existingCam.streamUrl || existingCam.stream_url_ref || '');
      setActiveDetections(existingCam.is_active ?? existingCam.status === 'Online');
    }
  }, [existingCam?.id]);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!isNew && !existingCam) return;
    setErrorMsg('');

    const trimmedUrl = streamUrl.trim();
    const originalUrl = String(existingCam?.stream_url_ref || existingCam?.streamUrl || '').trim();
    const hasMaskedCreds = trimmedUrl.includes('***:***@');
    if (!isNew && hasMaskedCreds && trimmedUrl !== originalUrl) {
      setErrorMsg('Please re-enter full RTSP credentials when modifying an authenticated stream URL.');
      return;
    }

    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        camera_type: type.toLowerCase() === 'thermal' ? 'thermal' : 'cctv',
        location_label: location.trim() || null,
        is_active: Boolean(activeDetections)
      };
      if (isNew || !(hasMaskedCreds && trimmedUrl === originalUrl)) {
        payload.stream_url_ref = trimmedUrl;
      }
      if (isNew) {
        await addCamera(payload);
      } else {
        await updateCamera(existingCam.id, payload);
      }
      navigate('/settings/cameras');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to save camera configuration.');
    } finally {
      setSaving(false);
    }
  };

  const handleToggleDisable = async () => {
    if (!existingCam) return;
    setErrorMsg('');
    try {
      await toggleCamera(existingCam.id);
      navigate('/settings/cameras');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to toggle camera.');
    }
  };

  if (!isNew && !existingCam && (isLoading || lookupLoading)) {
    return (
      <>
        <Navbar title="Loading Camera..." backTo="/settings/cameras" backLabel="Back to Cameras" />
        <div className="page-container">
          <div className="operix-card empty-state-box">
            <span>Loading camera configuration...</span>
          </div>
        </div>
      </>
    );
  }

  if (!isNew && !existingCam) {
    return (
      <>
        <Navbar title="Camera Not Found" backTo="/settings/cameras" backLabel="Back to Cameras" />
        <div className="page-container">
          <div className="operix-card empty-state-box">
            <span>The requested camera could not be found.</span>
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <Navbar
        title={isNew ? (isArabic ? 'تسجيل كاميرا جديدة' : 'Register Camera') : `${isArabic ? 'تعديل كاميرا' : 'Edit camera'} · ${existingCam?.name || ''}`}
        subtitle={isArabic ? 'إعداد مرجع البث وحالة الرصد الذكي' : 'Configure camera stream reference and detection status'}
        backTo="/settings/cameras"
        backLabel={t('common.backToCameras')}
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="settings"
          compact
          title={isNew ? (isArabic ? 'تسجيل مصدر كاميرا جديد' : 'Register New Camera Source') : `${isArabic ? 'إعداد الكاميرا' : 'Configure Camera'} · ${existingCam?.name || ''}`}
          description={isArabic ? 'ضبط رابط بث RTSP والموقع الفعلي وقياسات الرصد النشطة.' : 'Set RTSP stream reference, physical location, and active detection telemetry.'}
        />

        {errorMsg && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSave} className="grid-2col-settings">
          {/* Left Form */}
          <div className="operix-card">
            <h3 className="card-title">Camera details</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.5rem' }}>
              Identification and RTSP stream configuration
            </p>

            <div className="form-grid-2">
              <div className="form-group">
                <label className="form-label">Name</label>
                <input
                  type="text"
                  className="form-control"
                  placeholder="e.g. CAM-01 · Main Gate"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label className="form-label">Camera type</label>
                <select className="form-control form-select" value={type} onChange={(e) => setType(e.target.value)}>
                  <option value="CCTV">CCTV</option>
                  <option value="Thermal">Thermal</option>
                </select>
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">Location label (optional)</label>
              <input
                type="text"
                className="form-control"
                placeholder="e.g. Press Line · Zone B"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label className="form-label">Stream URL reference</label>
              <input
                type="text"
                className="form-control font-mono"
                placeholder="rtsp://camera-host:554/stream1"
                value={streamUrl}
                onChange={(e) => setStreamUrl(e.target.value)}
                required
              />
              <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', marginTop: '4px' }}>
                {!isNew && streamUrl.includes('***:***@')
                  ? 'Stored RTSP credentials are masked and preserved automatically unless you change this URL.'
                  : 'Embedded credentials are masked automatically by the backend when returned.'}
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', margin: '1.5rem 0' }}>
              <label className="switch-wrapper">
                <input
                  type="checkbox"
                  className="switch-input"
                  checked={activeDetections}
                  onChange={(e) => setActiveDetections(e.target.checked)}
                />
                <span className="switch-slider" />
              </label>
              <span style={{ fontSize: '13px', fontWeight: 600 }}>
                Active · detections enabled
              </span>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', borderTop: '1px solid var(--border-color)', paddingTop: '1.25rem', flexWrap: 'wrap', gap: '10px' }}>
              {!isNew && existingCam ? (
                <button type="button" className="btn btn-danger-outline" onClick={handleToggleDisable}>
                  {existingCam.is_active ? 'Disable camera' : 'Enable camera'}
                </button>
              ) : (
                <span />
              )}

              <div style={{ display: 'flex', gap: '10px' }}>
                <button type="button" className="btn btn-secondary" onClick={() => navigate('/settings/cameras')}>
                  Cancel
                </button>
                <button type="submit" disabled={saving} className="btn btn-primary">
                  {saving ? 'Saving...' : isNew ? 'Register camera' : 'Save changes'}
                </button>
              </div>
            </div>
          </div>

          {/* Right Status Panel */}
          <div className="operix-card" style={{ height: 'fit-content' }}>
            <h3 className="card-title">Source status</h3>
            <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>
              Backend device metadata
            </p>

            {isNew ? (
              <div style={{ fontSize: '13px', color: 'var(--text-muted)', lineHeight: 1.55 }}>
                Status will be tracked automatically once the camera is registered in the database.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', fontSize: '13px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ color: 'var(--text-muted)' }}>Status</span>
                  <span className={`status-pill ${String(existingCam?.status || 'online').toLowerCase()}`}>
                    <span className="badge-dot" /> {existingCam?.status || 'Configured'}
                  </span>
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                  <span style={{ color: 'var(--text-muted)' }}>Status since</span>
                  <span style={{ fontWeight: 600, fontSize: '12px' }}>
                    {existingCam?.status_since ? new Date(existingCam.status_since).toLocaleString() : '—'}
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
