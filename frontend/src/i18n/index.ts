import ar from "./ar";
import de from "./de";
import en, { type Dict } from "./en";
import es from "./es";
import fr from "./fr";
import hi from "./hi";
import type { DeepPartial } from "./types";
import ur from "./ur";

// Translations other than English were written without native-speaker review; see docs/I18N.md.
export const LOCALES = ["en", "ur", "ar", "es", "fr", "hi", "de"] as const;
export type Locale = (typeof LOCALES)[number];
export const RTL_LOCALES: readonly Locale[] = ["ur", "ar"];
export const LOCALE_NAMES: Record<Locale, string> = {
  en: "English", ur: "اردو", ar: "العربية", es: "Español", fr: "Français", hi: "हिन्दी", de: "Deutsch",
};
// BCP-47 tags used for Intl formatting and the Web Speech API.
export const SPEECH_TAGS: Record<Locale, string> = {
  en: "en-US", ur: "ur-PK", ar: "ar-SA", es: "es-ES", fr: "fr-FR", hi: "hi-IN", de: "de-DE",
};

const dicts: Record<Locale, DeepPartial<Dict>> = { en, ur, ar, es, fr, hi, de };

export function isLocale(v: unknown): v is Locale {
  return typeof v === "string" && (LOCALES as readonly string[]).includes(v);
}

export function dir(locale: Locale): "rtl" | "ltr" {
  return RTL_LOCALES.includes(locale) ? "rtl" : "ltr";
}

type Leaves<T, P extends string = ""> = {
  [K in keyof T & string]: T[K] extends string ? `${P}${K}` : Leaves<T[K], `${P}${K}.`>;
}[keyof T & string];
export type TKey = Leaves<Dict>;

function lookup(obj: unknown, path: string[]): string | undefined {
  let cur: unknown = obj;
  for (const p of path) {
    if (cur && typeof cur === "object" && p in cur) cur = (cur as Record<string, unknown>)[p];
    else return undefined;
  }
  return typeof cur === "string" ? cur : undefined;
}

export function translate(locale: Locale, key: TKey | string, vars?: Record<string, string | number>): string {
  const path = key.split(".");
  let s = lookup(dicts[locale], path) ?? lookup(en, path) ?? key;
  if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v));
  return s;
}

export { en };
export type { Dict };
