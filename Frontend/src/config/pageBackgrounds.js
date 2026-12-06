/**
 * Route-aware & theme-aware Gemini-generated Industrial Background Configuration.
 * Each page in Operix gets a bespoke atmospheric backdrop image tailored to its content,
 * visual color filter grading, accent glow, and ambient motion style.
 */

export const THEME_BACKGROUNDS = {
  auth: {
    image: '/backgrounds/auth.jpg',
    filter: 'saturate(1.05) contrast(1.04)',
    glow: 'rgba(34, 211, 238, 0.16)',
    secondaryGlow: 'rgba(245, 158, 11, 0.12)',
    position: 'center center'
  },
  dashboard: {
    image: '/backgrounds/dashboard.jpg',
    filter: 'saturate(1.05) contrast(1.04)',
    glow: 'rgba(34, 211, 238, 0.18)',
    secondaryGlow: 'rgba(245, 158, 11, 0.10)',
    position: 'center center'
  },
  monitoring: {
    image: '/backgrounds/monitoring.jpg',
    filter: 'saturate(1.08) contrast(1.05)',
    glow: 'rgba(34, 211, 238, 0.20)',
    secondaryGlow: 'rgba(34, 197, 94, 0.10)',
    position: 'center top'
  },
  incidents: {
    image: '/backgrounds/incidents.jpg',
    filter: 'saturate(1.06) contrast(1.05)',
    glow: 'rgba(245, 158, 11, 0.18)',
    secondaryGlow: 'rgba(239, 68, 68, 0.14)',
    position: 'center center'
  },
  assistant: {
    image: '/backgrounds/assistant.jpg',
    filter: 'saturate(1.12) contrast(1.06)',
    glow: 'rgba(34, 211, 238, 0.24)',
    secondaryGlow: 'rgba(59, 130, 246, 0.14)',
    position: 'center center'
  },
  analytics: {
    image: '/backgrounds/dashboard.jpg',
    filter: 'hue-rotate(14deg) saturate(1.12) brightness(0.92) contrast(1.06)',
    glow: 'rgba(56, 189, 248, 0.20)',
    secondaryGlow: 'rgba(59, 130, 246, 0.14)',
    position: 'right center'
  },
  thermal: {
    image: '/backgrounds/thermal.jpg',
    filter: 'saturate(1.14) contrast(1.06)',
    glow: 'rgba(239, 68, 68, 0.18)',
    secondaryGlow: 'rgba(245, 158, 11, 0.16)',
    position: 'center center'
  },
  reports: {
    image: '/backgrounds/rules.jpg',
    filter: 'hue-rotate(-14deg) saturate(1.08) brightness(0.94)',
    glow: 'rgba(6, 182, 212, 0.18)',
    secondaryGlow: 'rgba(59, 130, 246, 0.12)',
    position: 'center center'
  },
  rules: {
    image: '/backgrounds/rules.jpg',
    filter: 'saturate(1.08) contrast(1.05)',
    glow: 'rgba(251, 191, 36, 0.16)',
    secondaryGlow: 'rgba(34, 211, 238, 0.14)',
    position: 'center center'
  },
  settings: {
    image: '/backgrounds/monitoring.jpg',
    filter: 'saturate(0.84) contrast(1.08) brightness(0.92)',
    glow: 'rgba(34, 211, 238, 0.15)',
    secondaryGlow: 'rgba(148, 163, 184, 0.12)',
    position: 'center center'
  },
  sensors: {
    image: '/backgrounds/thermal.jpg',
    filter: 'hue-rotate(-10deg) saturate(1.05) brightness(0.9)',
    glow: 'rgba(245, 158, 11, 0.16)',
    secondaryGlow: 'rgba(34, 211, 238, 0.14)',
    position: 'center center'
  },
  profile: {
    image: '/backgrounds/auth.jpg',
    filter: 'saturate(0.9) contrast(1.04) brightness(0.92)',
    glow: 'rgba(34, 211, 238, 0.16)',
    secondaryGlow: 'rgba(59, 130, 246, 0.12)',
    position: 'center top'
  },
  security: {
    image: '/backgrounds/incidents.jpg',
    filter: 'hue-rotate(-18deg) saturate(1.18) brightness(0.88)',
    glow: 'rgba(239, 68, 68, 0.22)',
    secondaryGlow: 'rgba(245, 158, 11, 0.16)',
    position: 'center center'
  }
};

export function resolveThemeByPathname(pathname = '/') {
  const p = String(pathname || '/').toLowerCase();
  if (p === '/' || p === '/dashboard') return 'dashboard';
  if (p.startsWith('/monitoring') || p.startsWith('/viewer/monitoring')) return 'monitoring';
  if (p.startsWith('/incidents') || p.startsWith('/supervisor/incidents')) return 'incidents';
  if (p.startsWith('/assistant')) return 'assistant';
  if (p.startsWith('/analytics') || p.startsWith('/heatmaps')) return 'analytics';
  if (p.startsWith('/thermal')) return 'thermal';
  if (p.startsWith('/reports')) return 'reports';
  if (p.startsWith('/rules')) return 'rules';
  if (p.startsWith('/settings/sensors')) return 'sensors';
  if (p.startsWith('/settings/users') || p.startsWith('/settings/matrix') || p.startsWith('/settings/factory')) return 'profile';
  if (p.startsWith('/settings')) return 'settings';
  if (p.startsWith('/profile')) return 'profile';
  if (p.startsWith('/access-denied') || p.startsWith('/403')) return 'security';
  if (
    p.startsWith('/login') ||
    p.startsWith('/register') ||
    p.startsWith('/forgot-password') ||
    p.startsWith('/verify-email') ||
    p.startsWith('/reset-password') ||
    p.startsWith('/accept-invite')
  ) {
    return 'auth';
  }
  return 'dashboard';
}

export function getBackgroundForTheme(theme = 'dashboard') {
  return THEME_BACKGROUNDS[theme] || THEME_BACKGROUNDS.dashboard;
}

export function getBackgroundForPathname(pathname = '/') {
  const theme = resolveThemeByPathname(pathname);
  return { theme, ...getBackgroundForTheme(theme) };
}
