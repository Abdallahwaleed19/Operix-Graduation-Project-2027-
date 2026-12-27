import React, { useState, useEffect, useCallback } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { useFeedback } from '../../context/FeedbackContext';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, Camera, AlertCircle, Wifi, Server, RefreshCw, CheckCircle2, AlertTriangle, Trash2 } from 'lucide-react';
import cameraService from '../../services/cameraService';
import discoveryService from '../../services/discoveryService';

export default function CamerasPage() {
  const { cameras, sensors, toggleCamera, refreshData } = useData();
  const { hasPermission, isAdmin } = useAuth();
  const { t, tStatus, isArabic } = useLanguage();
  const { confirmAction, showToast } = useFeedback();
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');
  const [actionError, setActionError] = useState('');
  const [actionSuccess, setActionSuccess] = useState('');
  const [agents, setAgents] = useState([]);
  const [sessions, setSessions] = useState([]);
  const [discoveryBusy, setDiscoveryBusy] = useState(false);
  const [cidrInput, setCidrInput] = useState('');
  const [newAgentName, setNewAgentName] = useState('');
  const [pairCodeInput, setPairCodeInput] = useState('');
  const [pairNameInput, setPairNameInput] = useState('');
  const [issuedKeyInfo, setIssuedKeyInfo] = useState(null);
  const [testingCamId, setTestingCamId] = useState(null);
  const canManageDevices = hasPermission('device.manage');

  const loadEdgeData = useCallback(async () => {
    try {
      const [agentList, sessionList] = await Promise.all([
        discoveryService.listAgents(),
        discoveryService.listDiscoverySessions(5, 0),
      ]);
      setAgents(agentList);
      setSessions(sessionList);
    } catch {
      // Non-blocking if edge service is unavailable
    }
  }, []);

  useEffect(() => {
    loadEdgeData();
  }, [loadEdgeData]);

  const handleTestConnection = async (camId) => {
    setActionError('');
    setActionSuccess('');
    setTestingCamId(camId);
    try {
      const res = await cameraService.testConnection(camId);
      if (res.reachable) setActionSuccess(res.message);
      else setActionError(res.message);
      await refreshData();
    } catch (err) {
      setActionError(err.message || 'Connection test failed.');
    } finally {
      setTestingCamId(null);
    }
  };

  const handleStartDiscovery = async () => {
    setActionError('');
    setActionSuccess('');
    setDiscoveryBusy(true);
    try {
      const cidrs = cidrInput.split(',').map((s) => s.trim()).filter(Boolean);
      const sess = await discoveryService.startDiscoverySession({
        target_cidrs: cidrs.length > 0 ? cidrs : null,
      });
      setActionSuccess(`Discovery session ${String(sess.id).slice(0, 8)} queued for Edge Agent.`);
      await loadEdgeData();
    } catch (err) {
      setActionError(err.message || 'Failed to start discovery session.');
    } finally {
      setDiscoveryBusy(false);
    }
  };

  const handleRegisterAgent = async (e) => {
    e.preventDefault();
    if (!newAgentName.trim()) return;
    setActionError('');
    try {
      const res = await discoveryService.registerAgent({ name: newAgentName.trim() });
      setIssuedKeyInfo({
        agentId: res.agent?.id,
        name: res.agent?.name,
        agentKey: res.agent_key,
      });
      setNewAgentName('');
      await loadEdgeData();
    } catch (err) {
      setActionError(err.message || 'Failed to register Edge Agent.');
    }
  };

  const handlePairAgent = async (e) => {
    e.preventDefault();
    if (!pairCodeInput.trim()) return;
    setActionError('');
    setActionSuccess('');
    try {
      const agent = await discoveryService.pairAgent({
        pairing_code: pairCodeInput.trim(),
        name: pairNameInput.trim() || null,
      });
      setActionSuccess(`Paired Edge Agent "${agent.name}" automatically!`);
      setPairCodeInput('');
      setPairNameInput('');
      await loadEdgeData();
    } catch (err) {
      setActionError(err.message || 'Failed to pair Edge Agent.');
    }
  };

  const handleDownloadEnv = () => {
    if (!issuedKeyInfo) return;
    const content = [
      'OPERIX_BACKEND_URL=https://abdallah20-operix-backend.hf.space',
      `EDGE_AGENT_ID=${issuedKeyInfo.agentId}`,
      `EDGE_AGENT_KEY=${issuedKeyInfo.agentKey}`,
      'EDGE_AGENT_VERSION=1.0.0',
      'EDGE_HEARTBEAT_INTERVAL_S=15',
      'EDGE_DISCOVERY_TIMEOUT_S=2.0',
    ].join('\n');
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = '.env';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleConfirmDiscovered = async (disc) => {
    setActionError('');
    setActionSuccess('');
    try {
      await discoveryService.confirmDiscoveredCamera(disc.id, {
        name: disc.manufacturer ? `${disc.manufacturer} (${disc.ip_address})` : `Camera ${disc.ip_address}`,
        camera_type: 'cctv',
      });
      setActionSuccess(`Confirmed and registered camera at ${disc.ip_address}.`);
      await Promise.all([loadEdgeData(), refreshData()]);
    } catch (err) {
      setActionError(err.message || 'Failed to confirm discovered camera.');
    }
  };

  const handleRejectDiscovered = async (disc) => {
    setActionError('');
    setActionSuccess('');
    try {
      await discoveryService.rejectDiscoveredCamera(disc.id, 'Rejected by administrator');
      setActionSuccess(`Rejected discovered device at ${disc.ip_address}.`);
      await loadEdgeData();
    } catch (err) {
      setActionError(err.message || 'Failed to reject discovered camera.');
    }
  };

  const handleDeleteSession = async (sess) => {
    if (!isAdmin) return;
    const confirmed = await confirmAction({
      title: 'Delete Discovery Session',
      message: `Delete discovery session ${String(sess.id).slice(0, 8)}?`,
      confirmLabel: 'Delete Session',
      tone: 'danger'
    });
    if (!confirmed) return;
    setActionError('');
    setActionSuccess('');
    try {
      await discoveryService.deleteDiscoverySession(sess.id);
      const msg = `Deleted discovery session ${String(sess.id).slice(0, 8)}.`;
      setActionSuccess(msg);
      showToast({ type: 'success', title: 'Session Deleted', message: msg });
      await loadEdgeData();
    } catch (err) {
      setActionError(err.message || 'Failed to delete discovery session.');
      showToast({ type: 'error', title: 'Delete Failed', message: err.message || 'Failed to delete discovery session.' });
    }
  };

  const handleDeleteAgent = async (ag) => {
    if (!isAdmin) return;
    const confirmed = await confirmAction({
      title: 'Delete Edge Agent',
      message: `Delete Edge Agent "${ag.name}"? This action cannot be undone.`,
      confirmLabel: 'Delete Agent',
      tone: 'danger'
    });
    if (!confirmed) return;
    setActionError('');
    setActionSuccess('');
    try {
      await discoveryService.deleteAgent(ag.id);
      const msg = `Deleted Edge Agent "${ag.name}".`;
      setActionSuccess(msg);
      showToast({ type: 'success', title: 'Edge Agent Deleted', message: msg });
      await loadEdgeData();
    } catch (err) {
      setActionError(err.message || 'Failed to delete Edge Agent.');
      showToast({ type: 'error', title: 'Delete Failed', message: err.message || 'Failed to delete Edge Agent.' });
    }
  };

  const filteredCameras = (cameras || []).filter((cam) =>
    String(cam.name || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
    String(cam.location || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
    String(cam.department || '').toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleToggle = async (id) => {
    setActionError('');
    try {
      await toggleCamera(id);
    } catch (err) {
      setActionError(err.message || 'Failed to update camera status.');
    }
  };

  return (
    <>
      <Navbar
        title={t('settings.camerasCard')}
        subtitle={t('settings.camerasTitle')}
        backTo="/settings"
        backLabel={t('common.backToSettings')}
        rightActions={
          canManageDevices && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => navigate('/settings/cameras/edit/new')}
            >
              <Plus size={15} />
              <span>{t('settings.addCamera')}</span>
            </button>
          )
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="settings"
          compact
          title={t('settings.camerasTitle')}
          description={isArabic ? 'إدارة بث WebRTC RTSP وإقران وكلاء الحافة ومراجعة الكاميرات المكتشفة عبر ONVIF.' : 'Manage WebRTC RTSP sources, auto-pair Edge Agents, and review ONVIF camera discovery.'}
        />

        {actionError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{actionError}</span>
          </div>
        )}

        {/* Sub-tabs & Search Bar */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap' }}>
          <div className="tab-pills">
            <button type="button" className="tab-pill-btn active">
              {t('settings.camerasCard')} · {cameras.length}
            </button>
            <button
              type="button"
              className="tab-pill-btn"
              onClick={() => navigate('/settings/sensors')}
            >
              {t('settings.sensorsCard')} · {sensors.length}
            </button>
          </div>

          <div className="input-with-icon" style={{ width: '280px', maxWidth: '100%' }}>
            <Search size={16} />
            <input
              type="text"
              className="form-control"
              placeholder={t('settings.searchCameras')}
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
        </div>

        {/* Cameras Table Card */}
        <div className="operix-table-card">
          {filteredCameras.length === 0 ? (
            <div className="empty-state-box" style={{ padding: '3rem 1.5rem' }}>
              <Camera size={28} color="var(--text-light)" />
              <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                {cameras.length === 0 ? t('monitoring.noCamerasYet') : t('incidents.noMatching')}
              </span>
              {cameras.length === 0 && canManageDevices && (
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/settings/cameras/edit/new')}>
                  <Plus size={14} /> {t('settings.addCamera')}
                </button>
              )}
            </div>
          ) : (
            <div className="table-responsive">
              <table className="operix-table">
                <thead>
                  <tr>
                    <th>{t('analytics.colCamera')}</th>
                    <th>{isArabic ? 'النوع' : 'Type'}</th>
                    <th>{isArabic ? 'الشبكة (IP / MAC)' : 'Network (IP / MAC)'}</th>
                    <th>{isArabic ? 'الموقع' : 'Location'}</th>
                    <th>{t('common.status')}</th>
                    {canManageDevices && <th style={{ textAlign: 'end' }}>{t('common.actions')}</th>}
                  </tr>
                </thead>
                <tbody>
                  {filteredCameras.map((cam) => {
                    const statusClass = String(cam.status || 'online').toLowerCase();
                    const isDisabled = cam.status === 'Disabled' || !cam.is_active;

                    return (
                      <tr key={cam.id}>
                        <td style={{ fontWeight: 700, color: 'var(--text-primary)', whiteSpace: 'nowrap' }}>
                          {cam.name}
                        </td>
                        <td style={{ color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                          {cam.type}{cam.onvif_supported ? ' · ONVIF' : ''}
                        </td>
                        <td style={{ color: 'var(--text-secondary)', fontSize: '12px', whiteSpace: 'nowrap' }}>
                          <div>{cam.current_ip || 'IP not set'}</div>
                          <div style={{ color: 'var(--text-muted)' }}>{cam.mac_address || 'MAC unknown'}</div>
                        </td>
                        <td style={{ color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                          {cam.location || t('common.factoryFloor')}
                        </td>
                        <td>
                          <span className={`status-pill ${statusClass}`} style={{ whiteSpace: 'nowrap' }}>
                            <span className="badge-dot" />
                            {tStatus(cam.status)}
                          </span>
                        </td>
                        {canManageDevices && (
                          <td style={{ textAlign: 'end', whiteSpace: 'nowrap' }}>
                            <div style={{ display: 'inline-flex', gap: '8px' }}>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={testingCamId === cam.id}
                                onClick={() => handleTestConnection(cam.id)}
                              >
                                {testingCamId === cam.id ? (isArabic ? 'جارٍ الفحص...' : 'Testing...') : (isArabic ? 'فحص' : 'Test')}
                              </button>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => navigate(`/settings/cameras/edit/${cam.id}`)}
                              >
                                {t('common.edit')}
                              </button>
                              <button
                                type="button"
                                className={isDisabled ? 'btn btn-secondary btn-sm' : 'btn btn-danger-outline btn-sm'}
                                onClick={() => handleToggle(cam.id)}
                              >
                                {isDisabled ? t('common.enable') : t('common.disable')}
                              </button>
                            </div>
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          <div className="table-footer-meta">
            <span>Showing {filteredCameras.length} of {cameras.length} camera(s)</span>
            <span>Disable pauses stream detections via backend toggle.</span>
          </div>
        </div>

        {actionSuccess && (
          <div className="inline-feedback-banner success" style={{ marginTop: '12px' }}>
            <CheckCircle2 size={16} />
            <span>{actionSuccess}</span>
          </div>
        )}

        {/* Smart Camera Discovery */}
        <div className="operix-card" style={{ marginTop: '20px', padding: '18px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '14px' }}>
            <div>
              <h3 style={{ margin: 0, fontSize: '15px', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Wifi size={16} />
                Smart Camera Discovery
              </h3>
              <p style={{ margin: '4px 0 0', fontSize: '12px', color: 'var(--text-muted)' }}>
                Trigger ONVIF / RTSP LAN scans via your factory Edge Agent. Unknown cameras require manual confirmation.
              </p>
            </div>
            <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
              <input
                type="text"
                className="form-control"
                placeholder="Optional CIDRs (e.g. 192.168.1.0/24)"
                value={cidrInput}
                onChange={(e) => setCidrInput(e.target.value)}
                style={{ width: '230px' }}
              />
              <button type="button" className="btn btn-secondary btn-sm" onClick={loadEdgeData}>
                <RefreshCw size={14} />
                <span>Refresh</span>
              </button>
              {canManageDevices && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={discoveryBusy}
                  onClick={handleStartDiscovery}
                >
                  {discoveryBusy ? 'Starting...' : 'Scan Network'}
                </button>
              )}
            </div>
          </div>

          {sessions.length === 0 ? (
            <div style={{ fontSize: '13px', color: 'var(--text-muted)' }}>No discovery sessions yet.</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              {sessions.slice(0, 2).map((sess) => (
                <div key={sess.id} style={{ border: '1px solid var(--border-color)', borderRadius: '8px', padding: '12px' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '12px', marginBottom: '8px', gap: '8px', flexWrap: 'wrap' }}>
                    <strong>Session {String(sess.id).slice(0, 8)}</strong>
                    <div style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
                      <span className="status-pill online">{sess.status}</span>
                      {isAdmin && (
                        <button
                          type="button"
                          className="btn btn-danger-outline btn-sm"
                          title="Delete discovery session"
                          onClick={() => handleDeleteSession(sess)}
                          style={{ padding: '0.28rem 0.55rem' }}
                        >
                          <Trash2 size={13} />
                          <span>Delete</span>
                        </button>
                      )}
                    </div>
                  </div>
                  {(sess.discovered_cameras || []).length === 0 ? (
                    <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>No cameras reported in this session yet.</div>
                  ) : (
                    <div className="table-responsive">
                      <table className="operix-table">
                        <thead>
                          <tr>
                            <th>IP Address</th>
                            <th>MAC / Confidence</th>
                            <th>Vendor / Model</th>
                            <th>Match Status</th>
                            {canManageDevices && <th style={{ textAlign: 'right' }}>Action</th>}
                          </tr>
                        </thead>
                        <tbody>
                          {sess.discovered_cameras.map((dc) => (
                            <tr key={dc.id}>
                              <td>{dc.ip_address}</td>
                              <td style={{ fontSize: '12px' }}>{dc.mac_address || 'Unknown'} ({dc.mac_confidence})</td>
                              <td style={{ fontSize: '12px' }}>
                                {[dc.manufacturer, dc.model].filter(Boolean).join(' ') || (dc.onvif_supported ? 'ONVIF Device' : 'RTSP Endpoint')}
                              </td>
                              <td>
                                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', fontSize: '12px' }}>
                                  {dc.match_status === 'conflict' ? <AlertTriangle size={13} /> : <CheckCircle2 size={13} />}
                                  {dc.match_status}
                                </span>
                                {dc.conflict_reason && (
                                  <div style={{ fontSize: '11px', color: 'var(--text-muted)' }}>{dc.conflict_reason}</div>
                                )}
                              </td>
                              {canManageDevices && (
                                <td style={{ textAlign: 'right' }}>
                                  {(dc.match_status === 'discovered' || dc.match_status === 'conflict') && (
                                    <div style={{ display: 'inline-flex', gap: '6px' }}>
                                      <button
                                        type="button"
                                        className="btn btn-primary btn-sm"
                                        onClick={() => handleConfirmDiscovered(dc)}
                                      >
                                        Accept
                                      </button>
                                      <button
                                        type="button"
                                        className="btn btn-danger-outline btn-sm"
                                        onClick={() => handleRejectDiscovered(dc)}
                                      >
                                        Reject
                                      </button>
                                    </div>
                                  )}
                                </td>
                              )}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Edge Agents Monitoring */}
        <div className="operix-card" style={{ marginTop: '20px', padding: '18px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '12px' }}>
            <h3 style={{ margin: 0, fontSize: '15px', display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Server size={16} />
              OptiWork Edge Agents ({agents.length})
            </h3>
            {canManageDevices && (
              <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', alignItems: 'center' }}>
                <form onSubmit={handlePairAgent} style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  <input
                    type="text"
                    className="form-control"
                    placeholder="Pairing Code (OPX-123456)"
                    value={pairCodeInput}
                    onChange={(e) => setPairCodeInput(e.target.value)}
                    style={{ width: '175px' }}
                  />
                  <input
                    type="text"
                    className="form-control"
                    placeholder="Agent name (optional)"
                    value={pairNameInput}
                    onChange={(e) => setPairNameInput(e.target.value)}
                    style={{ width: '160px' }}
                  />
                  <button type="submit" className="btn btn-primary btn-sm">
                    Pair Agent
                  </button>
                </form>
                <form onSubmit={handleRegisterAgent} style={{ display: 'flex', gap: '6px' }}>
                  <input
                    type="text"
                    className="form-control"
                    placeholder="Manual agent name"
                    value={newAgentName}
                    onChange={(e) => setNewAgentName(e.target.value)}
                    style={{ width: '160px' }}
                  />
                  <button type="submit" className="btn btn-secondary btn-sm">
                    Register Manual
                  </button>
                </form>
              </div>
            )}
          </div>

          {issuedKeyInfo && (
            <div className="inline-feedback-banner success" style={{ marginBottom: '12px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
              <div>
                <div><strong>Edge Agent Registered: {issuedKeyInfo.name}</strong> (shown once):</div>
                <div style={{ fontSize: '12px', marginTop: '4px', wordBreak: 'break-all' }}>
                  <code>EDGE_AGENT_ID={issuedKeyInfo.agentId}</code><br />
                  <code>EDGE_AGENT_KEY={issuedKeyInfo.agentKey}</code>
                </div>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={handleDownloadEnv}>
                Download .env
              </button>
            </div>
          )}

          {agents.length === 0 ? (
            <div style={{ fontSize: '13px', color: 'var(--text-muted)' }}>No Edge Agents registered in this factory yet.</div>
          ) : (
            <div className="table-responsive">
              <table className="operix-table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Status</th>
                    <th>Hostname</th>
                    <th>Version</th>
                    <th>Last Heartbeat</th>
                    {isAdmin && <th style={{ textAlign: 'right' }}>Action</th>}
                  </tr>
                </thead>
                <tbody>
                  {agents.map((ag) => (
                    <tr key={ag.id}>
                      <td style={{ fontWeight: 600 }}>{ag.name}</td>
                      <td>
                        <span className={`status-pill ${ag.status === 'online' ? 'online' : 'recovering'}`}>
                          <span className="badge-dot" />
                          {ag.status}
                        </span>
                      </td>
                      <td>{ag.hostname || '—'}</td>
                      <td>{ag.version || '—'}</td>
                      <td style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                        {ag.last_heartbeat_at ? new Date(ag.last_heartbeat_at).toLocaleString() : 'Never'}
                      </td>
                      {isAdmin && (
                        <td style={{ textAlign: 'right' }}>
                          <button
                            type="button"
                            className="btn btn-danger-outline btn-sm"
                            title={`Delete ${ag.name}`}
                            onClick={() => handleDeleteAgent(ag)}
                          >
                            <Trash2 size={13} />
                            <span>Delete</span>
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
