import React from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useNavigate } from 'react-router-dom';
import { ShieldAlert, ArrowLeft } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { useLanguage } from '../../context/LanguageContext';

export default function AccessDeniedPage() {
  const navigate = useNavigate();
  const { role } = useAuth();
  const { t, tRole } = useLanguage();

  return (
    <>
      <Navbar
        title={t('accessDenied.title')}
        subtitle={t('accessDenied.subtitle')}
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="security"
          compact
          title={t('accessDenied.bannerTitle')}
          description={t('accessDenied.bannerDesc')}
        />

        <div className="access-denied-container">
          <div className="access-denied-box">
            <div className="access-denied-code">
              <ShieldAlert size={28} />
            </div>

            <h2 style={{ fontSize: '20px', fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '-0.02em' }}>
              {t('accessDenied.heading')}
            </h2>

            <p style={{ fontSize: '13.5px', color: 'var(--text-muted)', lineHeight: 1.6, maxWidth: '380px' }}>
              {t('accessDenied.body', { role: tRole(role || 'Viewer') })}
            </p>

            <div style={{ display: 'flex', gap: '12px', marginTop: '0.75rem', width: '100%', justifyContent: 'center' }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => navigate('/')}
              >
                <ArrowLeft size={15} className="rtl-flip-icon" />
                {t('accessDenied.backBtn')}
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
