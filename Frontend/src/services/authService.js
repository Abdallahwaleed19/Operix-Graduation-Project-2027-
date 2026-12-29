/**
 * Operix Authentication Service
 * 
 * Manages user registration, email verification, login/logout, session restoration,
 * and password reset flows.
 * Supports both Mock Mode (with simulated crypto hashing and local storage)
 * and FastAPI live backend endpoints.
 */

import apiClient, { API_CONFIG, isMockEnabled } from './apiClient.js';

const USERS_STORAGE_KEY = 'operix_users_db';
const SESSION_STORAGE_KEY = 'operix_auth_session';
const PENDING_VERIFICATIONS_KEY = 'operix_pending_verifications';
const RESET_TOKENS_KEY = 'operix_reset_tokens';

/**
 * SHA-256 password hashing helper (avoids storing plain-text passwords in localStorage)
 */
async function hashPassword(password) {
  try {
    if (typeof crypto !== 'undefined' && crypto.subtle) {
      const encoder = new TextEncoder();
      const data = encoder.encode(password + ':operix_salt_v1');
      const hashBuffer = await crypto.subtle.digest('SHA-256', data);
      return Array.from(new Uint8Array(hashBuffer))
        .map(b => b.toString(16).padStart(2, '0'))
        .join('');
    }
  } catch {
    // Fallback deterministic hash
  }
  let hash = 0;
  const str = password + ':operix_salt_v1';
  for (let i = 0; i < str.length; i++) {
    hash = (hash << 5) - hash + str.charCodeAt(i);
    hash |= 0;
  }
  return 'sh_' + Math.abs(hash).toString(16);
}

/**
 * Pre-seeded mock users for testing all roles
 */
async function getInitialUsers() {
  const hashDefault = await hashPassword('password123');
  const hashAdmin = await hashPassword('admin123');
  const hashManager = await hashPassword('manager123');
  const hashViewer = await hashPassword('viewer123');

  return [
    {
      id: 'usr-admin',
      name: 'Mona Hassan',
      email: 'mona@plant1.example',
      passwordHash: hashAdmin,
      role: 'Administrator',
      factory: 'Plant 1',
      timezone: 'Africa/Cairo',
      status: 'Active',
      isEmailVerified: true,
      initials: 'MH'
    },
    {
      id: 'usr-manager',
      name: 'Omar Khaled',
      email: 'omar@plant1.example',
      passwordHash: hashManager,
      role: 'Factory Manager',
      factory: 'Plant 1',
      timezone: 'Africa/Cairo',
      status: 'Active',
      isEmailVerified: true,
      initials: 'OK'
    },
    {
      id: 'usr-supervisor',
      name: 'Karim Adel',
      email: 'karim.adel@operix.io',
      passwordHash: hashDefault,
      role: 'Safety Supervisor',
      factory: 'Plant 1',
      timezone: 'Africa/Cairo',
      status: 'Active',
      isEmailVerified: true,
      initials: 'KA'
    },
    {
      id: 'usr-viewer',
      name: 'Sara Nabil',
      email: 'sara@plant1.example',
      passwordHash: hashViewer,
      role: 'Viewer',
      factory: 'Plant 1',
      timezone: 'Africa/Cairo',
      status: 'Active',
      isEmailVerified: true,
      initials: 'SN'
    },
    {
      id: 'usr-unverified',
      name: 'Youssef Adel',
      email: 'youssef@plant1.example',
      passwordHash: hashDefault,
      role: 'Viewer',
      factory: 'Plant 1',
      timezone: 'Africa/Cairo',
      status: 'Pending Verification',
      isEmailVerified: false,
      initials: 'YA'
    }
  ];
}

/**
 * Get or initialize mock user repository in localStorage
 */
async function getMockUsers() {
  const raw = localStorage.getItem(USERS_STORAGE_KEY);
  if (raw) {
    try {
      return JSON.parse(raw);
    } catch {
      // Reinitialize if corrupted
    }
  }
  const defaults = await getInitialUsers();
  localStorage.setItem(USERS_STORAGE_KEY, JSON.stringify(defaults));
  return defaults;
}

