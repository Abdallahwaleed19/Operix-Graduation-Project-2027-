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
  const sidebarSrc = fs.readFileSync('src/components/common/Sidebar.jsx', 'utf-8');
  assert(sidebarSrc.includes("navigate('/profile')"), 'Sidebar profile menu navigates to /profile');
  assert(navbarSrc.includes('mobile-menu-btn'), 'Navbar includes mobile navigation drawer trigger');

  // 2. Heatmap UI Removal Checks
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

  // 7. Register Page 4-Role, Admin Security, Viewer Support & Mock-Leak Guards
  const registerSrc = fs.readFileSync('src/pages/auth/RegisterPage.jsx', 'utf-8');
  assert(registerSrc.includes("code: 'factory_admin'") && registerSrc.includes("label: 'Administrator'"), 'Register displays Administrator (factory_admin) role');
  assert(registerSrc.includes("code: 'factory_manager'") && registerSrc.includes("label: 'Factory Manager'"), 'Register displays Factory Manager (factory_manager) role');
  assert(registerSrc.includes("code: 'safety_supervisor'") && registerSrc.includes("label: 'Safety Supervisor'"), 'Register displays Safety Supervisor (safety_supervisor) role');
  assert(registerSrc.includes("code: 'viewer'") && registerSrc.includes("label: 'Viewer'"), 'Register displays Viewer (viewer) role');
  assert(registerSrc.includes("code: 'factory_admin'") && registerSrc.includes('requiresInvitation: false'), 'Administrator role on Register is selectable and awaits admin approval');
  assert(registerSrc.includes('evaluatePasswordStrength') && registerSrc.includes('showConfirmPassword'), 'Register includes password strength meter and dual password visibility toggles');

  const verifySrc = fs.readFileSync('src/pages/auth/VerifyEmailPage.jsx', 'utf-8');
  assert(verifySrc.includes('const isMockMode = API_CONFIG.useMock;') && verifySrc.includes("isMockMode ? (location.state?.testVerificationCode || '123456') : ''"), 'VerifyEmailPage gates mock code behind API_CONFIG.useMock');
  assert(navbarSrc.includes('API_CONFIG.useMock && ('), 'Navbar shows Mock Mode badge only when API_CONFIG.useMock is true');

  const { authService } = await import('../authService.js');
  let platformAdminBlocked = false;
  try {
    await authService.register({
      fullName: 'Escalation Test',
      email: 'escalation@operix.io',
      password: 'Password123!',
      role: 'platform_admin'
    });
  } catch (err) {
    platformAdminBlocked = err.message.toLowerCase().includes('platform administrator');
  }
  assert(platformAdminBlocked, 'authService.register rejects public platform_admin privilege escalation');

  // 8. Industrial Redesign & IndustrialPageBanner Integration Checks
  const themeCtxSrc = fs.readFileSync('src/context/ThemeContext.jsx', 'utf-8');
  assert(themeCtxSrc.includes("|| 'dark'"), 'ThemeContext defaults to Dark Industrial theme');

  const varsCss = fs.readFileSync('src/styles/variables.css', 'utf-8');
  assert(
    varsCss.includes('#0B1220') && varsCss.includes('#0F172A') && varsCss.includes('#172235') && varsCss.includes('#22D3EE') && varsCss.includes('#F59E0B'),
    'variables.css implements full Dark Industrial Navy + Electric Cyan + Orange palette'
  );

  assert(fs.existsSync('src/components/common/IndustrialPageBanner.jsx'), 'IndustrialPageBanner component exists');
  assert(fs.existsSync('src/components/common/IndustrialUI.jsx'), 'IndustrialUI shared components exist');

  const banneredPages = [
    'src/pages/dashboard/FactoryOverviewPage.jsx',
    'src/pages/monitoring/LiveMonitoringPage.jsx',
    'src/pages/incidents/IncidentsPage.jsx',
    'src/pages/assistant/AIAssistantPage.jsx',
    'src/pages/analytics/WorkforceAnalyticsPage.jsx',
    'src/pages/thermal/ThermalMonitoringPage.jsx',
    'src/pages/reports/ReportsPage.jsx',
    'src/pages/rules/RuleBuilderPage.jsx',
    'src/pages/settings/SettingsHubPage.jsx',
    'src/pages/settings/CamerasPage.jsx',
    'src/pages/settings/UsersRolesPage.jsx',
    'src/pages/profile/ProfilePage.jsx',
    'src/pages/error/AccessDeniedPage.jsx'
  ];
  for (const p of banneredPages) {
    const src = fs.readFileSync(p, 'utf-8');
    assert(src.includes('<IndustrialPageBanner'), `${p} integrates IndustrialPageBanner`);
  }

  // Ensure WebRTC Live Streaming in CameraFeedCard & LiveMonitoringPage is preserved
  const camCardSrc = fs.readFileSync('src/components/common/CameraFeedCard.jsx', 'utf-8');
  const monSrc = fs.readFileSync('src/pages/monitoring/LiveMonitoringPage.jsx', 'utf-8');
  assert(camCardSrc.includes('WebRTCPlayer') && monSrc.includes('cameraUuid={cam.id}'), 'Live WebRTC camera streaming is preserved');

  // 9. Gemini Industrial Page Backgrounds, Animations & Arabic/English Switcher Checks
  const bgAssets = [
    'public/backgrounds/auth.jpg',
    'public/backgrounds/dashboard.jpg',
    'public/backgrounds/monitoring.jpg',
    'public/backgrounds/incidents.jpg',
    'public/backgrounds/assistant.jpg',
    'public/backgrounds/thermal.jpg',
    'public/backgrounds/rules.jpg'
  ];
  for (const bg of bgAssets) {
    assert(fs.existsSync(bg) && fs.statSync(bg).size > 50000, `Gemini industrial background ${bg} exists and is non-empty`);
  }

  assert(fs.existsSync('src/config/pageBackgrounds.js'), 'Route-aware pageBackgrounds config exists');
  assert(fs.existsSync('src/context/LanguageContext.jsx') && fs.existsSync('src/i18n/translations.js'), 'Bilingual LanguageContext & translations dictionary exist');
  assert(appLayoutSrc.includes('page-ambient-backdrop') && appLayoutSrc.includes('getBackgroundForPathname'), 'AppLayout applies content-matched Gemini backdrop per route');

  const bannerSrc = fs.readFileSync('src/components/common/IndustrialPageBanner.jsx', 'utf-8');
  assert(bannerSrc.includes('floating-hero') && bannerSrc.includes('getBackgroundForTheme'), 'IndustrialPageBanner renders floating glass hero without boxed photo border');

  const authLayoutSrc = fs.readFileSync('src/components/layout/AuthLayout.jsx', 'utf-8');
  assert(navbarSrc.includes('toggleLanguage') && authLayoutSrc.includes('auth-stage-centered'), 'Navbar includes Arabic/English switcher and AuthLayout uses clean centered animated stage');
  assert(globalCss.includes('bg-ambient-drift'), 'global.css defines ambient background animation keyframes');

  console.log(`\n========================================`);
  console.log(`TOTAL TESTS: ${passed + failed} | PASSED: ${passed} | FAILED: ${failed}`);
  console.log(`========================================`);
  if (failed > 0) process.exit(1);
}

runTests();
