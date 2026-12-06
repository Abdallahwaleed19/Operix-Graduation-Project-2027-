import React from 'react';
import { useLanguage } from '../../context/LanguageContext';

export default function IdleTimeChart({ bySeverity = null, totalIncidents = 0 }) {
  const { isArabic, tSeverity } = useLanguage();
  const rows = bySeverity
    ? [
        { name: tSeverity('Critical'), count: Number(bySeverity.critical || 0), color: '#DC2626' },
        { name: tSeverity('High'), count: Number(bySeverity.high || 0), color: '#EF4444' },
        { name: tSeverity('Medium'), count: Number(bySeverity.medium || 0), color: '#F59E0B' },
        { name: tSeverity('Low'), count: Number(bySeverity.low || 0), color: '#10B981' }
      ]
    : [];

  if (rows.length === 0 || totalIncidents === 0) {
    return (
      <div className="empty-state-box" style={{ height: '230px', marginTop: '1rem' }}>
        <span>{isArabic ? 'لا توجد بيانات توزيع خطورة في هذه الفترة.' : 'No severity distribution data recorded for this period.'}</span>
      </div>
    );
  }

  return (
    <div style={{ width: '100%', marginTop: '1.25rem', display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
      {rows.map((z) => {
        const pct = totalIncidents > 0 ? Math.round((z.count / totalIncidents) * 100) : 0;
        return (
          <div key={z.name} style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', fontWeight: 600 }}>
              <span style={{ color: 'var(--text-primary)' }}>{z.name}</span>
              <span style={{ color: 'var(--text-secondary)' }}>
                {z.count} ({pct}%)
              </span>
            </div>

            <div style={{ width: '100%', height: '8px', backgroundColor: 'var(--border-subtle)', borderRadius: '9999px', overflow: 'hidden' }}>
              <div
                style={{
                  width: `${pct}%`,
                  height: '100%',
                  backgroundColor: z.color,
                  borderRadius: '9999px',
                  transition: 'width 0.4s ease'
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