function saveMockUsers(users) {
  localStorage.setItem(USERS_STORAGE_KEY, JSON.stringify(users));
}

function getPendingVerifications() {
  const raw = localStorage.getItem(PENDING_VERIFICATIONS_KEY);
  return raw ? JSON.parse(raw) : {};
}

function savePendingVerifications(data) {
  localStorage.setItem(PENDING_VERIFICATIONS_KEY, JSON.stringify(data));
}

function getResetTokens() {
  const raw = localStorage.getItem(RESET_TOKENS_KEY);
  return raw ? JSON.parse(raw) : {};
}

function saveResetTokens(data) {
  localStorage.setItem(RESET_TOKENS_KEY, JSON.stringify(data));
}

const SELF_REGISTER_ROLE_MAP = {
  Administrator: 'factory_admin',
  administrator: 'factory_admin',
  'System Administrator': 'factory_admin',
  'system administrator': 'factory_admin',
  factory_admin: 'factory_admin',
  admin: 'factory_admin',
  'Factory Manager': 'factory_manager',
  factory_manager: 'factory_manager',
  manager: 'factory_manager',
  'Safety Supervisor': 'safety_supervisor',
  safety_supervisor: 'safety_supervisor',
  supervisor: 'safety_supervisor',
  Viewer: 'viewer',
  viewer: 'viewer',
  Operator: 'operator',
  operator: 'operator'
};

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function computeInitials(name, fallbackEmail = '') {
  const source = String(name || '').trim() || String(fallbackEmail || '').split('@')[0] || 'OP';
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase() || 'OP';
}

function persistSessionUserPatch(patch) {
  const key = SESSION_STORAGE_KEY;
  const inLocal = Boolean(localStorage.getItem(key));
  const raw = localStorage.getItem(key) || sessionStorage.getItem(key);
  if (!raw) return;
  try {
    const session = JSON.parse(raw);
    session.user = { ...(session.user || {}), ...patch };
    const storage = inLocal ? localStorage : sessionStorage;
    storage.setItem(key, JSON.stringify(session));
  } catch {
    // Ignore malformed session
  }
}

