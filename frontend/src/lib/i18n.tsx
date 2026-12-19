"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { dir, isLocale, LOCALES, type Locale, SPEECH_TAGS, translate, type TKey } from "@/i18n";

type Ctx = {
  locale: Locale;
  dir: "ltr" | "rtl";
  setLocale: (l: Locale) => void;
  t: (key: TKey, vars?: Record<string, string | number>) => string;
  speechTag: string;
  formatDate: (iso: string | null | undefined, opts?: Intl.DateTimeFormatOptions) => string;
  formatPercent: (v: number | null | undefined) => string;
};

const I18nContext = createContext<Ctx | null>(null);

function initialLocale(): Locale {
  if (typeof window === "undefined") return "en";
  const saved = localStorage.getItem("pp_locale");
  if (isLocale(saved)) return saved;
  const nav = navigator.language?.slice(0, 2);
  return isLocale(nav) ? nav : "en";
}

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>("en");

  useEffect(() => {
    // Read the saved locale after mount so server and client render the same first HTML.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLocaleState(initialLocale());
  }, []);

  useEffect(() => {
    const d = document.documentElement;
    d.lang = locale;
    d.dir = dir(locale);
  }, [locale]);

  const setLocale = useCallback((l: Locale) => {
    if (!LOCALES.includes(l)) return;
    localStorage.setItem("pp_locale", l);
    setLocaleState(l);
  }, []);

  const value = useMemo<Ctx>(() => {
    const tag = SPEECH_TAGS[locale];
    return {
      locale,
      dir: dir(locale),
      setLocale,
      t: (key, vars) => translate(locale, key, vars),
      speechTag: tag,
      formatDate: (iso, opts) => {
        if (!iso) return "—";
        const d = new Date(iso);
        if (Number.isNaN(d.getTime())) return "—";
        return new Intl.DateTimeFormat(tag, opts ?? { dateStyle: "medium" }).format(d);
      },
      formatPercent: (v) =>
        v === null || v === undefined ? "—" : new Intl.NumberFormat(tag, { style: "percent", maximumFractionDigits: 0 }).format(v),
    };
  }, [locale, setLocale]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): Ctx {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}
