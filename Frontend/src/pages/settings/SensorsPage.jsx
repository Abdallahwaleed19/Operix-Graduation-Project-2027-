import React, { useState } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, Activity, AlertCircle } from 'lucide-react';

export default function SensorsPage() {
  const { cameras, sensors, toggleSensor } = useData();
  const { hasPermission } = useAuth();
  const navigate = useNavigate();
  const [searchQuery, setSearchQuery] = useState('');
  const [actionError, setActionError] = useState('');
  const canManageDevices = hasPermission('device.manage');

  const filteredSensors = (sensors || []).filter((s) =>
    String(s.name || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
    String(s.location || '').toLowerCase().includes(searchQuery.toLowerCase()) ||
    String(s.department || '').toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleToggle = async (id) => {
    setActionError('');
    try {
      await toggleSensor(id);
    } catch (err) {
      setActionError(err.message || 'Failed to update sensor status.');
    }
  };

  return (
    <>
      <Navbar
        title="Sensors"
        subtitle="Register, edit, and enable or disable environmental sensors"
        backTo="/settings"
        backLabel="Back to Settings"
        rightActions={
          canManageDevices && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => navigate('/settings/sensors/edit/new')}
            >
              <Plus size={15} />
              <span>Add sensor</span>
            </button>
          )
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="thermal"
          compact
          title="Environmental & Thermal Sensors"
          description="Configure industrial temperature, gas, and environmental telemetry endpoints."
        />

        {actionError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{actionError}</span>
          </div>
        )}

        {/* Sub-tabs & Search */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '1rem', flexWrap: 'wrap' }}>
          <div className="tab-pills">
            <button
              type="button"
              className="tab-pill-btn"
              onClick={() => navigate('/settings/cameras')}
            >
              Cameras · {cameras.length}
            </button>
            <button type="button" className="tab-pill-btn active">
              Sensors · {sensors.length}
            </button>
          </div>

          <div className="input-with-icon" style={{ width: '280px', maxWidth: '100%' }}>
            <Search size={16} />
            <input
              type="text"
              className="form-control"
              placeholder="Search sensors..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
          </div>
        </div>

        {/* Sensors Table Card */}
        <div className="operix-table-card">
          {filteredSensors.length === 0 ? (
            <div className="empty-state-box" style={{ padding: '3rem 1.5rem' }}>
              <Activity size={28} color="var(--text-light)" />
              <span style={{ fontWeight: 600, color: 'var(--text-secondary)' }}>
                {sensors.length === 0 ? 'No sensors registered in database yet.' : 'No sensors match your search.'}
              </span>
              {sensors.length === 0 && canManageDevices && (
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate('/settings/sensors/edit/new')}>
                  <Plus size={14} /> Add first sensor
                </button>
              )}
            </div>
          ) : (
            <div className="table-responsive">
              <table className="operix-table">
                <thead>
                  <tr>
                    <th>Sensor</th>
                    <th>Type</th>
                    <th>Location</th>
                    <th>Unit</th>
                    <th>Sampling</th>
                    <th>Status</th>
                    {canManageDevices && <th style={{ textAlign: 'right' }}>Actions</th>}
                  </tr>
                </thead>
                <tbody>
                  {filteredSensors.map((s) => {
                    const statusClass = String(s.status || 'online').toLowerCase();
                    const isDisabled = s.status === 'Disabled' || !s.is_active;

                    return (
                      <tr key={s.id}>
                        <td style={{ fontWeight: 700, color: 'var(--text-primary)', whiteSpace: 'nowrap' }}>
                          {s.name}
                        </td>
                        <td style={{ color: 'var(--text-secondary)', whiteSpace: 'nowrap', textTransform: 'capitalize' }}>
                          {s.type}
                        </td>
                        <td style={{ color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                          {s.location || 'Factory Floor'}
                        </td>
                        <td className="font-mono" style={{ color: 'var(--text-secondary)' }}>
                          {s.unit}
                        </td>
                        <td style={{ color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                          {s.sampling || `every ${s.sampling_interval_s || 60} s`}
                        </td>
                        <td>
                          <span className={`status-pill ${statusClass}`} style={{ whiteSpace: 'nowrap' }}>
                            <span className="badge-dot" />
                            {s.status}
                          </span>
                        </td>
                        {canManageDevices && (
                          <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                            <div style={{ display: 'inline-flex', gap: '8px' }}>
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => navigate(`/settings/sensors/edit/${s.id}`)}
                              >
                                Edit
                              </button>
                              <button
                                type="button"
                                className={isDisabled ? 'btn btn-secondary btn-sm' : 'btn btn-danger-outline btn-sm'}
                                onClick={() => handleToggle(s.id)}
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
            <span>Showing {filteredSensors.length} of {sensors.length} sensor(s)</span>
            <span>One reading is ingested per sampling interval.</span>
          </div>
        </div>
      </div>
    </>
  );
}
