import React, { useEffect, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLayout } from '../../context/LayoutContext';
import { useLanguage } from '../../context/LanguageContext';
import { websocketService, WS_STATUS } from '../../services/websocketService';
import Logo from './Logo';
import {
  LayoutGrid,
  Monitor,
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
  X
} from 'lucide-react';

export default function Sidebar() {
  const { currentUser, role, isViewer, isSupervisor, isManager, isAdmin, hasPermission, logout } = useAuth();
  const { lastSyncedAt, factory } = useData();
  const { sidebarCollapsed, toggleSidebarCollapsed, mobileDrawerOpen, closeMobileDrawer } = useLayout();
  const { t, tRole, isArabic } = useLanguage();
  const location = useLocation();
  const navigate = useNavigate();
  const [wsStatus, setWsStatus] = useState(websocketService.status);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const profileRef = useRef(null);
  const [, setTick] = useState(0);

  useEffect(() => {
    const onOutside = (e) => {
      if (profileRef.current && !profileRef.current.contains(e.target)) {
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', onOutside);
    return () => document.removeEventListener('mousedown', onOutside);
  }, []);

  useEffect(() => {
    const unsub = websocketService.onStatusChange(setWsStatus);
    const timer = setInterval(() => setTick((n) => n + 1), 15000);
    return () => {
      unsub();
      clearInterval(timer);
    };
  }, []);

  const formatRelativeSync = (date) => {
    if (!date) return t('nav.waitingForSync');
    const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
    if (diffSec < 10) return t('nav.syncedJustNow');
    if (diffSec < 60) return t('nav.syncedSecsAgo', { n: diffSec });
    const diffMin = Math.floor(diffSec / 60);
    return t('nav.syncedMinsAgo', { n: diffMin });
  };

  // Primary navigation items
  const mainNavItems = [
    { name: t('nav.dashboard'), path: '/', icon: LayoutGrid },
    { name: t('nav.liveMonitoring'), path: '/monitoring', icon: Monitor },
    { name: t('nav.incidents'), path: '/incidents', icon: AlertTriangle },
    { name: t('nav.workforceAnalytics'), path: '/analytics', icon: BarChart2 },
    ...(!isViewer ? [{ name: t('nav.thermalMonitoring'), path: '/thermal', icon: Thermometer }] : [])
  ];

  // Configure / Operations section
  const configureNavItems = [
    ...(hasPermission('rule.manage') ? [{ name: t('nav.ruleBuilder'), path: '/rules', icon: Sliders }] : []),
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

  const isConnected = wsStatus === WS_STATUS.CONNECTED;
  const isConnecting = wsStatus === WS_STATUS.CONNECTING || wsStatus === WS_STATUS.RECONNECTING;

  const roleBadgeStyle = isViewer
    ? { color: 'var(--warning-text)', borderColor: 'var(--warning-border)', backgroundColor: 'var(--warning-bg)', dot: 'var(--warning)', label: t('nav.viewerBadge') }
    : isSupervisor
      ? { color: 'var(--success-text)', borderColor: 'var(--success-border)', backgroundColor: 'var(--success-bg)', dot: 'var(--success)', label: t('nav.supervisorBadge') }
      : isManager
        ? { color: 'var(--info-text)', borderColor: 'rgba(2, 132, 199, 0.3)', backgroundColor: 'var(--info-bg)', dot: 'var(--info)', label: t('nav.managerBadge') }
        : isAdmin
          ? { color: 'var(--primary)', borderColor: 'var(--border-color)', backgroundColor: 'var(--primary-light)', dot: 'var(--primary)', label: t('nav.adminBadge') }
          : { color: 'var(--text-secondary)', borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-pill)', dot: 'var(--text-muted)', label: tRole(role) };

  const CollapseChevron = sidebarCollapsed
    ? (isArabic ? ChevronsLeft : ChevronsRight)
    : (isArabic ? ChevronsRight : ChevronsLeft);

  return (
    <aside
      className={`app-sidebar ${sidebarCollapsed ? 'collapsed' : ''} ${mobileDrawerOpen ? 'drawer-open' : ''}`}
      aria-label="Primary Sidebar Navigation"
    >
      {/* Brand Logo Header + Collapse / Close Controls */}
      <div className="sidebar-brand">
        <NavLink to="/" onClick={closeMobileDrawer} style={{ display: 'inline-flex', alignItems: 'center', minWidth: 0 }}>
          <Logo size={36} showText={!sidebarCollapsed} />
        </NavLink>

        <button
          type="button"
          className="btn-icon sidebar-collapse-btn"
          onClick={toggleSidebarCollapsed}
          title={sidebarCollapsed ? t('nav.expandSidebar') : t('nav.collapseSidebar')}
          aria-label={sidebarCollapsed ? t('nav.expandSidebar') : t('nav.collapseSidebar')}
        >
          <CollapseChevron size={16} />
        </button>

        <button
          type="button"
          className="btn-icon sidebar-mobile-close-btn"
          onClick={closeMobileDrawer}
          title={t('nav.closeNavigation')}
          aria-label={t('nav.closeNavigation')}
        >
          <X size={16} />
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
              <Icon size={18} />
              {!sidebarCollapsed && <span>{item.name}</span>}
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
                  <Icon size={18} />
                  {!sidebarCollapsed && <span>{item.name}</span>}
                </NavLink>
              );
            })}
          </>
        )}
      </nav>

      {/* Sidebar Footer: User Profile + Live Status */}
      <div className="sidebar-footer">
        <div ref={profileRef} className="sidebar-profile-wrapper">
          {profileMenuOpen && (
            <div className="sidebar-profile-popover" role="menu">
              <div style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-subtle)' }}>
                <div style={{ fontWeight: 700, fontSize: '13px', color: 'var(--text-primary)' }}>
                  {currentUser?.name || currentUser?.full_name || 'Operix User'}
                </div>
                <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', wordBreak: 'break-all' }}>
                  {currentUser?.email || ''}
                </div>
                <div style={{ fontSize: '11px', color: 'var(--primary)', fontWeight: 600, marginTop: '3px' }}>
                  {currentUser?.factory || factory?.name || t('common.operixPlant')} · {tRole(role)}
                </div>
              </div>
              <div style={{ padding: '6px' }}>
                <button
                  type="button"
                  className="header-dropdown-item"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    closeMobileDrawer();
                    navigate('/profile');
                  }}
                >
                  <User size={14} />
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
                  <LogOut size={14} />
                  <span>{t('common.signOut')}</span>
                </button>
              </div>
            </div>
          )}

          <button
            type="button"
            className="sidebar-profile-card"
            onClick={() => setProfileMenuOpen((v) => !v)}
            aria-expanded={profileMenuOpen}
            title={sidebarCollapsed ? `${currentUser?.name || 'Operix User'} · ${tRole(role)}` : t('header.accountMenu')}
          >
            <span className="sidebar-profile-avatar">
              {currentUser?.initials || <User size={15} />}
            </span>
            {!sidebarCollapsed && (
              <>
                <div className="sidebar-profile-meta">
                  <span className="sidebar-profile-name">
                    {currentUser?.name || currentUser?.full_name || 'Operix User'}
                  </span>
                  <span className="sidebar-profile-role">{tRole(role)}</span>
                </div>
                <ChevronUp
                  size={15}
                  className={`sidebar-profile-chevron ${profileMenuOpen ? 'open' : ''}`}
                />
              </>
            )}
          </button>
        </div>

        {/* Live WebSocket & Sync Heartbeat */}
        <div
          className="sidebar-status-box"
          title={sidebarCollapsed ? `${isConnected ? t('nav.liveStreamActive') : t('nav.apiStandby')} · ${formatRelativeSync(lastSyncedAt)}` : undefined}
        >
          <div className="status-active-row">
            <span
              className={`badge-dot ${isConnected ? 'pulse' : ''}`}
              style={{
                backgroundColor: isConnected ? '#22C55E' : isConnecting ? '#F59E0B' : '#22D3EE'
              }}
            />
            {!sidebarCollapsed && (
              <span>
                {isConnected ? t('nav.liveStreamActive') : isConnecting ? t('nav.connectingStream') : t('nav.apiStandby')}
              </span>
            )}
          </div>
          {!sidebarCollapsed && (
            <div className="status-sync-time">{formatRelativeSync(lastSyncedAt)}</div>
          )}
        </div>
      </div>
    </aside>
  );
}
