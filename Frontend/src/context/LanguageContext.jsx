import React, { createContext, useContext, useEffect, useState, useCallback } from 'react';
import {
  TRANSLATIONS,
  translateStatusValue,
  translateSeverityValue,
  translateRoleValue
} from '../i18n/translations';

const LanguageContext = createContext();

const STORAGE_KEY = 'operix_lang';

function getNestedValue(obj, key) {
  if (!obj || !key) return undefined;
  if (Object.prototype.hasOwnProperty.call(obj, key)) return obj[key];
  const parts = String(key).split('.');
  let cur = obj;
  for (const part of parts) {
    if (cur && typeof cur === 'object' && Object.prototype.hasOwnProperty.call(cur, part)) {
      cur = cur[part];
    } else {
      return undefined;
    }
  }
  return typeof cur === 'string' ? cur : undefined;
}

export function LanguageProvider({ children }) {
  const [lang, setLangState] = useState(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      return saved === 'ar' || saved === 'en' ? saved : 'en';
    } catch {
      return 'en';
    }
  });

  useEffect(() => {
    const dir = lang === 'ar' ? 'rtl' : 'ltr';
    if (typeof document !== 'undefined') {
      document.documentElement.lang = lang;
      document.documentElement.dir = dir;
      document.documentElement.setAttribute('data-lang', lang);
    }
    try {
      localStorage.setItem(STORAGE_KEY, lang);
    } catch {
      // Ignore storage errors in restricted environments
    }
  }, [lang]);

  const toggleLanguage = useCallback(() => {
    setLangState((prev) => (prev === 'ar' ? 'en' : 'ar'));
  }, []);

  const setLanguage = useCallback((nextLang) => {
    if (nextLang === 'ar' || nextLang === 'en') {
      setLangState(nextLang);
    }
  }, []);

  const t = useCallback(
    (key, fallbackOrVars) => {
      const dict = TRANSLATIONS[lang] || TRANSLATIONS.en;
      const enDict = TRANSLATIONS.en;
      let text = getNestedValue(dict, key) ?? getNestedValue(enDict, key);

      if (text === undefined) {
        text = typeof fallbackOrVars === 'string' ? fallbackOrVars : key;
      }

      if (fallbackOrVars && typeof fallbackOrVars === 'object') {
        for (const [k, v] of Object.entries(fallbackOrVars)) {
          text = text.replace(new RegExp(`\\{\\{${k}\\}\\}`, 'g'), String(v ?? ''));
        }
      }

      return text;
    },
    [lang]
  );

  const tStatus = useCallback((val) => translateStatusValue(val, lang), [lang]);
  const tSeverity = useCallback((val) => translateSeverityValue(val, lang), [lang]);
  const tRole = useCallback((val) => translateRoleValue(val, lang), [lang]);

  return (
    <LanguageContext.Provider
      value={{
        lang,
        isArabic: lang === 'ar',
        isRtl: lang === 'ar',
        toggleLanguage,
        setLanguage,
        t,
        tStatus,
        tSeverity,
        tRole
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return context;
}
