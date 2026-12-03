# Frontend Testing & Verification Guide

---

## 1. Automated Unit & Integration Test Suites

Run all suites via Node.js ESM:

```powershell
node src/services/__tests__/phase5Integration.test.js
node src/services/__tests__/apiIntegration.test.js
node src/services/__tests__/authService.test.js
node src/services/__tests__/profileAndTheme.test.js
node src/services/__tests__/loginMockModeVisibility.test.js
```

### Coverage Summary
- `phase5Integration.test.js` (**22/22 passed**): Verifies S-1 through S-4 + Rules in live mode (`API_CONFIG.useMock = false`) against all OpenAPI contracts.
- `apiIntegration.test.js` (**24/24 passed**): Validates `buildUrl`, envelope unwrapping, error handling, and Phase 4 endpoints.
- `authService.test.js` (**30/30 passed**): Validates session storage, expiration, RBAC permissions, and auth state transitions.
- `profileAndTheme.test.js` (**17/17 passed**): Validates profile fallback safety and dark/light theme persistence.
- `loginMockModeVisibility.test.js` (**13/13 passed**): Ensures demo credentials are hidden when `API_CONFIG.useMock = false`.

---

## 2. Production Build Verification

```powershell
npm run build
```

Expected outcome: Vite production bundle compiles cleanly (`1648 modules transformed`, `0 errors`).
