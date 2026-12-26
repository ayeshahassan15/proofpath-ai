"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";
import { AiNotice } from "@/components/ai-notice";
import { Badge, Button, Card, CardTitle, ErrorState, Field, InlineError, Input, Loading, Notice, PageHeader, Prose, SourceLabel, Textarea } from "@/components/ui";
import { get, patch, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Project, ProjectMilestone } from "@/lib/types";

const tone = { accepted: "ok", submitted: "brand", awaiting_review: "brand", needs_work: "warn", todo: "neutral" } as const;

function MilestoneCard({ m, projectId }: { m: ProjectMilestone; projectId: string }) {
  const { t, formatPercent, formatDate } = useI18n();
  const qc = useQueryClient();
  const [notes, setNotes] = useState("");
  const [links, setLinks] = useState("");
  const submit = useMutation({
    mutationFn: () => post(`/project-milestones/${m.id}/submissions`, { notes, links: links.split(/\s+/).filter(Boolean).slice(0, 5) }),
    onSuccess: () => { setNotes(""); setLinks(""); qc.invalidateQueries({ queryKey: ["project", projectId] }); },
  });
  const statusKey = m.status === "awaiting_review" ? "awaitingReview" : `status_${m.status}`;
  return (
    <Card as="li">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold">{m.position}. {m.title}</h2>
        <div className="flex gap-2">
          <Badge tone={tone[m.status as keyof typeof tone] ?? "neutral"}>{t(`projects.${statusKey}` as never)}</Badge>
          {m.score != null && <Badge>{formatPercent(m.score)}</Badge>}
        </div>
      </div>
      <Prose text={m.instructions} className="mt-2" />
      <div className="mt-3 grid gap-4 md:grid-cols-2">
        <div>
          <h3 className="text-sm font-semibold">{t("assess.deliverables")}</h3>
          <ul className="list-disc ps-5 text-sm">{m.deliverables.map((d) => <li key={d}>{d}</li>)}</ul>
          <h3 className="mt-3 text-sm font-semibold">{t("projects.acceptance")}</h3>
          <ul className="list-disc ps-5 text-sm">{m.acceptance_criteria.map((d) => <li key={d}>{d}</li>)}</ul>
        </div>
        <div>
          <h3 className="text-sm font-semibold">{t("assess.rubric")}</h3>
          <ul className="text-sm">{m.rubric.map((r) => <li key={r.criterion}><b>{r.criterion}</b> ({Math.round(r.weight * 100)}%) <span className="text-muted">— {r.description}</span></li>)}</ul>
          {m.hints.length > 0 && (
            <details className="mt-3 text-sm"><summary className="cursor-pointer font-semibold">{t("projects.hints")}</summary><ul className="mt-1 list-disc ps-5 text-muted">{m.hints.map((h) => <li key={h}>{h}</li>)}</ul></details>
          )}
        </div>
      </div>
      {m.submissions.length > 0 && (
        <div className="mt-4 space-y-2">
          {m.submissions.map((s) => {
            const ev = s.evaluation as {
              summary?: string; criteria?: { criterion: string; score: number; notes?: string }[]; evaluator?: string | null; is_mock?: boolean;
              strengths?: string[]; improvements?: string[]; acceptance_missing?: string[];
            } | null;
            return (
              <div key={s.id} className="rounded-lg bg-surface-2 p-3 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone={tone[s.status as keyof typeof tone] ?? "neutral"}>{s.status}</Badge>
                  {s.score != null && <span>{formatPercent(s.score)}</span>}
                  {ev?.evaluator === "human-reviewer" ? <Badge tone="brand">{t("status.independently_reviewed")}</Badge> : ev?.evaluator && <SourceLabel generatedBy={ev.evaluator} isMock={ev.is_mock} />}
                  <span className="text-xs text-muted">{formatDate(s.created_at)}</span>
                </div>
                {ev?.summary && <p className="mt-2">{ev.summary}</p>}
                {!!ev?.strengths?.length && <p className="mt-1 text-xs"><b>{t("assess.strengths")}:</b> {ev.strengths.join("; ")}</p>}
                {!!ev?.improvements?.length && <p className="mt-1 text-xs"><b>{t("assess.nextSteps")}:</b> {ev.improvements.join("; ")}</p>}
                {ev?.criteria && <ul className="mt-2 text-xs text-muted">{ev.criteria.map((c) => <li key={c.criterion}>{c.criterion}: {formatPercent(c.score)} {c.notes && `— ${c.notes}`}</li>)}</ul>}
                {s.status === "awaiting_review" && <p className="mt-2 text-xs text-muted">{t("projects.awaitingReview")}</p>}
              </div>
            );
          })}
        </div>
      )}
      {m.status !== "accepted" && (
        <form className="mt-4 space-y-3 border-t border-border pt-4" onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
          <Field label={t("projects.notes")}>{(id) => <Textarea id={id} value={notes} onChange={(e) => setNotes(e.target.value)} />}</Field>
          <Field label={t("projects.links")} optional hint="https://…">{(id, d) => <Input id={id} aria-describedby={d} value={links} onChange={(e) => setLinks(e.target.value)} />}</Field>
          <AiNotice />
          <InlineError error={submit.error} />
          <Button type="submit" loading={submit.isPending} disabled={!notes.trim() && !links.trim()}>{t("projects.submit")}</Button>
        </form>
      )}
    </Card>
  );
}

export default function ProjectDetail() {
  const { id } = useParams<{ id: string }>();
  const { t } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["project", id], queryFn: () => get<Project>(`/projects/${id}`) });
  const [repo, setRepo] = useState<string | null>(null);
  const save = useMutation({ mutationFn: () => patch(`/projects/${id}`, { repo_url: repo || null }), onSuccess: () => qc.invalidateQueries({ queryKey: ["project", id] }) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const p = q.data!;
  return (
    <>
      <PageHeader title={p.title} />
      <Card className="mb-6">
        <div className="mb-2 flex gap-2"><SourceLabel generatedBy={p.generated_by} />{p.target_skills.map((s) => <Badge key={s}>{s}</Badge>)}</div>
        <CardTitle>{t("projects.problem")}</CardTitle>
        <Prose text={p.problem_statement} />
        {p.description && <Prose text={p.description} className="mt-2" />}
        {p.dataset_guidance && <><h3 className="mt-4 text-sm font-semibold">{t("projects.dataset")}</h3><Prose text={p.dataset_guidance} /></>}
        <form className="mt-4 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <Field label={t("projects.repo")} optional>{(id) => <Input id={id} type="url" value={repo ?? p.repo_url ?? ""} onChange={(e) => setRepo(e.target.value)} className="w-80 max-w-full" />}</Field>
          <Button type="submit" variant="secondary" loading={save.isPending}>{t("app.save")}</Button>
          <InlineError error={save.error} />
        </form>
      </Card>
      <Notice tone="neutral">{t("app.notCertification")}</Notice>
      <ol className="mt-4 space-y-4">{p.milestones?.map((m) => <MilestoneCard key={m.id} m={m} projectId={id} />)}</ol>
    </>
  );
}
