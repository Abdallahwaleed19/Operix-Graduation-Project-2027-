import React from 'react';
import Navbar from '../../components/common/Navbar';
import IndustrialPageBanner from '../../components/common/IndustrialPageBanner';
import { useNavigate } from 'react-router-dom';
import { ShieldAlert, ArrowLeft } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

export default function AccessDeniedPage() {
  const navigate = useNavigate();
  const { role } = useAuth();

  return (
    <>
      <Navbar
        title="Access Restricted"
        subtitle="403 · Insufficient role permissions"
      />

      <div className="page-container page-content">
        <IndustrialPageBanner
          theme="security"
          compact
          title="Access Restricted (403)"
          description="Your current role lacks authorization for this administrative or device configuration section."
        />

        <div className="access-denied-container">
          <div className="access-denied-box">
            <div className="access-denied-code">
              <ShieldAlert size={28} />
            </div>

            <h2 style={{ fontSize: '20px', fontWeight: 800, color: 'var(--text-primary)', letterSpacing: '-0.02em' }}>
              You don't have permission to open this area
            </h2>

            <p style={{ fontSize: '13.5px', color: 'var(--text-muted)', lineHeight: 1.6, maxWidth: '380px' }}>
              Your current role (<strong>{role || 'Viewer'}</strong>) does not have authorization for this administrative or configuration route. Contact your Factory Administrator if you need elevated permissions.
            </p>

            <div style={{ display: 'flex', gap: '12px', marginTop: '0.75rem', width: '100%', justifyContent: 'center' }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => navigate('/')}
              >
                <ArrowLeft size={15} />
                Back to Dashboard
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
