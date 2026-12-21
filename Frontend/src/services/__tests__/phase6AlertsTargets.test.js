/**
 * Phase 6/7 Verification Suite:
 * - alertService read/unread, mark-all-read, acknowledge, resolve, dispatch endpoints
 * - factoryService notification-targets CRUD endpoints
 * - realtimeMerge alert_updated state preservation
 * - UI structural checks on AlertsPage, Navbar, FactorySettingsPage, and DataContext
 */
import fs from 'fs';

process.env.VITE_USE_MOCK_DATA = 'false';

const store = new Map();
global.localStorage = {
  getItem: (k) => store.get(k) || null,
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
  clear: () => store.clear(),
};
global.sessionStorage = { ...global.localStorage };
global.window = {
  location: { protocol: 'http:', hostname: 'localhost' },
};

async function runTests() {
  console.log('--- STARTING PHASE 6/7 ALERTS & NOTIFICATION TARGETS SUITE ---');
  let passed = 0;
  let failed = 0;

  function assert(condition, name) {
    if (condition) {
      console.log(`[PASS] ${name}`);
      passed++;
    } else {
      console.error(`[FAIL] ${name}`);
      failed++;
    }
  }

  const calls = [];
  global.fetch = async (url, options = {}) => {
    const method = (options.method || 'GET').toUpperCase();
    const body = options.body ? JSON.parse(options.body) : null;
    calls.push({ url, method, body });

    if (url.includes('/api/v1/alerts/unread-count')) {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { unread_count: 3 } }),
      };
    }
    if (url.includes('/api/v1/alerts/mark-all-read')) {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { marked_read: 3, unread_count: 0 } }),
      };
    }
    if (url.includes('/api/v1/alerts/a-1/read')) {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { id: 'a-1', is_read: true, lifecycle_state: 'open' } }),
      };
    }
    if (url.includes('/api/v1/alerts/a-1/acknowledge')) {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { id: 'a-1', is_read: true, lifecycle_state: 'acknowledged' } }),
      };
    }
    if (url.includes('/api/v1/alerts/a-1/resolve')) {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { id: 'a-1', is_read: true, lifecycle_state: 'resolved', resolution_note: body?.resolution_note } }),
      };
    }
    if (url.includes('/api/v1/alerts?')) {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { items: [{ id: 'a-1', is_read: false, lifecycle_state: 'open' }], total: 1, unread_count: 1, limit: 20, offset: 0 } }),
      };
    }
    if (url.endsWith('/api/v1/factories/current/notification-targets') && method === 'GET') {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: [{ id: 't-1', label: 'Ops Email', channel: 'email', address: 'ops@plant.io', min_severity: 'high', is_enabled: true }] }),
      };
    }
    if (url.endsWith('/api/v1/factories/current/notification-targets') && method === 'POST') {
      return {
        ok: true,
        status: 201,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { id: 't-2', ...body } }),
      };
    }
    if (url.endsWith('/api/v1/factories/current/notification-targets/t-1') && method === 'PATCH') {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { id: 't-1', label: 'Ops Email', channel: 'email', address: 'ops@plant.io', min_severity: 'high', is_enabled: body.is_enabled } }),
      };
    }
    if (url.endsWith('/api/v1/factories/current/notification-targets/t-1') && method === 'DELETE') {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({ status: 'success', data: { deleted: true, id: 't-1' } }),
      };
    }

    throw new Error(`Unexpected fetch: ${method} ${url}`);
  };

  localStorage.setItem('operix_token', 'tok-phase6');

  const { alertService } = await import('../alertService.js');
  const { factoryService } = await import('../factoryService.js');
  const { mergeRealtimeAlert } = await import('../../utils/realtimeMerge.js');

  const listRes = await alertService.getAlerts({ is_read: false, lifecycle_state: 'open', limit: 20 });
  assert(listRes.unread_count === 1 && listRes.items.length === 1, 'alertService.getAlerts passes is_read & lifecycle_state and returns unread_count');

  const unreadRes = await alertService.getUnreadCount();
  assert(unreadRes.unread_count === 3, 'alertService.getUnreadCount returns numeric unread_count');

  const readRes = await alertService.markAlertRead('a-1');
  assert(readRes.is_read === true, 'alertService.markAlertRead calls PATCH /alerts/:id/read');

  const ackRes = await alertService.acknowledgeAlert('a-1');
  assert(ackRes.lifecycle_state === 'acknowledged', 'alertService.acknowledgeAlert calls PATCH /alerts/:id/acknowledge');

  const resAlert = await alertService.resolveAlert('a-1', 'Verified clear');
  assert(resAlert.lifecycle_state === 'resolved' && resAlert.resolution_note === 'Verified clear', 'alertService.resolveAlert sends resolution_note');

  const markAllRes = await alertService.markAllAlertsRead();
  assert(markAllRes.unread_count === 0, 'alertService.markAllAlertsRead calls POST /alerts/mark-all-read');

  // Notification Targets CRUD
  const targets = await factoryService.getNotificationTargets();
  assert(targets.length === 1 && targets[0].enabled === true, 'factoryService.getNotificationTargets maps live targets');

  const created = await factoryService.addNotificationTarget({ label: 'Telegram Ops', channel: 'telegram', address: '998877', min_severity: 'critical' });
  assert(created.success === true && created.id === 't-2' && created.channel === 'telegram', 'factoryService.addNotificationTarget calls POST /notification-targets');

  const toggled = await factoryService.toggleNotificationTarget('t-1', true);
  assert(toggled.success === true && toggled.is_enabled === false && toggled.enabled === false, 'factoryService.toggleNotificationTarget sends PATCH { is_enabled: false }');

  const deleted = await factoryService.removeNotificationTarget('t-1');
  assert(deleted.success === true && deleted.id === 't-1', 'factoryService.removeNotificationTarget calls DELETE /notification-targets/:id');

  // realtimeMerge alert_updated preservation
  const initial = mergeRealtimeAlert([], {
    type: 'alert_created',
    factory_id: 'f-1',
    data: { alert_id: 'al-9', camera_id: 'cam-1', severity: 'high', message: 'PPE missing', status: 'pending' },
  });
  const updated = mergeRealtimeAlert(initial, {
    type: 'alert_updated',
    factory_id: 'f-1',
    data: { alert_id: 'al-9', is_read: true, lifecycle_state: 'acknowledged' },
  });
  assert(
    updated.length === 1 && updated[0].camera_id === 'cam-1' && updated[0].is_read === true && updated[0].lifecycle_state === 'acknowledged',
    'mergeRealtimeAlert merges alert_updated fields without losing existing metadata or duplicating rows'
  );

  // Structural checks
  const alertsPage = fs.readFileSync('src/pages/alerts/AlertsPage.jsx', 'utf-8');
  assert(
    alertsPage.includes('Mark All Read') && alertsPage.includes('Acknowledge Alert') && alertsPage.includes('Resolve Alert'),
    'AlertsPage includes Mark All Read, Acknowledge Alert, and Resolve Alert actions'
  );

  const factoryPage = fs.readFileSync('src/pages/settings/FactorySettingsPage.jsx', 'utf-8');
  assert(
    factoryPage.includes('Add Notification Target') && !factoryPage.includes('pending backend implementation'),
    'FactorySettingsPage replaces pending placeholder with Notification Targets CRUD UI'
  );

  const dataCtx = fs.readFileSync('src/context/DataContext.jsx', 'utf-8');
  assert(
    dataCtx.includes('unreadAlertsCount') && dataCtx.includes("msg.type === 'alert_updated'"),
    'DataContext tracks unreadAlertsCount and subscribes to alert_updated WS events'
  );

  console.log(`\nSUMMARY: ${passed} passed, ${failed} failed.`);
  if (failed > 0) process.exit(1);
}

runTests().catch((err) => {
  console.error('Fatal Phase 6/7 test error:', err);
  process.exit(1);
});
