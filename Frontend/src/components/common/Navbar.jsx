import React, { useState, useRef, useEffect } from 'react';
import { useTheme } from '../../context/ThemeContext';
import { useLanguage } from '../../context/LanguageContext';
import { useAuth } from '../../context/AuthContext';
import { useData } from '../../context/DataContext';
import { useLayout } from '../../context/LayoutContext';
import { Sun, Moon, User, ArrowLeft, LogOut, Menu, Bell, ChevronDown, AlertTriangle, Radio, Globe } from 'lucide-react';
import { useNavigate, useLocation } from 'react-router-dom';
import { API_CONFIG } from '../../services/apiClient';
import { websocketService, WS_STATUS } from '../../services/websocketService';

export default function Navbar({ title, subtitle, breadcrumb, rightActions, backTo, backLabel }) {
  const { isDark, toggleTheme } = useTheme();
  const { isArabic, toggleLanguage, t, tStatus, tSeverity, tRole } = useLanguage();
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
    if (p === '/' || p === '/dashboard') return t('header.crumbs.overview');
    if (p.startsWith('/monitoring') || p.startsWith('/viewer/monitoring')) return t('header.crumbs.vision');
    if (p.startsWith('/incidents') || p.startsWith('/supervisor/incidents')) return t('header.crumbs.safety');
    if (p.startsWith('/analytics')) return t('header.crumbs.telemetry');
    if (p.startsWith('/thermal')) return t('header.crumbs.thermal');
    if (p.startsWith('/assistant')) return t('header.crumbs.aiEngine');
    if (p.startsWith('/reports')) return t('header.crumbs.compliance');
    if (p.startsWith('/rules')) return t('header.crumbs.automation');
    if (p.startsWith('/settings')) return t('header.crumbs.administration');
    if (p.startsWith('/profile')) return t('header.crumbs.account');
    return t('header.crumbs.platform');
  })();

  const isWsConnected = wsStatus === WS_STATUS.CONNECTED;
  const resolvedBackLabel = backLabel || t('common.backToSettings');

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
            title={t('nav.openNavigation')}
            aria-label={t('nav.openNavigation')}
          >
            <Menu size={18} />
          </button>

          {backTo && (
            <button
              type="button"
              className="btn btn-secondary btn-sm back-nav-btn"
              onClick={() => navigate(backTo)}
              title={resolvedBackLabel}
              aria-label={resolvedBackLabel}
            >
              <ArrowLeft size={14} className="rtl-flip-icon" />
              <span>{resolvedBackLabel}</span>
            </button>
          )}
          <div style={{ minWidth: 0 }}>
            <div className="header-breadcrumb">
              <span>{isArabic ? 'أوبيريكس' : 'Operix'}</span>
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
          title={isWsConnected ? t('header.wsConnectedTitle') : t('header.wsStandbyTitle')}
          style={{ fontSize: '11.5px', padding: '5px 10px' }}
        >
          <Radio size={13} color={isWsConnected ? '#22C55E' : 'var(--accent-cyan)'} />
          <span>{isWsConnected ? t('common.systemLive') : t('common.apiConnected')}</span>
        </span>

        {/* Development-only Mock Mode indicator (shown only when explicitly enabled via VITE_USE_MOCK_DATA=true) */}
        {API_CONFIG.useMock && (
          <span
            className="status-pill warning"
            title="Running in explicit local Mock Mode (VITE_USE_MOCK_DATA=true)"
            style={{ fontSize: '11px', padding: '5px 10px' }}
          >
            <span className="badge-dot" />
            {t('common.mockMode')}
          </span>
        )}

        {/* Dynamic actions passed from page */}
        {rightActions}

        {/* Real-time Active Alerts Popover */}
        <div ref={alertsRef} style={{ position: 'relative' }}>
          <button
            type="button"
            className="btn-icon"
            onClick={() => {
              setAlertsOpen((v) => !v);
              setProfileMenuOpen(false);
            }}
            title={t('header.activeSafetyIncidents')}
            aria-label={t('header.activeSafetyIncidents')}
            aria-expanded={alertsOpen}
            style={{ position: 'relative' }}
          >
            <Bell size={17} />
            {openIncidents.length > 0 && (
              <span className="header-notif-badge" aria-label={t('header.openCount', { n: openIncidents.length })}>
                {openIncidents.length > 9 ? '9+' : openIncidents.length}
              </span>
            )}
          </button>

          {alertsOpen && (
            <div className="header-dropdown-menu" role="menu" style={{ width: '310px' }}>
              <div className="header-dropdown-header">
                <span style={{ fontWeight: 700, fontSize: '13px' }}>{t('header.activeAlerts')}</span>
                <span className="status-pill neutral" style={{ fontSize: '11px', padding: '2px 8px' }}>
                  {t('header.openCount', { n: openIncidents.length })}
                </span>
              </div>

              <div className="header-dropdown-list">
                {openIncidents.length === 0 ? (
                  <div style={{ padding: '1.25rem', textAlign: 'center', fontSize: '12.5px', color: 'var(--text-muted)' }}>
                    {t('header.noOpenIncidents', { factory: factory?.name || t('common.operixPlant') })}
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
                          {inc.type || inc.event || t('dashboard.zoneEvent')}
                        </div>
                        <div style={{ fontSize: '11.5px', color: 'var(--text-muted)' }}>
                          {tSeverity(inc.severity)} · {tStatus(inc.status)}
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
                  {t('header.openIncidentsConsole')}
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Language switcher toggle button (Arabic / English) */}
        <button
          type="button"
          className="lang-switch-btn"
          onClick={toggleLanguage}
          title={t('common.switchLanguageTooltip')}
          aria-label={t('common.switchLanguageTooltip')}
        >
          <Globe size={15} color="var(--accent-cyan)" />
          <span>{t('common.switchLanguageLabel')}</span>
        </button>

        {/* Theme switcher toggle button */}
        <button
          type="button"
          className="btn-icon"
          onClick={toggleTheme}
          title={isDark ? t('common.switchToLight') : t('common.switchToDark')}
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
            title={t('header.userProfileTitle')}
            aria-label={t('header.userProfileTitle')}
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
            aria-label={t('header.accountMenu')}
          >
            <div className="header-user-meta">
              <span className="header-user-name">{currentUser?.name || currentUser?.full_name || 'Operix User'}</span>
              <span className="header-user-role">{tRole(role)}</span>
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
                  {currentUser?.factory || factory?.name || t('common.operixPlant')} · {tRole(role)}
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
                  <span>{t('common.myProfile')}</span>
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
                  <span>{t('common.signOut')}</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
