/**
 * Stage 5B Frontend Verification Suite
 * Validates:
 * 1. ErrorBoundary integration in main.jsx
 * 2. WebSocket async connect race condition guard, stale onclose ignore, and disconnect cancellation
 * 3. realtimeMerge preserves camera_id on both safety events and alerts
 * 4. ruleService propagates clear_scope on updates while omitting it on creates
 * 5. incidentService maps resolved_at and reviewed_at timestamps
 * 6. Static checks for masked RTSP credential preservation, Viewer role guard, dynamic timezone option,
 *    Reports generated_at fallback, and status-pill classes on Events & Alerts pages.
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
  console.log('--- STARTING STAGE 5B FRONTEND REMEDIATION SUITE ---');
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

  // 1. realtimeMerge camera_id normalization & preservation
  const { normalizeWsSafetyEvent, mergeRealtimeEvent, mergeRealtimeAlert } = await import(
    '../../utils/realtimeMerge.js'
  );
  const wsEv = normalizeWsSafetyEvent({
    type: 'safety_event',
    factory_id: 'f-1',
    sent_at: '2026-12-20T00:00:00Z',
    data: {
      event_id: 'ev-1',
      event_type: 'ppe_violation',
      confidence: 0.92,
      details: { camera_id: 'cam-99' },
    },
  });
  assert(wsEv?.camera_id === 'cam-99', 'normalizeWsSafetyEvent falls back to details.camera_id as string');

  const mergedEvents = mergeRealtimeEvent([], {
    type: 'safety_event',
    factory_id: 'f-1',
    data: { event_id: 'ev-1', camera_id: 42, event_type: 'fall' },
  });
  assert(mergedEvents[0]?.camera_id === '42', 'mergeRealtimeEvent stringifies numeric camera_id');

  const mergedAlerts = mergeRealtimeAlert([], {
    type: 'alert_created',
    factory_id: 'f-1',
    sent_at: '2026-12-20T00:00:00Z',
    data: { alert_id: 'al-1', incident_id: 'inc-1', camera_id: 'cam-5', severity: 'high', message: 'PPE alert' },
  });
  assert(mergedAlerts[0]?.camera_id === 'cam-5', 'mergeRealtimeAlert preserves camera_id');

  // 2. ruleService clear_scope propagation vs create stripping
  const { normalizeRulePayload, ruleService } = await import('../ruleService.js');
  const cleared = normalizeRulePayload({ name: 'Plant Rule', clear_scope: true });
  assert(cleared.clear_scope === true, 'normalizeRulePayload preserves clear_scope when no scope id is given');

  const withSensor = normalizeRulePayload({ name: 'Sensor Rule', sensor_id: 'sen-1', clear_scope: true });
  assert(withSensor.sensor_id === 'sen-1' && !('clear_scope' in withSensor), 'normalizeRulePayload prioritizes sensor_id over clear_scope');

  const sentBodies = [];
  global.fetch = async (url, options = {}) => {
    sentBodies.push({ url, method: options.method, body: options.body ? JSON.parse(options.body) : null });
    return {
      ok: true,
      status: 200,
      headers: { get: () => 'application/json' },
      json: async () => ({ status: 'success', data: { id: 'rule-1' } }),
    };
  };
  localStorage.setItem('operix_token', 'tok-1');
  await ruleService.createRule({ name: 'New Rule', event_type: 'fall', severity: 'high', clear_scope: true });
  assert(!('clear_scope' in sentBodies[0].body), 'ruleService.createRule omits clear_scope on POST /rules');

  // 3. incidentService resolved_at + reviewed_at mapping
  const { mapBackendIncident } = await import('../incidentService.js');
  const mappedInc = mapBackendIncident({
    id: 'inc-10',
    incident_type: 'fall',
    severity: 'critical',
    state: 'resolved',
    opened_at: '2026-12-20T10:00:00Z',
    reviewed_at: '2026-12-20T10:01:00Z',
    resolved_at: '2026-12-20T10:02:00Z',
  });
  assert(mappedInc.resolved_at === '2026-12-20T10:02:00Z', 'mapBackendIncident preserves resolved_at');
  assert(mappedInc.reviewed_at === '2026-12-20T10:01:00Z', 'mapBackendIncident preserves reviewed_at');

  // 4. WebSocket StrictMode async race cancellation & stale socket close guard
  const createdSockets = [];
  class FakeWebSocket {
    constructor(url) {
      this.url = url;
      this.readyState = 0; // CONNECTING
      this.closed = false;
      createdSockets.push(this);
    }
    send() {}
    close() {
      this.closed = true;
      this.readyState = 3; // CLOSED
    }
  }
  FakeWebSocket.OPEN = 1;
  FakeWebSocket.CONNECTING = 0;
  global.WebSocket = FakeWebSocket;

  localStorage.setItem(
    'operix_auth_session',
    JSON.stringify({ token: 'jwt-1', user: { user_id: 'u-1', factory_id: 'f-1' } })
  );

  let resolveTicket;
  global.fetch = async (url) => {
    if (url.includes('/ws-ticket')) {
      return await new Promise((resolve) => {
        resolveTicket = () =>
          resolve({
            ok: true,
            status: 200,
            headers: { get: () => 'application/json' },
            json: async () => ({ status: 'success', data: { ticket: 'ticket-abc' } }),
          });
      });
    }
    throw new Error(`Unexpected fetch URL: ${url}`);
  };

  const { websocketService } = await import('../websocketService.js');
  const connectPromise = websocketService.connect();
  websocketService.disconnect(); // simulate React StrictMode unmount during ticket fetch
  if (resolveTicket) resolveTicket();
  await connectPromise;
  assert(createdSockets.length === 0, 'websocketService.connect aborts socket creation after disconnect during ticket fetch');

  // Stale socket onclose guard test
  global.fetch = async () => ({
    ok: true,
    status: 200,
    headers: { get: () => 'application/json' },
    json: async () => ({ status: 'success', data: { ticket: 'ticket-live' } }),
  });
  await websocketService.connect();
  assert(createdSockets.length === 1, 'websocketService opens WebSocket when active');
  const activeSocket = websocketService.ws;
  const fakeStale = { close() {} };
  websocketService.ws = activeSocket;
  // Calling old reference close if any won't affect current active socket
  const firstOnClose = activeSocket.onclose;
  websocketService.ws = fakeStale;
  firstOnClose({ code: 1006 });
  assert(websocketService.ws === fakeStale, 'Stale socket onclose does not clear newer active websocket');
  websocketService.ws = activeSocket;
  websocketService.disconnect();

  // 5. UI component structural checks
  const mainSrc = fs.readFileSync('src/main.jsx', 'utf-8');
  assert(mainSrc.includes('<ErrorBoundary>'), 'main.jsx wraps app in ErrorBoundary');
  assert(fs.existsSync('src/components/common/ErrorBoundary.jsx'), 'ErrorBoundary component exists');

  const editCamSrc = fs.readFileSync('src/pages/settings/EditCameraPage.jsx', 'utf-8');
  assert(editCamSrc.includes('hasMaskedCreds'), 'EditCameraPage guards masked RTSP credentials');
  assert(editCamSrc.includes('getCameraById'), 'EditCameraPage fetches missing camera directly on deep link/reload');

  const editSenSrc = fs.readFileSync('src/pages/settings/EditSensorPage.jsx', 'utf-8');
  assert(editSenSrc.includes('getSensorById'), 'EditSensorPage fetches missing sensor directly on deep link/reload');

  const editRuleSrc = fs.readFileSync('src/pages/rules/EditRulePage.jsx', 'utf-8');
  assert(editRuleSrc.includes('getRuleById') && editRuleSrc.includes('clear_scope'), 'EditRulePage handles direct lookup and clear_scope');

  const profileSrc = fs.readFileSync('src/pages/profile/ProfilePage.jsx', 'utf-8');
  assert(profileSrc.includes('if (isViewer)'), 'ProfilePage skips getRoles() call for Viewer role');

  const factorySetSrc = fs.readFileSync('src/pages/settings/FactorySettingsPage.jsx', 'utf-8');
  assert(factorySetSrc.includes('timezoneOptions'), 'FactorySettingsPage preserves dynamic backend timezone option');

  const reportsSrc = fs.readFileSync('src/pages/reports/ReportsPage.jsx', 'utf-8');
  assert(reportsSrc.includes('rep.generated_at'), 'ReportsPage reads generated_at fallback timestamp');

  const incidentsSrc = fs.readFileSync('src/pages/incidents/IncidentsPage.jsx', 'utf-8');
  assert(incidentsSrc.includes("searchParams.get('incident')"), 'IncidentsPage supports ?incident= deep-linking');

  const eventsSrc = fs.readFileSync('src/pages/events/EventsPage.jsx', 'utf-8');
  assert(!eventsSrc.includes('badge badge-neutral') && eventsSrc.includes('status-pill'), 'EventsPage uses status-pill CSS classes');

  const alertsSrc = fs.readFileSync('src/pages/alerts/AlertsPage.jsx', 'utf-8');
  assert(!alertsSrc.includes('badge badge-neutral') && alertsSrc.includes('status-pill'), 'AlertsPage uses status-pill CSS classes');

  console.log(`\nSUMMARY: ${passed} passed, ${failed} failed.`);
  if (failed > 0) process.exit(1);
}

runTests().catch((err) => {
  console.error('Fatal Stage 5B test runner error:', err);
  process.exit(1);
});
