import React, { useState, useMemo } from 'react';
import AuthLayout from '../../components/layout/AuthLayout';
import { Link, useNavigate } from 'react-router-dom';
import {
  User,
  Mail,
  Lock,
  Eye,
  EyeOff,
  Building,
  LayoutGrid,
  Shield,
  Sliders,
  Eye as ViewerIcon,
  CheckCircle2,
  AlertCircle,
  KeyRound,
  ArrowRight,
  Info
} from 'lucide-react';
import Logo from '../../components/common/Logo';
import OperixGearLoader from '../../components/common/OperixGearLoader';
import { authService } from '../../services/authService';
import { API_CONFIG } from '../../services/apiClient';
import { useLanguage } from '../../context/LanguageContext';

const REGISTER_ROLES = [
  {
    code: 'factory_admin',
    label: 'Administrator',
    description: 'Manages authorized factory administration, users, and settings.',
    icon: Sliders,
    requiresInvitation: false
  },
  {
    code: 'factory_manager',
    label: 'Factory Manager',
    description: 'Monitors factory operations, performance, and approved analytics.',
    icon: LayoutGrid,
    requiresInvitation: false
  },
  {
    code: 'safety_supervisor',
    label: 'Safety Supervisor',
    description: 'Handles authorized safety operations, incidents, alerts, and evidence.',
    icon: Shield,
    requiresInvitation: false
  },
  {
    code: 'viewer',
    label: 'Viewer',
    description: 'Provides read-only access to authorized dashboards and information.',
    icon: ViewerIcon,
    requiresInvitation: false
  }
];

const UUID_REGEX = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function evaluatePasswordStrength(pwd) {
  if (!pwd) return { score: 0, label: '', color: 'var(--border-color)', pct: 0 };
  let score = 0;
  if (pwd.length >= 6) score += 1;
  if (pwd.length >= 10) score += 1;
  if (/[A-Z]/.test(pwd) && /[a-z]/.test(pwd)) score += 1;
  if (/[0-9]/.test(pwd) || /[^A-Za-z0-9]/.test(pwd)) score += 1;

  if (pwd.length < 6) {
    return { score: 1, label: 'Too short (min 6 characters)', color: '#EF4444', pct: 22 };
  }
  if (score <= 1) return { score: 1, label: 'Weak', color: '#EF4444', pct: 30 };
  if (score === 2) return { score: 2, label: 'Fair', color: '#F59E0B', pct: 55 };
  if (score === 3) return { score: 3, label: 'Good', color: '#0284C7', pct: 78 };
  return { score: 4, label: 'Strong', color: '#10B981', pct: 100 };
}

