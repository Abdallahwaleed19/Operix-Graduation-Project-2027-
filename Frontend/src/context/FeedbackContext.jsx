import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { AlertTriangle, ArrowRight, BellRing, CheckCircle2, Info, ShieldAlert, Sparkles, User, X, XCircle } from 'lucide-react';

const FeedbackContext = createContext(null);

let toastIdCounter = 0;

export function FeedbackProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const [confirmState, setConfirmState] = useState(null);
  const resolverRef = useRef(null);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    ({
      type = 'info',
      variant = 'standard', // 'standard' | 'welcome' | 'alert'
      title = '',
      message = '',
      badge = '',
      meta = '',
      avatarUrl = null,
      initials = '',
      actionLabel = '',
      onAction = null,
      duration = 4800
    }) => {
      const id = ++toastIdCounter;
      const item = {
        id,
        type,
        variant,
        title,
        message,
        badge,
        meta,
        avatarUrl,
        initials,
        actionLabel,
        onAction,
        duration
      };
      setToasts((prev) => [...prev.slice(-3), item]);
      if (duration > 0) {
        setTimeout(() => {
          setToasts((prev) => prev.filter((t) => t.id !== id));
        }, duration);
      }
      return id;
    },
    []
  );

  const confirmAction = useCallback(
    ({
      title = 'Confirm Action',
      message = 'Are you sure you want to proceed?',
      confirmLabel = 'Confirm',
      cancelLabel = 'Cancel',
      tone = 'danger'
    }) =>
      new Promise((resolve) => {
        if (resolverRef.current) {
          resolverRef.current(false);
        }
        resolverRef.current = resolve;
        setConfirmState({ title, message, confirmLabel, cancelLabel, tone });
      }),
    []
  );

  const handleConfirmClose = useCallback((accepted) => {
    if (resolverRef.current) {
      resolverRef.current(accepted);
      resolverRef.current = null;
    }
    setConfirmState(null);
  }, []);

  useEffect(() => {
    if (!confirmState) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') handleConfirmClose(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [confirmState, handleConfirmClose]);

  const toastIcon = (toast) => {
    if (toast.variant === 'alert') {
      if (toast.type === 'error') return <ShieldAlert size={19} color="#F87171" />;
      if (toast.type === 'warning') return <BellRing size={19} color="#FBBF24" />;
      return <BellRing size={19} color="#22D3EE" />;
    }
    if (toast.type === 'success') return <CheckCircle2 size={18} color="#14D9A0" />;
    if (toast.type === 'error') return <XCircle size={18} color="#F87171" />;
    if (toast.type === 'warning') return <AlertTriangle size={18} color="#FBBF24" />;
    return <Info size={18} color="#22D3EE" />;
  };

  return (
    <FeedbackContext.Provider value={{ showToast, confirmAction, dismissToast }}>
      {children}

      {/* Floating Side Pop-Up Notification Stack */}
      {toasts.length > 0 && (
        <div className="operix-toast-stack" role="region" aria-label="Notifications">
          {toasts.map((toast) => {
            const isWelcome = toast.variant === 'welcome';
            const isAlert = toast.variant === 'alert';
            return (
              <div
                key={toast.id}
                className={`operix-toast toast-${toast.type} variant-${toast.variant} ${toast.onAction ? 'is-clickable' : ''}`}
                role={isAlert ? 'alert' : 'status'}
                onClick={
                  toast.onAction
                    ? () => {
                        dismissToast(toast.id);
                        toast.onAction();
                      }
                    : undefined
                }
              >
                {isWelcome ? (
                  <div className="operix-toast-avatar-ring">
                    <div className="operix-toast-avatar">
                      {toast.avatarUrl ? (
                        <img src={toast.avatarUrl} alt={toast.title || 'User'} className="operix-toast-avatar-img" />
                      ) : (
                        <span>{toast.initials || <User size={18} />}</span>
                      )}
                    </div>
                    <span className="operix-toast-online-dot" aria-hidden="true" />
                  </div>
                ) : (
                  <div className={`operix-toast-icon-box tone-${toast.type}`}>
                    {toastIcon(toast)}
                  </div>
                )}

                <div className="operix-toast-body">
                  {toast.badge && (
                    <div className={`operix-toast-badge tone-${isWelcome ? 'welcome' : toast.type}`}>
                      {isWelcome ? <Sparkles size={11} /> : <span className="operix-toast-badge-dot" />}
                      <span>{toast.badge}</span>
                    </div>
                  )}
                  {toast.title && <div className="operix-toast-title">{toast.title}</div>}
                  {toast.message && <div className="operix-toast-msg">{toast.message}</div>}
                  {toast.meta && <div className="operix-toast-meta">{toast.meta}</div>}

                  {toast.actionLabel && toast.onAction && (
                    <button
                      type="button"
                      className="operix-toast-action-btn"
                      onClick={(e) => {
                        e.stopPropagation();
                        dismissToast(toast.id);
                        toast.onAction();
                      }}
                    >
                      <span>{toast.actionLabel}</span>
                      <ArrowRight size={12} className="rtl-flip-icon" />
                    </button>
                  )}
                </div>

                <button
                  type="button"
                  className="operix-toast-close"
                  onClick={(e) => {
                    e.stopPropagation();
                    dismissToast(toast.id);
                  }}
                  aria-label="Dismiss notification"
                >
                  <X size={14} />
                </button>

                {toast.duration > 0 && (
                  <div
                    className="operix-toast-progress"
                    style={{ animationDuration: `${toast.duration}ms` }}
                    aria-hidden="true"
                  />
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* In-App Branded Confirmation Dialog */}
      {confirmState && (
        <div
          className="modal-overlay"
          role="dialog"
          aria-modal="true"
          aria-labelledby="operix-confirm-title"
          onClick={() => handleConfirmClose(false)}
        >
          <div
            className="modal-dialog operix-confirm-dialog"
            style={{ maxWidth: '430px' }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <div className={`operix-confirm-badge tone-${confirmState.tone}`}>
                  <AlertTriangle size={18} />
                </div>
                <h3 id="operix-confirm-title" className="modal-title">
                  {confirmState.title}
                </h3>
              </div>
              <button
                type="button"
                className="btn-icon"
                onClick={() => handleConfirmClose(false)}
                aria-label="Close confirmation dialog"
              >
                <X size={16} />
              </button>
            </div>

            <div className="modal-body" style={{ fontSize: '13.5px', color: 'var(--text-secondary)', lineHeight: 1.6 }}>
              {confirmState.message}
            </div>

            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => handleConfirmClose(false)}
              >
                {confirmState.cancelLabel}
              </button>
              <button
                type="button"
                className={`btn btn-sm ${confirmState.tone === 'danger' ? 'btn-danger-solid' : 'btn-primary'}`}
                onClick={() => handleConfirmClose(true)}
                autoFocus
              >
                {confirmState.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </FeedbackContext.Provider>
  );
}

export function useFeedback() {
  const ctx = useContext(FeedbackContext);
  if (!ctx) {
    return {
      showToast: () => {},
      confirmAction: async () => true,
      dismissToast: () => {}
    };
  }
  return ctx;
}
