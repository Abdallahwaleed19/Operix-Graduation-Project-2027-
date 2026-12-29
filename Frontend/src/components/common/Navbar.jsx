import React, { useState, useRef, useEffect, useMemo } from 'react';
import { useTheme } from '../../context/ThemeContext';
import { useLanguage } from '../../context/LanguageContext';
import { useData } from '../../context/DataContext';
import { useLayout } from '../../context/LayoutContext';
import { Sun, Moon, ArrowLeft, Menu, Bell, AlertTriangle, Globe, Check, CheckCheck, ShieldAlert } from 'lucide-react';
import { useNavigate, useLocation } from 'react-router-dom';
import { API_CONFIG } from '../../services/apiClient';

export default function Navbar({ title, subtitle, breadcrumb, rightActions, backTo, backLabel }) {
  const { isDark, toggleTheme } = useTheme();
  const { isArabic, toggleLanguage, t, tStatus, tSeverity } = useLanguage();
  const {
    incidents,
    alerts,
    factory,
    unreadAlertsCount,
    readIncidentIds = [],
    markAlertAsRead,
    markAllAlertsAsRead,
    markIncidentNotificationRead,
  } = useData();
  const { toggleMobileDrawer } = useLayout();
  const navigate = useNavigate();
  const location = useLocation();

  const [alertsOpen, setAlertsOpen] = useState(false);
  const [markingId, setMarkingId] = useState(null);
  const alertsRef = useRef(null);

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

  const resolvedBackLabel = backLabel || t('common.backToSettings');

  const readIncidentSet = useMemo(() => new Set((readIncidentIds || []).map(String)), [readIncidentIds]);

  // Unified notification feed: prefer persisted DB alerts; fall back to open incidents when alerts list is empty
  const notificationFeed = useMemo(() => {
    if (Array.isArray(alerts) && alerts.length > 0) {
      return alerts.slice(0, 8).map((al) => ({
        id: String(al.id),
        kind: 'alert',
        title: al.message || t('dashboard.zoneEvent'),
        severity: String(al.severity || 'medium'),
        status: al.lifecycle_state || al.status || 'open',
        timestamp: al.created_at ? new Date(al.created_at).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) : '',
        isRead: Boolean(al.is_read),
        targetRoute: '/alerts',
      }));
    }
    const openInc = (incidents || []).filter((inc) => String(inc.status || '').toLowerCase() !== 'resolved');
    return openInc.slice(0, 8).map((inc) => ({
      id: String(inc.id),
      kind: 'incident',
      title: inc.type || inc.event || inc.incident_type || t('dashboard.zoneEvent'),
      severity: String(inc.severity || 'Medium'),
      status: inc.status || 'Open',
      timestamp: inc.time || inc.timestamp || '',
      isRead: readIncidentSet.has(String(inc.id)),
      targetRoute: `/incidents?incident=${inc.id}`,
    }));
  }, [alerts, incidents, readIncidentSet, t]);

  const unreadCount = useMemo(() => {
    if (Array.isArray(alerts) && alerts.length > 0) {
      return typeof unreadAlertsCount === 'number'
        ? unreadAlertsCount
        : alerts.filter((a) => !a.is_read).length;
    }
    return notificationFeed.filter((item) => !item.isRead).length;
  }, [alerts, unreadAlertsCount, notificationFeed]);

  const handleMarkItemRead = async (e, item) => {
    e.stopPropagation();
    if (item.isRead) return;
    setMarkingId(item.id);
    try {
      if (item.kind === 'alert' && markAlertAsRead) {
        await markAlertAsRead(item.id);
      } else if (markIncidentNotificationRead) {
        markIncidentNotificationRead(item.id);
      }
    } finally {
      setMarkingId(null);
    }
  };

  const handleMarkAllRead = async (e) => {
    e.stopPropagation();
    if (markAllAlertsAsRead) {
      await markAllAlertsAsRead();
    }
  };

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (alertsRef.current && !alertsRef.current.contains(e.target)) {
        setAlertsOpen(false);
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

        {/* Real-time Active Alerts & Notifications Popover */}
        <div ref={alertsRef} style={{ position: 'relative' }}>
          <button
            type="button"
            className="btn-icon"
            onClick={() => setAlertsOpen((v) => !v)}
            title={t('header.activeSafetyIncidents')}
            aria-label={t('header.activeSafetyIncidents')}
            aria-expanded={alertsOpen}
            style={{ position: 'relative' }}
          >
            <Bell size={17} />
            {unreadCount > 0 && (
              <span className="header-notif-badge" aria-label={t('header.openCount', { n: unreadCount })}>
                {unreadCount > 9 ? '9+' : unreadCount}
              </span>
            )}
          </button>

          {alertsOpen && (
            <div className="header-dropdown-menu notif-popover" role="menu">
              <div className="header-dropdown-header">
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <span style={{ fontWeight: 800, fontSize: '13.5px', color: 'var(--text-primary)' }}>
                    {isArabic ? 'الإشعارات والتنبيهات' : t('header.activeAlerts')}
                  </span>
                  <span className={`status-pill ${unreadCount > 0 ? 'warning' : 'online'}`} style={{ fontSize: '10.5px', padding: '2px 8px' }}>
                    {unreadCount > 0
                      ? (isArabic ? `${unreadCount} غير مقروء` : `${unreadCount} unread`)
                      : (isArabic ? 'الكل مقروء' : 'All read')}
                  </span>
                </div>

                {unreadCount > 0 && (
                  <button
                    type="button"
                    className="notif-mark-all-btn"
                    onClick={handleMarkAllRead}
                    title={isArabic ? 'تحديد الكل كمقروء' : 'Mark all as read'}
                  >
                    <CheckCheck size={13} />
                    <span>{isArabic ? 'قراءة الكل' : 'Mark all'}</span>
                  </button>
                )}
              </div>

              <div className="header-dropdown-list notif-popover-list">
                {notificationFeed.length === 0 ? (
                  <div style={{ padding: '1.5rem 1rem', textAlign: 'center', fontSize: '12.5px', color: 'var(--text-muted)' }}>
                    {t('header.noOpenIncidents', { factory: factory?.name || t('common.operixPlant') })}
                  </div>
                ) : (
                  notificationFeed.map((item) => {
                    const sevLow = item.severity.toLowerCase();
                    const isCritical = sevLow === 'critical' || sevLow === 'high';
                    const sevClass = isCritical ? 'danger' : sevLow === 'medium' ? 'warning' : 'info';
                    return (
                      <div
                        key={`${item.kind}-${item.id}`}
                        role="menuitem"
                        tabIndex={0}
                        className={`notif-msg-card ${sevClass} ${item.isRead ? 'is-read' : 'is-unread'}`}
                        onClick={() => {
                          setAlertsOpen(false);
                          navigate(item.targetRoute);
                        }}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setAlertsOpen(false);
                            navigate(item.targetRoute);
                          }
                        }}
                      >
                        <div className={`notif-msg-icon ${sevClass}`}>
                          {item.isRead ? (
                            <CheckCheck size={15} />
                          ) : isCritical ? (
                            <ShieldAlert size={15} />
                          ) : (
                            <AlertTriangle size={15} />
                          )}
                        </div>

                        <div className="notif-msg-body">
                          <div className="notif-msg-toprow">
                            <span className={`notif-sev-pill ${sevClass}`}>
                              {!item.isRead && <span className="notif-unread-dot" />}
                              <span>{tSeverity(item.severity)}</span>
                            </span>
                            {item.timestamp && (
                              <span className="notif-time-tag">{item.timestamp}</span>
                            )}
                          </div>

                          <div className="notif-msg-title">{item.title}</div>

                          <div className="notif-msg-footer">
                            <span className="notif-status-tag">{tStatus(item.status)}</span>
                            {item.isRead ? (
                              <span className="notif-read-check-badge">
                                <CheckCheck size={13} />
                                <span>{isArabic ? 'تمت القراءة' : 'Read'}</span>
                              </span>
                            ) : (
                              <button
                                type="button"
                                className="notif-mark-read-btn"
                                disabled={markingId === item.id}
                                onClick={(e) => handleMarkItemRead(e, item)}
                              >
                                <Check size={12} />
                                <span>{isArabic ? 'تحديد كمقروء' : 'Mark as read'}</span>
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>

              <div className="header-dropdown-footer" style={{ display: 'flex', gap: '8px' }}>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  style={{ flex: 1 }}
                  onClick={() => {
                    setAlertsOpen(false);
                    navigate('/alerts');
                  }}
                >
                  {isArabic ? `مركز التنبيهات (${unreadCount})` : `Alerts (${unreadCount})`}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  style={{ flex: 1 }}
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
      </div>
    </header>
  );
}
