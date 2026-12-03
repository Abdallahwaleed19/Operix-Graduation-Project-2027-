import React, { useEffect, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLayout } from '../../context/LayoutContext';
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

function formatRelativeSync(date) {
  if (!date) return 'Waiting for sync';
  const diffSec = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (diffSec < 10) return 'Synced just now';
  if (diffSec < 60) return `Synced ${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  return `Synced ${diffMin}m ago`;
}

export default function Sidebar() {
  const { role, isViewer, isSupervisor, isManager, isAdmin, hasPermission } = useAuth();
  const { lastSyncedAt } = useData();
  const { sidebarCollapsed, toggleSidebarCollapsed, mobileDrawerOpen, closeMobileDrawer } = useLayout();
  const location = useLocation();
  const [wsStatus, setWsStatus] = useState(websocketService.status);
  const [, setTick] = useState(0);

  useEffect(() => {
    const unsub = websocketService.onStatusChange(setWsStatus);
    const timer = setInterval(() => setTick((t) => t + 1), 15000);
    return () => {
      unsub();
      clearInterval(timer);
    };
  }, []);

  // Primary navigation items
  const mainNavItems = [
    { name: 'Dashboard', path: '/', icon: LayoutGrid },
    { name: 'Live Monitoring', path: '/monitoring', icon: Monitor },
    { name: 'Incidents', path: '/incidents', icon: AlertTriangle },
    { name: 'Workforce Analytics', path: '/analytics', icon: BarChart2 },
    ...(!isViewer ? [{ name: 'Thermal Monitoring', path: '/thermal', icon: Thermometer }] : [])
  ];

  // Configure / Operations section
  const configureNavItems = [
    ...(hasPermission('rule.manage') ? [{ name: 'No-Code Rule Builder', path: '/rules', icon: Sliders }] : []),
    ...(hasPermission('assistant.use') ? [{ name: 'AI Assistant', path: '/assistant', icon: MessageSquare }] : []),
    ...(hasPermission('report.view') ? [{ name: 'Reports', path: '/reports', icon: FileText }] : []),
    ...((hasPermission('device.manage') || hasPermission('user.manage') || hasPermission('factory.manage'))
      ? [{ name: 'Settings', path: '/settings', icon: Settings }]
      : [])
  ];

  // For Viewer: keep AI Assistant (read-only) and Reports (read-only) directly accessible
  const viewerNavItems = [
    { name: 'Dashboard', path: '/', icon: LayoutGrid },
    { name: 'Live Monitoring', path: '/monitoring', icon: Monitor },
    { name: 'Incidents', path: '/incidents', icon: AlertTriangle },
    { name: 'Workforce Analytics', path: '/analytics', icon: BarChart2 },
    { name: 'AI Assistant', path: '/assistant', icon: MessageSquare },
    { name: 'Reports', path: '/reports', icon: FileText }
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
    ? { color: 'var(--warning-text)', borderColor: 'var(--warning-border)', backgroundColor: 'var(--warning-bg)', dot: 'var(--warning)', label: 'Viewer · Read-only' }
    : isSupervisor
      ? { color: 'var(--success-text)', borderColor: 'var(--success-border)', backgroundColor: 'var(--success-bg)', dot: 'var(--success)', label: 'Safety Supervisor' }
      : isManager
        ? { color: 'var(--info-text)', borderColor: 'rgba(2, 132, 199, 0.3)', backgroundColor: 'var(--info-bg)', dot: 'var(--info)', label: 'Factory Manager' }
        : isAdmin
          ? { color: 'var(--primary)', borderColor: 'var(--border-color)', backgroundColor: 'var(--primary-light)', dot: 'var(--primary)', label: 'Factory Admin' }
          : { color: 'var(--text-secondary)', borderColor: 'var(--border-color)', backgroundColor: 'var(--bg-pill)', dot: 'var(--text-muted)', label: role };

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
          title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {sidebarCollapsed ? <ChevronsRight size={16} /> : <ChevronsLeft size={16} />}
        </button>

        <button
          type="button"
          className="btn-icon sidebar-mobile-close-btn"
          onClick={closeMobileDrawer}
          title="Close navigation"
          aria-label="Close navigation"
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
              <div className="sidebar-nav-section-title">Operations & Config</div>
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
          title={sidebarCollapsed ? `${isConnected ? 'Stream connected' : 'Stream standby'} · ${formatRelativeSync(lastSyncedAt)}` : undefined}
        >
          <div className="status-active-row">
            <span
              className={`badge-dot ${isConnected ? 'pulse' : ''}`}
              style={{
                backgroundColor: isConnected ? '#10B981' : isConnecting ? '#F59E0B' : '#94A3B8'
              }}
            />
            {!sidebarCollapsed && (
              <span>
                {isConnected ? 'Live stream active' : isConnecting ? 'Connecting stream...' : 'API standby'}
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
