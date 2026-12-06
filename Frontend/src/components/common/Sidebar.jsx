import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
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
  X
} from 'lucide-react';

export default function Sidebar() {
  const { role, isViewer, isSupervisor, isManager, isAdmin, hasPermission } = useAuth();
  const { lastSyncedAt } = useData();
  const { sidebarCollapsed, toggleSidebarCollapsed, mobileDrawerOpen, closeMobileDrawer } = useLayout();
  const { t, tRole, isArabic } = useLanguage();
  const location = useLocation();
  const [wsStatus, setWsStatus] = useState(websocketService.status);
  const [, setTick] = useState(0);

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
      {/* Top Industrial Diagonal Caution Stripes */}
      <div className="sidebar-stripe-ribbon" />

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

      {/* Sidebar Footer */}
      <div className="sidebar-footer">
        {!sidebarCollapsed && (
          <div
            className="sidebar-role-badge"
            style={{
              color: roleBadgeStyle.color,
              borderColor: roleBadgeStyle.borderColor,
              backgroundColor: roleBadgeStyle.backgroundColor
            }}
          >
            <span className="badge-dot" style={{ backgroundColor: roleBadgeStyle.dot }} />
            <span>{roleBadgeStyle.label}</span>
          </div>
        )}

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
