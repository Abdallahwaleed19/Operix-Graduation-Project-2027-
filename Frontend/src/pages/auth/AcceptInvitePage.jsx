import React, { useState } from 'react';
import AuthLayout from '../../components/layout/AuthLayout';
import { Link, useSearchParams } from 'react-router-dom';
import { Lock, Eye, EyeOff, CheckCircle, AlertCircle, KeyRound } from 'lucide-react';
import { authService } from '../../services/authService';
import { useLanguage } from '../../context/LanguageContext';
import Logo from '../../components/common/Logo';

export default function AcceptInvitePage() {
  const [searchParams] = useSearchParams();
  const { t } = useLanguage();
  const [token, setToken] = useState(searchParams.get('token') || '');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successData, setSuccessData] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrorMsg('');

    if (!token.trim()) {
      setErrorMsg('Invitation token is missing. Please open the link from your email.');
      return;
    }
    if (password.length < 6) {
      setErrorMsg('Password must be at least 6 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setErrorMsg('Passwords do not match.');
      return;
    }

    setIsLoading(true);
    try {
      const res = await authService.acceptInvite({ token: token.trim(), password });
      setSuccessData(res);
    } catch (err) {
      setErrorMsg(err.message || 'Invalid or expired invitation link.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthLayout
      badge={t('auth.invite.badge')}
      title={t('auth.invite.title')}
      subtitle={t('auth.invite.subtitle')}
      type="forgot"
    >
      <div className="auth-card" style={{ maxWidth: '420px', width: '100%' }}>
        <div style={{ marginBottom: '1.5rem', textAlign: 'center' }}>
          <Logo />
          <h2 style={{ marginTop: '1rem', fontSize: '1.35rem', fontWeight: 700, color: 'var(--text-primary)' }}>
            {t('auth.invite.heading')}
          </h2>
          <p style={{ fontSize: '13px', color: 'var(--text-muted)', marginTop: '0.25rem' }}>
            {t('auth.invite.subheading')}
          </p>
        </div>

        {successData ? (
          <div style={{ textAlign: 'center', padding: '1rem 0' }}>
            <CheckCircle size={44} color="#16a34a" style={{ margin: '0 auto 0.75rem' }} />
            <h3 style={{ fontSize: '1.1rem', fontWeight: 700, color: 'var(--text-primary)' }}>
              {t('auth.invite.activatedHeading')}
            </h3>
            <p style={{ fontSize: '13px', color: 'var(--text-secondary)', margin: '0.5rem 0 1.25rem' }}>
              {successData.message || t('auth.invite.activatedHeading')}
            </p>
            <Link to="/login" className="btn btn-primary" style={{ width: '100%', display: 'inline-block', textAlign: 'center' }}>
              {t('auth.invite.signInOperix')}
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit}>
            {errorMsg && (
              <div style={{
                display: 'flex', alignItems: 'center', gap: '8px',
                padding: '10px 12px', marginBottom: '1rem', borderRadius: '8px',
                backgroundColor: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)',
                color: '#EF4444', fontSize: '13px'
              }}>
                <AlertCircle size={16} />
                <span>{errorMsg}</span>
              </div>
            )}

            {!searchParams.get('token') && (
              <div className="form-group">
                <label className="form-label">Invitation Token</label>
                <div className="input-with-icon">
                  <KeyRound size={15} />
                  <input
                    type="text"
                    className="form-control font-mono"
                    placeholder="Paste token from email"
                    value={token}
                    onChange={(e) => setToken(e.target.value)}
                    required
                  />
                </div>
              </div>
            )}

            <div className="form-group">
              <label className="form-label">New Password</label>
              <div className="input-with-icon">
                <Lock size={15} />
                <input
                  type={showPassword ? 'text' : 'password'}
                  className="form-control has-toggle"
                  placeholder="At least 6 characters"
                  autoComplete="new-password"
                  maxLength={72}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowPassword(!showPassword)}
                  title={showPassword ? 'Hide password' : 'Show password'}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">Confirm Password</label>
              <div className="input-with-icon">
                <Lock size={15} />
                <input
                  type={showPassword ? 'text' : 'password'}
                  className="form-control"
                  placeholder="Repeat your password"
                  autoComplete="new-password"
                  maxLength={72}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
              </div>
            </div>

            <button type="submit" className="btn btn-primary" style={{ width: '100%', marginTop: '0.5rem' }} disabled={isLoading}>
              {isLoading ? t('auth.invite.activating') : t('auth.invite.activateBtn')}
            </button>

            <div style={{ textAlign: 'center', marginTop: '1rem', fontSize: '13px' }}>
              <Link to="/login" style={{ color: 'var(--accent-primary)' }}>
                {t('common.backToSignIn')}
              </Link>
            </div>
          </form>
        )}
      </div>
    </AuthLayout>
  );
}
