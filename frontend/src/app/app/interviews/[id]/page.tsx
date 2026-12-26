"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mic, MicOff, Send, Volume2 } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Badge, Button, ButtonLink, Card, CardTitle, Dialog, ErrorState, InlineError, Loading, PageHeader, Progress, Prose, SourceLabel, Textarea } from "@/components/ui";
import { isLocale, SPEECH_TAGS } from "@/i18n";
import { del, get, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { speak, stopSpeaking, useDictation } from "@/lib/speech";
import type { Interview } from "@/lib/types";

export default function InterviewPage() {
  const { id } = useParams<{ id: string }>();
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["interview", id], queryFn: () => get<Interview>(`/interviews/${id}`) });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const iv = q.data!;
  return (
    <>
      <PageHeader title={t("interview.title")} sub={iv.track ?? undefined} actions={<DeleteButton id={iv.id} />} />
      {iv.status === "completed" ? <Result iv={iv} />
        : iv.status === "answered" ? <Review iv={iv} />
        : <Question key={iv.answers.length} iv={iv} />}
    </>
  );
}

/** The interview keeps the language it was started in, even if the learner switches the app's language. */
function speechTagOf(iv: Interview) {
  return isLocale(iv.language) ? SPEECH_TAGS[iv.language] : SPEECH_TAGS.en;
}

function Question({ iv }: { iv: Interview }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const number = iv.answers.length + 1;
  const q = iv.questions[number - 1];
  const tag = speechTagOf(iv);
  // Drafts are kept in this browser tab, so a refresh or a lost connection does not lose the answer.
  const draftKey = `pp_interview_${iv.id}_${number}`;
  const [text, setText] = useState(() => sessionStorage.getItem(draftKey) ?? "");
  const heading = useRef<HTMLHeadingElement>(null);
  const onText = useCallback((s: string) => setText((x) => (x ? `${x} ${s}` : s)), []);
  const dict = useDictation(tag, onText);

  useEffect(() => {
    heading.current?.focus();
    return stopSpeaking;
  }, []);
  useEffect(() => sessionStorage.setItem(draftKey, text), [draftKey, text]);

  const send = useMutation({
    mutationFn: () => post<Interview>(`/interviews/${iv.id}/answers`, { number, text: text.trim() }),
    onSuccess: (next) => {
      sessionStorage.removeItem(draftKey);
      qc.setQueryData(["interview", iv.id], next);
    },
  });

  return (
    <Card className="max-w-3xl">
      <p className="text-sm text-muted">{t("interview.progress", { n: number, total: iv.questions.length })}</p>
      <Progress value={(number - 1) / iv.questions.length} label={t("interview.title")} className="mt-2" />
      <div className="mt-4 flex flex-wrap gap-1">
        <Badge tone="brand">{t(`interview.kind_${q.kind}`)}</Badge>
        {q.skill && <Badge>{q.skill}</Badge>}
      </div>
      <h2 ref={heading} tabIndex={-1} dir="auto" className="mt-3 text-lg font-semibold outline-none!">{q.question}</h2>
      <Button variant="ghost" size="sm" className="mt-1" onClick={() => speak(q.question, tag)}>
        <Volume2 className="size-4" aria-hidden /> {t("strategist.listen")}
      </Button>
      <form className="mt-3 space-y-3" onSubmit={(e) => { e.preventDefault(); dict.stop(); send.mutate(); }}>
        <label htmlFor="answer" className="block text-sm font-medium">{t("interview.yourAnswer")}</label>
        <Textarea id="answer" dir="auto" value={text} onChange={(e) => setText(e.target.value)} maxLength={5000} className="min-h-40" placeholder={t("interview.placeholder")} />
        <div className="flex flex-wrap items-center gap-2">
          <Button type="submit" loading={send.isPending} disabled={text.trim().length < 2}>
            <Send className="size-4 rtl:rotate-180" aria-hidden />
            {number === iv.questions.length ? t("interview.finish") : t("interview.nextQuestion")}
          </Button>
          {dict.supported ? (
            <Button type="button" variant="secondary" onClick={dict.listening ? dict.stop : dict.start} aria-pressed={dict.listening}>
              {dict.listening ? <MicOff className="size-4" aria-hidden /> : <Mic className="size-4" aria-hidden />}
              {dict.listening ? t("strategist.stop") : t("strategist.speak")}
            </Button>
          ) : <span className="text-xs text-muted">{t("strategist.voiceUnsupported")}</span>}
          {dict.error && <span role="alert" className="text-xs text-bad">{dict.error}</span>}
        </div>
        <InlineError error={send.error} />
      </form>
    </Card>
  );
}

