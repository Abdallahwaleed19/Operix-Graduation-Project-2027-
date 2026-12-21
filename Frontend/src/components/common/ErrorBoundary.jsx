import React from 'react';

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('[ErrorBoundary] Unhandled UI render error:', error, errorInfo);
  }

  handleReset = () => {
    this.setState({ hasError: false, error: null });
  };

  handleReload = () => {
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          style={{
            minHeight: '100vh',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '2rem',
            background: 'var(--bg-primary, #f8fafc)',
            color: 'var(--text-primary, #0f172a)',
          }}
        >
          <div
            className="operix-card"
            style={{
              maxWidth: '480px',
              width: '100%',
              padding: '2rem',
              borderRadius: '12px',
              border: '1px solid var(--border-color, #e2e8f0)',
              background: 'var(--bg-card, #ffffff)',
              boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
              textAlign: 'center',
            }}
          >
            <h2 style={{ margin: '0 0 0.75rem', fontSize: '1.25rem', fontWeight: 700 }}>
              Something went wrong
            </h2>
            <p style={{ margin: '0 0 1.25rem', fontSize: '0.9rem', color: 'var(--text-muted, #64748b)' }}>
              An unexpected error occurred while rendering this view. You can retry without reloading or refresh the application.
            </p>
            {this.state.error?.message && (
              <div
                style={{
                  marginBottom: '1.25rem',
                  padding: '0.6rem 0.75rem',
                  borderRadius: '8px',
                  background: 'rgba(239, 68, 68, 0.08)',
                  color: '#b91c1c',
                  fontSize: '0.8rem',
                  fontFamily: 'monospace',
                  wordBreak: 'break-word',
                }}
              >
                {this.state.error.message}
              </div>
            )}
            <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'center' }}>
              <button type="button" className="btn btn-secondary" onClick={this.handleReset}>
                Try Again
              </button>
              <button type="button" className="btn btn-primary" onClick={this.handleReload}>
                Reload Page
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}

export default ErrorBoundary;
