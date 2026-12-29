import React, { useEffect, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLayout } from '../../context/LayoutContext';
import { useLanguage } from '../../context/LanguageContext';
import Logo from './Logo';
import {
  LayoutGrid,
  Monitor,
  Activity,
  Bell,
  AlertTriangle,
  BarChart2,
  Thermometer,
  Sliders,
  MessageSquare,
  FileText,
  Settings,
  ChevronsLeft,
  ChevronsRight,
  ChevronUp,
  User,
  LogOut,
  Phone,
  ShieldCheck,
  Cpu,
  Sparkles
} from 'lucide-react';

export default function Sidebar() {
  const { currentUser, role, isViewer, hasPermission, logout } = useAuth();
  const { factory } = useData();
  const { sidebarCollapsed, toggleSidebarCollapsed, mobileDrawerOpen, closeMobileDrawer } = useLayout();
  const { t, tRole, isArabic } = useLanguage();
  const location = useLocation();
  const navigate = useNavigate();
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const profileRef = useRef(null);

  useEffect(() => {
    const onOutside = (e) => {
      if (profileRef.current && !profileRef.current.contains(e.target)) {
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, []);

  // Primary navigation items
  const mainNavItems = [
    { name: t('nav.dashboard'), path: '/', icon: LayoutGrid },
    { name: t('nav.liveMonitoring'), path: '/monitoring', icon: Monitor },
    { name: isArabic ? 'الأحداث' : 'Events', path: '/events', icon: Activity },
    { name: isArabic ? 'التنبيهات' : 'Alerts', path: '/alerts', icon: Bell },
    { name: t('nav.incidents'), path: '/incidents', icon: AlertTriangle },
    { name: t('nav.workforceAnalytics'), path: '/analytics', icon: BarChart2 },
    ...(!isViewer ? [{ name: t('nav.thermalMonitoring'), path: '/thermal', icon: Thermometer }] : [])
  ];

  // Configure / Operations section
  const configureNavItems = [
    ...(hasPermission('rule.manage') ? [{ name: t('nav.ruleBuilder'), path: '/rules', icon: Sliders }] : []),
    ...(hasPermission('device.manage') ? [
      { name: isArabic ? 'موديلات الـ AI' : 'AI Models Hub', path: '/ai-models', icon: Cpu },
      { name: isArabic ? 'معايرة وتدريب الـ AI' : 'Calibration Studio', path: '/calibration', icon: Sparkles }
    ] : []),
    ...(hasPermission('assistant.use') ? [{ name: t('nav.aiAssistant'), path: '/assistant', icon: MessageSquare }] : []),
    ...(hasPermission('report.view') ? [{ name: t('nav.reports'), path: '/reports', icon: FileText }] : []),
    ...((hasPermission('device.manage') || hasPermission('user.manage') || hasPermission('factory.manage'))
      ? [{ name: t('nav.settings'), path: '/settings', icon: Settings }]
      : [])
  ];

  // For Viewer: keep AI Assistant (read-only) and Reports (read-only) directly accessible
  const viewerNavItems = [
    { name: t('nav.dashboard'), path: '/', icon: LayoutGrid },
    { name: t('nav.liveMonitoring'), path: '/monitoring', icon: Monitor },
    { name: t('nav.incidents'), path: '/incidents', icon: AlertTriangle },
    { name: t('nav.workforceAnalytics'), path: '/analytics', icon: BarChart2 },
    { name: t('nav.aiAssistant'), path: '/assistant', icon: MessageSquare },
    { name: t('nav.reports'), path: '/reports', icon: FileText }
  ];

  const currentNav = isViewer ? viewerNavItems : mainNavItems;

  const isPathActive = (itemPath) => {
    if (itemPath === '/') {
      return location.pathname === '/' || location.pathname === '/dashboard';
    }
    if (itemPath === '/monitoring') {
      return location.pathname.startsWith('/monitoring') || location.pathname.startsWith('/viewer/monitoring');
    }
    if (itemPath === '/incidents') {
      return location.pathname.startsWith('/incidents') || location.pathname.startsWith('/supervisor/incidents');
    }
    return location.pathname.startsWith(itemPath);
  };

  const CollapseChevron = sidebarCollapsed
    ? (isArabic ? ChevronsLeft : ChevronsRight)
    : (isArabic ? ChevronsRight : ChevronsLeft);

  const displayName = currentUser?.name || currentUser?.full_name || 'Operix User';
  const avatarUrl = currentUser?.avatar_url || null;

  return (
    <aside
      className={`app-sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${mobileDrawerOpen ? 'drawer-open' : ''}`}
      aria-label="Primary Sidebar Navigation"
    >
      {/* Brand Logo Header + Desktop Collapse Arrow */}
      <div className="sidebar-brand">
        <NavLink to="/" onClick={closeMobileDrawer} className="sidebar-brand-link">
          <Logo size={34} showText={!sidebarCollapsed} />
        </NavLink>

        <button
          type="button"
          className="btn-icon sidebar-collapse-btn"
          onClick={toggleSidebarCollapsed}
          title={sidebarCollapsed ? t('nav.expandSidebar') : t('nav.collapseSidebar')}
          aria-label={sidebarCollapsed ? t('nav.expandSidebar') : t('nav.collapseSidebar')}
        >
          <CollapseChevron size={15} />
        </button>
      </div>

      {/* Navigation List */}
      <nav className="sidebar-nav">
        {currentNav.map((item) => {
          const Icon = item.icon;
          const isActive = isPathActive(item.path);
          return (
            <NavLink
              key={item.path}
              to={item.path}
              onClick={closeMobileDrawer}
              title={sidebarCollapsed ? item.name : undefined}
              className={`sidebar-nav-item ${isActive ? 'active' : ''}`}
            >
              <span className="sidebar-nav-icon">
                <Icon size={16} />
              </span>
              {!sidebarCollapsed && <span className="sidebar-nav-label">{item.name}</span>}
            </NavLink>
          );
        })}

        {/* Configure / Operations Section (Hidden for Viewer) */}
        {!isViewer && configureNavItems.length > 0 && (
          <>
            {!sidebarCollapsed ? (
              <div className="sidebar-nav-section-title">{t('nav.operationsAndConfig')}</div>
            ) : (
              <div className="sidebar-nav-divider" />
            )}
            {configureNavItems.map((item) => {
              const Icon = item.icon;
              const isActive = isPathActive(item.path);
              return (
                <NavLink
                  key={item.path}
                  to={item.path}
                  onClick={closeMobileDrawer}
                  title={sidebarCollapsed ? item.name : undefined}
                  className={`sidebar-nav-item ${isActive ? 'active' : ''}`}
                >
                  <span className="sidebar-nav-icon">
                    <Icon size={16} />
                  </span>
                  {!sidebarCollapsed && <span className="sidebar-nav-label">{item.name}</span>}
                </NavLink>
              );
            })}
          </>
        )}
      </nav>

      {/* Modern Sidebar Profile Dock */}
      <div className="sidebar-footer">
        <div ref={profileRef} className="sidebar-profile-wrapper">
          {profileMenuOpen && (
            <div className="sidebar-profile-popover" role="menu">
              <div className="sidebar-popover-header">
                <span className="sidebar-profile-avatar sidebar-popover-avatar">
                  {avatarUrl ? (
                    <img src={avatarUrl} alt={displayName} className="sidebar-profile-avatar-img" />
                  ) : (
                    currentUser?.initials || <User size={18} />
                  )}
                </span>
                <div className="sidebar-popover-info">
                  <div className="sidebar-popover-name">{displayName}</div>
                  <div className="sidebar-popover-email">
                    {currentUser?.job_title || currentUser?.email || ''}
                  </div>
                  {currentUser?.phone && (
                    <div className="sidebar-popover-phone">
                      <Phone size={10} />
                      <span dir="ltr">{currentUser.phone}</span>
                    </div>
                  )}
                </div>
              </div>

              <div className="sidebar-popover-meta-strip">
                <ShieldCheck size={12} color="var(--accent-emerald)" />
                <span>{currentUser?.factory || factory?.name || t('common.operixPlant')} · {tRole(role)}</span>
              </div>

              <div className="sidebar-popover-actions">
                <button
                  type="button"
                  className="header-dropdown-item"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    closeMobileDrawer();
                    navigate('/profile');
                  }}
                >
                  <User size={15} />
                  <span>{t('common.myProfile')}</span>
                </button>
                <button
                  type="button"
                  className="header-dropdown-item danger"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    closeMobileDrawer();
                    logout();
                    navigate('/login');
                  }}
                >
                  <LogOut size={15} />
                  <span>{t('common.signOut')}</span>
                </button>
              </div>
            </div>
          )}

          <button
            type="button"
            className={`sidebar-profile-card ${profileMenuOpen ? 'menu-open' : ''}`}
            onClick={() => setProfileMenuOpen((v) => !v)}
            aria-expanded={profileMenuOpen}
            title={sidebarCollapsed ? `${displayName} · ${tRole(role)}` : t('header.accountMenu')}
          >
            <span className="sidebar-profile-avatar-wrap">
              <span className="sidebar-profile-avatar">
                {avatarUrl ? (
                  <img src={avatarUrl} alt={displayName} className="sidebar-profile-avatar-img" />
                ) : (
                  currentUser?.initials || <User size={16} />
                )}
              </span>
              <span className="sidebar-avatar-online-dot" aria-hidden="true" />
            </span>

            {!sidebarCollapsed && (
              <>
                <div className="sidebar-profile-meta">
                  <span className="sidebar-profile-name">{displayName}</span>
                  <span className="sidebar-profile-role-pill">
                    {currentUser?.job_title || tRole(role)}
                  </span>
                </div>
                <ChevronUp
                  size={15}
                  className={`sidebar-profile-chevron ${profileMenuOpen ? 'open' : ''}`}
                />
              </>
            )}
          </button>
        </div>
      </div>
    </aside>
  );
}
