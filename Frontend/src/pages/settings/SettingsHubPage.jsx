import React from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useNavigate } from 'react-router-dom';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { Users, Camera, Shield, Plus, ExternalLink, Activity, Sliders } from 'lucide-react';

export default function SettingsHubPage() {
  const navigate = useNavigate();
  const { cameras, sensors, users, factory } = useData();
  const { hasPermission } = useAuth();

  const canManageDevices = hasPermission('device.manage');
  const canManageUsers = hasPermission('user.manage');
  const canViewRoles = hasPermission('roles.view');
  const canManageFactory = hasPermission('factory.manage');

  const cctvList = (cameras || []).filter((c) => c.type !== 'Thermal');
  const thermalList = (cameras || []).filter((c) => c.type === 'Thermal');
  const onlineCctv = cctvList.filter((c) => c.status === 'Online').length;
  const onlineThermal = thermalList.filter((c) => c.status === 'Online').length;
  const onlineSensors = (sensors || []).filter((s) => s.status === 'Online').length;

  return (
    <>
      <Navbar
        title="Settings"
        subtitle="Users, devices, and factory configuration"
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="settings"
          title="Workspace & Hardware Administration"
          description="Central hub for edge camera discovery, sensor calibration, RBAC memberships, and plant configuration."
        />

        {/* Quick Settings Subnav Grid */}
        <div className="metrics-grid">
          <div
            className="operix-card interactive-card"
            style={{ padding: '1rem 1.25rem', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '12px' }}
            onClick={() => navigate('/settings/cameras')}
          >
            <Camera size={18} color="var(--primary)" />
            <div>
              <div style={{ fontWeight: 700, fontSize: '13px' }}>Cameras</div>
              <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{cameras.length} registered</div>
            </div>
          </div>

          <div
            className="operix-card interactive-card"
            style={{ padding: '1rem 1.25rem', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '12px' }}
            onClick={() => navigate('/settings/sensors')}
          >
            <Activity size={18} color="var(--primary)" />
            <div>
              <div style={{ fontWeight: 700, fontSize: '13px' }}>Sensors</div>
              <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{sensors.length} registered</div>
            </div>
          </div>

          {canViewRoles && (
            <div
              className="operix-card interactive-card"
              style={{ padding: '1rem 1.25rem', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '12px' }}
              onClick={() => navigate('/settings/users')}
            >
              <Users size={18} color="var(--primary)" />
              <div>
                <div style={{ fontWeight: 700, fontSize: '13px' }}>Users & Roles</div>
                <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{users.length} team members</div>
              </div>
            </div>
          )}

          {canViewRoles && (
            <div
              className="operix-card interactive-card"
              style={{ padding: '1rem 1.25rem', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '12px' }}
              onClick={() => navigate('/settings/matrix')}
            >
              <Shield size={18} color="var(--primary)" />
              <div>
                <div style={{ fontWeight: 700, fontSize: '13px' }}>Role Matrix</div>
                <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>Permissions & RBAC</div>
              </div>
            </div>
          )}
        </div>

        {/* 2 Primary Settings Panels */}
        <div className="grid-2col-equal">
          {/* Left: Users & permissions */}
          <div className="operix-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
            <div>
              <div className="card-header-flex">
                <div>
                  <h3 className="card-title">Users & permissions</h3>
                  <p className="card-subtitle">Access to {factory?.name || 'your plant workspace'}</p>
                </div>
                {canViewRoles && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => navigate('/settings/users')}
                  >
                    {canManageUsers ? 'Manage' : 'View'} <ExternalLink size={12} />
                  </button>
                )}
              </div>

              {users.length === 0 ? (
                <div className="empty-state-box" style={{ padding: '2rem 1rem' }}>
                  <span>No team members returned for this factory.</span>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem', marginTop: '0.75rem' }}>
                  {users.slice(0, 4).map((u, idx) => (
                    <div
                      key={u.id || idx}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        paddingBottom: idx < Math.min(users.length, 4) - 1 ? '0.75rem' : 0,
                        borderBottom: idx < Math.min(users.length, 4) - 1 ? '1px solid var(--border-subtle)' : 'none'
                      }}
                    >
                      <div>
                        <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{u.name}</div>
                        <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{u.role}</div>
                      </div>
                      <span className={`status-pill ${u.access === 'Active' ? 'online' : 'warning'}`}>
                        <span className="badge-dot" /> {u.access || u.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div style={{ marginTop: '1.75rem', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)', fontSize: '12px', color: 'var(--text-muted)' }}>
              {users.length} member(s) · Role-based access control
            </div>
          </div>

          {/* Right: Cameras & sensors */}
          <div className="operix-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
            <div>
              <div className="card-header-flex">
                <div>
                  <h3 className="card-title">Cameras & sensors</h3>
                  <p className="card-subtitle">Connected hardware inventory</p>
                </div>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => navigate('/settings/factory')}
                >
                  <Sliders size={12} />
                  <span>{canManageFactory ? 'Factory Settings' : 'Factory Profile'}</span>
                </button>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem', marginTop: '0.75rem' }}>
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 700, fontSize: '13.5px' }}>CCTV cameras</span>
                    <span style={{ fontSize: '12.5px', color: onlineCctv > 0 ? '#10B981' : 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span className="badge-dot" style={{ backgroundColor: onlineCctv > 0 ? '#10B981' : '#94A3B8' }} />
                      {onlineCctv} online
                    </span>
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>{cctvList.length} registered</div>
                </div>

                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 700, fontSize: '13.5px' }}>Thermal cameras</span>
                    <span style={{ fontSize: '12.5px', color: onlineThermal > 0 ? '#10B981' : 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span className="badge-dot" style={{ backgroundColor: onlineThermal > 0 ? '#10B981' : '#94A3B8' }} />
                      {onlineThermal} online
                    </span>
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>{thermalList.length} registered</div>
                </div>

                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 700, fontSize: '13.5px' }}>Temperature sensors</span>
                    <span style={{ fontSize: '12.5px', color: onlineSensors > 0 ? '#10B981' : 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span className="badge-dot" style={{ backgroundColor: onlineSensors > 0 ? '#10B981' : '#94A3B8' }} />
                      {onlineSensors} online · {Math.max(0, sensors.length - onlineSensors)} inactive
                    </span>
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>{sensors.length} registered</div>
                </div>
              </div>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '1.75rem', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)' }}>
              {canManageDevices ? (
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => navigate('/settings/cameras/edit/new')}
                >
                  <Plus size={13} />
                  <span>Register camera</span>
                </button>
              ) : (
                <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Read-only hardware inventory</span>
              )}
              <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{factory?.name || 'Factory'}</span>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
