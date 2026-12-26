"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AiNotice } from "@/components/ai-notice";
import { Badge, Button, Card, Empty, ErrorState, InlineError, Loading, PageHeader, Progress, SourceLabel } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { LearningPath } from "@/lib/types";

export default function LearningPage() {
  const { t, formatDate, locale } = useI18n();
  const qc = useQueryClient();
  const router = useRouter();
  const q = useQuery({ queryKey: ["paths"], queryFn: () => get<{ items: LearningPath[] }>("/learning-paths") });
  const gen = useMutation({
    mutationFn: () => post<LearningPath>("/learning-paths", { language: locale }),
    onSuccess: (p) => { qc.invalidateQueries({ queryKey: ["paths"] }); router.push(`/app/learning/${p.id}`); },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const items = q.data!.items;
  return (
    <>
      <PageHeader title={t("learning.title")} actions={<Button onClick={() => gen.mutate()} loading={gen.isPending}>{items.length ? t("learning.regenerate") : t("learning.generate")}</Button>} />
      <AiNotice className="mb-4" />
      <InlineError error={gen.error} />
      {items.length === 0 ? <Empty>{t("learning.noPlan")}</Empty> : (
        <ul className="grid gap-4 md:grid-cols-2">
          {items.map((p) => (
            <Card key={p.id} as="li">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={p.status === "active" ? "ok" : "neutral"}>{p.status === "active" ? t("learning.inProgress") : t("learning.archived")}</Badge>
                <SourceLabel generatedBy={p.generated_by} />
                <span className="text-xs text-muted">v{p.version} · {formatDate(p.created_at)}</span>
              </div>
              <Link href={`/app/learning/${p.id}`} className="mt-2 block text-lg font-semibold hover:text-brand">{p.title}</Link>
              <p className="mt-1 text-sm text-muted">{p.objective}</p>
              <Progress value={p.progress.percent / 100} label={p.title} className="mt-3" />
              <p className="mt-1 text-xs text-muted">{p.progress.done}/{p.progress.total} · {p.rationale.summary ? t("learning.weeks", { n: p.rationale.summary.weeks }) : ""}</p>
            </Card>
          ))}
        </ul>
      )}
    </>
  );
}
