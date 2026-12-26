"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { Lightbulb } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { Badge, Button, Card, CardTitle, CodeBlock, ErrorState, InlineError, Loading, Notice, PageHeader, Prose, SourceLabel, Textarea, cx } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Challenge } from "@/lib/types";

const WRITTEN = ["short_answer", "scenario", "explanation", "dataset_analysis", "project"];
const CODE = ["code", "sql", "debugging"];

export default function Workspace() {
  const { id } = useParams<{ id: string }>();
  const { t, locale } = useI18n();
  const router = useRouter();
  const q = useQuery({ queryKey: ["challenge", id], queryFn: () => get<Challenge>(`/challenges/${id}`) });
  const [attempt, setAttempt] = useState<string | null>(null);
  const [answer, setAnswer] = useState({ answer_text: "", code: "", selected_option: "", answers: {} as Record<string, string> });
  const [hints, setHints] = useState<string[]>([]);
  const start = useMutation({
    mutationFn: () => post<{ attempt_id: string }>(`/challenges/${id}/attempts`),
    onSuccess: (r) => { setAttempt(r.attempt_id); setAnswer((a) => ({ ...a, code: q.data?.starter_code ?? "" })); },
  });
  const hint = useMutation({ mutationFn: () => post<{ hints: string[] }>(`/attempts/${attempt}/hint`), onSuccess: (r) => setHints(r.hints) });
  const submit = useMutation({
    mutationFn: () =>
      post(`/attempts/${attempt}/submit`, {
        answer_text: answer.answer_text || null, code: answer.code || null, selected_option: answer.selected_option || null,
        answers: q.data?.challenge_type === "quiz" ? answer.answers : null, answer_language: locale,
      }),
    onSuccess: () => router.push(`/app/assessments/attempts/${attempt}`),
  });

  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const c = q.data!;
  const isCode = CODE.includes(c.challenge_type);
  const isWritten = WRITTEN.includes(c.challenge_type);
  const isQuiz = c.challenge_type === "quiz";
  const canSubmit = isQuiz ? c.options.every((x) => answer.answers[x.id]) : c.challenge_type === "mcq" ? !!answer.selected_option : isCode ? !!answer.code.trim() : !!answer.answer_text.trim();

  return (
    <>
      <PageHeader title={c.title} sub={c.description} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Badge tone="brand">{t(`assess.type_${c.challenge_type}` as never)}</Badge>
        <Badge>L{c.difficulty}</Badge>
        <Badge>{c.skill.name}</Badge>
        <SourceLabel generatedBy={c.generated_by} />
        {c.time_estimate_minutes && <span className="text-xs text-muted">{t("assess.timeEstimate", { n: c.time_estimate_minutes })}</span>}
      </div>
      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="min-w-0 lg:col-span-2">
          <CardTitle>{t("assess.instructions")}</CardTitle>
          {c.learning_objective && <p className="mb-2 text-sm text-muted">{c.learning_objective}</p>}
          <Prose text={c.instructions} />
          {c.files.length > 0 && c.files.map((f) => (
            <div key={f.name} className="mt-3"><p className="text-xs font-medium">{f.name}</p>{f.content && <CodeBlock>{f.content}</CodeBlock>}</div>
          ))}
          {c.deliverables.length > 0 && (<><h3 className="mt-4 text-sm font-semibold">{t("assess.deliverables")}</h3><ul className="list-disc ps-5 text-sm">{c.deliverables.map((d) => <li key={d}>{d}</li>)}</ul></>)}
          {c.visible_tests.length > 0 && (
            <>
              <h3 className="mt-4 text-sm font-semibold">{t("assess.visibleTests")}</h3>
              {c.visible_tests.map((vt, i) => <CodeBlock key={i}>{vt.code ?? JSON.stringify({ input: vt.input, expected: vt.expected }, null, 2)}</CodeBlock>)}
            </>
          )}
          {c.hidden_test_count > 0 && <p className="mt-2 text-xs text-muted">{t("assess.hiddenTests", { n: c.hidden_test_count })}</p>}
          <h3 className="mt-4 text-sm font-semibold">{t("assess.rubric")}</h3>
          <ul className="space-y-1 text-sm">{c.rubric.map((r) => <li key={r.criterion}><b>{r.criterion}</b> ({Math.round(r.weight * 100)}%) — <span className="text-muted">{r.description}</span></li>)}</ul>
        </Card>

        <Card className="min-w-0 lg:col-span-3">
          {!attempt ? (
            <div className="flex flex-col items-start gap-3">
              {isCode && <Notice>{t("assess.sandboxNote")}</Notice>}
              {isWritten && <Notice>{t("assess.langNote")}</Notice>}
              <Button onClick={() => start.mutate()} loading={start.isPending}>{t("assess.start")}</Button>
              <InlineError error={start.error} />
            </div>
          ) : (
            <form onSubmit={(e) => { e.preventDefault(); submit.mutate(); }} className="space-y-4">
              {c.challenge_type === "mcq" && (
                <fieldset>
                  <legend className="mb-2 text-sm font-medium">{t("assess.selectOption")}</legend>
                  <div className="space-y-2">
                    {c.options.map((o) => (
                      <label key={o.id} className={cx("flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm", answer.selected_option === o.id ? "border-brand bg-brand-soft" : "border-border")}>
                        <input type="radio" name="opt" value={o.id} checked={answer.selected_option === o.id} onChange={() => setAnswer({ ...answer, selected_option: o.id })} className="mt-0.5" />
                        <span>{o.text}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
              {isQuiz && c.options.map((x, i) => (
                <fieldset key={x.id} className="min-w-0 border-b border-border pb-5">
                  <legend className="mb-2 text-sm font-medium">{i + 1}. {x.text}</legend>
                  {x.code && <div className="mb-3"><CodeBlock>{x.code}</CodeBlock></div>}
                  <div className="space-y-2">
                    {x.options?.map((o) => (
                      <label key={o.id} className={cx("flex cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm", answer.answers[x.id] === o.id ? "border-brand bg-brand-soft" : "border-border hover:border-brand")}>
                        <input type="radio" name={x.id} value={o.id} checked={answer.answers[x.id] === o.id} onChange={() => setAnswer({ ...answer, answers: { ...answer.answers, [x.id]: o.id } })} className="mt-0.5" />
                        <span className="min-w-0 break-words">{o.text}</span>
                      </label>
                    ))}
                  </div>
                </fieldset>
              ))}
              {isCode && (
                <label className="block">
                  <span className="mb-1 block text-sm font-medium">{t("assess.starter")} ({c.language ?? c.challenge_type})</span>
                  <Textarea
                    className="code min-h-80 font-mono text-xs"
                    dir="ltr"
                    spellCheck={false}
                    value={answer.code}
                    onChange={(e) => setAnswer({ ...answer, code: e.target.value })}
                    onKeyDown={(e) => {
                      if (e.key === "Tab" && !e.shiftKey) {
                        e.preventDefault();
                        const el = e.currentTarget; const s = el.selectionStart; const v = el.value;
                        setAnswer({ ...answer, code: v.slice(0, s) + "    " + v.slice(el.selectionEnd) });
                        requestAnimationFrame(() => { el.selectionStart = el.selectionEnd = s + 4; });
                      }
                    }}
                  />
                </label>
              )}
              {(isWritten || c.challenge_type === "debugging") && (
                <label className="block">
                  <span className="mb-1 block text-sm font-medium">{t("assess.answer")}</span>
                  <Textarea className="min-h-48" value={answer.answer_text} onChange={(e) => setAnswer({ ...answer, answer_text: e.target.value })} />
                </label>
              )}
              {c.hint_count > 0 && (
                <div>
                  <Button type="button" variant="ghost" size="sm" onClick={() => hint.mutate()} disabled={hints.length >= c.hint_count} loading={hint.isPending}>
                    <Lightbulb className="size-4" aria-hidden /> {t("assess.hint")} ({hints.length}/{c.hint_count})
                  </Button>
                  <ul aria-live="polite" className="mt-2 list-disc space-y-1 ps-5 text-sm text-muted">{hints.map((h) => <li key={h}>{h}</li>)}</ul>
                </div>
              )}
              <InlineError error={submit.error} />
              <Button type="submit" disabled={!canSubmit} loading={submit.isPending}>{submit.isPending ? t("assess.submitting") : t("assess.submit")}</Button>
            </form>
          )}
        </Card>
      </div>
    </>
  );
}
