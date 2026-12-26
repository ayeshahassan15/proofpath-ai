"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Badge, ButtonLink, Card, CardTitle, CodeBlock, ErrorState, Loading, Notice, PageHeader, Progress, Prose, SourceLabel } from "@/components/ui";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { AttemptResult } from "@/lib/types";

export default function ResultPage() {
  const { id } = useParams<{ id: string }>();
  const { t, formatPercent } = useI18n();
  const q = useQuery({
    queryKey: ["attempt", id],
    queryFn: () => get<AttemptResult>(`/attempts/${id}`),
    refetchInterval: (query) => (query.state.data && !query.state.data.challenge && query.state.data.status !== "expired" ? 3000 : false),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const r = q.data!;
  if (!r.challenge) return <Notice>{r.status === "in_progress" ? t("assess.submitting") : r.status === "expired" ? t("assess.timeUp") : r.status}</Notice>;
  const fb = r.feedback;
  const execErr = (r.execution as { execution_error?: string } | null)?.execution_error;

  return (
    <>
      <PageHeader title={`${t("assess.result")}: ${r.challenge.title}`} sub={r.challenge.skill.name} actions={
        <>
          {r.other_challenge_id && <ButtonLink href={`/app/assessments/${r.other_challenge_id}`}>{t("assess.otherQuestion")}</ButtonLink>}
          <ButtonLink href={`/app/assessments/${r.challenge.id}`} variant="secondary">{t("assess.tryAgain")}</ButtonLink>
        </>
      } />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card>
          <p className="text-sm text-muted">{t("assess.score")}</p>
          <p className="text-4xl font-semibold">{r.score == null ? "—" : formatPercent(r.score)}</p>
          {r.score != null && <Progress value={r.score} label={t("assess.score")} className="mt-2" />}
          <div className="mt-3">{r.passed ? <Badge tone="ok"><CheckCircle2 className="size-3" aria-hidden /> {t("assess.passed")}</Badge> : <Badge tone="warn">{t("assess.notPassed")}</Badge>}</div>
          <dl className="mt-4 space-y-1 text-sm">
            <div className="flex justify-between gap-2"><dt className="text-muted">{t("assess.evaluator")}</dt><dd>{r.evaluator}</dd></div>
            {r.confidence != null && <div className="flex justify-between gap-2"><dt className="text-muted">{t("skills.confidence")}</dt><dd>{formatPercent(r.confidence)}</dd></div>}
            {r.try_number != null && <div className="flex justify-between gap-2"><dt className="text-muted">{t("assess.tryNumber")}</dt><dd>{r.try_number}</dd></div>}
            {r.hints_used != null && <div className="flex justify-between gap-2"><dt className="text-muted">{t("assess.hintsUsed", { n: "" }).replace(/:\s*$/, "")}</dt><dd>{r.hints_used}</dd></div>}
          </dl>
          {r.next && <p className="mt-4 text-sm">{t("assess.nextDifficulty", { n: `L${r.next.difficulty}` })} <span className="block text-xs text-muted">{r.next.reason}</span></p>}
          {r.evidence_note && <p className="mt-4 text-xs text-muted">{r.evidence_note}</p>}
        </Card>

        <Card className="lg:col-span-2">
          <CardTitle>{t("assess.criteria")}</CardTitle>
          <ul className="space-y-3">
            {r.criteria.map((c) => (
              <li key={c.criterion} className="text-sm">
                <div className="flex justify-between gap-2"><span className="font-medium">{c.criterion} <span className="text-xs text-muted">({Math.round(c.weight * 100)}% · {c.method})</span></span><span>{formatPercent(c.score)}</span></div>
                <Progress value={c.score} label={c.criterion} className="mt-1" />
                {c.notes && <p className="mt-1 text-xs text-muted">{c.notes}</p>}
              </li>
            ))}
          </ul>
          {r.test_results.length > 0 && (
            <>
              <h3 className="mt-5 mb-2 text-sm font-semibold">{t("assess.tests")}</h3>
              <ul className="space-y-1 text-sm">
                {r.test_results.map((tr, i) => (
                  <li key={i} className="flex items-start gap-2">
                    {tr.status === "passed" ? <CheckCircle2 className="mt-0.5 size-4 text-ok" aria-label={t("assess.passed")} /> : <XCircle className="mt-0.5 size-4 text-bad" aria-label={t("assess.notPassed")} />}
                    <span>{tr.name}{tr.message && <span className="block text-xs text-muted" dir="ltr">{tr.message}</span>}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {execErr && <div className="mt-3"><CodeBlock>{execErr}</CodeBlock></div>}
        </Card>

        {fb && (
          <Card className="lg:col-span-3">
            <div className="mb-3 flex items-center gap-2"><CardTitle className="mb-0">{t("assess.feedback")}</CardTitle><SourceLabel generatedBy={fb.generated_by} /></div>
            <Prose text={fb.summary} />
            <div className="mt-4 grid gap-6 md:grid-cols-3">
              <div><h3 className="text-sm font-semibold">{t("assess.strengths")}</h3><ul className="mt-1 list-disc ps-5 text-sm">{fb.strengths.map((s) => <li key={s}>{s}</li>)}</ul></div>
              <div><h3 className="text-sm font-semibold">{t("assess.mistakes")}</h3><ul className="mt-1 space-y-1 text-sm">{fb.mistakes.map((m) => <li key={m.mistake}><b>{m.mistake}</b> — {m.explanation}</li>)}</ul></div>
              <div><h3 className="text-sm font-semibold">{t("assess.nextSteps")}</h3><ul className="mt-1 list-disc ps-5 text-sm">{fb.next_steps.map((s) => <li key={s}>{s}</li>)}</ul></div>
            </div>
            {fb.expected_outcome && <div className="mt-4"><h3 className="text-sm font-semibold">{t("assess.expected")}</h3><Prose text={fb.expected_outcome} /></div>}
            {fb.expected_withheld && <p className="mt-4 text-sm text-muted">{t("assess.answerLater")}</p>}
            {fb.language_quality_note && <p className="mt-3 text-xs text-muted">{fb.language_quality_note}</p>}
          </Card>
        )}

        {r.submission && (
          <Card className="lg:col-span-3">
            <CardTitle>{t("assess.answer")}</CardTitle>
            {r.submission.selected_option && <p className="text-sm">{r.challenge.options.find((o) => o.id === r.submission!.selected_option)?.text}</p>}
            {r.submission.code && <CodeBlock>{r.submission.code}</CodeBlock>}
            {r.submission.answer_text && <Prose text={r.submission.answer_text} />}
            {!!r.hints?.length && <p className="mt-3 text-xs text-muted">{t("assess.hint")}: {r.hints.join(" · ")}</p>}
          </Card>
        )}
      </div>
      <p className="mt-6 text-xs text-muted">{t("app.notCertification")} <Link className="underline" href="/app/assessments">{t("nav.assessments")}</Link></p>
    </>
  );
}
