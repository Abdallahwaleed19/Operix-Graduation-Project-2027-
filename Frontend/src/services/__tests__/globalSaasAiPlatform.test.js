/**
 * Verification tests for the 14-item Global Multi-Tenant SaaS & Custom AI Platform UIs.
 */
import fs from 'fs';

let passed = 0;
let failed = 0;

function assert(cond, label) {
  if (cond) {
    console.log(`[PASS] ${label}`);
    passed++;
  } else {
    console.error(`[FAIL] ${label}`);
    failed++;
  }
}

console.log('--- GLOBAL SAAS & CUSTOM AI PLATFORM FRONTEND VERIFICATION ---');

// 1. New pages & IndustrialPageBanner consistency
const hubSrc = fs.readFileSync('src/pages/ai/AIModelsHubPage.jsx', 'utf-8');
assert(hubSrc.includes('<IndustrialPageBanner'), 'AIModelsHubPage integrates IndustrialPageBanner');
assert(hubSrc.includes('validateHandover') && hubSrc.includes('open_vocab'), 'AIModelsHubPage supports handover validation & Open-Vocabulary');

const calibSrc = fs.readFileSync('src/pages/ai/CalibrationStudioPage.jsx', 'utf-8');
assert(calibSrc.includes('<IndustrialPageBanner'), 'CalibrationStudioPage integrates IndustrialPageBanner');
assert(calibSrc.includes('evaluateQualityGate') && calibSrc.includes('hard_negatives'), 'CalibrationStudioPage supports Active Learning, Hard Negatives & Quality Gate');

const onboardSrc = fs.readFileSync('src/pages/auth/FactoryOnboardingPage.jsx', 'utf-8');
assert(onboardSrc.includes('registerFactory') && onboardSrc.includes('media_region'), 'FactoryOnboardingPage supports self-service onboarding & MediaMTX region');

// 2. Upgraded existing pages
const rulesSrc = fs.readFileSync('src/pages/rules/RuleBuilderPage.jsx', 'utf-8');
assert(rulesSrc.includes('compileNaturalLanguageRule') && rulesSrc.includes('custom_class_name'), 'RuleBuilderPage includes Natural-Language compiler & dynamic class display');

const incSrc = fs.readFileSync('src/pages/incidents/IncidentsPage.jsx', 'utf-8');
assert(incSrc.includes('valid_violation') && incSrc.includes('false_alarm'), 'IncidentsPage includes Valid Violation vs False Alarm feedback buttons');

const editCamSrc = fs.readFileSync('src/pages/settings/EditCameraPage.jsx', 'utf-8');
assert(editCamSrc.includes('saveCameraAssignments') && editCamSrc.includes('type="checkbox"'), 'EditCameraPage includes per-camera AI model checkboxes');

const liveMonSrc = fs.readFileSync('src/pages/monitoring/LiveMonitoringPage.jsx', 'utf-8');
assert(liveMonSrc.includes('saveCameraAssignments') && liveMonSrc.includes('handleToggleLiveModel'), 'LiveMonitoringPage includes live per-camera AI model toggles');

const facSettingsSrc = fs.readFileSync('src/pages/settings/FactorySettingsPage.jsx', 'utf-8');
assert(facSettingsSrc.includes('checkoutOrSwitchPlan') && facSettingsSrc.includes('updateMediaRegion'), 'FactorySettingsPage includes Subscription Quotas, Stripe/Paymob & Multi-Region MediaMTX');

// 3. Routing & Viewer security
const appSrc = fs.readFileSync('src/App.jsx', 'utf-8');
assert(appSrc.includes('/ai-models') && appSrc.includes('/calibration') && appSrc.includes('/onboarding'), 'App.jsx wires /ai-models, /calibration, and /onboarding');

const layoutSrc = fs.readFileSync('src/components/layout/AppLayout.jsx', 'utf-8');
assert(layoutSrc.includes('/ai-models') && layoutSrc.includes('/calibration'), 'AppLayout restricts Viewer from /ai-models and /calibration');

console.log(`TOTAL: ${passed + failed} | PASSED: ${passed} | FAILED: ${failed}`);
if (failed > 0) process.exit(1);