function Review({ iv }: { iv: Interview }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const review = useMutation({
    mutationFn: () => post<Interview>(`/interviews/${iv.id}/review`),
    onSuccess: (done) => {
      qc.setQueryData(["interview", iv.id], done);
      qc.invalidateQueries({ queryKey: ["interviews"] });
    },
  });
  return (
    <Card className="max-w-3xl space-y-3">
      <CardTitle>{t("interview.allAnswered")}</CardTitle>
      <p className="text-sm text-muted">{t("interview.saved")}</p>
      <Button onClick={() => review.mutate()} loading={review.isPending}>{t("interview.getFeedback")}</Button>
      {review.isPending && <p role="status" className="text-sm text-muted">{t("interview.scoring")}</p>}
      <InlineError error={review.error} />
    </Card>
  );
}

function Result({ iv }: { iv: Interview }) {
  const { t, formatPercent } = useI18n();
  const fb = iv.feedback!;
  return (
    <div className="space-y-6">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-muted">{t("interview.score")}</p>
          <SourceLabel generatedBy={iv.generated_by} isMock={iv.is_mock} />
        </div>
        <p className="text-4xl font-semibold">{formatPercent(iv.score)}</p>
        <Progress value={iv.score ?? 0} label={t("interview.score")} className="mt-2" />
        <Prose text={fb.summary} className="mt-4" />
        {fb.next_steps.length > 0 && (
          <>
            <h2 className="mt-4 text-sm font-semibold">{t("interview.practiseNext")}</h2>
            <ul className="mt-1 list-disc space-y-1 ps-5 text-sm">{fb.next_steps.map((s, i) => <li key={i}>{s}</li>)}</ul>
          </>
        )}
        <p className="mt-4 text-xs text-muted">{t("interview.practiceOnly")}</p>
        <div className="mt-4"><ButtonLink href="/app/interviews">{t("interview.again")}</ButtonLink></div>
      </Card>
      {iv.questions.map((q, i) => {
        const r = fb.reviews[i];
        return (
          <Card key={i} as="article">
            <div className="flex items-start justify-between gap-3">
              <h2 dir="auto" className="font-medium">{i + 1}. {q.question}</h2>
              <Badge tone={r.score >= 0.8 ? "ok" : r.score >= 0.5 ? "warn" : "bad"}>{formatPercent(r.score)}</Badge>
            </div>
            <dl className="mt-3 space-y-3 text-sm">
              <Row label={t("interview.yourAnswer")} text={iv.answers[i]} />
              <Row label={t("interview.good")} text={r.good} />
              <Row label={t("interview.improve")} text={r.improve} />
              <Row label={t("interview.betterAnswer")} text={r.better_answer} />
            </dl>
          </Card>
        );
      })}
    </div>
  );
}

function Row({ label, text }: { label: string; text: string }) {
  if (!text) return null;
  return (
    <div>
      <dt className="font-semibold">{label}</dt>
      <dd dir="auto" className="mt-0.5 whitespace-pre-wrap text-muted">{text}</dd>
    </div>
  );
}

function DeleteButton({ id }: { id: string }) {
  const { t } = useI18n();
  const router = useRouter();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const remove = useMutation({
    mutationFn: () => del(`/interviews/${id}`),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["interviews"] });
      router.replace("/app/interviews");
    },
  });
  return (
    <>
      <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>{t("app.delete")}</Button>
      <Dialog open={open} onOpenChange={setOpen} title={t("interview.deleteTitle")} description={t("interview.deleteText")}>
        <InlineError error={remove.error} />
        <div className="mt-3 flex gap-2">
          <Button variant="danger" onClick={() => remove.mutate()} loading={remove.isPending || remove.isSuccess}>{t("app.delete")}</Button>
          <Button variant="secondary" onClick={() => setOpen(false)}>{t("app.cancel")}</Button>
        </div>
      </Dialog>
    </>
  );
}
