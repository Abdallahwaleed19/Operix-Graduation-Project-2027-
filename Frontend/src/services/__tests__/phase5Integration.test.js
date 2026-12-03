/**
 * Phase 5 Integration Verification Test Suite
 * Validates all S-1 through S-4 + Phase 4 Rules service contracts against OpenAPI
 * with API_CONFIG.useMock = false (live FastAPI mode) and mocked fetch.
 */
import { API_CONFIG, isMockEnabled } from '../apiClient.js';
import { authService } from '../authService.js';
import { incidentService } from '../incidentService.js';
import { cameraService } from '../cameraService.js';
import { sensorService } from '../sensorService.js';
import { userService } from '../userService.js';
import { factoryService } from '../factoryService.js';
import { ruleService } from '../ruleService.js';

// Mock browser storage
const store = new Map();
global.localStorage = {
  getItem: (k) => store.get(k) || null,
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
  clear: () => store.clear()
};
global.sessionStorage = { ...global.localStorage };

// Track fetch calls
const calls = [];
global.fetch = async (url, options = {}) => {
  const method = options.method || 'GET';
  const body = options.body ? JSON.parse(options.body) : null;
  calls.push({ url, method, body, headers: options.headers });

  // Return appropriate envelope per route
  if (url.includes('/auth/login')) {
    return {
      ok: true,
      status: 200,
      headers: { get: () => 'application/json' },
      json: async () => ({
        status: 'success',
        data: {
          access_token: 'jwt-access-123',
          refresh_token: 'jwt-refresh-456',
          expires_in: 900,
          user: {
            user_id: 'u-1',
            email: 'mona@plant1.example',
            full_name: 'Mona Ali',
            role: 'factory_admin',
            factory_id: 'f-1',
            factory_name: 'Plant 1'
          }
        }
      })
    };
  }
  if (url.includes('/auth/me')) {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({ status: 'success', data: { user_id: 'u-1', factory_id: 'f-1', role: 'factory_admin' } })
    };
  }
  if (url.includes('/incidents') && method === 'GET') {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({
        status: 'success',
        data: { items: [{ id: 'inc-1', incident_type: 'ppe_violation', severity: 'high', state: 'detected', opened_at: new Date().toISOString() }], total: 1 }
      })
    };
  }
  if (url.includes('/incidents')) {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({ status: 'success', data: { id: 'inc-1', incident_type: 'ppe_violation', severity: 'high', state: 'resolved', opened_at: new Date().toISOString() } })
    };
  }
  if (url.includes('/devices/cameras')) {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({
        status: 'success',
        data: url.endsWith('/cameras') && method === 'GET'
          ? { items: [{ id: 'cam-1', name: 'Gate Cam', camera_type: 'cctv', stream_url_ref: 'rtsp://***:***@cam', status: 'available', is_active: true }], total: 1 }
          : { id: 'cam-1', name: 'Gate Cam', camera_type: 'cctv', stream_url_ref: 'rtsp://cam', status: 'available', is_active: true }
      })
    };
  }
  if (url.includes('/devices/sensors') && url.includes('/readings')) {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({ status: 'success', data: { items: [{ sensor_id: 'sen-1', value: 42.5, recorded_at: new Date().toISOString() }], total: 1 } })
    };
  }
  if (url.includes('/devices/sensors')) {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({
        status: 'success',
        data: url.endsWith('/sensors') && method === 'GET'
          ? { items: [{ id: 'sen-1', name: 'Temp 1', sensor_type: 'temperature', unit: 'C', status: 'available', is_active: true }], total: 1 }
          : { id: 'sen-1', name: 'Temp 1', sensor_type: 'temperature', unit: 'C', status: 'available', is_active: true }
      })
    };
  }
  if (url.includes('/users')) {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({
        status: 'success',
        data: url.endsWith('/users') && method === 'GET'
          ? { items: [{ user_id: 'u-1', email: 'mona@plant1.example', full_name: 'Mona', role_code: 'factory_admin', role_name: 'Administrator', membership_active: true, status: 'active' }], total: 1 }
          : { user_id: 'u-1', email: 'mona@plant1.example', full_name: 'Mona', role_code: 'factory_admin', role_name: 'Administrator', membership_active: true, status: 'active' }
      })
    };
  }
  if (url.includes('/roles/permissions')) {
    return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => ({ status: 'success', data: [{ id: 'p-1', code: 'incident.view', description: 'View' }] }) };
  }
  if (url.includes('/roles/memberships')) {
    return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => ({ status: 'success', data: { user_id: 'u-1', role_code: 'factory_manager', role_name: 'Factory Manager', membership_active: true } }) };
  }
  if (url.includes('/roles')) {
    return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => ({ status: 'success', data: { items: [{ id: 'r-1', code: 'factory_admin', name: 'Admin', permissions: [{ code: 'incident.view' }] }], total: 1 } }) };
  }
  if (url.includes('/factories/current')) {
    return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => ({ status: 'success', data: { id: 'f-1', name: 'Plant 1', slug: 'plant-1', status: 'active', timezone: 'Africa/Cairo', evidence_retention_days: 90 } }) };
  }
  if (url.includes('/rules')) {
    return {
      ok: true, status: 200, headers: { get: () => 'application/json' },
      json: async () => ({
        status: 'success',
        data: url.endsWith('/rules') && method === 'GET'
          ? { items: [{ id: 'rule-1', name: 'Helmet Rule', event_type: 'ppe_violation', severity: 'high', is_enabled: true }], total: 1 }
          : { id: 'rule-1', is_enabled: false }
      })
    };
  }

  return { ok: true, status: 200, headers: { get: () => 'application/json' }, json: async () => ({ status: 'success', data: {} }) };
};

