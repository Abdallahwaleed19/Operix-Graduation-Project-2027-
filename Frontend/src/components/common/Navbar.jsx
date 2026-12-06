import React, { useState, useRef, useEffect } from 'react';
import { useTheme } from '../../context/ThemeContext';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLayout } from '../../context/LayoutContext';
import { Sun, Moon, User, ArrowLeft, LogOut, Menu, Bell, ChevronDown, AlertTriangle, Radio } from 'lucide-react';
import { useNavigate, useLocation } from 'react-router-dom';
import { API_CONFIG } from '../../services/apiClient';
import { websocketService, WS_STATUS } from '../../services/websocketService';

export default function Navbar({ title, subtitle, breadcrumb, rightActions, backTo, backLabel = 'Back to Settings' }) {
  const { isDark, toggleTheme } = useTheme();
  const { currentUser, role, logout } = useAuth();
  const { incidents, factory } = useData();
  const { toggleMobileDrawer } = useLayout();
  const navigate = useNavigate();
  const location = useLocation();

  const [alertsOpen, setAlertsOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [wsStatus, setWsStatus] = useState(websocketService.status);
  const alertsRef = useRef(null);
  const profileRef = useRef(null);

  useEffect(() => {
    return websocketService.onStatusChange(setWsStatus);
  }, []);

  const sectionCrumb = breadcrumb || (() => {
    const p = location.pathname;
    if (p === '/' || p === '/dashboard') return 'Command Overview';
    if (p.startsWith('/monitoring')) return 'Vision Control';
    if (p.startsWith('/incidents')) return 'Safety Console';
    if (p.startsWith('/analytics')) return 'Telemetry';
    if (p.startsWith('/thermal')) return 'Thermal IR';
    if (p.startsWith('/assistant')) return 'AI Engine';
    if (p.startsWith('/reports')) return 'Compliance';
    if (p.startsWith('/rules')) return 'Automation';
    if (p.startsWith('/settings')) return 'Administration';
    if (p.startsWith('/profile')) return 'Account';
    return 'Platform';
  })();

  const isWsConnected = wsStatus === WS_STATUS.CONNECTED;

  const openIncidents = (incidents || []).filter(
    (inc) => String(inc.status || '').toLowerCase() !== 'resolved'
  );

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (alertsRef.current && !alertsRef.current.contains(e.target)) {
        setAlertsOpen(false);
      }
      if (profileRef.current && !profileRef.current.contains(e.target)) {
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  return (
    <header className="app-header">
      <div className="header-left">
        <div className="header-title-row">
          <button
            type="button"
            className="btn-icon mobile-menu-btn"
            onClick={toggleMobileDrawer}
            title="Open navigation menu"
            aria-label="Open navigation menu"
          >
            <Menu size={18} />
          </button>

          {backTo && (
            <button
              type="button"
              className="btn btn-secondary btn-sm back-nav-btn"
              onClick={() => navigate(backTo)}
              title={backLabel}
              aria-label={backLabel}
            >
              <ArrowLeft size={14} />
              <span>{backLabel}</span>
            </button>
          )}
          <div style={{ minWidth: 0 }}>
            <div className="header-breadcrumb">
              <span>Operix</span>
              <span>/</span>
              <span>{sectionCrumb}</span>
            </div>
            <h1 className="header-page-title">{title}</h1>
          </div>
        </div>
        {subtitle && <p className="header-page-subtitle">{subtitle}</p>}
      </div>

      <div className="header-right">
        <span
          className="header-pill-info"
          title={isWsConnected ? 'Real-time WebSocket stream connected' : 'Real-time stream standby'}
          style={{ fontSize: '11.5px', padding: '5px 10px' }}
        >
          <Radio size={13} color={isWsConnected ? '#22C55E' : 'var(--accent-cyan)'} />
          <span>{isWsConnected ? 'System Live' : 'API Connected'}</span>
        </span>

        {/* Development-only Mock Mode indicator (shown only when explicitly enabled via VITE_USE_MOCK_DATA=true) */}
        {API_CONFIG.useMock && (
          <span
            className="status-pill warning"
            title="Running in explicit local Mock Mode (VITE_USE_MOCK_DATA=true)"
            style={{ fontSize: '11px', padding: '5px 10px' }}
          >
            <span className="badge-dot" />
            Mock Mode
          </span>
        )}

        {/* Dynamic actions passed from page (e.g. Export report, Add camera, etc.) */}
        {rightActions}

        {/* Real-time Active Alerts Popover (backed by real incidents from DataContext) */}
        <div ref={alertsRef} style={{ position: 'relative' }}>
          <button
            type="button"
            className="btn-icon"
            onClick={() => {
              setAlertsOpen((v) => !v);
              setProfileMenuOpen(false);
            }}
            title="Active Safety Incidents"
            aria-label="Active Safety Incidents"
            aria-expanded={alertsOpen}
            style={{ position: 'relative' }}
          >
            <Bell size={17} />
            {openIncidents.length > 0 && (
              <span className="header-notif-badge" aria-label={`${openIncidents.length} open incidents`}>
                {openIncidents.length > 9 ? '9+' : openIncidents.length}
              </span>
            )}
          </button>

          {alertsOpen && (
            <div className="header-dropdown-menu" role="menu" style={{ width: '310px' }}>
              <div className="header-dropdown-header">
                <span style={{ fontWeight: 700, fontSize: '13px' }}>Active Alerts</span>
                <span className="status-pill neutral" style={{ fontSize: '11px', padding: '2px 8px' }}>
                  {openIncidents.length} open
                </span>
              </div>

              <div className="header-dropdown-list">
                {openIncidents.length === 0 ? (
                  <div style={{ padding: '1.25rem', textAlign: 'center', fontSize: '12.5px', color: 'var(--text-muted)' }}>
                    No active open incidents for {factory?.name || 'this factory'}.
                  </div>
                ) : (
                  openIncidents.slice(0, 5).map((inc) => (
                    <button
                      key={inc.id}
                      type="button"
                      className="header-dropdown-item"
                      onClick={() => {
                        setAlertsOpen(false);
                        navigate('/incidents');
                      }}
                    >
                      <AlertTriangle
                        size={15}
                        color={inc.severity === 'High' || inc.severity === 'Critical' ? '#EF4444' : '#F59E0B'}
                        style={{ flexShrink: 0, marginTop: '2px' }}
                      />
                      <div style={{ minWidth: 0, flex: 1, textAlign: 'start' }}>
                        <div style={{ fontWeight: 600, fontSize: '12.5px', color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {inc.type || inc.event || 'Safety Incident'}
                        </div>
                        <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
                          {inc.severity} · {inc.status}
                        </div>
                      </div>
                    </button>
                  ))
                )}
              </div>

              <div className="header-dropdown-footer">
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  style={{ width: '100%' }}
                  onClick={() => {
                    setAlertsOpen(false);
                    navigate('/incidents');
                  }}
                >
                  Open Incidents Console
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Theme switcher toggle button */}
        <button
          type="button"
          className="btn-icon"
          onClick={toggleTheme}
          title={isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
          aria-label="Toggle theme"
        >
          {isDark ? <Sun size={18} /> : <Moon size={18} />}
        </button>

        {/* User profile avatar + account menu */}
        <div ref={profileRef} style={{ position: 'relative', display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
          <button
            type="button"
            className="user-avatar-btn"
            onClick={() => navigate('/profile')}
            title="User Profile & Settings"
            aria-label="User Profile"
          >
            {currentUser?.initials || <User size={16} />}
          </button>

          <button
            type="button"
            className="header-user-chip"
            onClick={() => {
              setProfileMenuOpen((v) => !v);
              setAlertsOpen(false);
            }}
            aria-expanded={profileMenuOpen}
            aria-label="Account menu"
          >
            <div className="header-user-meta">
              <span className="header-user-name">{currentUser?.name || currentUser?.full_name || 'Operix User'}</span>
              <span className="header-user-role">{role}</span>
            </div>
            <ChevronDown size={14} color="var(--text-muted)" />
          </button>

          {profileMenuOpen && (
            <div className="header-dropdown-menu" role="menu" style={{ width: '240px' }}>
              <div style={{ padding: '12px 14px', borderBottom: '1px solid var(--border-subtle)' }}>
                <div style={{ fontWeight: 700, fontSize: '13px', color: 'var(--text-primary)' }}>
                  {currentUser?.name || currentUser?.full_name || 'Operix User'}
                </div>
                <div style={{ fontSize: '11.5px', color: 'var(--text-muted)', wordBreak: 'break-all' }}>
                  {currentUser?.email || ''}
                </div>
                <div style={{ fontSize: '11px', color: 'var(--primary)', fontWeight: 600, marginTop: '4px' }}>
                  {currentUser?.factory || factory?.name || 'Factory Workspace'} · {role}
                </div>
              </div>

              <div style={{ padding: '6px' }}>
                <button
                  type="button"
                  className="header-dropdown-item"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    navigate('/profile');
                  }}
                >
                  <User size={14} />
                  <span>My Profile</span>
                </button>
                <button
                  type="button"
                  className="header-dropdown-item danger"
                  onClick={() => {
                    setProfileMenuOpen(false);
                    logout();
                    navigate('/login');
                  }}
                >
                  <LogOut size={14} />
                  <span>Sign out</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
