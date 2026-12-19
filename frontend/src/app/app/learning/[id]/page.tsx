"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, CircleDot } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ResourceItem } from "@/components/learning/resource-item";
import { Badge, Button, Card, CardTitle, ErrorState, InlineError, Loading, Notice, PageHeader, Progress, SourceLabel, cx } from "@/components/ui";
import { get, patch, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { LearningPath, Milestone } from "@/lib/types";

const icon = { done: CheckCircle2, in_progress: CircleDot, todo: Circle, skipped: Circle } as const;

export default function Roadmap() {
  const { id } = useParams<{ id: string }>();
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const key = ["path", id];
  const q = useQuery({ queryKey: key, queryFn: () => get<LearningPath>(`/learning-paths/${id}`) });
  const adapt = useMutation({ mutationFn: () => post(`/learning-paths/${id}/adapt`), onSuccess: () => qc.invalidateQueries({ queryKey: key }) });
  const setStatus = useMutation({
    mutationFn: ({ m, status }: { m: Milestone; status: string }) => patch(`/learning-milestones/${m.id}`, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const p = q.data!;
  const adaptations = p.rationale.adaptations ?? [];

  return (
    <>
      <PageHeader title={p.title} sub={p.objective} actions={<Button variant="secondary" onClick={() => adapt.mutate()} loading={adapt.isPending}>{t("learning.adapt")}</Button>} />
      <InlineError error={adapt.error} />
      <div className="mb-6 grid gap-6 lg:grid-cols-3">
        <Card>
          <div className="flex items-center gap-2"><SourceLabel generatedBy={p.generated_by} /><span className="text-xs text-muted">v{p.version}</span></div>
          <p className="mt-3 text-3xl font-semibold">{p.progress.percent}%</p>
          <Progress value={p.progress.percent / 100} label={t("overview.learningProgress")} className="mt-2" />
          {p.rationale.summary && (
            <p className="mt-2 text-sm text-muted">{t("learning.weeks", { n: p.rationale.summary.weeks })} · {t("learning.hours", { n: p.rationale.summary.total_hours })} · {p.weekly_hours} h/{t("learning.week", { n: "" }).trim()}</p>
          )}
        </Card>
        <Card className="lg:col-span-2">
          <CardTitle>{t("learning.rationale")}</CardTitle>
          <p className="text-sm">{p.rationale.text}</p>
          {!!p.rationale.verification?.issues?.length && <p className="mt-2 text-xs text-warn">{p.rationale.verification.issues.join("; ")}</p>}
          {adaptations.length > 0 && (
            <>
              <h3 className="mt-3 text-sm font-semibold">{t("learning.adaptations")}</h3>
              <ul className="list-disc ps-5 text-sm text-muted">
                {adaptations.slice(-10).reverse().map((a, i) => (
                  <li key={i}>{a.reason}{a.at && <span className="text-xs"> · {formatDate(a.at)}</span>}</li>
                ))}
              </ul>
            </>
          )}
        </Card>
      </div>

      <ol className="relative space-y-4 border-s-2 border-border ps-6">
        {p.milestones?.map((m) => {
          const Icon = icon[m.status] ?? Circle;
          return (
            <li key={m.id} className="relative">
              <Icon className={cx("absolute -start-[34px] top-5 size-5 bg-bg", m.status === "done" ? "text-ok" : m.status === "in_progress" ? "text-brand" : "text-muted")} aria-hidden />
              <Card>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="text-xs text-muted">{t("learning.week", { n: m.target_week })} · {t("learning.hours", { n: m.estimated_hours })}</p>
                    <h2 className="text-lg font-semibold">{m.position}. {m.title}</h2>
                  </div>
                  <div className="flex gap-2">
                    <Badge tone={m.status === "done" ? "ok" : m.status === "in_progress" ? "brand" : "neutral"}>
                      {m.status === "done" ? t("learning.completed") : m.status === "in_progress" ? t("learning.inProgress") : t("learning.todo")}
                    </Badge>
                    {m.status === "todo" && <Button size="sm" variant="secondary" onClick={() => setStatus.mutate({ m, status: "in_progress" })}>{t("learning.markInProgress")}</Button>}
                    {m.status === "in_progress" && <Button size="sm" variant="secondary" onClick={() => setStatus.mutate({ m, status: "done" })}>{t("learning.markDone")}</Button>}
                  </div>
                </div>
                <p className="mt-2 text-sm">{m.objective}</p>
                {m.adaptation_note && <Notice tone="warn">{m.adaptation_note}</Notice>}
                <div className="mt-4 grid gap-4 lg:grid-cols-2">
                  <div>
                    <h3 className="mb-2 text-sm font-semibold">{t("learning.resources")}</h3>
                    {m.resources.length ? <ul className="space-y-2">{m.resources.map((r) => <ResourceItem key={r.id} r={r} invalidate={["path", id]} />)}</ul> : <p className="text-sm text-muted">{t("app.none")}</p>}
                  </div>
                  <div>
                    <h3 className="mb-2 text-sm font-semibold">{t("learning.exercises")}</h3>
                    <ul className="space-y-1 text-sm">
                      {m.exercises.map((e) => <li key={e.challenge_id}><Link className="text-brand hover:underline" href={`/app/assessments/${e.challenge_id}`}>{e.title}</Link> <span className="text-xs text-muted">L{e.difficulty}</span></li>)}
                    </ul>
                    {m.checkpoint && (
                      <div className="mt-3 rounded-lg bg-surface-2 p-3 text-sm">
                        <p className="font-medium">{t("learning.checkpoint")}: L{m.checkpoint.difficulty} · ≥{Math.round(m.checkpoint.pass_score * 100)}%</p>
                        <p className="text-xs text-muted">{m.checkpoint.why}</p>
                        <ul className="mt-1 list-disc ps-5 text-xs text-muted">{m.checkpoint.criteria.map((c) => <li key={c}>{c}</li>)}</ul>
                        <Link href={`/app/skills/${m.checkpoint.skill}`} className="mt-2 inline-block text-xs text-brand underline">{t("skills.takeAssessment")}</Link>
                      </div>
                    )}
                  </div>
                </div>
              </Card>
            </li>
          );
        })}
      </ol>
    </>
  );
}
