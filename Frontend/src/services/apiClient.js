/**
 * Operix Centralized API Client
 * 
 * Provides a unified HTTP client for communicating with the FastAPI backend.
 * Fully supports the official Operix API v1 specification:
 * - Standardized envelope unwrapping: extracts payload.data from { status: "success", data, meta }
 * - Uniform error handling: extracts status, error_code, message, details from { status: "error" }
 * - Automatic Authorization: Bearer <token> and X-Factory-Id header injection
 * - Dual-mode architecture: configurable base URL and transparent mock fallback
 * - Protected binary blob downloads (for PDF/Excel reports and evidence snapshots/clips)
 */

// Safe environment resolver (works in both Vite browser environment and Node/SSR)
const env = (typeof import.meta !== 'undefined' && import.meta.env)
  ? import.meta.env
  : (typeof process !== 'undefined' && process.env)
    ? process.env
    : {};

const globalUseMock = env.VITE_USE_MOCK_DATA === 'true';

// Central API Configuration
export const API_CONFIG = {
  baseURL: env.VITE_API_BASE_URL || 'http://localhost:8000',
  wsURL: env.VITE_WS_URL || 'ws://localhost:8000',
  useMock: globalUseMock,
  modules: {
    // Connected FastAPI modules: all follow VITE_USE_MOCK_DATA (live backend unless explicitly 'true')
    analytics: env.VITE_USE_MOCK_ANALYTICS !== undefined ? env.VITE_USE_MOCK_ANALYTICS === 'true' : globalUseMock,
    assistant: env.VITE_USE_MOCK_ASSISTANT !== undefined ? env.VITE_USE_MOCK_ASSISTANT === 'true' : globalUseMock,
    reports: env.VITE_USE_MOCK_REPORTS !== undefined ? env.VITE_USE_MOCK_REPORTS === 'true' : globalUseMock,
    evidence: env.VITE_USE_MOCK_EVIDENCE !== undefined ? env.VITE_USE_MOCK_EVIDENCE === 'true' : globalUseMock,
    rules: env.VITE_USE_MOCK_RULES !== undefined ? env.VITE_USE_MOCK_RULES === 'true' : globalUseMock,
    websockets: env.VITE_USE_MOCK_WEBSOCKETS !== undefined ? env.VITE_USE_MOCK_WEBSOCKETS === 'true' : globalUseMock,
    auth: env.VITE_USE_MOCK_AUTH !== undefined ? env.VITE_USE_MOCK_AUTH === 'true' : globalUseMock,
    incidents: env.VITE_USE_MOCK_INCIDENTS !== undefined ? env.VITE_USE_MOCK_INCIDENTS === 'true' : globalUseMock,
    cameras: env.VITE_USE_MOCK_CAMERAS !== undefined ? env.VITE_USE_MOCK_CAMERAS === 'true' : globalUseMock,
    sensors: env.VITE_USE_MOCK_SENSORS !== undefined ? env.VITE_USE_MOCK_SENSORS === 'true' : globalUseMock,
    users: env.VITE_USE_MOCK_USERS !== undefined ? env.VITE_USE_MOCK_USERS === 'true' : globalUseMock,
    factory: env.VITE_USE_MOCK_FACTORY !== undefined ? env.VITE_USE_MOCK_FACTORY === 'true' : globalUseMock,
  },
  timeout: 25000,
  headers: {
    'Content-Type': 'application/json',
    'Accept': 'application/json'
  }
};

/**
 * Resolves whether mock mode should be used for a specific module.
 * When VITE_USE_MOCK_DATA=false, all connected modules use live FastAPI endpoints.
 */
export function isMockEnabled(moduleName) {
  if (moduleName && API_CONFIG.modules && moduleName in API_CONFIG.modules) {
    return API_CONFIG.useMock && API_CONFIG.modules[moduleName];
  }
  return API_CONFIG.useMock;
}

/**
 * Retrieve authorization and tenant context headers
 */
