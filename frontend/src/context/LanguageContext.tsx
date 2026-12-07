import { createContext, ReactNode, useContext, useEffect, useState } from 'react';
import { translations } from '@/i18n/translations';

export type Language = 'en' | 'ar';

type LanguageContextValue = {
  lang: Language;
  setLanguage: (language: Language) => void;
  t: (text: string) => string;
};

const STORAGE_KEY = 'vitae-language';
const LanguageContext = createContext<LanguageContextValue | null>(null);

function getInitialLanguage(): Language {
  const savedLanguage = window.localStorage.getItem(STORAGE_KEY);
  return savedLanguage === 'en' ? 'en' : 'ar';
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Language>(getInitialLanguage);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    window.localStorage.setItem(STORAGE_KEY, lang);
  }, [lang]);

  const setLanguage = (language: Language): void => setLang(language);
  const t = (text: string): string => lang === 'ar' ? translations[text] ?? text : text;

  return <LanguageContext.Provider value={{ lang, setLanguage, t }}>{children}</LanguageContext.Provider>;
}

export function useLanguage(): LanguageContextValue {
  const context = useContext(LanguageContext);
  if (!context) throw new Error('useLanguage must be used within LanguageProvider.');
  return context;
}