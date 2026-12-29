import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import {
  initialFactory,
  initialMetrics,
  initialIncidents,
  initialCameras,
  initialSensors,
  initialRules,
  initialUsers,
  initialNotificationTargets,
  initialReports
} from '../data/mockData';
import { mergeRealtimeAlert, mergeRealtimeEvent } from '../utils/realtimeMerge';
import {
  incidentService,
  alertService,
  eventService,
  cameraService,
  sensorService,
  ruleService,
  userService,
  factoryService,
  reportService,
  analyticsService,
  websocketService
} from '../services';
import { API_CONFIG } from '../services/apiClient';
import { useAuth } from './AuthContext';
import { useFeedback } from './FeedbackContext';
import { useLanguage } from './LanguageContext';

const DataContext = createContext();

const EMPTY_FACTORY = {
  name: 'Operix Plant',
  slug: '',
  shift: 'Active Shift',
  timezone: 'UTC',
  evidenceRetentionDays: 90,
  departments: []
};

const EMPTY_METRICS = {
  activeIncidents: 0,
  activeIncidentsDelta: '',
  ppeCompliance: '0%',
  ppeComplianceDelta: '',
  resolutionRate: '0%',
  workersOnFloor: 0,
  workersScheduled: 0,
  avgResponse: '—',
  avgResponseDelta: '',
  rawSummary: null
};

const unwrapList = (val) => (Array.isArray(val) ? val : (val?.items || []));
const READ_INCIDENT_STORAGE_KEY = 'operix_read_notif_ids';

function loadReadIncidentIds() {
  try {
    const raw = typeof localStorage !== 'undefined' ? localStorage.getItem(READ_INCIDENT_STORAGE_KEY) : null;
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.map(String) : [];
  } catch {
    return [];
  }
}

