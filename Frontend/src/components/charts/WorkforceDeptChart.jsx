import React from 'react';
import { useLanguage } from '../../context/LanguageContext';

const TYPE_LABELS_EN = {
  ppe_violation: 'PPE',
  restricted_zone_intrusion: 'Zone',
  potential_fatigue: 'Fatigue',
  fall: 'Fall',
  fire: 'Fire',
  smoke: 'Smoke',
  temperature_anomaly: 'Temp',
  source_failure: 'Source'
};

const TYPE_LABELS_AR = {
  ppe_violation: 'معدات وقاية',
  restricted_zone_intrusion: 'منطقة محظورة',
  potential_fatigue: 'إرهاق',
  fall: 'سقوط',
  fire: 'حريق',
  smoke: 'دخان',
  temperature_anomaly: 'حرارة',
  source_failure: 'عطل مصدر'
};

export default function WorkforceDeptChart({ byType = null, totalIncidents = 0 }) {
  const { isArabic } = useLanguage();
  const labels = isArabic ? TYPE_LABELS_AR : TYPE_LABELS_EN;
  const entries = byType
    ? Object.entries(byType).map(([key, count]) => ({
        key,
        name: labels[key] || key.replace(/_/g, ' '),
        count: Number(count || 0)
      }))
    : [];

  const nonZero = entries.some((e) => e.count > 0);
  if (entries.length === 0 || !nonZero) {
    return (
      <div className="empty-state-box" style={{ height: '230px', marginTop: '1rem' }}>
        <span>{isArabic ? 'لا توجد قياسات لفئات الحوادث في هذه الفترة.' : 'No incident category metrics recorded for this period.'}</span>
      </div>
    );
  }

  const maxVal = Math.max(...entries.map((e) => e.count), 1);

  return (
    <div style={{ width: '100%', marginTop: '1rem' }}>
      <div style={{ display: 'flex', height: '200px', alignItems: 'flex-end', gap: '12px', paddingInlineStart: '34px', position: 'relative' }}>
        <div style={{ position: 'absolute', insetInlineStart: 0, top: 0, bottom: 0, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', fontSize: '11px', color: 'var(--text-light)', width: '28px' }}>
          <span>{maxVal}</span>
          <span>{Math.round(maxVal * 0.5)}</span>
          <span>0</span>
        </div>

        <div style={{ position: 'absolute', insetInlineStart: '35px', insetInlineEnd: 0, top: 0, borderTop: '1px solid var(--border-subtle)' }} />
        <div style={{ position: 'absolute', insetInlineStart: '35px', insetInlineEnd: 0, top: '50%', borderTop: '1px solid var(--border-subtle)' }} />
        <div style={{ position: 'absolute', insetInlineStart: '35px', insetInlineEnd: 0, bottom: 0, borderTop: '1px solid var(--border-subtle)' }} />

        <div style={{ display: 'flex', width: '100%', height: '100%', alignItems: 'flex-end', justifyContent: 'space-around', zIndex: 1, gap: '6px' }}>
          {entries.map((d) => {
            const pct = Math.max(d.count > 0 ? 6 : 0, Math.round((d.count / maxVal) * 100));
            return (
              <div key={d.key} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1, maxWidth: '48px', height: '100%', justifyContent: 'flex-end' }}>
                <span style={{ fontSize: '11px', fontWeight: 700, color: 'var(--text-secondary)', marginBottom: '4px' }}>
                  {d.count}
                </span>
                <div
                  title={`${d.name}: ${d.count}`}
                  style={{
                    width: '100%',
                    height: `${pct}%`,
                    background: 'linear-gradient(180deg, #22D3EE 0%, #0891B2 100%)',
                    borderRadius: '6px 6px 0 0',
                    transition: 'height 0.4s cubic-bezier(0.16, 1, 0.3, 1)'
                  }}
                />
              </div>
            );
          })}
        </div>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-around', paddingInlineStart: '34px', marginTop: '10px', fontSize: '11px', color: 'var(--text-secondary)', fontWeight: 600, gap: '6px' }}>
        {entries.map((d) => (
          <span key={d.key} style={{ flex: 1, maxWidth: '48px', textAlign: 'center', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
            {d.name}
          </span>
        ))}
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid var(--border-subtle)', fontSize: '12px' }}>
        <span style={{ color: 'var(--text-muted)' }}>{isArabic ? 'إجمالي الحوادث في الفترة' : 'Total incidents in window'}</span>
        <span style={{ fontWeight: 800, color: 'var(--text-primary)', fontSize: '14px' }}>{totalIncidents}</span>
      </div>
    </div>
  );
}
