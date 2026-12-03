import React, { useState } from 'react';
import Navbar from '../../components/common/Navbar';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, Camera, AlertCircle } from 'lucide-react';

export default function CamerasPage() {
  const { cameras, sensors, toggleCamera } = useData();
  const { hasPermission } = useAuth();
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');
  const [actionError, setActionError] = useState('');
  const canManageDevices = hasPermission('device.manage');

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
        title="Cameras"
        subtitle="Register, edit, and enable or disable factory cameras"
        backTo="/settings"
        backLabel="Back to Settings"
        rightActions={
          canManageDevices && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => navigate('/settings/cameras/edit/new')}
            >
              <Plus size={15} />
              <span>Add camera</span>
            </button>
          )
        }
      />

      <div className="page-container">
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
              Cameras · {cameras.length}
            </button>
            <button
              type="button"
              className="tab-pill-btn"
              onClick={() => navigate('/settings/sensors')}
            >
              Sensors · {sensors.length}
            </button>
          </div>

          <div className="input-with-icon" style={{ width: '280px', maxWidth: '100%' }}>
            <Search size={16} />
            <input
              type="text"
              className="form-control"
              placeholder="Search cameras..."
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
                {cameras.length === 0 ? 'No cameras registered in database yet.' : 'No cameras match your search.'}
              </span>
              {cameras.length === 0 && canManageDevices && (
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/settings/cameras/edit/new')}>
                  <Plus size={14} /> Add first camera
                </button>
              )}
            </div>
          ) : (
            <div className="table-responsive">
              <table className="operix-table">
                <thead>
                  <tr>
                    <th>Camera</th>
                    <th>Type</th>
                    <th>Location</th>
                    <th>Status</th>
                    {canManageDevices && <th style={{ textAlign: 'right' }}>Actions</th>}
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
                          {cam.type}
                        </td>
                        <td style={{ color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                          {cam.location || 'Factory Floor'}
                        </td>
                        <td>
                          <span className={`status-pill ${statusClass}`} style={{ whiteSpace: 'nowrap' }}>
                            <span className="badge-dot" />
                            {cam.status}
                          </span>
                        </td>
                        {canManageDevices && (
                          <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                            <div style={{ display: 'inline-flex', gap: '8px' }}>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => navigate(`/settings/cameras/edit/${cam.id}`)}
                              >
                                Edit
                              </button>
                              <button
                                type="button"
                                className={isDisabled ? 'btn btn-secondary btn-sm' : 'btn btn-danger-outline btn-sm'}
                                onClick={() => handleToggle(cam.id)}
                              >
                                {isDisabled ? 'Enable' : 'Disable'}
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
      </div>
    </>
  );
}