export default function RegisterPage() {
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [selectedRoleCode, setSelectedRoleCode] = useState('safety_supervisor');
  const [adminNoticeOpen, setAdminNoticeOpen] = useState(false);

  const [useCustomFactoryId, setUseCustomFactoryId] = useState(false);
  const [factoryId, setFactoryId] = useState('');
  const [agreed, setAgreed] = useState(true);

  const [touched, setTouched] = useState({});
  const [errorMsg, setErrorMsg] = useState('');
  const [registrationResult, setRegistrationResult] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const navigate = useNavigate();
  const { t, isArabic, tRole } = useLanguage();

  const strength = useMemo(() => evaluatePasswordStrength(password), [password]);

  const fieldErrors = useMemo(() => {
    const errs = {};
    if (touched.fullName && fullName.trim().length < 2) {
      errs.fullName = 'Full name must be at least 2 characters.';
    }
    if (touched.email && (!email.trim() || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()))) {
      errs.email = 'Please enter a valid work email address.';
    }
    if (touched.password && (password.length < 6 || password.length > 72)) {
      errs.password = 'Password must be between 6 and 72 characters.';
    }
    if (touched.confirmPassword && confirmPassword !== password) {
      errs.confirmPassword = 'Passwords do not match.';
    }
    if (touched.factoryId && useCustomFactoryId && factoryId.trim() && !UUID_REGEX.test(factoryId.trim())) {
      errs.factoryId = 'Enter a valid factory UUID or leave blank for the default factory.';
    }
    return errs;
  }, [touched, fullName, email, password, confirmPassword, useCustomFactoryId, factoryId]);

  const selectedRoleObj = REGISTER_ROLES.find((r) => r.code === selectedRoleCode) || REGISTER_ROLES[2];

  const handleRoleCardClick = (roleOption) => {
    if (roleOption.requiresInvitation) {
      setAdminNoticeOpen(true);
      return;
    }
    setAdminNoticeOpen(false);
    setSelectedRoleCode(roleOption.code);
  };

  const handleRegister = async (e) => {
    e.preventDefault();
    setTouched({
      fullName: true,
      email: true,
      password: true,
      confirmPassword: true,
      factoryId: true
    });
    setErrorMsg('');

    const cleanName = fullName.trim();
    const cleanEmail = email.trim();

    if (cleanName.length < 2) {
      setErrorMsg('Full name must be at least 2 characters.');
      return;
    }
    if (!cleanEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(cleanEmail)) {
      setErrorMsg('Please enter a valid work email address.');
      return;
    }
    if (password.length < 6 || password.length > 72) {
      setErrorMsg('Password must be between 6 and 72 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setErrorMsg('Passwords do not match.');
      return;
    }
    if (useCustomFactoryId && factoryId.trim() && !UUID_REGEX.test(factoryId.trim())) {
      setErrorMsg('Factory ID must be a valid UUID or left blank for the default workspace.');
      return;
    }
    if (!agreed) {
      setErrorMsg('You must agree to the Terms of use and Privacy policy.');
      return;
    }

    setIsLoading(true);
    try {
      const res = await authService.register({
        fullName: cleanName,
        email: cleanEmail,
        password,
        role: selectedRoleObj.label,
        factoryId: useCustomFactoryId ? factoryId.trim() : ''
      });

      if (res?.requiresVerification) {
        navigate('/verify-email', {
          state: {
            email: cleanEmail,
            role: selectedRoleObj.label
          }
        });
        return;
      }

      setRegistrationResult(res);
    } catch (err) {
      setErrorMsg(err.message || 'Registration failed. Please check your details and try again.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <AuthLayout
      badge={t('auth.register.badge')}
      title={t('auth.register.title')}
      subtitle={t('auth.register.subtitle')}
      type="register"
    >
      <div style={{ width: '100%', maxWidth: '560px' }}>
        <div className="auth-card wide">
          <div style={{ marginBottom: '1.5rem' }}>
            <div className="auth-mobile-logo" style={{ marginBottom: '1.25rem' }}>
              <Logo size={46} showText={true} />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
              <h2 style={{ fontSize: '24px', fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '-0.02em', marginBottom: '4px' }}>
                {t('auth.register.heading')}
              </h2>
              {API_CONFIG.useMock && (
                <span className="status-pill warning" style={{ fontSize: '11px' }}>
                  <span className="badge-dot" />
                  {t('common.mockMode')}
                </span>
              )}
            </div>
            <p style={{ fontSize: '13px', color: 'var(--text-muted)' }}>
              {t('auth.register.subheading')}
            </p>
          </div>

          {errorMsg && (
            <div
              role="alert"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                backgroundColor: 'var(--danger-bg)',
                border: '1px solid var(--danger-border)',
                borderRadius: 'var(--radius-md)',
                padding: '10px 14px',
                fontSize: '13px',
                color: 'var(--danger-text)',
                fontWeight: 600,
                marginBottom: '1.25rem'
              }}
            >
              <AlertCircle size={16} style={{ flexShrink: 0 }} />
              <span>{errorMsg}</span>
            </div>
          )}

          {registrationResult ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
              <div
                style={{
                  backgroundColor: 'var(--success-bg)',
                  border: '1px solid var(--success-border)',
                  borderRadius: 'var(--radius-md)',
                  padding: '1.25rem',
                  display: 'flex',
                  gap: '12px',
                  alignItems: 'flex-start'
                }}
              >
                <CheckCircle2 size={22} color="var(--success)" style={{ flexShrink: 0, marginTop: '2px' }} />
                <div>
                  <div style={{ fontWeight: 700, fontSize: '15px', color: 'var(--text-primary)', marginBottom: '4px' }}>
                    {t('auth.register.submittedTitle')}
                  </div>
                  <p style={{ fontSize: '13px', color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                    {registrationResult.message || t('auth.register.submittedFallback')}
                  </p>
                </div>
              </div>

              <div
                style={{
                  backgroundColor: 'var(--bg-card-subtle)',
                  border: '1px solid var(--border-color)',
                  borderRadius: 'var(--radius-md)',
                  padding: '1rem 1.15rem',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '8px',
                  fontSize: '13px'
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px' }}>
                  <span style={{ color: 'var(--text-muted)' }}>{isArabic ? 'البريد المقدم' : 'Applicant email'}</span>
                  <span style={{ fontWeight: 700 }}>{registrationResult.email || email}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px' }}>
                  <span style={{ color: 'var(--text-muted)' }}>{isArabic ? 'المصنع المعين' : 'Assigned factory'}</span>
                  <span style={{ fontWeight: 600 }}>{registrationResult.factory_name || (isArabic ? 'المصنع الافتراضي' : 'Default Factory')}</span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px' }}>
                  <span style={{ color: 'var(--text-muted)' }}>{isArabic ? 'الدور المطلوب' : 'Requested role'}</span>
                  <span className="font-mono" style={{ fontWeight: 600 }}>
                    {tRole(registrationResult.role || selectedRoleObj.code)}
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: '12px', alignItems: 'center' }}>
                  <span style={{ color: 'var(--text-muted)' }}>{isArabic ? 'حالة العضوية' : 'Membership status'}</span>
                  <span className="status-pill warning">
                    <span className="badge-dot" />
                    {isArabic ? 'بانتظار اعتماد المسؤول' : 'Pending Admin Approval'}
                  </span>
                </div>
              </div>

              <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
                <Link
                  to="/login"
                  state={{ email: registrationResult.email || email }}
                  className="btn btn-primary"
                  style={{ flex: 1, padding: '0.75rem', fontSize: '14px' }}
                >
                  <span>{isArabic ? 'الذهاب لتسجيل الدخول' : 'Go to Sign in'}</span>
                  <ArrowRight size={15} className="rtl-flip-icon" />
                </Link>
                <Link to="/accept-invite" className="btn btn-secondary" style={{ padding: '0.75rem 1rem', fontSize: '13px' }}>
                  {isArabic ? 'لديك رمز دعوة؟' : 'Have an invite token?'}
                </Link>
              </div>
            </div>
          ) : (
            <form onSubmit={handleRegister} noValidate>
              {/* Name & Email Row */}
              <div className="form-grid-2">
                <div className="form-group">
                  <label htmlFor="reg-fullname" className="form-label">{t('auth.register.fullName')}</label>
                  <div className="input-with-icon">
                    <User size={15} />
                    <input
                      id="reg-fullname"
                      type="text"
                      className="form-control"
                      placeholder={t('auth.register.fullNamePlaceholder')}
                      autoComplete="name"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      onBlur={() => setTouched((t) => ({ ...t, fullName: true }))}
                      aria-invalid={Boolean(fieldErrors.fullName)}
                      required
                    />
                  </div>
                  {fieldErrors.fullName && <div className="field-error-text">{fieldErrors.fullName}</div>}
                </div>

                <div className="form-group">
                  <label htmlFor="reg-email" className="form-label">{t('auth.workEmail')}</label>
                  <div className="input-with-icon">
                    <Mail size={15} />
                    <input
                      id="reg-email"
                      type="email"
                      className="form-control"
                      placeholder={t('auth.register.emailPlaceholder')}
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      onBlur={() => setTouched((t) => ({ ...t, email: true }))}
                      aria-invalid={Boolean(fieldErrors.email)}
                      required
                    />
                  </div>
                  {fieldErrors.email && <div className="field-error-text">{fieldErrors.email}</div>}
                </div>
              </div>

              {/* Password & Confirm Password Row */}
              <div className="form-grid-2">
                <div className="form-group">
                  <label htmlFor="reg-password" className="form-label">{t('auth.password')}</label>
                  <div className="input-with-icon">
                    <Lock size={15} />
                    <input
                      id="reg-password"
                      type={showPassword ? 'text' : 'password'}
                      className="form-control has-toggle"
                      placeholder={t('auth.register.passwordPlaceholder')}
                      autoComplete="new-password"
                      maxLength={72}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      onBlur={() => setTouched((t) => ({ ...t, password: true }))}
                      aria-invalid={Boolean(fieldErrors.password)}
                      required
                    />
                    <button
                      type="button"
                      className="password-toggle-btn"
                      onClick={() => setShowPassword((v) => !v)}
                      title={showPassword ? 'Hide password' : 'Show password'}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                    >
                      {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>

                  {password && (
                    <div>
                      <div className="password-strength-track">
                        <div
                          className="password-strength-fill"
                          style={{ width: `${strength.pct}%`, backgroundColor: strength.color }}
                        />
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: 'var(--text-muted)', marginTop: '3px' }}>
                        <span style={{ color: strength.color, fontWeight: 600 }}>
                          {isArabic
                            ? (strength.score <= 1 ? (password.length < 6 ? t('auth.register.strength.tooShort') : t('auth.register.strength.weak')) : strength.score === 2 ? t('auth.register.strength.fair') : strength.score === 3 ? t('auth.register.strength.good') : t('auth.register.strength.strong'))
                            : strength.label}
                        </span>
                        <span>{password.length}/72</span>
                      </div>
                    </div>
                  )}
                  {fieldErrors.password && <div className="field-error-text">{fieldErrors.password}</div>}
                </div>

                <div className="form-group">
                  <label htmlFor="reg-confirm-password" className="form-label">{t('auth.register.confirmPassword')}</label>
                  <div className="input-with-icon">
                    <Lock size={15} />
                    <input
                      id="reg-confirm-password"
                      type={showConfirmPassword ? 'text' : 'password'}
                      className="form-control has-toggle"
                      placeholder={t('auth.register.confirmPlaceholder')}
                      autoComplete="new-password"
                      maxLength={72}
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      onBlur={() => setTouched((t) => ({ ...t, confirmPassword: true }))}
                      aria-invalid={Boolean(fieldErrors.confirmPassword)}
                      required
                    />
                    <button
                      type="button"
                      className="password-toggle-btn"
                      onClick={() => setShowConfirmPassword((v) => !v)}
                      title={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                      aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                    >
                      {showConfirmPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                    </button>
                  </div>
                  {confirmPassword && confirmPassword === password && (
                    <div style={{ fontSize: '11px', color: '#10B981', fontWeight: 600, marginTop: '4px', display: 'flex', alignItems: 'center', gap: '4px' }}>
                      <CheckCircle2 size={12} /> {isArabic ? 'كلمات المرور متطابقة' : 'Passwords match'}
                    </div>
                  )}
                  {fieldErrors.confirmPassword && <div className="field-error-text">{fieldErrors.confirmPassword}</div>}
                </div>
              </div>

              {/* Factory Assignment Context */}
              <div className="form-group">
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.45rem', gap: '8px' }}>
                  <label htmlFor="reg-factory-id" className="form-label" style={{ margin: 0 }}>
                    {isArabic ? 'مساحة عمل المصنع' : 'Factory workspace'}
                  </label>
                  <button
                    type="button"
                    onClick={() => setUseCustomFactoryId((v) => !v)}
                    style={{ fontSize: '11.5px', fontWeight: 600, color: 'var(--primary)' }}
                  >
                    {useCustomFactoryId
                      ? (isArabic ? 'استخدام المصنع الافتراضي' : 'Use default workspace')
                      : (isArabic ? 'هل لديك معرّف مصنع مخصص؟' : 'Have a specific Factory ID?')}
                  </button>
                </div>

                {useCustomFactoryId ? (
                  <>
                    <div className="input-with-icon">
                      <Building size={15} />
                      <input
                        id="reg-factory-id"
                        type="text"
                        className="form-control font-mono"
                        placeholder={t('auth.register.factoryPlaceholder')}
                        value={factoryId}
                        onChange={(e) => setFactoryId(e.target.value)}
                        onBlur={() => setTouched((t) => ({ ...t, factoryId: true }))}
                        aria-invalid={Boolean(fieldErrors.factoryId)}
                      />
                    </div>
                    {fieldErrors.factoryId && <div className="field-error-text">{fieldErrors.factoryId}</div>}
                  </>
                ) : (
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '10px',
                      padding: '0.62rem 0.9rem',
                      borderRadius: 'var(--radius-md)',
                      backgroundColor: 'var(--bg-card-subtle)',
                      border: '1px solid var(--border-color)',
                      fontSize: '12.5px',
                      color: 'var(--text-secondary)'
                    }}
                  >
                    <Building size={15} color="var(--primary)" style={{ flexShrink: 0 }} />
                    <span>
                      {isArabic
                        ? 'يُعيَّن تلقائيًا إلى المصنع الرئيسي لمؤسستك فور اعتماد المسؤول'
                        : "Assigned automatically to your organization's primary factory upon admin approval"}
                    </span>
                  </div>
                )}
              </div>

              {/* Role Selection Cards (All 4 canonical roles) */}
              <div style={{ marginBottom: '1.15rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                  <label className="form-label" style={{ margin: 0 }}>{t('auth.register.selectRole')}</label>
                  <span style={{ fontSize: '11px', color: 'var(--text-light)', fontWeight: 600 }}>
                    {isArabic ? 'مطلوب · مُتحقَّق من الخادم' : 'Backend verified · Required'}
                  </span>
                </div>

                <div className="auth-role-grid" role="radiogroup" aria-label="Workspace role selection">
                  {REGISTER_ROLES.map((r) => {
                    const Icon = r.icon;
                    const isSelected = !r.requiresInvitation && selectedRoleCode === r.code;
                    return (
                      <button
                        key={r.code}
                        type="button"
                        role="radio"
                        aria-checked={isSelected}
                        aria-disabled={r.requiresInvitation}
                        onClick={() => handleRoleCardClick(r)}
                        className={`auth-role-card ${isSelected ? 'selected' : ''} ${r.requiresInvitation ? 'locked' : ''}`}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%', gap: '6px' }}>
                          <Icon size={16} color={isSelected ? 'var(--primary)' : 'var(--text-muted)'} />
                          {r.requiresInvitation ? (
                            <span className="auth-role-pill locked" style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                              <Lock size={10} />
                              {isArabic ? 'بدعوة فقط' : 'Invite Only'}
                            </span>
                          ) : isSelected ? (
                            <CheckCircle2 size={16} color="var(--primary)" />
                          ) : (
                            <span
                              style={{
                                width: '16px',
                                height: '16px',
                                borderRadius: '50%',
                                border: '1.5px solid var(--border-color)'
                              }}
                            />
                          )}
                        </div>

                        <div>
                          <div style={{ fontSize: '13px', fontWeight: 700, color: 'var(--text-primary)', marginBottom: '2px' }}>
                            {t(`auth.register.roles.${r.code}.label`, r.label)}
                          </div>
                          <div style={{ fontSize: '11px', color: 'var(--text-muted)', lineHeight: 1.35 }}>
                            {t(`auth.register.roles.${r.code}.desc`, r.description)}
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>

                {adminNoticeOpen && (
                  <div
                    style={{
                      marginTop: '10px',
                      padding: '10px 12px',
                      borderRadius: 'var(--radius-md)',
                      backgroundColor: 'var(--warning-bg)',
                      border: '1px solid var(--warning-border)',
                      color: 'var(--warning-text)',
                      fontSize: '12px',
                      display: 'flex',
                      alignItems: 'flex-start',
                      gap: '8px'
                    }}
                  >
                    <Info size={15} style={{ flexShrink: 0, marginTop: '2px' }} />
                    <div style={{ flex: 1 }}>
                      <strong>Administrator access requires authorization:</strong> For security,{' '}
                      <code className="font-mono">factory_admin</code> privileges cannot be self-assigned through public registration. Ask an existing Administrator to provision your account or{' '}
                      <Link to="/accept-invite" style={{ textDecoration: 'underline', fontWeight: 700 }}>
                        accept an invitation link
                      </Link>
                      .
                    </div>
                  </div>
                )}
              </div>

              {/* Admin approval info banner */}
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '10px',
                  padding: '10px 14px',
                  borderRadius: 'var(--radius-md)',
                  backgroundColor: 'var(--bg-card-subtle)',
                  border: '1px solid var(--border-color)',
                  fontSize: '12px',
                  color: 'var(--text-secondary)',
                  marginBottom: '1.15rem'
                }}
              >
                <Shield size={15} color="var(--primary)" style={{ flexShrink: 0 }} />
                <span>
                  {isArabic
                    ? 'تبقى الطلبات في حالة قيد الانتظار حتى يفعّل مسؤول المصنع عضويتك.'
                    : 'Requests enter pending status until your factory administrator activates your membership.'}
                </span>
              </div>

              {/* Terms checkbox */}
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '1.35rem' }}>
                <input
                  type="checkbox"
                  id="terms"
                  checked={agreed}
                  onChange={(e) => setAgreed(e.target.checked)}
                  style={{ width: '16px', height: '16px', accentColor: 'var(--primary)' }}
                  required
                />
                <label htmlFor="terms" style={{ fontSize: '12.5px', color: 'var(--text-secondary)' }}>
                  {t('auth.register.agreeTerms')}
                </label>
              </div>

              <button
                type="submit"
                disabled={isLoading}
                className={`btn btn-primary operix-auth-submit ${isLoading ? 'is-loading' : ''}`}
                style={{ width: '100%', padding: '0.78rem', fontSize: '14px', borderRadius: 'var(--radius-md)' }}
              >
                {isLoading ? (
                  <>
                    <OperixGearLoader size={30} />
                    <span>{t('auth.register.submitting')}</span>
                  </>
                ) : (
                  <>
                    <span>{t('auth.register.submitBtn')}</span>
                    <ArrowRight size={15} className="rtl-flip-icon" />
                  </>
                )}
              </button>

              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  marginTop: '1.25rem',
                  fontSize: '12.5px',
                  color: 'var(--text-muted)',
                  flexWrap: 'wrap',
                  gap: '8px'
                }}
              >
                <span>
                  {t('auth.register.alreadyHaveAccount')}{' '}
                  <Link to="/login" style={{ color: 'var(--primary)', fontWeight: 700 }}>
                    {t('auth.register.signInHere')}
                  </Link>
                </span>
                <Link
                  to="/accept-invite"
                  style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', color: 'var(--text-secondary)', fontWeight: 600 }}
                >
                  <KeyRound size={13} />
                  <span>{isArabic ? 'قبول رمز الدعوة' : 'Accept invite token'}</span>
                </Link>
              </div>
            </form>
          )}
        </div>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '6px',
            fontSize: '11.5px',
            color: 'var(--text-light)',
            marginTop: '1.15rem'
          }}
        >
          <Shield size={13} />
          <span>{isArabic ? 'تُفرض الأدوار والصلاحيات بدقة عبر خادم أوبيريكس' : 'Role assignments and access are strictly enforced by the Operix backend'}</span>
        </div>
      </div>
    </AuthLayout>
  );
}
