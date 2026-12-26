"use client";

import { useQuery } from "@tanstack/react-query";
import {
  Bell, BookOpen, Briefcase, ClipboardCheck, Compass, FolderGit2, Gauge, GraduationCap, IdCard, LayoutDashboard,
  LibraryBig, LogOut, Menu, MessagesSquare, Mic, Settings, Shield, Sparkles, User, X,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Loading, cx } from "@/components/ui";
import { get } from "@/lib/api";
import { hasRole, useLogout, useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type { TKey } from "@/i18n";
import { LanguageSelect, ThemeToggle } from "./controls";

type NavItem = { href: string; key: TKey; icon: React.ComponentType<{ className?: string }>; role?: string };

const NAV: NavItem[] = [
  { href: "/app", key: "nav.overview", icon: LayoutDashboard },
  { href: "/app/profile", key: "nav.profile", icon: User },
  { href: "/app/skills", key: "nav.skills", icon: Sparkles },
  { href: "/app/gap-analysis", key: "nav.gap", icon: Gauge },
  { href: "/app/assessments", key: "nav.assessments", icon: ClipboardCheck },
  { href: "/app/learning", key: "nav.learning", icon: GraduationCap },
  { href: "/app/resources", key: "nav.resources", icon: LibraryBig },
  { href: "/app/projects", key: "nav.projects", icon: Briefcase },
  { href: "/app/github", key: "nav.github", icon: FolderGit2 },
  { href: "/app/strategist", key: "nav.strategist", icon: MessagesSquare },
  { href: "/app/interviews", key: "nav.interview", icon: Mic },
  { href: "/app/passport", key: "nav.passport", icon: IdCard },
  { href: "/app/reviews", key: "nav.reviews", icon: BookOpen, role: "reviewer" },
  { href: "/app/admin", key: "nav.admin", icon: Shield, role: "admin" },
  { href: "/app/settings", key: "nav.settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const { user, isLoading, authenticated, isError } = useSession();
  const pathname = usePathname();
  const router = useRouter();
  const logout = useLogout();
  const [open, setOpen] = useState(false);

  const mustVerify = !!user?.email_verification_required;

  const unread = useQuery({
    queryKey: ["notifications", "count"],
    queryFn: () => get<{ unread: number }>("/notifications", { limit: 1 }),
    enabled: authenticated && !mustVerify,
    refetchInterval: 60_000,
  });

  useEffect(() => {
    if (isLoading) return;
    if (!authenticated || isError) {
      router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    } else if (mustVerify) {
      router.replace("/verify-email");
    } else if (user && !user.onboarding_completed && pathname !== "/app/onboarding") {
      router.replace("/app/onboarding");
    }
  }, [isLoading, authenticated, isError, mustVerify, user, pathname, router]);

  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setOpen(false), [pathname]);

  if (isLoading || !user || mustVerify) return <Loading />;

  const items = NAV.filter((n) => !n.role || hasRole(user, n.role) || hasRole(user, "admin"));
  const isActive = (href: string) => (href === "/app" ? pathname === "/app" : pathname.startsWith(href));
  const onboarding = pathname === "/app/onboarding";

  const nav = (
    <nav aria-label={t("app.mainNav")} className="flex flex-col gap-0.5">
      {items.map(({ href, key, icon: Icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={isActive(href) ? "page" : undefined}
          className={cx(
            "flex items-center gap-3 rounded-lg px-3 py-2 text-sm",
            isActive(href) ? "bg-brand-soft text-brand font-medium" : "text-muted hover:bg-surface-2 hover:text-text",
          )}
        >
          <Icon className="size-4 shrink-0" aria-hidden />
          {t(key)}
        </Link>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-brand focus:px-3 focus:py-2 focus:text-brand-fg">
        {t("app.skip")}
      </a>
      {user.is_demo && (
        <div className="no-print bg-warn-soft px-4 py-2 text-center text-xs text-warn" role="note">
          {t("app.demoBanner")}
        </div>
      )}
      <header className="no-print sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-border bg-surface/95 px-4 backdrop-blur">
        {!onboarding && (
          <button className="rounded-md p-2 transition-colors hover:bg-brand-soft hover:text-brand lg:hidden" onClick={() => setOpen(true)} aria-label={t("app.menu")} aria-expanded={open}>
            <Menu className="size-5" aria-hidden />
          </button>
        )}
        <Link href="/app" className="flex items-center gap-2 font-semibold">
          <Compass className="size-5 text-brand" aria-hidden />
          <span>{t("app.name")}</span>
        </Link>
        <div className="ms-auto flex items-center gap-1">
          <LanguageSelect compact />
          <ThemeToggle />
          <Link href="/app/notifications" className="relative rounded-md p-2 transition-colors hover:bg-brand-soft hover:text-brand" title={t("nav.notifications")}>
            <Bell className="size-4" aria-hidden />
            {/* Name comes from the content (no aria-label) so it always includes the visible count. */}
            <span className="sr-only">{t("nav.notifications")} </span>
            {!!unread.data?.unread && (
              <span className="absolute -end-0.5 -top-0.5 rounded-full bg-bad px-1 text-[10px] font-semibold text-white">{unread.data.unread}</span>
            )}
          </Link>
          <button onClick={logout} className="rounded-md p-2 transition-colors hover:bg-brand-soft hover:text-brand" aria-label={t("nav.logout")} title={t("nav.logout")}>
            <LogOut className="size-4" aria-hidden />
          </button>
        </div>
      </header>
      <div className="flex flex-1">
        {!onboarding && (
          <aside className="no-print hidden w-60 shrink-0 border-e border-border bg-surface p-3 lg:block">
            <div className="sticky top-17">{nav}</div>
          </aside>
        )}
        {open && (
          <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label={t("app.menu")}>
            <div className="absolute inset-0 bg-black/50" onClick={() => setOpen(false)} />
            <div className="absolute inset-y-0 start-0 w-72 overflow-y-auto bg-surface p-3 shadow-xl">
              <div className="mb-3 flex justify-end">
                <button className="rounded-md p-2 transition-colors hover:bg-brand-soft hover:text-brand" onClick={() => setOpen(false)} aria-label={t("app.close")}>
                  <X className="size-5" aria-hidden />
                </button>
              </div>
              {nav}
            </div>
          </div>
        )}
        <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {/* The key resets forms when a different account signs in, so answers never move between accounts. */}
          <div key={user.id} className="mx-auto max-w-6xl">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
