"use client";

import { useMutation } from "@tanstack/react-query";
import { Mic, MicOff, Send, Volume2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useState } from "react";
import { AiNotice } from "@/components/ai-notice";
import { Badge, Button, Card, InlineError, PageHeader, Prose, SourceLabel, Textarea } from "@/components/ui";
import { post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { speak, useDictation } from "@/lib/speech";

type Answer = {
  answer: string;
  actions: { title: string; reason: string; kind: string; ref_id: string; ref?: { id: string; title: string; url?: string } }[];
  caveats: string[];
  corrections?: string[];
  generated_by: string;
  is_mock?: boolean;
  verification?: { issues?: string[] };
};
type Turn = { q: string; a?: Answer; error?: unknown };

export default function StrategistPage() {
  const { t, locale, speechTag } = useI18n();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const onText = useCallback((text: string) => setQuestion((q) => (q ? `${q} ${text}` : text)), []);
  const dict = useDictation(speechTag, onText);
  const ask = useMutation({
    mutationFn: (q: string) => post<Answer>("/ai/strategist", { question: q, language: locale }),
    onMutate: (q) => setTurns((ts) => [...ts, { q }]),
    onSuccess: (a) => setTurns((ts) => ts.map((x, i) => (i === ts.length - 1 ? { ...x, a } : x))),
    onError: (error) => setTurns((ts) => ts.map((x, i) => (i === ts.length - 1 ? { ...x, error } : x))),
  });
  const submit = () => {
    const q = question.trim();
    if (q.length < 3) return;
    setQuestion("");
    ask.mutate(q);
  };

  return (
    <>
      <PageHeader title={t("strategist.title")} sub={t("strategist.sub")} />
      <div className="space-y-4" aria-live="polite">
        {turns.map((turn, i) => (
          <div key={i} className="space-y-2">
            <div className="ms-auto max-w-2xl rounded-xl bg-brand-soft px-4 py-3 text-sm">{turn.q}</div>
            {turn.a && (
              <Card className="max-w-3xl">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <SourceLabel generatedBy={turn.a.generated_by} isMock={turn.a.is_mock} />
                  <Button variant="ghost" size="sm" onClick={() => speak(turn.a!.answer, speechTag)} aria-label={t("strategist.listen")}>
                    <Volume2 className="size-4" aria-hidden /> {t("strategist.listen")}
                  </Button>
                </div>
                <Prose text={turn.a.answer} />
                {turn.a.actions.length > 0 && (
                  <>
                    <h3 className="mt-4 text-sm font-semibold">{t("strategist.actions")}</h3>
                    <ul className="mt-1 space-y-1 text-sm">
                      {turn.a.actions.map((a, j) => (
                        <li key={j}>
                          {a.ref ? (
                            a.kind === "resource" && a.ref.url ? (
                              <a href={a.ref.url} target="_blank" rel="noopener noreferrer nofollow" className="text-brand underline">{a.title}</a>
                            ) : (
                              <Link href={`/app/assessments/${a.ref.id}`} className="text-brand underline">{a.title}</Link>
                            )
                          ) : a.kind === "plan" ? (
                            <Link href="/app/learning" className="text-brand underline">{a.title}</Link>
                          ) : <b>{a.title}</b>}
                          {a.reason && <span className="text-muted"> — {a.reason}</span>}
                        </li>
                      ))}
                    </ul>
                  </>
                )}
                {!!turn.a.corrections?.length && <p className="mt-3 text-xs text-warn"><b>{t("strategist.corrections")}:</b> {turn.a.corrections.join(" ")}</p>}
                {turn.a.caveats.length > 0 && <p className="mt-3 text-xs text-muted"><b>{t("strategist.caveats")}:</b> {turn.a.caveats.join(" ")}</p>}
              </Card>
            )}
            {!!turn.error && <InlineError error={turn.error} />}
          </div>
        ))}
      </div>
      <Card className="sticky bottom-4 mt-6">
        <form onSubmit={(e) => { e.preventDefault(); submit(); }} className="space-y-3">
          <label htmlFor="q" className="sr-only">{t("strategist.placeholder")}</label>
          <Textarea id="q" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={t("strategist.placeholder")} className="min-h-20" maxLength={2000}
            onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(); }} />
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" loading={ask.isPending} disabled={question.trim().length < 3}><Send className="size-4 rtl:rotate-180" aria-hidden />{t("strategist.ask")}</Button>
            {dict.supported ? (
              <Button type="button" variant="secondary" onClick={dict.listening ? dict.stop : dict.start} aria-pressed={dict.listening}>
                {dict.listening ? <MicOff className="size-4" aria-hidden /> : <Mic className="size-4" aria-hidden />}
                {dict.listening ? t("strategist.stop") : t("strategist.speak")}
              </Button>
            ) : <span className="text-xs text-muted">{t("strategist.voiceUnsupported")}</span>}
            {dict.listening && <Badge tone="bad">● REC</Badge>}
            {dict.error && <span className="text-xs text-bad">{dict.error}</span>}
          </div>
          <AiNotice />
        </form>
      </Card>
    </>
  );
}
