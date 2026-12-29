import React, { createContext, useContext, useState, useEffect } from 'react';
import { authService } from '../services/authService';
import { API_CONFIG } from '../services/apiClient';
import { websocketService } from '../services/websocketService';

const AuthContext = createContext();

export const ROLES = {
  ADMIN: 'Administrator',
  MANAGER: 'Factory Manager',
  SUPERVISOR: 'Safety Supervisor',
  VIEWER: 'Viewer'
};

export function normalizeRoleLabel(roleOrCode) {
  const raw = String(roleOrCode || '').toLowerCase().trim();
  if (raw === 'factory_admin' || raw === 'platform_admin' || raw === 'administrator' || raw === 'admin') {
    return ROLES.ADMIN;
  }
  if (raw === 'factory_manager' || raw === 'manager') {
    return ROLES.MANAGER;
  }
  if (raw === 'safety_supervisor' || raw === 'supervisor') {
    return ROLES.SUPERVISOR;
  }
  if (raw === 'viewer') {
    return ROLES.VIEWER;
  }
  return roleOrCode || ROLES.VIEWER;
}

/**
 * Canonical permission matrix aligned with backend FastAPI endpoint guards & RBAC schema.
 * Note: Frontend checks only control UI visibility; backend remains the source of truth.
 */
const ROLE_PERMISSIONS = {
  [ROLES.ADMIN]: new Set([
    'dashboard.view',
    'monitoring.view',
    'incident.view',
    'incident.resolve',
    'evidence.view',
    'analytics.view',
    'analytics.per_worker',
    'report.view',
    'report.generate',
    'rule.manage',
    'device.manage',
    'user.manage',
    'roles.view',
    'roles.assign',
    'factory.manage',
    'assistant.use',
    'assistant.action',
    'ai.sensitive_data.read'
  ]),
  [ROLES.MANAGER]: new Set([
    'dashboard.view',
    'monitoring.view',
    'incident.view',
    'incident.resolve',
    'evidence.view',
    'analytics.view',
    'report.view',
    'report.generate',
    'rule.manage',
    'device.manage',
    'user.manage',
    'roles.view',
    'roles.assign',
    'factory.manage',
    'assistant.use',
    'assistant.action'
  ]),
  [ROLES.SUPERVISOR]: new Set([
    'dashboard.view',
    'monitoring.view',
    'incident.view',
    'incident.resolve',
    'evidence.view',
    'analytics.view',
    'report.view',
    'report.generate',
    'rule.manage',
    'device.manage',
    'roles.view',
    'assistant.use',
    'assistant.action'
  ]),
  [ROLES.VIEWER]: new Set([
    'dashboard.view',
    'monitoring.view',
    'incident.view',
    'analytics.view',
    'report.view',
    'assistant.use'
  ])
};

function computeUserInitials(name, fallbackEmail = '') {
  const source = String(name || '').trim() || String(fallbackEmail || '').split('@')[0] || 'OP';
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase() || 'OP';
}

