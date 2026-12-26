"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import {
  Badge, Button, Card, CardTitle, Dialog, ErrorState, Field, InlineError, Input, Loading, PageHeader, Select, StatusBadge, Textarea, cx,
} from "@/components/ui";
import { del, get, post, put } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { STATUS_ORDER, type UserSkill } from "@/lib/types";

type Detail = UserSkill & {
  definition: UserSkill["definition"] & { prerequisites: string[] };
  assessment_history: { attempt_id: string; challenge_title: string; difficulty: number; score: number; outcome: string; date: string }[];
};
const SOURCES = ["manual", "certificate", "document", "portfolio_project", "external"] as const;

export default function SkillDetail() {
  const { slug } = useParams<{ slug: string }>();
  const { t, formatDate, formatPercent } = useI18n();
  const qc = useQueryClient();
  const router = useRouter();
  const q = useQuery({ queryKey: ["my-skill", slug], queryFn: () => get<Detail>(`/me/skills/${slug}`) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["my-skill", slug] }); qc.invalidateQueries({ queryKey: ["my-skills"] }); };
  const report = useMutation({ mutationFn: (reported: boolean) => put(`/me/skills/${slug}/self-report`, { reported, level: reported ? 1 : null }), onSuccess: refresh });
  const removeEv = useMutation({ mutationFn: (id: string) => del(`/evidence/${id}`), onSuccess: refresh });
  const gen = useMutation({
    mutationFn: () => post<{ challenge: { id: string } }>("/challenges/generate", { skill_slug: slug }),
    onSuccess: (r) => router.push(`/app/assessments/${r.challenge.id}`),
  });
  const [open, setOpen] = useState(false);
  const [ev, setEv] = useState({ source_type: "manual", title: "", description: "", url: "" });
  const addEv = useMutation({
    mutationFn: () => post("/evidence", { skill_slug: slug, ...ev, description: ev.description || null, url: ev.url || null }),
    onSuccess: () => { setOpen(false); setEv({ source_type: "manual", title: "", description: "", url: "" }); refresh(); },
  });

  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  const idx = STATUS_ORDER.indexOf(d.status);
  const userEvidence = (s: string) => ["manual", "certificate", "document", "portfolio_project", "external"].includes(s);

  return (
    <>
      <PageHeader
        title={d.skill.name}
        sub={d.definition?.description}
        actions={
          <>
            <Button onClick={() => gen.mutate()} loading={gen.isPending}>{t("skills.takeAssessment")}</Button>
            <Button variant="secondary" onClick={() => setOpen(true)}>{t("skills.addEvidence")}</Button>
          </>
        }
      />
      <InlineError error={gen.error} />
      <Card className="mb-6">
        <div className="flex flex-wrap items-center gap-3">
          <StatusBadge status={d.status} />
          <span className="text-sm text-muted">{t("skills.confidence")}: {formatPercent(d.confidence)}</span>
          {d.best_score != null && <span className="text-sm text-muted">{t("skills.bestScore")}: {formatPercent(d.best_score)}</span>}
          <span className="text-sm text-muted">{t("skills.lastVerified")}: {formatDate(d.last_verified_at)}</span>
        </div>
        <ol className="mt-4 grid grid-cols-2 gap-1 sm:grid-cols-6" aria-label={t("skills.why")}>
          {STATUS_ORDER.map((s, i) => (
            <li key={s} aria-current={i === idx ? "step" : undefined} className={cx("rounded px-2 py-1 text-center text-[11px]", i <= idx ? "bg-brand-soft text-brand" : "bg-surface-2 text-muted", i === idx && "font-semibold ring-1 ring-brand")}>
              {t(`status.${s}`)}
            </li>
          ))}
        </ol>
        <p className="mt-3 text-sm"><span className="font-medium">{t("skills.why")}:</span> {d.status_reason}</p>
        <div className="mt-3">
          {d.self_reported ? (
            <Button variant="ghost" size="sm" onClick={() => report.mutate(false)} loading={report.isPending}>{t("skills.removeSelfReport")}</Button>
          ) : (
            <Button variant="secondary" size="sm" onClick={() => report.mutate(true)} loading={report.isPending}>{t("skills.selfReport")}</Button>
          )}
        </div>
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardTitle>{t("skills.evidence")}</CardTitle>
          {d.evidence?.length ? (
            <ul className="divide-y divide-border">
              {d.evidence.map((e) => (
                <li key={e.id} className="flex items-start justify-between gap-3 py-3 text-sm">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{e.title}</span>
                      <Badge tone={e.strength === "demonstration" ? "ok" : e.strength === "review" ? "brand" : "neutral"}>{e.strength}</Badge>
                      <Badge>{e.source_type}</Badge>
                    </div>
                    {e.description && <p className="mt-1 text-muted">{e.description}</p>}
                    {e.url && <a href={e.url} target="_blank" rel="noopener noreferrer nofollow" className="text-xs text-brand underline">{e.url}</a>}
                    <p className="text-xs text-muted">{formatDate(e.created_at)}</p>
                  </div>
                  {userEvidence(e.source_type) && (
                    <button className="rounded p-1 text-muted hover:text-bad" aria-label={`${t("app.delete")} ${e.title}`} onClick={() => removeEv.mutate(e.id)}>
                      <Trash2 className="size-4" aria-hidden />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">{t("skills.noEvidence")}</p>}
          <h3 className="mt-6 mb-2 text-sm font-semibold">{t("assess.history")}</h3>
          {d.assessment_history.length ? (
            <ul className="space-y-1 text-sm">
              {d.assessment_history.map((a) => (
                <li key={a.attempt_id} className="flex justify-between gap-2">
                  <Link href={`/app/assessments/attempts/${a.attempt_id}`} className="hover:text-brand">{a.challenge_title} (L{a.difficulty})</Link>
                  <span>{formatPercent(a.score)}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">{t("app.none")}</p>}
        </Card>
        <Card>
          <CardTitle>{t("skills.catalog")}</CardTitle>
          <dl className="space-y-2 text-sm">
            {Object.entries(d.definition?.levels ?? {}).map(([lvl, txt]) => (
              <div key={lvl}><dt className="font-medium">L{lvl}</dt><dd className="text-muted">{txt}</dd></div>
            ))}
          </dl>
          {d.definition?.prerequisites?.length > 0 && (
            <p className="mt-4 text-sm">{t("gap.prereq")}: {d.definition.prerequisites.map((p, i) => <span key={p}>{i > 0 && ", "}<Link className="text-brand underline" href={`/app/skills/${p}`}>{p}</Link></span>)}</p>
          )}
          {d.definition?.evidence_requirements?.length > 0 && (
            <ul className="mt-4 list-disc ps-5 text-xs text-muted">{d.definition.evidence_requirements.map((r) => <li key={r}>{r}</li>)}</ul>
          )}
        </Card>
      </div>

      <Dialog open={open} onOpenChange={setOpen} title={t("skills.addEvidence")}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); addEv.mutate(); }}>
          <Field label={t("skills.sourceType")}>
            {(id) => (
              <Select id={id} value={ev.source_type} onChange={(e) => setEv({ ...ev, source_type: e.target.value })}>
                {SOURCES.map((s) => <option key={s} value={s}>{t(`skills.src_${s}`)}</option>)}
              </Select>
            )}
          </Field>
          <Field label={t("skills.evTitle")}>{(id) => <Input id={id} required minLength={2} value={ev.title} onChange={(e) => setEv({ ...ev, title: e.target.value })} />}</Field>
          <Field label={t("skills.evUrl")} optional>{(id) => <Input id={id} type="url" value={ev.url} onChange={(e) => setEv({ ...ev, url: e.target.value })} />}</Field>
          <Field label={t("skills.evDesc")} optional>{(id) => <Textarea id={id} value={ev.description} onChange={(e) => setEv({ ...ev, description: e.target.value })} />}</Field>
          <InlineError error={addEv.error} />
          <Button type="submit" loading={addEv.isPending}>{t("app.save")}</Button>
        </form>
      </Dialog>
    </>
  );
}