export const authService = {
  /**
   * Register a new user
   */
  async register({ fullName, email, password, role = 'Safety Supervisor', factory = 'Plant 1', factoryId = '' }) {
    const cleanName = String(fullName || '').trim();
    const normalizedEmail = String(email || '').trim().toLowerCase();
    const rawRole = String(role || 'Safety Supervisor').trim().toLowerCase();

    if (cleanName.length < 2) {
      throw new Error('Full name must be at least 2 characters.');
    }
    if (!normalizedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(normalizedEmail)) {
      throw new Error('Please enter a valid work email address.');
    }
    if (!password || password.length < 6 || password.length > 72) {
      throw new Error('Password must be between 6 and 72 characters.');
    }
    if (rawRole === 'platform_admin') {
      throw new Error('Platform administrator accounts cannot be created via public self-registration.');
    }

    const roleCode = SELF_REGISTER_ROLE_MAP[role] || SELF_REGISTER_ROLE_MAP[rawRole];
    if (!roleCode) {
      throw new Error('Please select a valid role for registration.');
    }

    if (isMockEnabled('auth')) {
      const users = await getMockUsers();
      const existing = users.find(u => u.email.toLowerCase() === normalizedEmail);

      if (existing) {
        throw new Error('An account with this email address already exists. Please sign in or use another email.');
      }

      const pHash = await hashPassword(password);
      const initials = fullName
        .split(' ')
        .map(n => n[0])
        .join('')
        .toUpperCase()
        .slice(0, 2) || 'OP';

      const newUser = {
        id: `usr-${Date.now()}`,
        name: fullName.trim(),
        email: normalizedEmail,
        passwordHash: pHash,
        role,
        factory,
        timezone: 'Africa/Cairo',
        status: 'Pending Verification',
        isEmailVerified: false,
        initials,
        createdAt: new Date().toISOString()
      };

      users.push(newUser);
      saveMockUsers(users);

      // Generate 6-digit test code (defaults to 123456 or 6-digit number)
      const code = '123456';
      const verifications = getPendingVerifications();
      verifications[normalizedEmail] = {
        code,
        expiresAt: Date.now() + 15 * 60 * 1000, // 15 mins
        attempts: 0
      };
      savePendingVerifications(verifications);

      console.info(`[Operix Mock Auth] Verification code for ${normalizedEmail}: ${code}`);

      return {
        success: true,
        email: normalizedEmail,
        testVerificationCode: code,
        message: 'Registration successful. Please verify your email.'
      };
    }

    // Live FastAPI Backend: submit registration request for admin approval
    const body = {
      full_name: cleanName,
      email: normalizedEmail,
      password,
      role_code: roleCode,
    };
    const cleanFactoryId = String(factoryId || '').trim();
    if (cleanFactoryId) {
      if (!UUID_REGEX.test(cleanFactoryId)) {
        throw new Error('Factory ID must be a valid UUID (or leave blank for the default workspace).');
      }
      body.factory_id = cleanFactoryId;
    }

    return apiClient.post('/api/v1/auth/register', body);
  },

  /**
   * Verify email with 6-digit code
   */
  async verifyEmail({ email, code }) {
    const normalizedEmail = email.trim().toLowerCase();
    const cleanCode = code.trim();

    if (isMockEnabled('auth')) {
      const verifications = getPendingVerifications();
      const entry = verifications[normalizedEmail];

      if (!entry) {
        throw new Error('No pending verification code found for this email. Please request a new code.');
      }

      if (Date.now() > entry.expiresAt) {
        delete verifications[normalizedEmail];
        savePendingVerifications(verifications);
        throw new Error('The verification code has expired. Please request a new one.');
      }

      if (entry.code !== cleanCode) {
        entry.attempts = (entry.attempts || 0) + 1;
        savePendingVerifications(verifications);
        throw new Error('Invalid verification code. Please check and try again.');
      }

      // Mark user verified in mock DB
      const users = await getMockUsers();
      const user = users.find(u => u.email.toLowerCase() === normalizedEmail);

      if (!user) {
        throw new Error('User account not found.');
      }

      user.isEmailVerified = true;
      user.status = 'Active'; // Email verified
      saveMockUsers(users);

      // Clean up verification entry
      delete verifications[normalizedEmail];
      savePendingVerifications(verifications);

      return {
        success: true,
        email: normalizedEmail,
        status: user.status,
        message: 'Email verified successfully! You can now sign in.'
      };
    }

    // Live FastAPI Backend: POST /auth/verify-email
    return apiClient.post('/auth/verify-email', {
      email: normalizedEmail,
      code: cleanCode
    });
  },

  /**
   * Resend verification code
   */
  async resendVerificationCode(email) {
    const normalizedEmail = email.trim().toLowerCase();

    if (isMockEnabled('auth')) {
      const users = await getMockUsers();
      const user = users.find(u => u.email.toLowerCase() === normalizedEmail);

      if (!user) {
        throw new Error('No account found with this email address.');
      }

      if (user.isEmailVerified) {
        throw new Error('This email address has already been verified. You can sign in.');
      }

      const code = '123456';
      const verifications = getPendingVerifications();
      verifications[normalizedEmail] = {
        code,
        expiresAt: Date.now() + 15 * 60 * 1000,
        attempts: 0
      };
      savePendingVerifications(verifications);

      console.info(`[Operix Mock Auth] New verification code for ${normalizedEmail}: ${code}`);

      return {
        success: true,
        email: normalizedEmail,
        testVerificationCode: code,
        message: 'A new verification code has been generated.'
      };
    }

    // Live FastAPI Backend: POST /auth/resend-verification
    return apiClient.post('/auth/resend-verification', { email: normalizedEmail });
  },

  /**
   * Authenticate user with credentials
   */
  async login({ email, password, keepSignedIn = true }) {
    const normalizedEmail = email.trim().toLowerCase();

    if (isMockEnabled('auth')) {
      const users = await getMockUsers();
      const user = users.find(u => u.email.toLowerCase() === normalizedEmail);

      if (!user) {
        throw new Error('Invalid email or password.');
      }

      const pHash = await hashPassword(password);
      if (user.passwordHash !== pHash) {
        throw new Error('Invalid email or password.');
      }

      // Enforcement 1: Check Email Verification
      if (!user.isEmailVerified) {
        const error = new Error('Your email address has not been verified yet. Please verify your account before logging in.');
        error.code = 'EMAIL_NOT_VERIFIED';
        error.email = normalizedEmail;
        throw error;
      }

      // Enforcement 2: Check Account Activation Status
      if (user.status === 'Suspended' || user.status === 'Deactivated') {
        throw new Error('Your account is inactive. Please contact your factory administrator.');
      }

      // Create session
      const token = `mock-token-${Date.now()}-${user.id}`;
      const session = {
        user: {
          id: user.id,
          name: user.name,
          full_name: user.name,
          email: user.email,
          phone: user.phone || '',
          contact_number: user.contact_number || '',
          address: user.address || '',
          job_title: user.job_title || '',
          bio: user.bio || '',
          avatar_url: user.avatar_url || null,
          role: user.role,
          factory: user.factory,
          timezone: user.timezone || 'Africa/Cairo',
          status: user.status,
          initials: computeInitials(user.name, user.email),
          isEmailVerified: true,
          memberships: user.memberships || [
            { factory: user.factory || 'Plant 1', role: user.role || 'Safety Supervisor', status: 'Active' },
            { factory: 'Plant 3', role: user.role || 'Safety Supervisor', status: 'Pending' }
          ],
          notifications: user.notifications || {
            dashboardAlerts: true,
            emailAlerts: true,
            minSeverity: 'Medium'
          }
        },
        token,
        expiresAt: Date.now() + (keepSignedIn ? 7 * 24 * 3600 * 1000 : 8 * 3600 * 1000)
      };

      const storage = keepSignedIn ? localStorage : sessionStorage;
      storage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
      localStorage.setItem('operix_token', token);

      return session;
    }

    // Live FastAPI Backend: POST /api/v1/auth/login
    const payload = {
      email: normalizedEmail,
      password
    };
    const data = await apiClient.post('/api/v1/auth/login', payload);

    const backendUser = data.user || {};
    const name = backendUser.full_name || backendUser.email || normalizedEmail;
    const initials = name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2) || 'OP';
    const roleMap = {
      factory_admin: 'Administrator',
      admin: 'Administrator',
      administrator: 'Administrator',
      factory_manager: 'Factory Manager',
      manager: 'Factory Manager',
      safety_supervisor: 'Safety Supervisor',
      supervisor: 'Safety Supervisor',
      viewer: 'Viewer'
    };
    const role = roleMap[String(backendUser.role || '').toLowerCase()] || backendUser.role || 'Viewer';

    const session = {
      user: {
        id: backendUser.user_id,
        user_id: backendUser.user_id,
        name,
        full_name: backendUser.full_name,
        email: backendUser.email || normalizedEmail,
        phone: backendUser.phone || '',
        contact_number: backendUser.contact_number || '',
        address: backendUser.address || '',
        job_title: backendUser.job_title || '',
        bio: backendUser.bio || '',
        avatar_url: backendUser.avatar_url || null,
        role,
        role_code: backendUser.role,
        factory_id: backendUser.factory_id,
        factory: backendUser.factory_name || 'Factory',
        factory_name: backendUser.factory_name,
        initials: computeInitials(name, backendUser.email || normalizedEmail),
        isEmailVerified: true,
        memberships: [
          {
            factory_id: backendUser.factory_id,
            factory: backendUser.factory_name || 'Factory',
            role,
            status: 'Active'
          }
        ],
        notifications: {
          dashboardAlerts: true,
          emailAlerts: true,
          minSeverity: 'Medium'
        }
      },
      token: data.access_token,
      accessToken: data.access_token,
      refreshToken: data.refresh_token,
      expiresAt: Date.now() + (data.expires_in ? data.expires_in * 1000 : 15 * 60 * 1000)
    };

    const storage = keepSignedIn ? localStorage : sessionStorage;
    storage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
    localStorage.setItem('operix_token', data.access_token);
    if (data.refresh_token) {
      localStorage.setItem('operix_refresh_token', data.refresh_token);
    }
    return session;
  },

  /**
   * GET /api/v1/auth/me
   * Fetch current authenticated user from backend
   */
  async getMe() {
    if (isMockEnabled('auth')) {
      const session = this.getCurrentSession();
      return session ? session.user : null;
    }
    return apiClient.get('/api/v1/auth/me');
  },

  /**
   * PATCH /api/v1/auth/me
   * Update current authenticated user's profile fields and avatar
   */
  async updateProfile(fields = {}) {
    const payload = {};
    if (fields.full_name !== undefined) payload.full_name = String(fields.full_name || '').trim();
    if (fields.email !== undefined) payload.email = String(fields.email || '').trim().toLowerCase();
    if (fields.phone !== undefined) payload.phone = String(fields.phone || '').trim();
    if (fields.contact_number !== undefined) payload.contact_number = String(fields.contact_number || '').trim();
    if (fields.address !== undefined) payload.address = String(fields.address || '').trim();
    if (fields.job_title !== undefined) payload.job_title = String(fields.job_title || '').trim();
    if (fields.bio !== undefined) payload.bio = String(fields.bio || '').trim();
    if (fields.remove_avatar) {
      payload.remove_avatar = true;
    } else if (fields.avatar_url !== undefined) {
      payload.avatar_url = fields.avatar_url;
    }

    if (isMockEnabled('auth')) {
      const session = this.getCurrentSession();
      if (!session?.user) {
        throw new Error('No active session found.');
      }
      const users = await getMockUsers();
      const idx = users.findIndex(
        (u) =>
          u.id === session.user.id ||
          u.email.toLowerCase() === String(session.user.email || '').toLowerCase()
      );
      const nextName = payload.full_name || session.user.name;
      const nextEmail = payload.email || session.user.email;
      const nextAvatar = payload.remove_avatar
        ? null
        : payload.avatar_url !== undefined
          ? payload.avatar_url
          : session.user.avatar_url || null;

      if (idx !== -1) {
        users[idx] = {
          ...users[idx],
          name: nextName,
          email: nextEmail,
          phone: payload.phone !== undefined ? payload.phone : users[idx].phone || '',
          contact_number:
            payload.contact_number !== undefined ? payload.contact_number : users[idx].contact_number || '',
          address: payload.address !== undefined ? payload.address : users[idx].address || '',
          job_title: payload.job_title !== undefined ? payload.job_title : users[idx].job_title || '',
          bio: payload.bio !== undefined ? payload.bio : users[idx].bio || '',
          avatar_url: nextAvatar,
          initials: computeInitials(nextName, nextEmail)
        };
        saveMockUsers(users);
      }

      const patch = {
        name: nextName,
        full_name: nextName,
        email: nextEmail,
        phone: payload.phone !== undefined ? payload.phone : session.user.phone || '',
        contact_number:
          payload.contact_number !== undefined ? payload.contact_number : session.user.contact_number || '',
        address: payload.address !== undefined ? payload.address : session.user.address || '',
        job_title: payload.job_title !== undefined ? payload.job_title : session.user.job_title || '',
        bio: payload.bio !== undefined ? payload.bio : session.user.bio || '',
        avatar_url: nextAvatar,
        initials: computeInitials(nextName, nextEmail)
      };
      persistSessionUserPatch(patch);
      return patch;
    }

    const updated = await apiClient.patch('/api/v1/auth/me', payload);
    const nextName = updated?.full_name || payload.full_name;
    const nextEmail = updated?.email || payload.email;
    const normalizedPatch = {
      ...(nextName ? { name: nextName, full_name: nextName } : {}),
      ...(nextEmail ? { email: nextEmail } : {}),
      phone: updated?.phone || '',
      contact_number: updated?.contact_number || '',
      address: updated?.address || '',
      job_title: updated?.job_title || '',
      bio: updated?.bio || '',
      avatar_url: updated?.avatar_url || null,
      ...(updated?.factory_name ? { factory: updated.factory_name, factory_name: updated.factory_name } : {}),
      ...(nextName ? { initials: computeInitials(nextName, nextEmail) } : {})
    };
    persistSessionUserPatch(normalizedPatch);
    return updated;
  },

  /**
   * POST /api/v1/auth/change-password
   * Change current authenticated user's password
   */
  async changePassword({ currentPassword, newPassword }) {
    if (!currentPassword) {
      throw new Error('Please enter your current password.');
    }
    if (!newPassword || newPassword.length < 6 || newPassword.length > 72) {
      throw new Error('New password must be between 6 and 72 characters.');
    }

    if (isMockEnabled('auth')) {
      const session = this.getCurrentSession();
      if (!session?.user) throw new Error('No active session found.');
      const users = await getMockUsers();
      const user = users.find(
        (u) =>
          u.id === session.user.id ||
          u.email.toLowerCase() === String(session.user.email || '').toLowerCase()
      );
      if (!user) throw new Error('User account not found.');
      const curHash = await hashPassword(currentPassword);
      if (user.passwordHash !== curHash) {
        throw new Error('Current password is incorrect.');
      }
      if (currentPassword === newPassword) {
        throw new Error('New password must be different from your current password.');
      }
      user.passwordHash = await hashPassword(newPassword);
      saveMockUsers(users);
      return { message: 'Password updated successfully.' };
    }

    return apiClient.post('/api/v1/auth/change-password', {
      current_password: currentPassword,
      new_password: newPassword
    });
  },

  /**
   * POST /api/v1/auth/refresh
   * Rotate refresh token
   */
  async refreshSession() {
    const session = this.getCurrentSession();
    if (!session?.refreshToken) return null;
    if (isMockEnabled('auth')) return session;

    const data = await apiClient.post('/api/v1/auth/refresh', {
      refresh_token: session.refreshToken,
      ...(session.user?.factory_id ? { factory_id: session.user.factory_id } : {})
    });

    const updated = {
      ...session,
      token: data.access_token,
      accessToken: data.access_token,
      refreshToken: data.refresh_token || session.refreshToken,
      expiresAt: Date.now() + (data.expires_in ? data.expires_in * 1000 : 15 * 60 * 1000)
    };
    if (localStorage.getItem(SESSION_STORAGE_KEY)) {
      localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(updated));
    } else {
      sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(updated));
    }
    localStorage.setItem('operix_token', data.access_token);
    return updated;
  },

  /**
   * Restore existing session on page load
   */
  getCurrentSession() {
    let raw = localStorage.getItem(SESSION_STORAGE_KEY) || sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;

    try {
      const session = JSON.parse(raw);
      if (session.expiresAt && Date.now() > session.expiresAt) {
        this.logout();
        return null;
      }
      return session;
    } catch {
      this.logout();
      return null;
    }
  },

  /**
   * Log out active user (revokes refresh token on backend if present)
   */
  logout() {
    try {
      const raw = localStorage.getItem(SESSION_STORAGE_KEY) || sessionStorage.getItem(SESSION_STORAGE_KEY);
      if (raw && !isMockEnabled('auth')) {
        const session = JSON.parse(raw);
        if (session?.refreshToken) {
          apiClient.post('/api/v1/auth/logout', { refresh_token: session.refreshToken }).catch(() => {});
        }
      }
    } catch {}

    localStorage.removeItem(SESSION_STORAGE_KEY);
    sessionStorage.removeItem(SESSION_STORAGE_KEY);
    localStorage.removeItem('operix_token');
    localStorage.removeItem('operix_refresh_token');
    return true;
  },

  /**
   * Request password reset link / token
   */
  async requestPasswordReset(email) {
    const normalizedEmail = email.trim().toLowerCase();

    if (isMockEnabled('auth')) {
      const users = await getMockUsers();
      const user = users.find(u => u.email.toLowerCase() === normalizedEmail);

      // Even if user not found, for security return success message, but only generate token if user exists
      if (!user) {
        return {
          success: true,
          email: normalizedEmail,
          message: 'If an account exists with this email, reset instructions have been generated.'
        };
      }

      const token = `rst-${Date.now().toString(36)}-${Math.random().toString(36).substring(2, 8)}`;
      const tokens = getResetTokens();
      tokens[token] = {
        email: normalizedEmail,
        expiresAt: Date.now() + 60 * 60 * 1000, // 1 hour
        used: false
      };
      saveResetTokens(tokens);

      console.info(`[Operix Mock Auth] Reset password token for ${normalizedEmail}: ${token}`);

      return {
        success: true,
        email: normalizedEmail,
        testResetToken: token,
        message: 'Password reset link generated.'
      };
    }

    // Live FastAPI Backend: POST /auth/forgot-password
    return apiClient.post('/auth/forgot-password', { email: normalizedEmail });
  },

  /**
   * Validate a reset token
   */
  async validateResetToken(token) {
    if (!token) return { valid: false, message: 'Missing token' };

    if (isMockEnabled('auth')) {
      const tokens = getResetTokens();
      const entry = tokens[token];

      if (!entry) {
        return { valid: false, message: 'Invalid or unknown reset token.' };
      }
      if (entry.used) {
        return { valid: false, message: 'This reset link has already been used.' };
      }
      if (Date.now() > entry.expiresAt) {
        return { valid: false, message: 'This reset link has expired. Please request a new one.' };
      }

      return { valid: true, email: entry.email };
    }

    return apiClient.get(`/auth/validate-reset-token?token=${encodeURIComponent(token)}`);
  },

  /**
   * Set new password with valid reset token
   */
  async resetPassword({ token, newPassword }) {
    if (isMockEnabled('auth')) {
      const validation = await this.validateResetToken(token);
      if (!validation.valid) {
        throw new Error(validation.message || 'Invalid or expired reset token.');
      }

      const users = await getMockUsers();
      const user = users.find(u => u.email.toLowerCase() === validation.email.toLowerCase());

      if (!user) {
        throw new Error('User account not found.');
      }

      user.passwordHash = await hashPassword(newPassword);
      saveMockUsers(users);

      // Invalidate used token
      const tokens = getResetTokens();
      if (tokens[token]) {
        tokens[token].used = true;
        saveResetTokens(tokens);
      }

      return {
        success: true,
        message: 'Password updated successfully. You can now sign in with your new password.'
      };
    }

    // Live FastAPI Backend: POST /auth/reset-password
    return apiClient.post('/auth/reset-password', {
      token,
      new_password: newPassword
    });
  },

  /**
   * POST /api/v1/auth/accept-invite
   * Accept an invitation token, set password, and activate account
   */
  async acceptInvite({ token, password }) {
    if (isMockEnabled('auth')) {
      return {
        status: 'active',
        message: 'Account activated successfully. You can now sign in.'
      };
    }
    return apiClient.post('/api/v1/auth/accept-invite', {
      token,
      password
    });
  },

  /**
   * POST /api/v1/auth/ws-ticket
   * Request a signed, one-time WebSocket ticket
   */
  async getWsTicket(factoryId) {
    if (isMockEnabled('websockets')) {
      return {
        ticket: `mock-ws-ticket-${Date.now()}`,
        expires_at: Math.floor(Date.now() / 1000) + 30,
        expires_in_seconds: 30,
        factory_id: factoryId || 'aaaaaaaa-0001-0001-0001-000000000001'
      };
    }
    return apiClient.post('/api/v1/auth/ws-ticket', { factory_id: factoryId });
  }
};

export default authService;