export function DataProvider({ children }) {
  const useMock = API_CONFIG.useMock;
  const { isAuthenticated, currentUser, isViewer } = useAuth();
  const { showToast } = useFeedback();
  const { isArabic } = useLanguage();
  const seenPopupIdsRef = useRef(new Set());

  const [factory, setFactory] = useState(useMock ? initialFactory : EMPTY_FACTORY);
  const [metrics, setMetrics] = useState(useMock ? initialMetrics : EMPTY_METRICS);
  const [incidents, setIncidents] = useState(useMock ? initialIncidents : []);
  const [events, setEvents] = useState([]);
  const [liveDetectionsByCamera, setLiveDetectionsByCamera] = useState({});
  const [alerts, setAlerts] = useState([]);
  const [unreadAlertsCount, setUnreadAlertsCount] = useState(0);
  const [readIncidentIds, setReadIncidentIds] = useState(() => loadReadIncidentIds());
  const [cameras, setCameras] = useState(useMock ? initialCameras : []);
  const [sensors, setSensors] = useState(useMock ? initialSensors : []);
  const [rules, setRules] = useState(useMock ? initialRules : []);
  const [users, setUsers] = useState(useMock ? initialUsers : []);
  const [notificationTargets, setNotificationTargets] = useState(useMock ? initialNotificationTargets : []);
  const [reports, setReports] = useState(useMock ? initialReports : []);
  const [isLoading, setIsLoading] = useState(false);
  const [syncError, setSyncError] = useState(null);
  const [lastSyncedAt, setLastSyncedAt] = useState(null);

  const syncServices = useCallback(async () => {
    const token = typeof localStorage !== 'undefined' ? localStorage.getItem('operix_token') : null;
    if (!useMock && (!isAuthenticated || !token)) {
      return;
    }

    setIsLoading(true);
    setSyncError(null);

    try {
      const canReadUsers = !isViewer;
      const canReadRules = !isViewer;

      // Wave 1: Primary dashboard & monitoring data first (keeps DB pool burst low over WAN)
      const primaryResults = await Promise.allSettled([
        factoryService.getFactorySettings(),
        analyticsService.getOverviewMetrics(),
        incidentService.getIncidents({ limit: 200 }),
        cameraService.getCameras(),
        alertService.getAlerts({ limit: 50 })
      ]);

      const [factRes, metRes, incRes, camRes, altRes] = primaryResults;

      if (factRes.status === 'fulfilled' && factRes.value) setFactory(factRes.value);
      if (metRes.status === 'fulfilled' && metRes.value) setMetrics(metRes.value);
      if (incRes.status === 'fulfilled' && incRes.value) setIncidents(unwrapList(incRes.value));
      if (camRes.status === 'fulfilled' && camRes.value) setCameras(unwrapList(camRes.value));
      if (altRes.status === 'fulfilled' && altRes.value) {
        const alertItems = unwrapList(altRes.value);
        setAlerts(alertItems);
        if (typeof altRes.value?.unread_count === 'number') {
          setUnreadAlertsCount(altRes.value.unread_count);
        } else {
          setUnreadAlertsCount(alertItems.filter((a) => !a.is_read).length);
        }
      }

      // Wave 2: Secondary settings, reports & event history
      const secondaryResults = await Promise.allSettled([
        sensorService.getSensors(),
        canReadRules ? ruleService.getRules() : Promise.resolve([]),
        canReadUsers ? userService.getUsers() : Promise.resolve([]),
        factoryService.getNotificationTargets(),
        reportService.getReports(),
        eventService.getEvents({ limit: 30 })
      ]);

      const [senRes, rulRes, usrRes, notRes, repRes, evtRes] = secondaryResults;

      if (senRes.status === 'fulfilled' && senRes.value) setSensors(unwrapList(senRes.value));
      if (rulRes.status === 'fulfilled' && rulRes.value) setRules(unwrapList(rulRes.value));
      if (usrRes.status === 'fulfilled' && usrRes.value) setUsers(unwrapList(usrRes.value));
      if (notRes.status === 'fulfilled' && notRes.value) setNotificationTargets(unwrapList(notRes.value));
      if (repRes.status === 'fulfilled' && repRes.value) setReports(unwrapList(repRes.value));
      if (evtRes.status === 'fulfilled' && evtRes.value) setEvents(unwrapList(evtRes.value));

      const results = [...primaryResults, ...secondaryResults];

      const networkFailures = results.filter(
        (r) => r.status === 'rejected' && (r.reason?.isNetworkError || r.reason?.status >= 500)
      );
      if (networkFailures.length > 0 && networkFailures.length >= results.length - 2) {
        setSyncError(networkFailures[0].reason?.message || 'Unable to synchronize with Operix backend.');
      }

      setLastSyncedAt(new Date());
    } catch (err) {
      setSyncError(err?.message || 'Data synchronization failed.');
    } finally {
      setIsLoading(false);
    }
  }, [useMock, isAuthenticated, isViewer]);

  // Reset state on logout in live mode; sync on login or identity/factory switch
  useEffect(() => {
    if (!useMock && !isAuthenticated) {
      setFactory(EMPTY_FACTORY);
      setMetrics(EMPTY_METRICS);
      setIncidents([]);
      setEvents([]);
      setLiveDetectionsByCamera({});
      setAlerts([]);
      setUnreadAlertsCount(0);
      setCameras([]);
      setSensors([]);
      setRules([]);
      setUsers([]);
      setNotificationTargets([]);
      setReports([]);
      setSyncError(null);
      setLastSyncedAt(null);
      return;
    }
    syncServices();
  }, [useMock, isAuthenticated, currentUser?.user_id, currentUser?.factory_id, syncServices]);

  // Live WebSocket updates for incidents, events, alerts, and telemetry
  useEffect(() => {
    if (!isAuthenticated) return;
    const unsubscribe = websocketService.on('*', (msg) => {
      if (!msg || !msg.type || msg.type === 'pong' || msg.type === 'connection_established') return;
      if (msg.type === 'live_detections') {
        const camId = msg.data?.camera_id ? String(msg.data.camera_id) : null;
        if (camId) {
          setLiveDetectionsByCamera((prev) => ({
            ...prev,
            [camId]: {
              camera_id: camId,
              detections: Array.isArray(msg.data?.detections) ? msg.data.detections : [],
              summary: msg.data?.summary || {},
              captured_at: msg.data?.captured_at || msg.sent_at || null,
              latency_ms: msg.data?.latency_ms ?? null,
              receivedAtMs: Date.now(),
            },
          }));
        }
        return;
      }
      setLastSyncedAt(new Date());
      if (msg.type === 'safety_event') {
        setEvents((prev) => mergeRealtimeEvent(prev, msg));
        return;
      }
      if (msg.type === 'alert_created') {
        setAlerts((prev) => mergeRealtimeAlert(prev, msg));
        alertService.getUnreadCount()
          .then((res) => {
            if (typeof res?.unread_count === 'number') setUnreadAlertsCount(res.unread_count);
          })
          .catch(() => {
            setUnreadAlertsCount((c) => c + 1);
          });

        const alertId = String(msg.data?.alert_id || msg.data?.id || `${Date.now()}`);
        if (!seenPopupIdsRef.current.has(`alert:${alertId}`)) {
          seenPopupIdsRef.current.add(`alert:${alertId}`);
          if (seenPopupIdsRef.current.size > 60) {
            seenPopupIdsRef.current = new Set(Array.from(seenPopupIdsRef.current).slice(-30));
          }
          const sev = String(msg.data?.severity || 'high').toLowerCase();
          const toastType = sev === 'critical' || sev === 'high' ? 'error' : sev === 'medium' ? 'warning' : 'info';
          const alertMsg =
            msg.data?.message ||
            (isArabic ? 'تم رصد تنبيه سلامة جديد في المصنع.' : 'A new safety alert was triggered.');
          showToast({
            variant: 'alert',
            type: toastType,
            badge: isArabic ? 'تنبيه جديد · NEW ALERT' : 'NEW ALERT',
            title: isArabic ? 'تنبيه سلامة فوري' : 'Live Safety Alert',
            message: alertMsg,
            meta: msg.data?.camera_name || msg.data?.zone_name || (isArabic ? 'مضاف إلى قائمة التنبيهات' : 'Added to Alerts Bell'),
            actionLabel: isArabic ? 'فتح التنبيهات' : 'View Alerts',
            onAction: () => window.dispatchEvent(new CustomEvent('operix:navigate', { detail: '/alerts' })),
            duration: 6500
          });
        }
        return;
      }
      if (msg.type === 'alert_updated') {
        if (msg.data?.alert_id) {
          setAlerts((prev) => mergeRealtimeAlert(prev, msg));
        }
        if (typeof msg.data?.unread_count === 'number') {
          setUnreadAlertsCount(msg.data.unread_count);
        } else {
          alertService.getUnreadCount()
            .then((res) => {
              if (typeof res?.unread_count === 'number') setUnreadAlertsCount(res.unread_count);
            })
            .catch(() => {});
        }
        return;
      }
      if (
        msg.type === 'incident_created' ||
        msg.type === 'incident_updated' ||
        msg.type.includes('incident')
      ) {
        incidentService.getIncidents({ limit: 200 })
          .then((incRes) => {
            if (incRes) setIncidents(unwrapList(incRes));
          })
          .catch(() => {});

        if (msg.type === 'incident_created') {
          const incId = String(msg.data?.incident_id || msg.data?.id || `${Date.now()}`);
          if (!seenPopupIdsRef.current.has(`inc:${incId}`)) {
            seenPopupIdsRef.current.add(`inc:${incId}`);
            const sev = String(msg.data?.severity || 'high').toLowerCase();
            const incType = msg.data?.incident_type || msg.data?.type || (isArabic ? 'مخالفة سلامة' : 'Safety Incident');
            showToast({
              variant: 'alert',
              type: sev === 'critical' || sev === 'high' ? 'error' : 'warning',
              badge: isArabic ? 'حادثة جديدة · NEW INCIDENT' : 'NEW INCIDENT',
              title: String(incType).replace(/_/g, ' '),
              message:
                msg.data?.summary ||
                msg.data?.message ||
                (isArabic ? 'تم تسجيل حادثة جديدة وتتطلب المتابعة.' : 'A new safety incident has been recorded.'),
              actionLabel: isArabic ? 'عرض الحادثة' : 'View Incidents',
              onAction: () => window.dispatchEvent(new CustomEvent('operix:navigate', { detail: '/incidents' })),
              duration: 6500
            });
          }
        }
        return;
      }
      if (msg.type.includes('sensor') || msg.type.includes('camera')) {
        syncServices();
      }
    });
    return () => unsubscribe();
  }, [isAuthenticated, syncServices, showToast, isArabic]);

  // Incident methods
  const createIncident = async (payload) => {
    const created = await incidentService.createIncident(payload);
    if (created) {
      setIncidents(prev => [created, ...prev]);
    }
    return created;
  };

  const acknowledgeIncident = async (id) => {
    const updated = await incidentService.acknowledgeIncident(id);
    setIncidents(prev =>
      prev.map(inc => {
        if (inc.id === id) {
          return updated && updated.id ? updated : { ...inc, status: 'Under Review' };
        }
        return inc;
      })
    );
    return updated;
  };

  const resolveIncident = async (id, resolutionNote = null) => {
    const updated = await incidentService.resolveIncident(id, resolutionNote);
    setIncidents(prev =>
      prev.map(inc => {
        if (inc.id === id) {
          if (updated && updated.id && updated.status) {
            return updated;
          }
          return {
            ...inc,
            status: 'Resolved',
            auditTrail: [
              ...(inc.auditTrail || []),
              {
                time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
                text: 'Resolved by user',
                detail: resolutionNote || 'Marked as resolved in dashboard'
              }
            ]
          };
        }
        return inc;
      })
    );
    return updated;
  };

  // Camera methods
  const toggleCamera = async (id) => {
    const updated = await cameraService.toggleCamera(id);
    setCameras(prev =>
      prev.map(cam => {
        if (cam.id === id) {
          if (updated && updated.id && updated.status) return updated;
          const isOnline = cam.status === 'Online';
          return {
            ...cam,
            status: isOnline ? 'Disabled' : 'Online',
            activeDetections: !isOnline
          };
        }
        return cam;
      })
    );
    return updated;
  };

  const updateCamera = async (id, updatedFields) => {
    const updated = await cameraService.updateCamera(id, updatedFields);
    setCameras(prev =>
      prev.map(cam => (cam.id === id ? (updated && updated.id ? updated : { ...cam, ...updatedFields }) : cam))
    );
    return updated;
  };

  const addCamera = async (newCam) => {
    const created = await cameraService.addCamera(newCam);
    setCameras(prev => [...prev, created && created.id ? created : newCam]);
    return created;
  };

  // Sensor methods
  const toggleSensor = async (id) => {
    const updated = await sensorService.toggleSensor(id);
    setSensors(prev =>
      prev.map(sen => {
        if (sen.id === id) {
          if (updated && updated.id && updated.status) return updated;
          const isOnline = sen.status === 'Online';
          return {
            ...sen,
            status: isOnline ? 'Disabled' : 'Online',
            active: !isOnline
          };
        }
        return sen;
      })
    );
    return updated;
  };

  const updateSensor = async (id, updatedFields) => {
    const updated = await sensorService.updateSensor(id, updatedFields);
    setSensors(prev =>
      prev.map(sen => (sen.id === id ? (updated && updated.id ? updated : { ...sen, ...updatedFields }) : sen))
    );
    return updated;
  };

  const addSensor = async (newSensor) => {
    const created = await sensorService.addSensor(newSensor);
    setSensors(prev => [...prev, created && created.id ? created : newSensor]);
    return created;
  };

  // Rule methods
  const toggleRule = async (id) => {
    const current = rules.find(r => r.id === id);
    const currentStatus = current ? (current.enabled ?? current.is_enabled) : false;
    await ruleService.toggleRule(id, currentStatus);
    setRules(prev =>
      prev.map(r => (r.id === id ? { ...r, enabled: !currentStatus, is_enabled: !currentStatus } : r))
    );
  };

  const createRule = async (newRule) => {
    const created = await ruleService.createRule(newRule);
    await syncServices();
    return created;
  };

  const updateRule = async (id, updatedFields) => {
    const updated = await ruleService.updateRule(id, updatedFields);
    await syncServices();
    return updated;
  };

  const deleteRule = async (id) => {
    await ruleService.deleteRule(id);
    setRules(prev => prev.filter(r => r.id !== id));
  };

  // User methods
  const toggleUserAccess = async (id) => {
    const existing = users.find(u => u.id === id);
    const updated = await userService.toggleUserAccess(id, existing);
    setUsers(prev =>
      prev.map(u => {
        if (u.id === id) {
          if (updated && updated.id && updated.access) {
            return updated;
          }
          const isActive = u.access === 'Active' && u.status === 'Active';
          return {
            ...u,
            membership_active: !isActive,
            access: isActive ? 'Inactive' : 'Active',
            status: isActive ? 'Disabled' : 'Active'
          };
        }
        return u;
      })
    );
    return updated;
  };

  const inviteUser = async (user) => {
    const res = await userService.inviteUser(user);
    setUsers(prev => [...prev, res]);
    return res;
  };

  const updateUserRole = async (id, newRole) => {
    const updated = await userService.updateUserRole(id, newRole);
    setUsers(prev =>
      prev.map(u => (u.id === id ? (updated && updated.id ? updated : { ...u, role: newRole }) : u))
    );
    return updated;
  };

  const deleteUser = async (id) => {
    await userService.deleteUser(id);
    setUsers(prev => prev.filter(u => u.id !== id));
  };

  const refreshUnreadAlerts = useCallback(async () => {
    if (useMock) {
      setUnreadAlertsCount(0);
      return 0;
    }
    try {
      const res = await alertService.getUnreadCount();
      const count = Number(res?.unread_count ?? 0);
      setUnreadAlertsCount(count);
      return count;
    } catch {
      return unreadAlertsCount;
    }
  }, [useMock, unreadAlertsCount]);

  // Notification target methods
  const toggleNotificationTarget = async (id) => {
    const existing = notificationTargets.find((t) => t.id === id);
    const currentEnabled = existing ? Boolean(existing.is_enabled ?? existing.enabled) : true;
    const res = await factoryService.toggleNotificationTarget(id, currentEnabled);
    if (res?.success) {
      const nextEnabled = res.is_enabled !== undefined ? Boolean(res.is_enabled) : !currentEnabled;
      setNotificationTargets(prev =>
        prev.map(t => (t.id === id ? { ...t, ...res, is_enabled: nextEnabled, enabled: nextEnabled } : t))
      );
    }
    return res;
  };

  const removeNotificationTarget = async (id) => {
    const res = await factoryService.removeNotificationTarget(id);
    if (res?.success) {
      setNotificationTargets(prev => prev.filter(t => t.id !== id));
    }
    return res;
  };

  const addNotificationTarget = async (target) => {
    const res = await factoryService.addNotificationTarget(target);
    if (res?.success) {
      setNotificationTargets(prev => [...prev, res]);
    }
    return res;
  };

  const markAlertAsRead = useCallback(async (alertId) => {
    if (!alertId) return null;
    const idStr = String(alertId);
    let wasUnread = false;
    setAlerts((prev) =>
      prev.map((al) => {
        if (String(al.id) === idStr) {
          if (!al.is_read) wasUnread = true;
          return { ...al, is_read: true, read_at: al.read_at || new Date().toISOString() };
        }
        return al;
      })
    );
    if (wasUnread) {
      setUnreadAlertsCount((c) => Math.max(0, c - 1));
    }
    try {
      const updated = await alertService.markAlertRead(alertId);
      if (updated?.id) {
        setAlerts((prev) => prev.map((al) => (String(al.id) === idStr ? { ...al, ...updated, is_read: true } : al)));
      }
      const res = await alertService.getUnreadCount().catch(() => null);
      if (typeof res?.unread_count === 'number') {
        setUnreadAlertsCount(res.unread_count);
      }
      return updated;
    } catch {
      return null;
    }
  }, []);

  const markAllAlertsAsRead = useCallback(async () => {
    const nowIso = new Date().toISOString();
    setAlerts((prev) => prev.map((al) => ({ ...al, is_read: true, read_at: al.read_at || nowIso })));
    setUnreadAlertsCount(0);
    // Also mark all currently open incident notifications read locally
    setReadIncidentIds((prev) => {
      const next = Array.from(new Set([...prev, ...(incidents || []).map((inc) => String(inc.id))]));
      try {
        localStorage.setItem(READ_INCIDENT_STORAGE_KEY, JSON.stringify(next.slice(-200)));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
    try {
      await alertService.markAllAlertsRead();
    } catch {
      // ignore if alerts API returns empty
    }
  }, [incidents]);

  const markIncidentNotificationRead = useCallback((incidentId) => {
    if (!incidentId) return;
    const idStr = String(incidentId);
    setReadIncidentIds((prev) => {
      if (prev.includes(idStr)) return prev;
      const next = [...prev, idStr].slice(-200);
      try {
        localStorage.setItem(READ_INCIDENT_STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

  // Factory Settings
  const updateFactorySettings = async (settings) => {
    const updated = await factoryService.updateFactorySettings(settings);
    setFactory(prev => ({ ...prev, ...(updated || settings) }));
    return updated;
  };

  return (
    <DataContext.Provider
      value={{
        factory,
        metrics,
        incidents,
        events,
        liveDetectionsByCamera,
        alerts,
        unreadAlertsCount,
        readIncidentIds,
        refreshUnreadAlerts,
        markAlertAsRead,
        markAllAlertsAsRead,
        markIncidentNotificationRead,
        createIncident,
        acknowledgeIncident,
        resolveIncident,
        cameras,
        toggleCamera,
        updateCamera,
        addCamera,
        sensors,
        toggleSensor,
        updateSensor,
        addSensor,
        rules,
        toggleRule,
        createRule,
        updateRule,
        deleteRule,
        users,
        toggleUserAccess,
        inviteUser,
        updateUserRole,
        deleteUser,
        notificationTargets,
        toggleNotificationTarget,
        removeNotificationTarget,
        addNotificationTarget,
        reports,
        updateFactorySettings,
        isLoading,
        syncError,
        lastSyncedAt,
        refreshData: syncServices
      }}
    >
      {children}
    </DataContext.Provider>
  );
}

export function useData() {
  const context = useContext(DataContext);
  if (!context) {
    throw new Error('useData must be used within a DataProvider');
  }
  return context;
}
