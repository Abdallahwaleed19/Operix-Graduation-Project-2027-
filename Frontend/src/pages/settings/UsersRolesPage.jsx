import React, { useState, useEffect } from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import PendingBackendBadge from '../../components/common/PendingBackendBadge';
import { useData } from '../../context/DataContext';
import { useAuth } from '../../context/AuthContext';
import { useFeedback } from '../../context/FeedbackContext';
import { useLanguage } from '../../context/LanguageContext';
import { userService } from '../../services';
import { isMockEnabled } from '../../services/apiClient';
import { Plus, UserPlus, Trash2, Check, XCircle, AlertCircle, CheckCircle2, Users } from 'lucide-react';

export default function UsersRolesPage() {
  const { users, factory, toggleUserAccess, inviteUser, updateUserRole, deleteUser } = useData();
  const { hasPermission, isAdmin, isManager, isViewer, currentUser } = useAuth();
  const { t, tStatus, tRole, isArabic } = useLanguage();

  const canManageUsers = hasPermission('user.manage');

  const [inviteFullName, setInviteFullName] = useState('');
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState('Safety Supervisor');
  const [selectedRolePreview, setSelectedRolePreview] = useState('Safety Supervisor');
  const [backendRoles, setBackendRoles] = useState([]);
  const [actionError, setActionError] = useState('');
  const [actionSuccess, setActionSuccess] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (isViewer) return;
    userService
      .getRoles()
      .then((list) => {
        if (Array.isArray(list) && list.length > 0) setBackendRoles(list);
      })
      .catch(() => {});
  }, [isViewer]);

  const assignableRoles = isAdmin
    ? ['Administrator', 'Factory Manager', 'Safety Supervisor', 'Viewer']
    : isManager
      ? ['Safety Supervisor', 'Viewer']
      : [];

  const handleSendInvite = async (e) => {
    e.preventDefault();
    if (!inviteEmail.trim() || !canManageUsers) return;
    setActionError('');
    setActionSuccess('');
    setSubmitting(true);
    try {
      await inviteUser({
        full_name: inviteFullName.trim() || inviteEmail.split('@')[0],
        name: inviteFullName.trim() || inviteEmail.split('@')[0],
        email: inviteEmail.trim(),
        role: inviteRole
      });
      setActionSuccess(`Invitation created for ${inviteEmail.trim()} (${inviteRole}).`);
      setInviteFullName('');
      setInviteEmail('');
    } catch (err) {
      setActionError(err.message || 'Failed to invite user.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRoleChange = async (userId, nextRole) => {
    setActionError('');
    setActionSuccess('');
    try {
      await updateUserRole(userId, nextRole);
      setSelectedRolePreview(nextRole);
      setActionSuccess('Member role updated.');
    } catch (err) {
      setActionError(err.message || 'Failed to update role.');
    }
  };

  const { confirmAction, showToast } = useFeedback();

  const handleDeleteUser = async (u) => {
    const confirmed = await confirmAction({
      title: 'Remove Factory Member',
      message: `Remove ${u.name} (${u.email}) from this factory?`,
      confirmLabel: 'Remove Member',
      tone: 'danger'
    });
    if (!confirmed) return;
    setActionError('');
    setActionSuccess('');
    try {
      await deleteUser(u.id);
      setActionSuccess(`Removed ${u.email}.`);
      showToast({ type: 'success', title: 'Member Removed', message: `${u.email} was removed from this factory.` });
    } catch (err) {
      setActionError(err.message || 'Failed to remove user.');
      showToast({ type: 'error', title: 'Action Failed', message: err.message || 'Failed to remove user.' });
    }
  };

  const previewRoleObj = backendRoles.find(
    (r) =>
      String(r.name || '').toLowerCase() === selectedRolePreview.toLowerCase() ||
      String(r.code || '').toLowerCase() === selectedRolePreview.toLowerCase().replace(/\s+/g, '_') ||
      (selectedRolePreview === 'Administrator' && r.code === 'factory_admin')
  );

  return (
    <>
      <Navbar
        title={t('settings.usersRolesCard')}
        subtitle={t('settings.accessTo', { factory: factory?.name || t('common.operixPlant') })}
        backTo="/settings"
        backLabel={t('common.backToSettings')}
        rightActions={
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            {isMockEnabled('users') && (
              <PendingBackendBadge moduleCode="S-4" dependency="Users & Roles API" />
            )}
            {canManageUsers && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => document.getElementById('invite-email-input')?.focus()}
              >
                <Plus size={15} />
                <span>{t('settings.inviteUser')}</span>
              </button>
            )}
          </div>
        }
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="settings"
          compact
          title={t('settings.usersRolesCard')}
          description={isArabic ? 'اعتماد طلبات التسجيل المعلقة، إرسال دعوات المصنع، وإدارة الصلاحيات.' : 'Approve pending registrations, issue factory invitations, and manage role-based permissions.'}
        />

        {actionError && (
          <div className="inline-feedback-banner error">
            <AlertCircle size={16} />
            <span>{actionError}</span>
          </div>
        )}
        {actionSuccess && (
          <div className="inline-feedback-banner success">
            <CheckCircle2 size={16} />
            <span>{actionSuccess}</span>
          </div>
        )}

        <div className="grid-2col-settings">
          {/* Members Table */}
          <div className="operix-table-card">
            <div style={{ padding: '1.25rem 1.5rem', borderBottom: '1px solid var(--border-color)' }}>
              <h3 className="card-title">Factory members</h3>
              <p className="card-subtitle">
                {users.length} member(s) · {canManageUsers ? 'Role-based access control' : 'Read-only directory'}
              </p>
            </div>

            {users.length === 0 ? (
              <div className="empty-state-box" style={{ padding: '3rem' }}>
                <Users size={26} color="var(--text-light)" />
                <span>No factory members found.</span>
              </div>
            ) : (
              <div className="table-responsive">
                <table className="operix-table">
                  <thead>
                    <tr>
                      <th>Member</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Access</th>
                      {canManageUsers && <th style={{ textAlign: 'right' }}>Actions</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => {
                      const isActive = u.access === 'Active';
                      const isSelf = currentUser?.user_id && String(u.id) === String(currentUser.user_id);
                      const targetIsHigherOrEqualForManager =
                        isManager && (u.role_code === 'factory_admin' || u.role_code === 'factory_manager' || u.role === 'Administrator' || u.role === 'Factory Manager');

                      return (
                        <tr key={u.id}>
                          <td>
                            <div style={{ fontWeight: 700, fontSize: '13.5px', color: 'var(--text-primary)', whiteSpace: 'nowrap' }}>
                              {u.name} {isSelf && <span style={{ fontSize: '11px', color: 'var(--primary)' }}>(You)</span>}
                            </div>
                            <div style={{ fontSize: '12px', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                              {u.email}
                            </div>
                          </td>
                          <td>
                            {canManageUsers && !isSelf && !targetIsHigherOrEqualForManager ? (
                              <select
                                aria-label={`Change role for ${u.email}`}
                                className="form-control form-select"
                                style={{ padding: '0.25rem 0.55rem', fontSize: '12px', minWidth: '140px' }}
                                value={assignableRoles.includes(u.role) ? u.role : (u.role || 'Viewer')}
                                onChange={(e) => handleRoleChange(u.id, e.target.value)}
                              >
                                {!assignableRoles.includes(u.role) && u.role && (
                                  <option value={u.role}>{u.role}</option>
                                )}
                                {assignableRoles.map((r) => (
                                  <option key={r} value={r}>{r}</option>
                                ))}
                              </select>
                            ) : (
                              <span className="status-pill neutral">{u.role}</span>
                            )}
                          </td>
                          <td>
                            <span className={`status-pill ${u.status === 'Active' ? 'online' : 'warning'}`} style={{ whiteSpace: 'nowrap' }}>
                              <span className="badge-dot" />
                              {u.status}
                            </span>
                          </td>
                          <td>
                            <span className={`status-pill ${isActive ? 'online' : 'disabled'}`} style={{ whiteSpace: 'nowrap' }}>
                              <span className="badge-dot" />
                              {u.access}
                            </span>
                          </td>
                          {canManageUsers && (
                            <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                              <div style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                                <button
                                  type="button"
                                  disabled={isSelf}
                                  className={isActive ? 'btn btn-danger-outline btn-sm' : 'btn btn-secondary btn-sm'}
                                  onClick={() =>
                                    toggleUserAccess(u.id).catch((err) => setActionError(err.message || 'Action failed'))
                                  }
                                >
                                  {u.status === 'Invited' && !isActive ? (
                                    <>
                                      <Check size={13} />
                                      <span>Approve</span>
                                    </>
                                  ) : isActive ? 'Deactivate' : 'Activate'}
                                </button>
                                {u.status === 'Invited' && !isActive ? (
                                  <button
                                    type="button"
                                    disabled={isSelf}
                                    className="btn btn-danger-outline btn-sm"
                                    title="Reject request"
                                    onClick={() => handleDeleteUser(u)}
                                  >
                                    <XCircle size={13} />
                                    <span>Reject</span>
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    disabled={isSelf}
                                    className="btn btn-danger-outline btn-sm"
                                    title="Delete user"
                                    onClick={() => handleDeleteUser(u)}
                                    style={{ padding: '0.35rem 0.55rem' }}
                                  >
                                    <Trash2 size={14} />
                                  </button>
                                )}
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
          </div>

          {/* Right Column: Invite & Permissions preview */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            {canManageUsers && (
              <div className="operix-card">
                <h3 className="card-title">Invite user</h3>
                <p className="card-subtitle" style={{ marginBottom: '1.25rem' }}>
                  Sends an activation invite for {factory?.name || 'this factory'}
                </p>

                <form onSubmit={handleSendInvite}>
                  <div className="form-group">
                    <label className="form-label">Full name</label>
                    <input
                      type="text"
                      className="form-control"
                      placeholder="Member full name"
                      value={inviteFullName}
                      onChange={(e) => setInviteFullName(e.target.value)}
                      required
                    />
                  </div>

                  <div className="form-group">
                    <label className="form-label">Work email</label>
                    <input
                      id="invite-email-input"
                      type="email"
                      className="form-control"
                      placeholder="name@company.com"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      required
                    />
                  </div>

                  <div className="form-group">
                    <label className="form-label">Role</label>
                    <select
                      className="form-control form-select"
                      value={inviteRole}
                      onChange={(e) => {
                        setInviteRole(e.target.value);
                        setSelectedRolePreview(e.target.value);
                      }}
                    >
                      {assignableRoles.map((r) => (
                        <option key={r} value={r}>{r}</option>
                      ))}
                    </select>
                  </div>

                  <button type="submit" disabled={submitting} className="btn btn-primary" style={{ width: '100%' }}>
                    <UserPlus size={15} />
                    <span>{submitting ? 'Sending...' : 'Send invite'}</span>
                  </button>
                </form>
              </div>
            )}

            {/* Role Permissions Card from backend /roles */}
            <div className="operix-card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', gap: '8px' }}>
                <div>
                  <h3 className="card-title">Role permissions</h3>
                  <p className="card-subtitle">{selectedRolePreview}</p>
                </div>
                <select
                  className="form-control form-select"
                  style={{ width: '150px', padding: '0.35rem 0.7rem', fontSize: '12px' }}
                  value={selectedRolePreview}
                  onChange={(e) => setSelectedRolePreview(e.target.value)}
                >
                  <option value="Administrator">Administrator</option>
                  <option value="Factory Manager">Factory Manager</option>
                  <option value="Safety Supervisor">Safety Supervisor</option>
                  <option value="Viewer">Viewer</option>
                </select>
              </div>

              {previewRoleObj?.permissions?.length > 0 ? (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', fontSize: '12.5px' }}>
                  {previewRoleObj.permissions.map((p) => (
                    <div key={p.id || p.code} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                      <span className="font-mono" style={{ color: 'var(--text-primary)', fontWeight: 600 }}>{p.code}</span>
                      <span style={{ fontSize: '11.5px', color: 'var(--text-muted)', textAlign: 'end' }}>{p.description}</span>
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{ fontSize: '12.5px', color: 'var(--text-muted)' }}>
                  No explicit permissions returned for this role.
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
