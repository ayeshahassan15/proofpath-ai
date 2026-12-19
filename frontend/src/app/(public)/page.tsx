"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ClipboardCheck, Languages, Route } from "lucide-react";
import { Button, ButtonLink, Card, InlineError } from "@/components/ui";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Track } from "@/lib/types";
import { useDemoLogin } from "@/lib/use-demo-login";

export default function Landing() {
  const { t } = useI18n();
  const demo = useDemoLogin();
  const tracks = useQuery({ queryKey: ["careers"], queryFn: () => get<{ items: Track[] }>("/careers") });
  const features = [
    { icon: CheckCircle2, title: t("landing.f1t"), body: t("landing.f1d") },
    { icon: ClipboardCheck, title: t("landing.f2t"), body: t("landing.f2d") },
    { icon: Route, title: t("landing.f3t"), body: t("landing.f3d") },
    { icon: Languages, title: t("landing.f4t"), body: t("landing.f4d") },
  ];
  return (
    <div className="mx-auto max-w-6xl px-4 py-14">
      <section className="max-w-3xl">
        <p className="text-sm font-medium text-brand">{t("app.tagline")}</p>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight sm:text-5xl">{t("landing.headline")}</h1>
        <p className="mt-5 text-lg text-muted">{t("landing.sub")}</p>
        <div className="mt-8 flex flex-wrap gap-3">
          <ButtonLink href="/register">{t("landing.cta")}</ButtonLink>
          <Button variant="secondary" onClick={() => demo.mutate()} loading={demo.isPending}>
            {t("landing.demo")}
          </Button>
          <ButtonLink href="/login" variant="ghost">
            {t("landing.login")}
          </ButtonLink>
        </div>
        <div className="mt-3">
          <InlineError error={demo.error} />
        </div>
      </section>

      <section className="mt-16 grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Features">
        {features.map(({ icon: Icon, title, body }) => (
          <Card key={title} as="article">
            <Icon className="mb-3 size-6 text-brand" aria-hidden />
            <h2 className="font-semibold">{title}</h2>
            <p className="mt-2 text-sm text-muted">{body}</p>
          </Card>
        ))}
      </section>

      <section className="mt-16">
        <h2 className="text-xl font-semibold">{t("landing.tracks")}</h2>
        <ul className="mt-4 grid gap-4 md:grid-cols-3">
          {tracks.data?.items.map((tr) => (
            <Card key={tr.id} as="li">
              <h3 className="font-semibold">{tr.name}</h3>
              <p className="mt-2 text-sm text-muted">{tr.summary}</p>
              <p className="mt-3 text-xs text-muted">
                {tr.skill_count} {t("nav.skills").toLowerCase()}
              </p>
            </Card>
          ))}
        </ul>
      </section>
    </div>
  );
}
