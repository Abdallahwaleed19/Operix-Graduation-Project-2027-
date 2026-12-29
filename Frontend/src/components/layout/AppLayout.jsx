import React, { useEffect, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import Sidebar from '../common/Sidebar';
import LoginSplash from '../common/LoginSplash';
import FloatingIndustrialShapes from '../common/FloatingIndustrialShapes';
import { useAuth } from '../../context/AuthContext';
import { useFeedback } from '../../context/FeedbackContext';
import { LayoutProvider, useLayout } from '../../context/LayoutContext';
import { useLanguage } from '../../context/LanguageContext';
import { getBackgroundForPathname } from '../../config/pageBackgrounds';
import AccessDeniedPage from '../../pages/error/AccessDeniedPage';
import { websocketService } from '../../services/websocketService';
import { ShieldAlert, X } from 'lucide-react';

function AppShell() {
  const { isViewer, isAuthenticated, currentUser, role } = useAuth();
  const { showToast } = useFeedback();
  const { sidebarCollapsed, mobileDrawerOpen, closeMobileDrawer } = useLayout();
  const { isArabic, tRole } = useLanguage();
  const location = useLocation();
  const navigate = useNavigate();
  const pageBg = getBackgroundForPathname(location.pathname);
  const [forbiddenBanner, setForbiddenBanner] = useState(null);
  const [showLoginSplash, setShowLoginSplash] = useState(() => {
    try {
      return sessionStorage.getItem('operix_login_splash') === '1';
    } catch {
      return false;
    }
  });

  useEffect(() => {
    if (!showLoginSplash) return;
    try {
      sessionStorage.removeItem('operix_login_splash');
    } catch {
      // Ignore storage errors
    }
  }, [showLoginSplash]);

  // Show personalized Welcome Side Pop-Up with User Name + Profile Photo right after login splash ends
  useEffect(() => {
    if (showLoginSplash || !isAuthenticated || !currentUser) return;
    let shouldWelcome = false;
    try {
      shouldWelcome = sessionStorage.getItem('operix_welcome_popup') === '1';
      if (shouldWelcome) sessionStorage.removeItem('operix_welcome_popup');
    } catch {
      shouldWelcome = false;
    }
    if (!shouldWelcome) return;

    const fullName = String(currentUser.name || currentUser.full_name || '').trim() || (isArabic ? 'عضو Operix' : 'Operix User');
    const roleLabel = tRole(currentUser.role || role);
    const factoryName = currentUser.factory || currentUser.factory_name || (isArabic ? 'مصنع أوبيريكس' : 'Operix Plant');

    const timer = setTimeout(() => {
      showToast({
        variant: 'welcome',
        type: 'success',
        badge: isArabic ? 'مرحباً بعودتك' : 'WELCOME BACK',
        title: isArabic ? `أهلاً بك يا ${fullName}!` : `Welcome back, ${fullName}!`,
        message: currentUser.job_title
          ? `${currentUser.job_title} · ${factoryName}`
          : `${roleLabel} · ${factoryName}`,
        avatarUrl: currentUser.avatar_url || null,
        initials: currentUser.initials || '',
        actionLabel: isArabic ? 'ملفي الشخصي' : 'My Profile',
        onAction: () => navigate('/profile'),
        duration: 6000
      });
    }, 180);

    return () => clearTimeout(timer);
  }, [showLoginSplash, isAuthenticated, currentUser, isArabic, role, tRole, showToast, navigate]);

  // Allow global real-time pop-up notifications to navigate seamlessly
  useEffect(() => {
    const onNavigate = (e) => {
      if (typeof e?.detail === 'string' && e.detail.startsWith('/')) {
        navigate(e.detail);
      }
    };
    window.addEventListener('operix:navigate', onNavigate);
    return () => window.removeEventListener('operix:navigate', onNavigate);
  }, [navigate]);

  useEffect(() => {
    if (isAuthenticated) {
      websocketService.connect();
    }
    return () => {
      websocketService.disconnect();
    };
  }, [isAuthenticated]);

  // Close mobile drawer on route navigation
  useEffect(() => {
    closeMobileDrawer();
  }, [location.pathname]);

  // Close mobile drawer on Escape
  useEffect(() => {
    if (!mobileDrawerOpen) return;
    const onKey = (e) => {
      if (e.key === 'Escape') closeMobileDrawer();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileDrawerOpen]);

  // Global 403 Forbidden feedback listener
  useEffect(() => {
    const onForbidden = (e) => {
      const msg =
        e?.detail?.message ||
        (isArabic
          ? 'الإجراء محظور: دورك لا يملك صلاحية تنفيذ هذه العملية.'
          : 'Action blocked: your role does not have permission for this operation.');
      setForbiddenBanner(msg);
    };
    window.addEventListener('operix:forbidden', onForbidden);
    return () => window.removeEventListener('operix:forbidden', onForbidden);
  }, [isArabic]);

  useEffect(() => {
    if (!forbiddenBanner) return;
    const t = setTimeout(() => setForbiddenBanner(null), 6000);
    return () => clearTimeout(t);
  }, [forbiddenBanner]);

  // Viewer role route restrictions (Settings, Rules, Thermal)
  // Note: Viewer IS permitted on read-only Dashboard, Live Monitoring, Incidents, Aggregated Analytics, Reports, and Read-only AI Assistant.
  const isRestrictedForViewer =
    isViewer &&
    (location.pathname.startsWith('/settings') ||
      location.pathname.startsWith('/rules') ||
      location.pathname.startsWith('/thermal') ||
      location.pathname.startsWith('/ai-models') ||
      location.pathname.startsWith('/calibration'));

  return (
    <div className={`app-shell ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      {showLoginSplash && (
        <LoginSplash user={currentUser} onDone={() => setShowLoginSplash(false)} />
      )}
      {mobileDrawerOpen && (
        <div
          className="sidebar-backdrop"
          onClick={closeMobileDrawer}
          aria-hidden="true"
        />
      )}

      <Sidebar />

      <main
        className="app-main"
        style={{
          '--ambient-glow': pageBg.glow,
          '--ambient-glow-2': pageBg.secondaryGlow
        }}
      >
        {/* Route-aware Gemini-generated Atmospheric Industrial Page Background */}
        <div className="page-ambient-backdrop" aria-hidden="true">
          <div
            className="page-ambient-photo"
            style={{
              backgroundImage: `url('${pageBg.image}')`,
              backgroundPosition: pageBg.position,
              filter: pageBg.filter
            }}
          />
          <div className="page-ambient-grid" />
          <div className="page-ambient-overlay" />
        </div>

        <FloatingIndustrialShapes variant="app" />

        {forbiddenBanner && (
          <div className="global-alert-banner danger" role="alert">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <ShieldAlert size={16} />
              <span>{forbiddenBanner}</span>
            </div>
            <button
              type="button"
              className="btn-icon"
              style={{ width: '26px', height: '26px', border: 'none', background: 'transparent' }}
              onClick={() => setForbiddenBanner(null)}
              aria-label="Dismiss permission alert"
            >
              <X size={14} />
            </button>
          </div>
        )}

        <div key={location.pathname} className="page-transition-enter">
          {isRestrictedForViewer ? <AccessDeniedPage /> : <Outlet />}
        </div>
      </main>
    </div>
  );
}

export default function AppLayout() {
  return (
    <LayoutProvider>
      <AppShell />
    </LayoutProvider>
  );
}
