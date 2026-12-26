"use client";

import { Languages, Monitor, Moon, Sun } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { patch } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { type Theme, useTheme } from "@/lib/theme";
import { LOCALE_NAMES, LOCALES, type Locale } from "@/i18n";

export function LanguageSelect({ compact }: { compact?: boolean }) {
  const { locale, setLocale, t } = useI18n();
  const { authenticated } = useSession();
  const save = useMutation({ mutationFn: (l: Locale) => patch("/preferences", { ui_language: l }) });
  return (
    <label className="inline-flex items-center gap-1 text-sm">
      <Languages className="size-4 text-muted" aria-hidden />
      <span className={compact ? "sr-only" : ""}>{t("app.language")}</span>
      <select
        value={locale}
        onChange={(e) => {
          const l = e.target.value as Locale;
          setLocale(l);
          if (authenticated) save.mutate(l);
        }}
        className="rounded-md border border-border bg-surface px-2 py-1 text-sm min-h-8 transition-colors hover:border-brand"
      >
        {LOCALES.map((l) => (
          <option key={l} value={l} lang={l}>
            {LOCALE_NAMES[l]}
          </option>
        ))}
      </select>
    </label>
  );
}

const icons: Record<Theme, React.ComponentType<{ className?: string }>> = { light: Sun, dark: Moon, system: Monitor };

export function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  const { t } = useI18n();
  const order: Theme[] = ["light", "dark", "system"];
  const Icon = icons[theme];
  const next = order[(order.indexOf(theme) + 1) % order.length];
  return (
    <button
      type="button"
      onClick={() => setTheme(next)}
      className="rounded-md p-2 transition-colors hover:bg-brand-soft hover:text-brand"
      aria-label={`${t("app.theme")}: ${t(`app.${theme}`)}`}
      title={`${t("app.theme")}: ${t(`app.${theme}`)}`}
    >
      <Icon className="size-4" aria-hidden />
    </button>
  );
}