function getAuthHeaders() {
  const headers = {};
  const token = localStorage.getItem('operix_token');
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  try {
    const sessionStr = localStorage.getItem('operix_auth_session') || sessionStorage.getItem('operix_auth_session');
    if (sessionStr) {
      const session = JSON.parse(sessionStr);
      if (session?.user?.factory_id) {
        headers['X-Factory-Id'] = session.user.factory_id;
      }
    }
  } catch {}

  return headers;
}

/**
 * Build clean URL handling base URL and /api/v1 prefixes cleanly
 */
export function buildUrl(endpoint) {
  if (endpoint.startsWith('http://') || endpoint.startsWith('https://')) {
    return endpoint;
  }

  const base = (API_CONFIG.baseURL || 'http://localhost:8000').replace(/\/+$/, '');
  const cleanEndpoint = endpoint.startsWith('/') ? endpoint : `/${endpoint}`;

  // If base already contains /api/v1 and endpoint starts with /api/v1, prevent duplication
  if (base.endsWith('/api/v1') && cleanEndpoint.startsWith('/api/v1')) {
    return `${base.slice(0, -7)}${cleanEndpoint}`;
  }

  // If neither base nor endpoint has /api/v1, inject /api/v1 prefix
  if (!base.endsWith('/api/v1') && !cleanEndpoint.startsWith('/api/v1')) {
    return `${base}/api/v1${cleanEndpoint}`;
  }

  return `${base}${cleanEndpoint}`;
}

/**
 * Refresh token helper (single in-flight promise to avoid concurrent refresh races)
 */
let refreshPromise = null;

