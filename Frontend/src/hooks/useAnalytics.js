import { useState, useEffect, useCallback } from 'react';
import { analyticsService } from '../services';

export function useAnalytics(periodHours = 168) {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await analyticsService.getSummary({ periodHours });
      setSummary(data || null);
    } catch (err) {
      setError(err?.message || 'Failed to load workforce analytics.');
    } finally {
      setLoading(false);
    }
  }, [periodHours]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  return {
    summary,
    loading,
    error,
    reload: loadData
  };
}

export default useAnalytics;
