"use client";

import { Compass } from "lucide-react";
import Link from "next/link";
import { useI18n } from "@/lib/i18n";
import { LanguageSelect, ThemeToggle } from "./controls";

export function PublicShell({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-brand focus:px-3 focus:py-2 focus:text-brand-fg">
        {t("app.skip")}
      </a>
      <header className="no-print flex h-14 items-center gap-3 border-b border-border bg-surface px-4">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <Compass className="size-5 text-brand" aria-hidden />
          {t("app.name")}
        </Link>
        <div className="ms-auto flex items-center gap-2">
          <LanguageSelect compact />
          <ThemeToggle />
          <Link href="/login" className="rounded-md px-3 py-1.5 text-sm hover:bg-surface-2">
            {t("nav.login")}
          </Link>
          <Link href="/register" className="rounded-md bg-brand px-3 py-1.5 text-sm font-medium text-brand-fg">
            {t("nav.register")}
          </Link>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="flex-1">
        {children}
      </main>
      <footer className="no-print border-t border-border px-4 py-6 text-center text-xs text-muted">
        {t("app.name")} · {t("app.tagline")} · {t("landing.disclaimer")}
      </footer>
    </div>
  );
}

export function AuthCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-md px-4 py-12">
      <div className="rounded-xl border border-border bg-surface p-6 sm:p-8">
        <h1 className="mb-6 text-xl font-semibold">{title}</h1>
        {children}
      </div>
    </div>
  );
}
