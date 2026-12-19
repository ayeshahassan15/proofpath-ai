"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { ActivityBars, ScoreLine } from "@/components/charts";
import { Badge, ButtonLink, Card, CardTitle, ErrorState, Loading, Notice, PageHeader, Progress, Stat } from "@/components/ui";
import { get } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

type Dashboard = {
  target_role: { slug: string; name: string } | null;
  readiness: { overall: number; met: number; total: number; core_coverage: number } | null;
  disclaimer: string;
  verified_skills: number;
  assessments: { completed: number; passed: number; average_score: number | null; history: { date: string; score: number; title: string }[] };
  learning: { path_id: string; title: string; done: number; total: number } | null;
  projects: { active: number; completed: number };
  streak_days: number;
  weekly_activity: { week_start: string; events: number }[];
  recent_activity: { kind: string; at: string; meta: Record<string, unknown> }[];
  next_actions: { kind: string; title: string; link: string }[];
  priorities: { slug: string; name: string; severity: string; next_action: string }[];
};

const sevTone = { critical: "bad", high: "bad", medium: "warn", low: "neutral", none: "ok" } as const;

export default function Overview() {
  const { t, formatPercent, formatDate } = useI18n();
  const { user } = useSession();
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => get<Dashboard>("/dashboard") });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  return (
    <>
      <PageHeader title={t("overview.greeting", { name: user?.name.split(" ")[0] ?? "" })} sub={d.target_role?.name} />
      {d.readiness ? (
        <Card className="mb-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h2 className="text-sm text-muted">{t("overview.readiness")}</h2>
              <p className="text-4xl font-semibold">{formatPercent(d.readiness.overall)}</p>
              <p className="text-sm text-muted">{t("overview.met", { met: d.readiness.met, total: d.readiness.total })}</p>
            </div>
            <ButtonLink href="/app/gap-analysis" variant="secondary">
              {t("gap.formula")}
            </ButtonLink>
          </div>
          <Progress className="mt-4" value={d.readiness.overall} label={t("overview.readiness")} />
          <p className="mt-3 text-xs text-muted">{d.disclaimer}</p>
        </Card>
      ) : (
        <Notice>{t("overview.noTarget")}</Notice>
      )}

      <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label={t("overview.verified")} value={d.verified_skills} />
        <Stat label={t("overview.assessmentsDone")} value={d.assessments.completed} sub={`${d.assessments.passed} ${t("assess.passed").toLowerCase()}`} />
        <Stat label={t("overview.avgScore")} value={formatPercent(d.assessments.average_score)} />
        <Stat label={t("overview.streak")} value={d.streak_days} />
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardTitle>{t("overview.nextActions")}</CardTitle>
          <ul className="divide-y divide-border">
            {d.next_actions.map((a, i) => (
              <li key={i}>
                <Link href={a.link} className="flex items-center justify-between gap-3 py-3 text-sm hover:text-brand">
                  <span>{a.title}</span>
                  <ArrowRight className="size-4 shrink-0 rtl:rotate-180" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardTitle>{t("overview.priorities")}</CardTitle>
          <ul className="space-y-3">
            {d.priorities.map((p) => (
              <li key={p.slug} className="text-sm">
                <div className="flex items-center justify-between gap-2">
                  <Link href={`/app/skills/${p.slug}`} className="font-medium hover:text-brand">
                    {p.name}
                  </Link>
                  <Badge tone={sevTone[p.severity as keyof typeof sevTone] ?? "neutral"}>{t(`gap.sev_${p.severity}` as never)}</Badge>
                </div>
                <p className="text-xs text-muted">{p.next_action}</p>
              </li>
            ))}
          </ul>
        </Card>

        <Card className="lg:col-span-2">
          <CardTitle>{t("overview.progress")}</CardTitle>
          {d.assessments.history.length ? (
            <ScoreLine
              label={t("overview.progress")}
              data={[...d.assessments.history].reverse().map((h) => ({ date: formatDate(h.date, { month: "short", day: "numeric" }), score: Math.round(h.score * 100), title: h.title }))}
            />
          ) : (
            <p className="text-sm text-muted">{t("app.none")}</p>
          )}
        </Card>
        <Card>
          <CardTitle>{t("overview.learningProgress")}</CardTitle>
          {d.learning ? (
            <>
              <Link href={`/app/learning/${d.learning.path_id}`} className="text-sm font-medium hover:text-brand">
                {d.learning.title}
              </Link>
              <Progress className="mt-2" value={d.learning.total ? d.learning.done / d.learning.total : 0} label={t("overview.learningProgress")} />
              <p className="mt-1 text-xs text-muted">
                {d.learning.done}/{d.learning.total}
              </p>
            </>
          ) : (
            <ButtonLink href="/app/learning" variant="secondary">
              {t("learning.generate")}
            </ButtonLink>
          )}
          <h3 className="mt-5 text-sm font-semibold">{t("overview.projectsActive")}</h3>
          <p className="text-2xl font-semibold">{d.projects.active}</p>
        </Card>

        <Card className="lg:col-span-2">
          <CardTitle>{t("overview.activity")}</CardTitle>
          <ActivityBars
            label={t("overview.activity")}
            data={d.weekly_activity.map((w) => ({ week: formatDate(w.week_start, { month: "short", day: "numeric" }), events: w.events }))}
          />
        </Card>
        <Card>
          <CardTitle>{t("overview.recent")}</CardTitle>
          <ul className="space-y-2 text-sm">
            {d.recent_activity.slice(0, 8).map((a, i) => (
              <li key={i} className="flex justify-between gap-2">
                <span className="capitalize">{a.kind.replaceAll("_", " ")}</span>
                <time className="text-xs text-muted" dateTime={a.at}>
                  {formatDate(a.at, { month: "short", day: "numeric" })}
                </time>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
