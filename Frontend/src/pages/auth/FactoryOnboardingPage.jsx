import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AuthLayout from '../../components/layout/AuthLayout';
import OperixGearLoader from '../../components/common/OperixGearLoader';
import { useLanguage } from '../../context/LanguageContext';
import { onboardingService } from '../../services';
import { Building2, Mail, Lock, User, Globe, CheckCircle2, AlertCircle, ArrowRight } from 'lucide-react';

export default function FactoryOnboardingPage() {
  const { isArabic } = useLanguage();
  const navigate = useNavigate();

  const [plans, setPlans] = useState([
    { code: 'starter', name: 'Starter Plant', currency: 'EGP', price_monthly_egp: 3500, max_cameras: 4, max_models: 3 },
    { code: 'growth', name: 'Growth Industrial', currency: 'EGP', price_monthly_egp: 12000, max_cameras: 16, max_models: 10 },
    { code: 'enterprise', name: 'Enterprise Global', currency: 'EGP', price_monthly_egp: 35000, max_cameras: 100, max_models: 50 }
  ]);
  const [regions, setRegions] = useState([
    { code: 'eu-central', label: 'Europe Central (Frankfurt / Stockholm)' },
    { code: 'me-central', label: 'Middle East & North Africa (Cairo / UAE)' },
    { code: 'us-east', label: 'US East (N. Virginia)' }
  ]);

  const [factoryName, setFactoryName] = useState('');
  const [adminName, setAdminName] = useState('');
  const [adminEmail, setAdminEmail] = useState('');
  const [adminPassword, setAdminPassword] = useState('');
  const [selectedPlan, setSelectedPlan] = useState('growth');
  const [mediaRegion, setMediaRegion] = useState('me-central');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    onboardingService
      .getPublicPlans()
      .then((res) => {
        if (res?.plans?.length) setPlans(res.plans);
        if (res?.regions?.length) setRegions(res.regions);
      })
      .catch(() => {});
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await onboardingService.registerFactory({
        factory_name: factoryName.trim(),
        admin_full_name: adminName.trim(),
        admin_email: adminEmail.trim(),
        admin_password: adminPassword,
        subscription_plan: selectedPlan,
        media_region: mediaRegion,
        timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
      });

      if (res?.access_token && res?.user) {
        localStorage.setItem('operix_token', res.access_token);
        const sessionObj = {
          token: res.access_token,
          accessToken: res.access_token,
          refreshToken: res.refresh_token,
          user: {
            ...res.user,
            name: res.user.full_name,
            factory: res.factory?.name || res.user.factory_name
          }
        };
        localStorage.setItem('operix_auth_session', JSON.stringify(sessionObj));
        sessionStorage.setItem('operix_login_splash', '1');
        sessionStorage.setItem('operix_welcome_popup', '1');
        window.location.href = '/dashboard';
        return;
      }
      navigate('/login');
    } catch (err) {
      setErrorMsg(err.message || 'Factory onboarding failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthLayout>
      <div className="auth-card auth-card-enter" style={{ maxWidth: '540px', width: '100%' }}>
        <h2 className="auth-card-title">
          {isArabic ? 'تسجيل مصنع جديد على Operix' : 'Launch Your Factory on Operix'}
        </h2>
        <p className="auth-card-sub">
          {isArabic
            ? 'إنشاء مساحة عمل معزولة بالكامل (FORCE RLS) مع صلاحيات المدير وقواعد السلامة الأساسية في ثوانٍ.'
            : 'Provision an isolated multi-tenant workspace (FORCE RLS), admin RBAC, and starter safety rules in seconds.'}
        </p>

        {errorMsg && (
          <div className="inline-feedback-banner error" style={{ marginBottom: '1rem' }}>
            <AlertCircle size={15} />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {/* Subscription Tier Selector */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px' }}>
            {plans.map((p) => {
              const active = selectedPlan === p.code;
              return (
                <button
                  key={p.code}
                  type="button"
                  onClick={() => setSelectedPlan(p.code)}
                  style={{
                    padding: '10px 8px',
                    borderRadius: '10px',
                    textAlign: 'start',
                    cursor: 'pointer',
                    border: active ? '1.5px solid var(--primary)' : '1px solid var(--border-color)',
                    backgroundColor: active ? 'var(--bg-active-nav)' : 'var(--bg-card-subtle)',
                    color: 'var(--text-primary)'
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: '12.5px', display: 'flex', justifyContent: 'space-between' }}>
                    <span>{p.name.split(' ')[0]}</span>
                    {active && <CheckCircle2 size={13} color="var(--primary)" />}
                  </div>
                  <div style={{ fontSize: '13.5px', fontWeight: 800, color: 'var(--primary)', margin: '2px 0' }}>
                    {Number(p.price_monthly_egp ?? 0).toLocaleString()} {isArabic ? 'ج.م/شهر' : 'EGP/mo'}
                  </div>
                  <div style={{ fontSize: '10.5px', color: 'var(--text-muted)' }}>
                    {p.max_cameras} cams · {p.max_models} AI models
                  </div>
                </button>
              );
            })}
          </div>

          <div className="form-group">
            <label className="form-label">{isArabic ? 'اسم المصنع / الشركة' : 'Factory / Company Name'}</label>
            <div className="input-icon-wrapper">
              <Building2 size={15} />
              <input className="form-control" placeholder="e.g. Delta Steel Industries" value={factoryName} onChange={(e) => setFactoryName(e.target.value)} required />
            </div>
          </div>

          <div className="form-grid-2">
            <div className="form-group">
              <label className="form-label">{isArabic ? 'اسم المدير المسؤول' : 'Administrator Name'}</label>
              <div className="input-icon-wrapper">
                <User size={15} />
                <input className="form-control" placeholder="Ahmed Hassan" value={adminName} onChange={(e) => setAdminName(e.target.value)} required />
              </div>
            </div>
            <div className="form-group">
              <label className="form-label">{isArabic ? 'منطقة البث المباشر' : 'MediaMTX Streaming Region'}</label>
              <div className="input-icon-wrapper">
                <Globe size={15} />
                <select className="form-control form-select" value={mediaRegion} onChange={(e) => setMediaRegion(e.target.value)}>
                  {regions.map((r) => (
                    <option key={r.code} value={r.code}>{r.label}</option>
                  ))}
                </select>
              </div>
            </div>
          </div>

          <div className="form-group">
            <label className="form-label">{isArabic ? 'بريد العمل (Admin Email)' : 'Work Email'}</label>
            <div className="input-icon-wrapper">
              <Mail size={15} />
              <input type="email" className="form-control" placeholder="admin@factory.com" value={adminEmail} onChange={(e) => setAdminEmail(e.target.value)} required />
            </div>
          </div>

          <div className="form-group">
            <label className="form-label">{isArabic ? 'كلمة المرور' : 'Password (min 8 chars)'}</label>
            <div className="input-icon-wrapper">
              <Lock size={15} />
              <input type="password" minLength={8} className="form-control" placeholder="••••••••" value={adminPassword} onChange={(e) => setAdminPassword(e.target.value)} required />
            </div>
          </div>

          <button type="submit" disabled={loading} className="btn btn-primary operix-auth-submit" style={{ width: '100%', padding: '0.78rem' }}>
            {loading ? (
              <>
                <OperixGearLoader size={28} />
                <span>{isArabic ? 'جارٍ إنشاء مساحة المصنع...' : 'Provisioning factory workspace...'}</span>
              </>
            ) : (
              <>
                <span>{isArabic ? 'إنشاء المصنع والبدء فوراً' : 'Create Factory & Launch'}</span>
                <ArrowRight size={15} />
              </>
            )}
          </button>

          <div style={{ textAlign: 'center', fontSize: '13px', color: 'var(--text-muted)', marginTop: '6px' }}>
            {isArabic ? 'لديك مصنع مسجل بالفعل؟' : 'Already have a workspace?'}{' '}
            <Link to="/login" style={{ color: 'var(--primary)', fontWeight: 700 }}>
              {isArabic ? 'تسجيل الدخول' : 'Sign in'}
            </Link>
          </div>
        </form>
      </div>
    </AuthLayout>
  );
}
