"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AiNotice } from "@/components/ai-notice";
import { Badge, Button, ButtonLink, Card, CardTitle, ErrorState, InlineError, Loading, Notice, PageHeader } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Interview, InterviewOverview } from "@/lib/types";

export default function InterviewsPage() {
  const { t, locale, formatDate, formatPercent } = useI18n();
  const router = useRouter();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["interviews"], queryFn: () => get<InterviewOverview>("/interviews") });
  const start = useMutation({
    mutationFn: () => post<Interview>("/interviews", { language: locale }),
    onSuccess: (iv) => {
      qc.setQueryData(["interview", iv.id], iv);
      router.push(`/app/interviews/${iv.id}`);
    },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const { ai, track, items, daily_limit } = q.data!;
  // Stay in the waiting state until the interview page opens, so the button cannot be pressed twice.
  const starting = start.isPending || start.isSuccess;

  return (
    <>
      <PageHeader title={t("interview.title")} sub={t("interview.sub")} />
      <Card>
        {!ai.available ? (
          ai.reason === "not_configured" ? <Notice>{t("interview.unavailable")}</Notice> : <AiNotice status={ai} className="text-sm" />
        ) : !track ? (
          <div className="space-y-3 text-sm">
            <p>{t("interview.noTrack")}</p>
            <ButtonLink href="/app/profile">{t("nav.profile")}</ButtonLink>
          </div>
        ) : (
          <div className="space-y-3">
            <p className="text-sm"><span className="text-muted">{t("interview.role")}:</span> <b>{track}</b></p>
            <ul className="list-disc space-y-1 ps-5 text-sm text-muted">
              <li>{t("interview.rule1")}</li>
              <li>{t("interview.rule2")}</li>
              <li>{t("interview.rule3")}</li>
              {!ai.free_plan && <li>{t("interview.privacy")}</li>}
            </ul>
            <AiNotice status={ai} />
            <Button onClick={() => start.mutate()} loading={starting}>{t("interview.start")}</Button>
            {starting && <p role="status" className="text-sm text-muted">{t("interview.preparing")}</p>}
            <InlineError error={start.error} />
            <p className="text-xs text-muted">{t("interview.limit", { n: daily_limit })}</p>
          </div>
        )}
      </Card>

      {items.length > 0 && (
        <Card className="mt-6">
          <CardTitle>{t("interview.past")}</CardTitle>
          <ul className="divide-y divide-border text-sm">
            {items.map((i) => (
              <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <Link href={`/app/interviews/${i.id}`} className="hover:text-brand">
                  {i.track ?? t("interview.title")} <span className="text-muted">· {formatDate(i.created_at)}</span>
                </Link>
                {i.score == null
                  ? <Badge>{t("interview.unfinished")}</Badge>
                  : <Badge tone={i.score >= 0.8 ? "ok" : i.score >= 0.5 ? "warn" : "bad"}>{formatPercent(i.score)}</Badge>}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  );
}
