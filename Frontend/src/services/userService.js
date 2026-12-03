import apiClient, { isMockEnabled } from './apiClient.js';
import { initialUsers, roleMatrixData } from '../data/mockData.js';

export function toBackendRoleCode(roleNameOrCode) {
  if (!roleNameOrCode) return 'viewer';
  const raw = String(roleNameOrCode).toLowerCase().trim();
  if (raw === 'administrator' || raw === 'admin' || raw === 'factory_admin') return 'factory_admin';
  if (raw === 'factory manager' || raw === 'manager' || raw === 'factory_manager') return 'factory_manager';
  if (raw === 'safety supervisor' || raw === 'supervisor' || raw === 'safety_supervisor') return 'safety_supervisor';
  if (raw === 'viewer') return 'viewer';
  return raw;
}

export function mapBackendUser(u) {
  if (!u) return null;
  const statusStr = String(u.status || 'active').toLowerCase();
  const statusLabel = statusStr.charAt(0).toUpperCase() + statusStr.slice(1);
  return {
    id: u.user_id,
    user_id: u.user_id,
    factory_id: u.factory_id,
    name: u.full_name || u.email,
    full_name: u.full_name,
    email: u.email,
    role: u.role_name || u.role_code || 'Viewer',
    role_code: u.role_code,
    role_id: u.role_id,
    status: statusLabel,
    membership_active: Boolean(u.membership_active),
    access: u.membership_active ? 'Active' : 'Inactive',
    activated_at: u.activated_at,
    created_at: u.created_at
  };
}

/**
 * User Accounts & Role Permissions Service
 * Connects to FastAPI `/api/v1/users` and `/api/v1/roles`
 */
export const userService = {
  async getUsers(filters = {}) {
    if (isMockEnabled('users')) {
      let result = [...initialUsers];
      if (filters.role && filters.role !== 'All') {
        result = result.filter(u => u.role.toLowerCase() === filters.role.toLowerCase());
      }
      return result;
    }

    const params = new URLSearchParams();
    if (filters.limit) params.set('limit', String(filters.limit));
    if (filters.offset) params.set('offset', String(filters.offset));
    const data = await apiClient.get(`/api/v1/users${params.toString() ? `?${params}` : ''}`);
    const items = data?.items || (Array.isArray(data) ? data : []);
    return items.map(mapBackendUser);
  },

  async getUserById(id) {
    if (isMockEnabled('users')) {
      return initialUsers.find(u => u.id === id) || null;
    }
    const data = await apiClient.get(`/api/v1/users/${id}`);
    return mapBackendUser(data);
  },

  async toggleUserAccess(id, currentActiveOrUser) {
    if (isMockEnabled('users')) {
      const user = initialUsers.find(u => u.id === id);
      if (user) {
        const isActive = user.access === 'Active';
        user.access = isActive ? 'Inactive' : 'Active';
        user.status = isActive ? 'Inactive' : 'Active';
      }
      return { success: true, id };
    }
    let currentlyActive = false;
    if (typeof currentActiveOrUser === 'boolean') {
      currentlyActive = currentActiveOrUser;
    } else if (currentActiveOrUser && typeof currentActiveOrUser === 'object') {
      currentlyActive = currentActiveOrUser.access === 'Active' && currentActiveOrUser.status === 'Active';
    }
    const nextActive = !currentlyActive;
    const data = await apiClient.patch(`/api/v1/users/${id}`, {
      membership_active: nextActive,
      status: nextActive ? 'active' : 'disabled'
    });
    return mapBackendUser(data);
  },

  async deleteUser(id) {
    if (isMockEnabled('users')) {
      const idx = initialUsers.findIndex(u => u.id === id);
      if (idx !== -1) initialUsers.splice(idx, 1);
      return { deleted: true, user_id: id };
    }
    return apiClient.delete(`/api/v1/users/${id}`);
  },

  async updateUser(id, payload) {
    if (isMockEnabled('users')) {
      const user = initialUsers.find(u => u.id === id);
      if (user) Object.assign(user, payload);
      return user;
    }
    const body = {};
    if (payload.full_name !== undefined) body.full_name = payload.full_name;
    if (payload.status !== undefined) body.status = String(payload.status).toLowerCase();
    if (payload.membership_active !== undefined) body.membership_active = Boolean(payload.membership_active);
    if (payload.role_code !== undefined) body.role_code = toBackendRoleCode(payload.role_code);
    const data = await apiClient.patch(`/api/v1/users/${id}`, body);
    return mapBackendUser(data);
  },

  async inviteUser(userPayload) {
    if (isMockEnabled('users')) {
      const newUser = {
        id: `usr-${Date.now()}`,
        status: 'Invited',
        access: 'Inactive',
        ...userPayload
      };
      initialUsers.push(newUser);
      return { success: true, ...newUser };
    }
    const data = await apiClient.post('/api/v1/users/invite', {
      email: userPayload.email,
      full_name: userPayload.full_name || userPayload.name || userPayload.email.split('@')[0],
      role_code: toBackendRoleCode(userPayload.role_code || userPayload.role)
    });
    return mapBackendUser(data);
  },

  async updateUserRole(id, newRole) {
    if (isMockEnabled('users')) {
      const user = initialUsers.find(u => u.id === id);
      if (user) {
        user.role = newRole;
      }
      return { success: true, id, role: newRole };
    }
    const data = await apiClient.patch(`/api/v1/roles/memberships/${id}`, {
      role_code: toBackendRoleCode(newRole)
    });
    return mapBackendUser(data);
  },

  async getRoles() {
    if (isMockEnabled('users')) {
      return [];
    }
    const data = await apiClient.get('/api/v1/roles');
    return data?.items || (Array.isArray(data) ? data : []);
  },

  async getPermissions() {
    if (isMockEnabled('users')) {
      return [];
    }
    const data = await apiClient.get('/api/v1/roles/permissions');
    return Array.isArray(data) ? data : (data?.items || []);
  },

  async getRoleMatrix() {
    if (isMockEnabled('users')) {
      return roleMatrixData;
    }
    const [roles, permissions] = await Promise.all([this.getRoles(), this.getPermissions()]);
    const permsByRole = new Map();
    roles.forEach(r => {
      permsByRole.set(String(r.code).toLowerCase(), new Set((r.permissions || []).map(p => p.code)));
    });
    return permissions.map(p => ({
      code: p.code,
      description: p.description,
      admin: permsByRole.get('factory_admin')?.has(p.code) || false,
      manager: permsByRole.get('factory_manager')?.has(p.code) || false,
      supervisor: permsByRole.get('safety_supervisor')?.has(p.code) || false,
      viewer: permsByRole.get('viewer')?.has(p.code) || false
    }));
  }
};

export default userService;
