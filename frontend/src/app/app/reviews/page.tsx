"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Card, Empty, ErrorState, Field, InlineError, Input, Loading, Notice, PageHeader, Prose, Textarea } from "@/components/ui";
import { get, post } from "@/lib/api";
import { hasRole, useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

type Pending = { id: string; notes: string | null; links: string[]; created_at: string; project_title: string; milestone: { id: string; title: string; rubric: { criterion: string; description: string; weight: number }[]; acceptance_criteria: string[] } };

function ReviewCard({ s }: { s: Pending }) {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const [scores, setScores] = useState<Record<string, number>>(() => Object.fromEntries(s.milestone.rubric.map((r) => [r.criterion, 0.5])));
  const [comment, setComment] = useState("");
  const submit = useMutation({ mutationFn: () => post(`/reviews/project-submissions/${s.id}`, { scores, comment }), onSuccess: () => qc.invalidateQueries({ queryKey: ["reviews"] }) });
  return (
    <Card as="li">
      <p className="text-xs text-muted">{s.project_title} · {formatDate(s.created_at)}</p>
      <h2 className="text-lg font-semibold">{s.milestone.title}</h2>
      <ul className="mt-2 list-disc ps-5 text-sm">{s.milestone.acceptance_criteria.map((c) => <li key={c}>{c}</li>)}</ul>
      <div className="mt-3 rounded-lg bg-surface-2 p-3"><Prose text={s.notes} />{s.links.map((l) => <a key={l} href={l} target="_blank" rel="noopener noreferrer nofollow" className="block text-sm text-brand underline" dir="ltr">{l}</a>)}</div>
      <form className="mt-4 space-y-3" onSubmit={(e) => { e.preventDefault(); submit.mutate(); }}>
        {s.milestone.rubric.map((r) => (
          <Field key={r.criterion} label={`${t("reviews.scoreFor", { c: r.criterion })} (${Math.round(r.weight * 100)}%)`} hint={r.description}>
            {(id, d) => <Input id={id} aria-describedby={d} type="number" min={0} max={1} step={0.05} value={scores[r.criterion]} onChange={(e) => setScores({ ...scores, [r.criterion]: Number(e.target.value) })} className="w-28" />}
          </Field>
        ))}
        <Field label={t("reviews.comment")}>{(id) => <Textarea id={id} required minLength={5} value={comment} onChange={(e) => setComment(e.target.value)} />}</Field>
        <InlineError error={submit.error} />
        <Button type="submit" loading={submit.isPending}>{t("reviews.submit")}</Button>
      </form>
    </Card>
  );
}

export default function ReviewsPage() {
  const { t } = useI18n();
  const { user } = useSession();
  const allowed = hasRole(user, "reviewer") || hasRole(user, "admin");
  const q = useQuery({ queryKey: ["reviews"], queryFn: () => get<Pending[] | { items: Pending[] }>("/reviews/project-submissions"), enabled: allowed });
  if (!allowed) return <Notice tone="bad">403</Notice>;
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const items = Array.isArray(q.data) ? q.data : q.data?.items ?? [];
  return (
    <>
      <PageHeader title={t("reviews.title")} />
      {items.length === 0 ? <Empty>{t("reviews.empty")}</Empty> : <ul className="space-y-4">{items.map((s) => <ReviewCard key={s.id} s={s} />)}</ul>}
    </>
  );
}
