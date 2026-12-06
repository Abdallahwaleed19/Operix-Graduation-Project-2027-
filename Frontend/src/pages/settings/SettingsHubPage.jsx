import React from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useNavigate } from 'react-router-dom';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';
import { Users, Camera, Shield, Plus, ExternalLink, Activity, Sliders } from 'lucide-react';

export default function SettingsHubPage() {
  const navigate = useNavigate();
  const { cameras, sensors, users, factory } = useData();
  const { hasPermission } = useAuth();
  const { t, tStatus, tRole } = useLanguage();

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
        title={t('settings.title')}
        subtitle={t('settings.subtitle')}
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="settings"
          title={t('settings.bannerTitle')}
          description={t('settings.bannerDesc')}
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
              <div style={{ fontWeight: 700, fontSize: '13px' }}>{t('settings.camerasCard')}</div>
              <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{t('settings.registeredCount', { n: cameras.length })}</div>
            </div>
          </div>

          <div
            className="operix-card interactive-card"
            style={{ padding: '1rem 1.25rem', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '12px' }}
            onClick={() => navigate('/settings/sensors')}
          >
            <Activity size={18} color="var(--primary)" />
            <div>
              <div style={{ fontWeight: 700, fontSize: '13px' }}>{t('settings.sensorsCard')}</div>
              <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{t('settings.registeredCount', { n: sensors.length })}</div>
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
                <div style={{ fontWeight: 700, fontSize: '13px' }}>{t('settings.usersRolesCard')}</div>
                <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{t('settings.membersCount', { n: users.length })}</div>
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
                <div style={{ fontWeight: 700, fontSize: '13px' }}>{t('settings.roleMatrixCard')}</div>
                <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>{t('settings.permissionsRbac')}</div>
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
                  <h3 className="card-title">{t('settings.usersPermsTitle')}</h3>
                  <p className="card-subtitle">{t('settings.accessTo', { factory: factory?.name || t('common.operixPlant') })}</p>
                </div>
                {canViewRoles && (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => navigate('/settings/users')}
                  >
                    {canManageUsers ? t('common.manage') : t('common.view')} <ExternalLink size={12} />
                  </button>
                )}
              </div>

              {users.length === 0 ? (
                <div className="empty-state-box" style={{ padding: '2rem 1rem' }}>
                  <span>{t('settings.noMembersReturned')}</span>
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
                        <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{tRole(u.role)}</div>
                      </div>
                      <span className={`status-pill ${u.access === 'Active' ? 'online' : 'warning'}`}>
                        <span className="badge-dot" /> {tStatus(u.access || u.status)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div style={{ marginTop: '1.75rem', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)', fontSize: '12px', color: 'var(--text-muted)' }}>
              {t('settings.rbacFooter', { n: users.length })}
            </div>
          </div>

          {/* Right: Cameras & sensors */}
          <div className="operix-card" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
            <div>
              <div className="card-header-flex">
                <div>
                  <h3 className="card-title">{t('settings.camsSensorsTitle')}</h3>
                  <p className="card-subtitle">{t('settings.connectedInventory')}</p>
                </div>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => navigate('/settings/factory')}
                >
                  <Sliders size={12} />
                  <span>{t('settings.factorySettingsTitle')}</span>
                </button>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem', marginTop: '0.75rem' }}>
                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('monitoring.cctvCameras')}</span>
                    <span style={{ fontSize: '12.5px', color: onlineCctv > 0 ? '#10B981' : 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span className="badge-dot" style={{ backgroundColor: onlineCctv > 0 ? '#10B981' : '#94A3B8' }} />
                      {onlineCctv} {t('common.online')}
                    </span>
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>{t('settings.registeredCount', { n: cctvList.length })}</div>
                </div>

                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('monitoring.thermalCameras')}</span>
                    <span style={{ fontSize: '12.5px', color: onlineThermal > 0 ? '#10B981' : 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span className="badge-dot" style={{ backgroundColor: onlineThermal > 0 ? '#10B981' : '#94A3B8' }} />
                      {onlineThermal} {t('common.online')}
                    </span>
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>{t('settings.registeredCount', { n: thermalList.length })}</div>
                </div>

                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 700, fontSize: '13.5px' }}>{t('monitoring.sensorsLabel')}</span>
                    <span style={{ fontSize: '12.5px', color: onlineSensors > 0 ? '#10B981' : 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '6px' }}>
                      <span className="badge-dot" style={{ backgroundColor: onlineSensors > 0 ? '#10B981' : '#94A3B8' }} />
                      {onlineSensors} {t('common.online')} · {Math.max(0, sensors.length - onlineSensors)} {t('common.inactive')}
                    </span>
                  </div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)', marginTop: '2px' }}>{t('settings.registeredCount', { n: sensors.length })}</div>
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
                  <span>{t('monitoring.registerCamera')}</span>
                </button>
              ) : (
                <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>Read-only hardware inventory</span>
              )}
              <span style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{factory?.name || t('common.operixPlant')}</span>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
