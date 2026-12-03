/**
 * Verification Suite for Operix Frontend Audit & UI/UX Upgrade
 * Verifies:
 * 1. Header has no Administrator role-switcher button
 * 2. Heatmap UI is removed from Sidebar, Dashboard, Analytics, and CSS
 * 3. Role-based permissions & Viewer read-only AI Assistant access
 * 4. analyticsService.getOverviewMetrics maps nested WorkforceSummary correctly
 * 5. Favicon & Operix branding metadata exist
 * 6. Reduced-motion & RTL CSS support exist
 */
import fs from 'fs';

process.env.VITE_USE_MOCK_DATA = 'false';

const store = new Map();
global.localStorage = {
  getItem: (k) => store.get(k) || null,
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: (k) => store.delete(k),
  clear: () => store.clear()
};
global.sessionStorage = { ...global.localStorage };

async function runTests() {
  console.log('--- STARTING UI AUDIT & UPGRADE VERIFICATION SUITE ---');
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

  // 1. Header & Navigation Checks
  const navbarSrc = fs.readFileSync('src/components/common/Navbar.jsx', 'utf-8');
  assert(!navbarSrc.includes('RoleSwitcherModal'), 'Navbar does not import or render RoleSwitcherModal');
  assert(!navbarSrc.includes('Administrator'), 'Navbar does not display Administrator button');
  assert(navbarSrc.includes("onClick={() => navigate('/profile')}"), 'Navbar avatar still navigates to /profile');
  assert(navbarSrc.includes('mobile-menu-btn'), 'Navbar includes mobile navigation drawer trigger');

  // 2. Heatmap UI Removal Checks
  const sidebarSrc = fs.readFileSync('src/components/common/Sidebar.jsx', 'utf-8');
  const dashboardSrc = fs.readFileSync('src/pages/dashboard/FactoryOverviewPage.jsx', 'utf-8');
  const analyticsSrc = fs.readFileSync('src/pages/analytics/WorkforceAnalyticsPage.jsx', 'utf-8');
  const pagesCss = fs.readFileSync('src/styles/pages.css', 'utf-8');

  assert(!/heatmap/i.test(sidebarSrc), 'Sidebar contains no Heatmap item');
  assert(!/heatmap/i.test(dashboardSrc), 'Dashboard contains no Heatmap widget');
  assert(!/heatmap/i.test(analyticsSrc), 'Workforce Analytics contains no Heatmap widget');
  assert(!pagesCss.includes('floor-heatmap-container'), 'CSS removes deprecated heatmap floor styles');

  // 3. Role-based Route & AI Assistant Checks
  const appLayoutSrc = fs.readFileSync('src/components/layout/AppLayout.jsx', 'utf-8');
  assert(!appLayoutSrc.includes("startsWith('/assistant')"), 'AppLayout allows Viewer read-only access to /assistant');
  assert(appLayoutSrc.includes("startsWith('/settings')"), 'AppLayout restricts Viewer from /settings');
  assert(appLayoutSrc.includes("startsWith('/rules')"), 'AppLayout restricts Viewer from /rules');

  const assistantSrc = fs.readFileSync('src/pages/assistant/AIAssistantPage.jsx', 'utf-8');
  assert(assistantSrc.includes('listConversations'), 'AI Assistant integrates persistent conversation history');
  assert(assistantSrc.includes('handleNewChat'), 'AI Assistant supports New Chat');
  assert(assistantSrc.includes("hasPermission('assistant.action')"), 'AI Assistant enforces role permissions on remediation actions');

  // 4. Branding & Favicon Checks
  const indexHtml = fs.readFileSync('index.html', 'utf-8');
  assert(indexHtml.includes('/favicon.svg'), 'index.html references Operix /favicon.svg');
  assert(!indexHtml.includes('/vite.svg'), 'index.html no longer references /vite.svg');
  assert(fs.existsSync('public/favicon.svg'), 'public/favicon.svg asset exists');

  // 5. Accessibility & RTL Checks
  const globalCss = fs.readFileSync('src/styles/global.css', 'utf-8');
  const componentsCss = fs.readFileSync('src/styles/components.css', 'utf-8');
  assert(globalCss.includes('prefers-reduced-motion'), 'global.css respects prefers-reduced-motion');
  assert(globalCss.includes(':focus-visible'), 'global.css defines keyboard focus-visible indicators');
  assert(componentsCss.includes("[dir='rtl']"), 'components.css supports RTL layout');

  // 6. Live Analytics Summary Mapping Check
  global.fetch = async (url) => {
    if (url.includes('/analytics/summary')) {
      return {
        ok: true,
        status: 200,
        headers: { get: () => 'application/json' },
        json: async () => ({
          status: 'success',
          data: {
            overview: { total_users: 10, active_workers: 8 },
            incidents: { total_incidents: 6, resolved_incidents: 4, open_incidents: 2, avg_time_to_resolve_hrs: 0.5 },
            camera_coverage: { total_cameras: 5, active_cameras: 4, overall_coverage_pct: 96.4 }
          }
        })
      };
    }
    throw new Error(`Unexpected URL ${url}`);
  };
  const { analyticsService } = await import('../analyticsService.js');
  const mapped = await analyticsService.getOverviewMetrics();
  assert(mapped.activeIncidents === 2, 'getOverviewMetrics maps nested summary.incidents.open_incidents');
  assert(mapped.workersOnFloor === 8 && mapped.workersScheduled === 10, 'getOverviewMetrics maps nested summary.overview workers');
  assert(mapped.ppeCompliance === '96.4%', 'getOverviewMetrics maps nested summary.camera_coverage.overall_coverage_pct');
  assert(mapped.avgResponse === '30m', 'getOverviewMetrics formats avg_time_to_resolve_hrs cleanly');

  console.log(`\n========================================`);
  console.log(`TOTAL TESTS: ${passed + failed} | PASSED: ${passed} | FAILED: ${failed}`);
  console.log(`========================================`);
  if (failed > 0) process.exit(1);
}

runTests();