async function run() {
  console.log('--- STARTING PHASE 5 LIVE CONTRACT INTEGRATION SUITE ---');
  let passed = 0;
  let failed = 0;
  const assert = (cond, name) => {
    if (cond) { console.log(`[PASS] ${name}`); passed++; }
    else { console.error(`[FAIL] ${name}`); failed++; }
  };

  // Switch all modules to live mode
  API_CONFIG.useMock = false;
  Object.keys(API_CONFIG.modules).forEach(k => { API_CONFIG.modules[k] = false; });

  assert(isMockEnabled('auth') === false, 'S-1 auth mock disabled');
  assert(isMockEnabled('incidents') === false, 'S-2 incidents mock disabled');
  assert(isMockEnabled('cameras') === false, 'S-3 cameras mock disabled');
  assert(isMockEnabled('sensors') === false, 'S-3 sensors mock disabled');
  assert(isMockEnabled('users') === false, 'S-4 users mock disabled');
  assert(isMockEnabled('factory') === false, 'S-4 factory mock disabled');

  // S-1 Auth
  const session = await authService.login({ email: 'mona@plant1.example', password: 'secret' });
  assert(calls.at(-1).url.endsWith('/api/v1/auth/login') && calls.at(-1).method === 'POST', 'S-1 login calls POST /api/v1/auth/login');
  assert(session.token === 'jwt-access-123' && session.user.role === 'Administrator', 'S-1 login normalizes JWT and role');
  const me = await authService.getMe();
  assert(calls.at(-1).url.endsWith('/api/v1/auth/me') && me.user_id === 'u-1', 'S-1 getMe calls GET /api/v1/auth/me');

  // S-2 Incidents
  const incs = await incidentService.getIncidents();
  assert(calls.at(-1).url.endsWith('/api/v1/incidents') && incs.length === 1, 'S-2 getIncidents maps backend items');
  await incidentService.acknowledgeIncident('inc-1');
  assert(calls.at(-1).url.endsWith('/api/v1/incidents/inc-1/acknowledge') && calls.at(-1).method === 'PATCH', 'S-2 acknowledge uses PATCH');
  await incidentService.resolveIncident('inc-1', 'Fixed');
  assert(calls.at(-1).url.endsWith('/api/v1/incidents/inc-1/resolve') && calls.at(-1).method === 'PATCH', 'S-2 resolve uses PATCH');

  // S-3 Cameras & Sensors
  const cams = await cameraService.getCameras();
  assert(calls.at(-1).url.endsWith('/api/v1/devices/cameras') && cams[0].id === 'cam-1', 'S-3 getCameras calls /api/v1/devices/cameras');
  await cameraService.toggleCamera('cam-1');
  assert(calls.at(-1).url.endsWith('/api/v1/devices/cameras/cam-1/toggle') && calls.at(-1).method === 'POST', 'S-3 toggleCamera uses POST');
  const sens = await sensorService.getSensors();
  assert(calls.at(-1).url.endsWith('/api/v1/devices/sensors') && sens[0].id === 'sen-1', 'S-3 getSensors calls /api/v1/devices/sensors');
  const readings = await sensorService.getSensorReadings('sen-1');
  assert(calls.at(-1).url.includes('/api/v1/devices/sensors/sen-1/readings') && readings[0].value === 42.5, 'S-3 getSensorReadings calls /readings');

  // S-4 Users, Roles & Factory
  const usrs = await userService.getUsers();
  assert(calls.at(-1).url.endsWith('/api/v1/users') && usrs[0].access === 'Active', 'S-4 getUsers maps membership_active');
  await userService.updateUserRole('u-1', 'Factory Manager');
  assert(calls.at(-1).url.endsWith('/api/v1/roles/memberships/u-1') && calls.at(-1).body.role_code === 'factory_manager', 'S-4 updateUserRole uses PATCH /roles/memberships/{id}');
  const matrix = await userService.getRoleMatrix();
  assert(matrix[0].code === 'incident.view' && matrix[0].admin === true, 'S-4 getRoleMatrix builds matrix from /roles and /roles/permissions');
  const fac = await factoryService.getFactorySettings();
  assert(calls.at(-1).url.endsWith('/api/v1/factories/current') && fac.evidenceRetentionDays === 90, 'S-4 getFactorySettings calls /factories/current');

  // Phase 4 Rules
  const rules = await ruleService.getRules();
  assert(calls.at(-1).url.endsWith('/api/v1/rules') && rules[0].enabled === true, 'Phase 4 getRules maps SafetyRule');
  await ruleService.toggleRule('rule-1', true);
  assert(calls.at(-1).url.endsWith('/api/v1/rules/rule-1/status') && calls.at(-1).method === 'PATCH' && calls.at(-1).body.is_enabled === false, 'Phase 4 toggleRule uses PATCH /status');

  console.log(`\n========================================\nTOTAL TESTS: ${passed + failed} | PASSED: ${passed} | FAILED: ${failed}\n========================================`);
  process.exit(failed > 0 ? 1 : 0);
}

run();
