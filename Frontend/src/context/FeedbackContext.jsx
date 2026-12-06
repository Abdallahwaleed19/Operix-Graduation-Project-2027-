import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';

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
    ({ type = 'info', title = '', message = '', duration = 4200 }) => {
      const id = ++toastIdCounter;
      setToasts((prev) => [...prev.slice(-3), { id, type, title, message }]);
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

  const toastIcon = (type) => {
    if (type === 'success') return <CheckCircle2 size={18} color="#22C55E" />;
    if (type === 'error') return <XCircle size={18} color="#EF4444" />;
    if (type === 'warning') return <AlertTriangle size={18} color="#F59E0B" />;
    return <Info size={18} color="#22D3EE" />;
  };

  return (
    <FeedbackContext.Provider value={{ showToast, confirmAction, dismissToast }}>
      {children}

      {/* In-App Toast Notification Stack */}
      {toasts.length > 0 && (
        <div className="operix-toast-stack" role="region" aria-label="Notifications">
          {toasts.map((toast) => (
            <div key={toast.id} className={`operix-toast toast-${toast.type}`} role="status">
              <div className="operix-toast-icon">{toastIcon(toast.type)}</div>
              <div className="operix-toast-body">
                {toast.title && <div className="operix-toast-title">{toast.title}</div>}
                {toast.message && <div className="operix-toast-msg">{toast.message}</div>}
              </div>
              <button
                type="button"
                className="operix-toast-close"
                onClick={() => dismissToast(toast.id)}
                aria-label="Dismiss notification"
              >
                <X size={14} />
              </button>
            </div>
          ))}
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
