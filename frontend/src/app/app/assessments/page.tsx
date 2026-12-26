"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge, Button, Card, CardTitle, Dialog, Empty, ErrorState, Field, InlineError, Input, Loading, PageHeader, Select } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { CatalogSkill, ChallengeSummary } from "@/lib/types";

const TYPES = ["quiz", "mcq", "short_answer", "code", "sql", "debugging", "dataset_analysis", "scenario", "explanation"] as const;
type History = { items: { attempt_id: string; title: string; skill_name: string; type: string; difficulty: number; score: number | null; outcome: string; evaluator: string; date: string }[] };

export default function AssessmentsPage() {
  const { t, formatPercent, formatDate } = useI18n();
  const router = useRouter();
  const [filters, setFilters] = useState({ skill: "", type: "", difficulty: "", q: "" });
  const list = useQuery({ queryKey: ["challenges", filters], queryFn: () => get<{ items: ChallengeSummary[]; total: number }>("/challenges", { ...filters, page_size: 100 }) });
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => get<{ items: CatalogSkill[] }>("/skills/catalog") });
  const history = useQuery({ queryKey: ["history"], queryFn: () => get<History>("/assessments/history") });
  const [open, setOpen] = useState(false);
  const [g, setG] = useState({ skill_slug: "", difficulty: "", challenge_type: "" });
  const gen = useMutation({
    mutationFn: () => post<{ challenge: { id: string } }>("/challenges/generate", { skill_slug: g.skill_slug, difficulty: g.difficulty ? Number(g.difficulty) : null, challenge_type: g.challenge_type || null }),
    onSuccess: (r) => router.push(`/app/assessments/${r.challenge.id}`),
  });
  const skills = catalog.data?.items ?? [];

  return (
    <>
      <PageHeader title={t("assess.title")} sub={t("assess.sub")} actions={<Button onClick={() => setOpen(true)}>{t("assess.generate")}</Button>} />
      <p className="mb-4 text-xs text-muted">{t("app.notCertification")}</p>
      <div className="mb-4 grid gap-3 sm:grid-cols-4">
        <Select aria-label={t("assess.skill")} value={filters.skill} onChange={(e) => setFilters({ ...filters, skill: e.target.value })}>
          <option value="">{t("assess.skill")}: {t("skills.all")}</option>
          {skills.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
        </Select>
        <Select aria-label={t("assess.type")} value={filters.type} onChange={(e) => setFilters({ ...filters, type: e.target.value })}>
          <option value="">{t("assess.type")}: {t("skills.all")}</option>
          {TYPES.map((x) => <option key={x} value={x}>{t(`assess.type_${x}`)}</option>)}
        </Select>
        <Select aria-label={t("assess.difficulty")} value={filters.difficulty} onChange={(e) => setFilters({ ...filters, difficulty: e.target.value })}>
          <option value="">{t("assess.difficulty")}: {t("skills.all")}</option>
          {[1, 2, 3, 4].map((d) => <option key={d} value={d}>L{d}</option>)}
        </Select>
        <Input type="search" aria-label={t("app.search")} placeholder={t("app.search")} value={filters.q} onChange={(e) => setFilters({ ...filters, q: e.target.value })} />
      </div>
      {list.isLoading ? <Loading /> : list.error ? <ErrorState error={list.error} /> : list.data!.items.length === 0 ? <Empty>{t("app.none")}</Empty> : (
        <ul className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {list.data!.items.map((c) => (
            <Card key={c.id} as="li" className="flex flex-col p-4">
              <div className="flex flex-wrap gap-1">
                <Badge tone="brand">{t(`assess.type_${c.challenge_type}` as never)}</Badge>
                <Badge>L{c.difficulty}</Badge>
                {c.is_ai_generated ? <Badge tone="warn">{t("assess.aiGenerated")}</Badge> : <Badge>{t("assess.curated")}</Badge>}
              </div>
              <Link href={`/app/assessments/${c.id}`} className="mt-2 font-medium hover:text-brand">{c.title}</Link>
              <p className="mt-1 flex-1 text-sm text-muted">{c.description}</p>
              <div className="mt-3 flex justify-between text-xs text-muted">
                <span>{c.skill.name}</span>
                <span>{c.best_score != null ? `${t("skills.bestScore")}: ${formatPercent(c.best_score)}` : c.time_estimate_minutes ? t("assess.timeEstimate", { n: c.time_estimate_minutes }) : ""}</span>
              </div>
            </Card>
          ))}
        </ul>
      )}

      <Card className="mt-8">
        <CardTitle>{t("assess.history")}</CardTitle>
        {history.data?.items.length ? (
          <ul className="divide-y divide-border text-sm">
            {history.data.items.map((h) => (
              <li key={h.attempt_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <Link href={`/app/assessments/attempts/${h.attempt_id}`} className="hover:text-brand">{h.title} <span className="text-muted">· {h.skill_name} · L{h.difficulty}</span></Link>
                <span className="flex items-center gap-2">
                  <span className="text-xs text-muted">{formatDate(h.date)}</span>
                  <Badge tone={h.score == null ? "neutral" : h.score >= 0.8 ? "ok" : h.score >= 0.5 ? "warn" : "bad"}>{h.score == null ? h.outcome : formatPercent(h.score)}</Badge>
                </span>
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-muted">{t("app.none")}</p>}
      </Card>

      <Dialog open={open} onOpenChange={setOpen} title={t("assess.generate")}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); gen.mutate(); }}>
          <Field label={t("assess.skill")}>
            {(id) => (
              <Select id={id} required value={g.skill_slug} onChange={(e) => setG({ ...g, skill_slug: e.target.value })}>
                <option value="" disabled>—</option>
                {skills.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
              </Select>
            )}
          </Field>
          <Field label={t("assess.difficulty")} optional>
            {(id) => (
              <Select id={id} value={g.difficulty} onChange={(e) => setG({ ...g, difficulty: e.target.value })}>
                <option value="">{t("onboarding.diff_adaptive")}</option>
                {[1, 2, 3, 4].map((d) => <option key={d} value={d}>L{d}</option>)}
              </Select>
            )}
          </Field>
          <Field label={t("assess.type")} optional>
            {(id) => (
              <Select id={id} value={g.challenge_type} onChange={(e) => setG({ ...g, challenge_type: e.target.value })}>
                <option value="">—</option>
                {TYPES.filter((x) => x !== "quiz").map((x) => <option key={x} value={x}>{t(`assess.type_${x}`)}</option>)}
              </Select>
            )}
          </Field>
          <InlineError error={gen.error} />
          <Button type="submit" loading={gen.isPending}>{t("assess.start")}</Button>
        </form>
      </Dialog>
    </>
  );
}