export function AuthProvider({ children }) {
  // Initialize from persistent session if one exists
  const initialSession = authService.getCurrentSession();

  const [currentUser, setCurrentUser] = useState(
    initialSession?.user
      ? { ...initialSession.user, role: normalizeRoleLabel(initialSession.user.role) }
      : null
  );
  const [isAuthenticated, setIsAuthenticated] = useState(!!initialSession);
  const [authLoading, setAuthLoading] = useState(false);

  // Restore or validate session on mount and listen for 401 unauthorized events
  useEffect(() => {
    let isMounted = true;
    const session = authService.getCurrentSession();
    if (session && session.user) {
      setCurrentUser({ ...session.user, role: normalizeRoleLabel(session.user.role) });
      setIsAuthenticated(true);

      // Verify live JWT session against /api/v1/auth/me in non-mock mode
      if (!API_CONFIG.useMock && session.token) {
        authService
          .getMe()
          .then((me) => {
            if (!isMounted || !me) return;
            const resolvedRole = normalizeRoleLabel(me.role || session.user.role);
            setCurrentUser((prev) => {
              if (!prev) return prev;
              const nextName = me.full_name || prev.name;
              const nextEmail = me.email || prev.email;
              const synced = {
                ...prev,
                user_id: me.user_id || prev.user_id,
                factory_id: me.factory_id || prev.factory_id,
                factory: me.factory_name || prev.factory,
                factory_name: me.factory_name || prev.factory_name,
                role: resolvedRole,
                role_code: me.role || prev.role_code,
                name: nextName,
                full_name: nextName,
                email: nextEmail,
                phone: me.phone ?? prev.phone ?? '',
                contact_number: me.contact_number ?? prev.contact_number ?? '',
                address: me.address ?? prev.address ?? '',
                job_title: me.job_title ?? prev.job_title ?? '',
                bio: me.bio ?? prev.bio ?? '',
                avatar_url: me.avatar_url !== undefined ? me.avatar_url : (prev.avatar_url ?? null),
                created_at: me.created_at || prev.created_at || null,
                last_login_at: me.last_login_at || prev.last_login_at || null,
                initials: computeUserInitials(nextName, nextEmail)
              };
              const stored = authService.getCurrentSession();
              if (stored) {
                stored.user = { ...stored.user, ...synced };
                const key = 'operix_auth_session';
                if (localStorage.getItem(key)) {
                  localStorage.setItem(key, JSON.stringify(stored));
                } else if (sessionStorage.getItem(key)) {
                  sessionStorage.setItem(key, JSON.stringify(stored));
                }
              }
              return synced;
            });
          })
          .catch(() => {
            // 401 handling is performed centrally in apiClient via operix:unauthorized
          });
      }
    } else {
      setCurrentUser(null);
      setIsAuthenticated(false);
    }

    const handleUnauthorized = () => {
      websocketService.disconnect();
      setCurrentUser(null);
      setIsAuthenticated(false);
    };

    window.addEventListener('operix:unauthorized', handleUnauthorized);
    return () => {
      isMounted = false;
      window.removeEventListener('operix:unauthorized', handleUnauthorized);
    };
  }, []);

  const switchRole = (newRole) => {
    if (!currentUser) return;
    const normalized = normalizeRoleLabel(newRole);
    const updated = {
      ...currentUser,
      role: normalized
    };
    setCurrentUser(updated);

    // Update stored session with switched role
    const session = authService.getCurrentSession();
    if (session) {
      session.user.role = normalized;
      const key = 'operix_auth_session';
      if (localStorage.getItem(key)) {
        localStorage.setItem(key, JSON.stringify(session));
      } else if (sessionStorage.getItem(key)) {
        sessionStorage.setItem(key, JSON.stringify(session));
      }
    }
  };

  const hasPermission = (permissionCode) => {
    if (!currentUser) return false;
    const roleLabel = normalizeRoleLabel(currentUser.role);
    const allowed = ROLE_PERMISSIONS[roleLabel];
    return allowed ? allowed.has(permissionCode) : false;
  };

  const login = async (email, password, keepSignedIn = true) => {
    setAuthLoading(true);
    try {
      const session = await authService.login({ email, password, keepSignedIn });
      const normalizedUser = {
        ...session.user,
        role: normalizeRoleLabel(session.user?.role)
      };
      setCurrentUser(normalizedUser);
      setIsAuthenticated(true);
      return { ...session, user: normalizedUser };
    } finally {
      setAuthLoading(false);
    }
  };

  const logout = () => {
    websocketService.disconnect();
    authService.logout();
    setCurrentUser(null);
    setIsAuthenticated(false);
  };

  const updateUserProfile = (updatedFields) => {
    if (!currentUser) return;
    const nextName = updatedFields.name || updatedFields.full_name || currentUser.name;
    const nextEmail = updatedFields.email || currentUser.email;
    const computedFields = {
      ...updatedFields,
      ...(updatedFields.name || updatedFields.full_name
        ? {
            name: nextName,
            full_name: nextName,
            initials: computeUserInitials(nextName, nextEmail)
          }
        : {})
    };
    const updated = {
      ...currentUser,
      ...computedFields
    };
    setCurrentUser(updated);

    const session = authService.getCurrentSession();
    if (session) {
      session.user = { ...session.user, ...computedFields };
      const key = 'operix_auth_session';
      if (localStorage.getItem(key)) {
        localStorage.setItem(key, JSON.stringify(session));
      } else if (sessionStorage.getItem(key)) {
        sessionStorage.setItem(key, JSON.stringify(session));
      }
    }
  };

  const roleLabel = normalizeRoleLabel(currentUser?.role);

  return (
    <AuthContext.Provider
      value={{
        currentUser,
        role: roleLabel || 'Guest',
        roleCode: currentUser?.role_code || '',
        switchRole,
        hasPermission,
        isAuthenticated,
        authLoading,
        login,
        logout,
        updateUserProfile,
        isViewer: roleLabel === ROLES.VIEWER,
        isSupervisor: roleLabel === ROLES.SUPERVISOR,
        isAdmin: roleLabel === ROLES.ADMIN,
        isManager: roleLabel === ROLES.MANAGER
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
