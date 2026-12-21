import React, { useState, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLanguage } from '../../context/LanguageContext';
import { userService } from '../../services';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, Check, Shield, Building, KeyRound } from 'lucide-react';

export default function ProfilePage() {
  const { currentUser, role, logout, updateUserProfile, isAdmin, isManager, isViewer } = useAuth();
  const { factory } = useData();
  const { t, tStatus, tRole, isArabic } = useLanguage();
  const navigate = useNavigate();

  const user = currentUser || {
    name: 'Operix User',
    email: '',
    initials: 'OP',
    role: role || 'Viewer',
    factory: factory?.name || 'Operix Plant',
    timezone: factory?.timezone || 'UTC',
    status: 'Active',
    memberships: []
  };

  const memberships =
    user.memberships && Array.isArray(user.memberships) && user.memberships.length > 0
      ? user.memberships
      : [{ factory: user.factory || factory?.name || 'Factory Workspace', role: user.role || role, status: 'Active' }];

  const [isEditing, setIsEditing] = useState(false);
  const [fullName, setFullName] = useState(user.name || '');
  const [rolePerms, setRolePerms] = useState([]);
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileMsg, setProfileMsg] = useState('');

  useEffect(() => {
    setFullName(user.name || '');
  }, [user.name]);

  useEffect(() => {
    if (isViewer) {
      setRolePerms([]);
      return;
    }
    userService
      .getRoles()
      .then((roles) => {
        if (!Array.isArray(roles)) return;
        const matched = roles.find(
          (r) =>
            String(r.code || '').toLowerCase() === String(user.role_code || '').toLowerCase() ||
            String(r.name || '').toLowerCase() === String(user.role || '').toLowerCase()
        );
        if (matched?.permissions) {
          setRolePerms(matched.permissions);
        }
      })
      .catch(() => {});
  }, [user.role_code, user.role, isViewer]);

  const handleSignOut = () => {
    logout();
    navigate('/login');
  };

  const handleSaveProfile = async () => {
    const nextName = fullName.trim() || user.name;
    setProfileMsg('');
    if ((isAdmin || isManager) && user.user_id) {
      setProfileSaving(true);
      try {
        await userService.updateUser(user.user_id, { full_name: nextName });
      } catch (err) {
        setProfileMsg(err.message || 'Failed to save profile to server.');
        setProfileSaving(false);
        return;
      } finally {
        setProfileSaving(false);
      }
    }
    updateUserProfile({ name: nextName, full_name: nextName });
    setIsEditing(false);
  };

  return (
    <>
      <Navbar
        title={t('profile.title')}
        subtitle={t('profile.subtitle')}
        rightActions={
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate('/')}>
            <ArrowLeft size={14} className="rtl-flip-icon" />
            <span>{t('common.backToDashboard')}</span>
          </button>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="profile"
          compact
          title={user.name || t('profile.title')}
          description={t('profile.bannerDesc')}
        />

        <div className="grid-2col-settings">
          {/* Left Column: User Summary & Factory Memberships */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div className="operix-card" style={{ textAlign: 'center', padding: '2rem 1.5rem' }}>
              <div
                style={{
                  width: '74px',
                  height: '74px',
                  borderRadius: '50%',
                  backgroundColor: 'var(--primary)',
                  color: '#FFFFFF',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: '24px',
                  fontWeight: 800,
                  margin: '0 auto 1rem',
                  border: '3px solid var(--border-color)'
                }}
              >
                {user.initials || 'OP'}
              </div>

              <h2 style={{ fontSize: '20px', fontWeight: 800, color: 'var(--text-primary)', marginBottom: '4px' }}>
                {user.name}
              </h2>
              <div style={{ fontSize: '13px', color: 'var(--text-muted)', marginBottom: '1rem' }}>
                {user.email}
              </div>

              <div style={{ display: 'flex', justifyContent: 'center', gap: '8px', marginBottom: '1.5rem', flexWrap: 'wrap' }}>
                <span className="status-pill neutral" style={{ fontSize: '12px' }}>
                  <Shield size={12} color="var(--primary)" />
                  {tRole(user.role || role)}
                </span>
                <span className="status-pill online" style={{ fontSize: '12px' }}>
                  <span className="badge-dot" />
                  {tStatus(user.status || 'Active')}
                </span>
              </div>

              <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: '1.25rem', textAlign: 'start', display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '13px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: 'var(--text-muted)' }}>{t('profile.factoryLabel')}</span>
                  <span style={{ fontWeight: 600 }}>{user.factory || factory?.name || '—'}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ color: 'var(--text-muted)' }}>{t('profile.timezoneLabel')}</span>
                  <span style={{ fontWeight: 600 }}>{factory?.timezone || user.timezone || 'UTC'}</span>
                </div>
              </div>

              <div style={{ marginTop: '1.5rem', display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <button type="button" className="btn btn-secondary" style={{ width: '100%' }} onClick={handleSignOut}>
                  {t('common.signOut')}
                </button>
              </div>
            </div>

            {/* Factory memberships */}
            <div className="operix-card">
              <h4 style={{ fontSize: '14px', fontWeight: 700, marginBottom: '1rem' }}>
                {t('profile.membershipsTitle')}
              </h4>

              <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                {memberships.map((m, idx) => (
                  <div key={idx} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                      <div className="btn-icon" style={{ backgroundColor: 'var(--bg-active-nav)', border: 'none' }}>
                        <Building size={16} color="var(--primary)" />
                      </div>
                      <div>
                        <div style={{ fontWeight: 700, fontSize: '13.5px' }}>{m.factory}</div>
                        <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>{tRole(m.role)}</div>
                      </div>
                    </div>

                    <span className={`status-pill ${m.status === 'Active' ? 'online' : 'warning'}`}>
                      <span className="badge-dot" />
                      {tStatus(m.status)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Right Column */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            <div className="operix-card">
              <div className="card-header-flex">
                <h3 className="card-title">{isArabic ? 'المعلومات الشخصية' : 'Personal information'}</h3>
                <button type="button" className="btn btn-outline btn-sm" onClick={() => setIsEditing(!isEditing)}>
                  {isEditing ? t('common.cancel') : t('profile.editName')}
                </button>
              </div>

              <div className="form-grid-2">
                <div className="form-group" style={{ margin: 0 }}>
                  <label className="form-label">{t('auth.register.fullName')}</label>
                  <input
                    type="text"
                    className="form-control"
                    value={fullName}
                    disabled={!isEditing}
                    onChange={(e) => setFullName(e.target.value)}
                  />
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <label className="form-label">{t('auth.workEmail')}</label>
                  <input type="email" className="form-control" value={user.email} disabled />
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <label className="form-label">{isArabic ? 'رمز الدور' : 'Role code'}</label>
                  <input type="text" className="form-control font-mono" value={user.role_code || user.role || '—'} disabled />
                </div>

                <div className="form-group" style={{ margin: 0 }}>
                  <label className="form-label">{isArabic ? 'مستوى الوصول' : 'Admin access'}</label>
                  <input type="text" className="form-control" value={isAdmin ? tRole('Administrator') : (isArabic ? 'قياسي' : 'Standard')} disabled />
                </div>
              </div>

              {profileMsg && (
                <div className="inline-feedback-banner error" style={{ marginTop: '0.75rem' }}>
                  <span>{profileMsg}</span>
                </div>
              )}

              {isEditing && (
                <div style={{ marginTop: '1.25rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                  <span style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
                    {(isAdmin || isManager)
                      ? (isArabic ? 'يحفظ الاسم في حسابك بالخادم.' : 'Persists display name to backend user account.')
                      : (isArabic ? 'يحدث الاسم الظاهر للجلسة الحالية.' : 'Updates local session display name.')}
                  </span>
                  <button type="button" className="btn btn-primary btn-sm" disabled={profileSaving} onClick={handleSaveProfile}>
                    {profileSaving ? t('common.saving') : t('profile.saveName')}
                  </button>
                </div>
              )}
            </div>

            {/* Role & Permissions */}
            <div className="operix-card">
              <div className="card-header-flex">
                <div>
                  <h3 className="card-title">{t('profile.permissionsTitle')}</h3>
                  <p className="card-subtitle">{t('settings.accessTo', { factory: user.factory || factory?.name || t('common.operixPlant') })}</p>
                </div>
                <span className="status-pill neutral">
                  <Shield size={13} color="var(--primary)" />
                  {tRole(user.role || role)}
                </span>
              </div>

              {rolePerms.length > 0 ? (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px', marginTop: '1rem' }}>
                  {rolePerms.map((perm) => (
                    <span
                      key={perm.id || perm.code}
                      className="status-pill neutral"
                      title={perm.description}
                      style={{ padding: '6px 12px', fontSize: '12px', gap: '6px' }}
                    >
                      <Check size={13} color="#10B981" />
                      <span className="font-mono">{perm.code}</span>
                    </span>
                  ))}
                </div>
              ) : (
                <div style={{ fontSize: '12.5px', color: 'var(--text-muted)', marginTop: '0.5rem' }}>
                  {isArabic ? 'تُفرض الصلاحيات من الخادم وفقًا لدورك.' : `Permissions are enforced server-side according to your ${user.role || role} membership.`}
                </div>
              )}
            </div>

            {/* Security */}
            <div className="operix-card">
              <h3 className="card-title" style={{ marginBottom: '1rem' }}>{isArabic ? 'الأمان' : 'Security'}</h3>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                <div>
                  <div style={{ fontWeight: 600, fontSize: '13.5px' }}>{isArabic ? 'استعادة كلمة المرور' : 'Password recovery'}</div>
                  <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>
                    {isArabic ? 'اطلب رمز إعادة تعيين لمرة واحدة إلى بريدك المهني' : 'Request a one-time password reset token to your work email'}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => navigate('/forgot-password')}
                >
                  <KeyRound size={14} />
                  <span>{t('auth.reset.submitBtn')}</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
