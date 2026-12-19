"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { SkillBars } from "@/components/charts";
import { Badge, Button, Card, CardTitle, ErrorState, Loading, Notice, PageHeader, Progress, Prose, SourceLabel, StatusBadge } from "@/components/ui";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { GapSkill } from "@/lib/types";

type Gap = {
  track: { slug: string; name: string } | null;
  readiness: { overall: number; core_coverage: number; met_count: number; total: number; skills: GapSkill[] } | null;
  strengths: string[];
  missing_skills: string[];
  weak_prerequisites: string[];
  learning_sequence: string[];
  disclaimer: string;
};
type Explanation = { summary: string; encouragement: string; priorities: { skill: string; explanation: string }[]; generated_by: string; is_mock?: boolean; verification_issues?: string[] };
const sevTone = { critical: "bad", high: "bad", medium: "warn", low: "neutral", none: "ok" } as const;

export default function GapPage() {
  const { t, formatPercent, locale } = useI18n();
  const q = useQuery({ queryKey: ["gap"], queryFn: () => get<Gap>("/gap-analysis") });
  const [explain, setExplain] = useState(false);
  const ex = useQuery({ queryKey: ["gap-explain", locale], queryFn: () => get<Explanation>("/ai/gap-explanation", { language: locale }), enabled: explain, staleTime: 300_000 });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  if (!d.readiness || !d.track) return <Notice>{t("overview.noTarget")}</Notice>;
  const r = d.readiness;
  const names = Object.fromEntries(r.skills.map((s) => [s.slug, s.name]));
  const pct = (v: number) => `${Math.round(v * 100)}%`;

  return (
    <>
      <PageHeader title={t("gap.title")} sub={t("gap.readinessFor", { role: d.track.name })} actions={<Button variant="secondary" onClick={() => setExplain(true)} loading={ex.isFetching}>{t("gap.explain")}</Button>} />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <h2 className="text-sm text-muted">{t("overview.readiness")}</h2>
          <p className="text-4xl font-semibold">{formatPercent(r.overall)}</p>
          <Progress value={r.overall} label={t("overview.readiness")} className="mt-3" />
          <p className="mt-2 text-sm text-muted">{t("overview.met", { met: r.met_count, total: r.total })}</p>
          <p className="mt-3 text-xs text-muted">{d.disclaimer}</p>
        </Card>
        <Card className="lg:col-span-2">
          <CardTitle>{t("gap.formula")}</CardTitle>
          <p className="font-mono text-xs" dir="ltr">skill_score = evidence × performance × recency × level × prerequisites</p>
          <p className="mt-1 font-mono text-xs" dir="ltr">readiness = Σ(importance × skill_score) / Σ(importance)</p>
          <ul className="mt-3 grid gap-1 text-xs text-muted sm:grid-cols-2">
            <li><b>{t("gap.evidenceWeight")}</b>: {t("status.self_reported")} 0.1 · {t("status.evidence_submitted")} 0.3 · {t("status.partially_demonstrated")} 0.55 · {t("status.demonstrated")} 0.9 · {t("status.independently_reviewed")} 1.0</li>
            <li><b>{t("gap.performance")}</b>: {t("gap.performanceHint")}</li>
            <li><b>{t("gap.recency")}</b>: {t("gap.recencyHint")}</li>
            <li><b>{t("gap.levelF")}</b>: {t("gap.levelHint")}</li>
            <li><b>{t("gap.prereq")}</b>: {t("gap.prereqHint")}</li>
          </ul>
        </Card>
      </div>

      {explain && (
        <Card className="mt-6">
          <div className="mb-2 flex items-center gap-2"><CardTitle className="mb-0">{t("gap.explain")}</CardTitle>{ex.data && <SourceLabel generatedBy={ex.data.generated_by} isMock={ex.data.is_mock} />}</div>
          {ex.isLoading && <Loading />}
          {ex.error && <ErrorState error={ex.error} />}
          {ex.data && (
            <>
              <Prose text={ex.data.summary} />
              <ul className="mt-3 space-y-2 text-sm">
                {ex.data.priorities.map((p) => <li key={p.skill}><b>{names[p.skill] ?? p.skill}:</b> {p.explanation}</li>)}
              </ul>
              {ex.data.encouragement && <p className="mt-3 text-sm text-muted">{ex.data.encouragement}</p>}
              {!!ex.data.verification_issues?.length && <p className="mt-2 text-xs text-warn">{t("strategist.corrections")}: {ex.data.verification_issues.join("; ")}</p>}
            </>
          )}
        </Card>
      )}

      <Card className="mt-6">
        <CardTitle>{t("gap.score")}</CardTitle>
        <SkillBars label={t("gap.score")} data={r.skills.map((s) => ({ name: s.name, score: Math.round(s.score * 100), importance: s.importance }))} />
      </Card>

      <Card className="mt-6 overflow-x-auto">
        <CardTitle>{t("gap.missing")}</CardTitle>
        <table className="w-full min-w-[760px] text-sm">
          <caption className="sr-only">{t("gap.title")}</caption>
          <thead className="text-start text-xs text-muted">
            <tr>
              {[t("skills.evTitle"), t("profile.status"), t("gap.importance"), t("gap.evidenceWeight"), t("gap.performance"), t("gap.recency"), t("gap.levelF"), t("gap.prereq"), t("gap.score"), t("gap.severity")].map((h) => (
                <th key={h} scope="col" className="px-2 py-2 text-start font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {r.skills.map((s) => (
              <tr key={s.slug}>
                <th scope="row" className="px-2 py-2 text-start font-medium">
                  <Link href={`/app/skills/${s.slug}`} className="hover:text-brand">{s.name}</Link>
                  {s.is_core && <span className="ms-1 text-xs text-muted">*</span>}
                  <span className="block text-xs font-normal text-muted">{s.next_action}</span>
                </th>
                <td className="px-2"><StatusBadge status={s.status} /></td>
                <td className="px-2">{s.importance.toFixed(2)}</td>
                <td className="px-2">{s.evidence_weight.toFixed(2)}</td>
                <td className="px-2">{s.performance_factor.toFixed(2)}</td>
                <td className="px-2">{s.recency_factor.toFixed(2)}</td>
                <td className="px-2">{s.level_factor.toFixed(2)}</td>
                <td className="px-2">{s.prerequisite_factor.toFixed(2)}</td>
                <td className="px-2 font-medium">{pct(s.score)}</td>
                <td className="px-2"><Badge tone={sevTone[s.gap_severity]}>{t(`gap.sev_${s.gap_severity}`)}</Badge></td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-muted">{t("gap.coreNote")}</p>
      </Card>

      <Card className="mt-6">
        <CardTitle>{t("gap.sequence")}</CardTitle>
        <ol className="flex flex-wrap gap-2 text-sm">
          {d.learning_sequence.map((s, i) => (
            <li key={s} className="rounded-full bg-surface-2 px-3 py-1"><span className="text-muted">{i + 1}.</span> {names[s] ?? s}</li>
          ))}
        </ol>
        {d.weak_prerequisites.length > 0 && <p className="mt-3 text-sm text-muted">{t("gap.weakPrereqs")}: {d.weak_prerequisites.map((s) => names[s] ?? s).join(", ")}</p>}
      </Card>
    </>
  );
}