async function attemptTokenRefresh() {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    try {
      const raw = localStorage.getItem('operix_auth_session') || sessionStorage.getItem('operix_auth_session');
      if (!raw) return false;
      const session = JSON.parse(raw);
      if (!session?.refreshToken) return false;

      const refreshUrl = buildUrl('/api/v1/auth/refresh');
      const res = await fetch(refreshUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify({
          refresh_token: session.refreshToken,
          ...(session?.user?.factory_id ? { factory_id: session.user.factory_id } : {})
        })
      });

      if (!res.ok) return false;
      const payload = await res.json();
      const data = payload?.status === 'success' ? payload.data : payload;
      if (!data?.access_token) return false;

      const updatedSession = {
        ...session,
        token: data.access_token,
        accessToken: data.access_token,
        refreshToken: data.refresh_token || session.refreshToken,
        expiresAt: Date.now() + (data.expires_in ? data.expires_in * 1000 : 15 * 60 * 1000)
      };

      if (localStorage.getItem('operix_auth_session')) {
        localStorage.setItem('operix_auth_session', JSON.stringify(updatedSession));
      } else {
        sessionStorage.setItem('operix_auth_session', JSON.stringify(updatedSession));
      }
      localStorage.setItem('operix_token', data.access_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

/**
 * Core HTTP Request Wrapper
 */
async function request(endpoint, options = {}) {
  const url = buildUrl(endpoint);
  const timeoutMs = options.timeout ?? API_CONFIG.timeout ?? 15000;
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const timeoutId = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;

  const config = {
    ...options,
    ...(controller && !options.signal ? { signal: controller.signal } : {}),
    headers: {
      ...API_CONFIG.headers,
      ...getAuthHeaders(),
      ...options.headers
    }
  };

  // If body is FormData, do not set application/json Content-Type (browser sets boundary)
  if (config.body instanceof FormData) {
    delete config.headers['Content-Type'];
  } else if (config.body && typeof config.body === 'object') {
    config.body = JSON.stringify(config.body);
  }

  try {
    const response = await fetch(url, config);

    // Handle 401 Unauthorized via refresh token rotation (skip for auth login/refresh itself)
    if (
      response.status === 401 &&
      !options._retried &&
      !endpoint.includes('/auth/login') &&
      !endpoint.includes('/auth/refresh')
    ) {
      const refreshed = await attemptTokenRefresh();
      if (refreshed) {
        return request(endpoint, { ...options, _retried: true });
      }
      if (typeof window !== 'undefined') {
        localStorage.removeItem('operix_token');
        localStorage.removeItem('operix_auth_session');
        sessionStorage.removeItem('operix_auth_session');
        window.dispatchEvent(new CustomEvent('operix:unauthorized'));
      }
    }

    if (response.status === 204) {
      return null;
    }

    let payload;
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
    } else {
      payload = await response.text();
    }

    // Handle HTTP errors or envelope { status: "error" }
    if (!response.ok || (payload && payload.status === 'error')) {
      const fallbackMsg =
        response.status === 403
          ? 'You do not have permission to perform this action.'
          : response.status === 404
            ? 'Requested resource was not found.'
            : response.status === 422
              ? 'Validation failed. Please check the submitted fields.'
              : response.status >= 500
                ? 'Server error while processing your request. Please try again.'
                : `HTTP Error ${response.status}`;
      const message = payload?.message || payload?.detail || fallbackMsg;
      const error = new Error(message);
      error.status = response.status;
      error.errorCode = payload?.error_code;
      error.details = payload?.details;
      error.data = payload;

      if (response.status === 403 && typeof window !== 'undefined') {
        window.dispatchEvent(new CustomEvent('operix:forbidden', { detail: { endpoint, message } }));
      }

      throw error;
    }

    // Standard Operix envelope: extract data from { status: "success", data, meta }
    if (payload && typeof payload === 'object' && payload.status === 'success' && 'data' in payload) {
      return payload.data;
    }

    return payload;
  } catch (error) {
    if (error?.name === 'AbortError') {
      const timeoutError = new Error(`Request timed out after ${Math.round(timeoutMs / 1000)}s. Please try again.`);
      timeoutError.isTimeout = true;
      timeoutError.status = 408;
      throw timeoutError;
    }
    console.warn(`[Operix API] ${config.method || 'GET'} ${url} failed:`, error.message);
    if (error instanceof TypeError || /failed to fetch|can't fetch|networkerror/i.test(error.message || '')) {
      const networkError = new Error(
        `Cannot reach Operix Backend at ${API_CONFIG.baseURL}. Please ensure the FastAPI server is running and CORS allows this origin.`
      );
      networkError.isNetworkError = true;
      networkError.cause = error;
      throw networkError;
    }
    throw error;
  } finally {
    if (timeoutId) clearTimeout(timeoutId);
  }
}

export const apiClient = {
  get: (endpoint, options) => request(endpoint, { ...options, method: 'GET' }),
  post: (endpoint, body, options) => request(endpoint, { ...options, method: 'POST', body }),
  put: (endpoint, body, options) => request(endpoint, { ...options, method: 'PUT', body }),
  patch: (endpoint, body, options) => request(endpoint, { ...options, method: 'PATCH', body }),
  delete: (endpoint, options) => request(endpoint, { ...options, method: 'DELETE' }),

  /**
   * Protected binary file download with Authorization token, timeout, and 401 refresh retry
   */
  downloadBlob: async (endpoint, filename, _retried = false) => {
    const url = buildUrl(endpoint);
    const timeoutMs = API_CONFIG.timeout ?? 15000;
    const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timeoutId = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
    try {
      const authHeaders = getAuthHeaders();
      const res = await fetch(url, {
        headers: authHeaders,
        ...(controller ? { signal: controller.signal } : {})
      });

      if (res.status === 401 && !_retried) {
        const refreshed = await attemptTokenRefresh();
        if (refreshed) {
          return apiClient.downloadBlob(endpoint, filename, true);
        }
        if (typeof window !== 'undefined') {
          localStorage.removeItem('operix_token');
          localStorage.removeItem('operix_auth_session');
          sessionStorage.removeItem('operix_auth_session');
          window.dispatchEvent(new CustomEvent('operix:unauthorized'));
        }
      }

      if (!res.ok) {
        let errDetail = `HTTP ${res.status}`;
        try {
          const errJson = await res.json();
          errDetail = errJson.message || errJson.detail || errDetail;
        } catch {}
        throw new Error(`Download failed: ${errDetail}`);
      }

      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = blobUrl;
      if (filename) a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
      return true;
    } finally {
      if (timeoutId) clearTimeout(timeoutId);
    }
  },

  buildUrl,
  config: API_CONFIG
};

export default apiClient;
