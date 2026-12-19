"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge, Button, Card, Empty, ErrorState, InlineError, Loading, PageHeader, Progress, SourceLabel } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Project } from "@/lib/types";

export default function ProjectsPage() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const router = useRouter();
  const [useAi, setUseAi] = useState(true);
  const q = useQuery({ queryKey: ["projects"], queryFn: () => get<{ items: Project[] }>("/projects") });
  const gen = useMutation({
    mutationFn: () => post<Project>("/projects", { use_ai: useAi }),
    onSuccess: (p) => { qc.invalidateQueries({ queryKey: ["projects"] }); router.push(`/app/projects/${p.id}`); },
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  return (
    <>
      <PageHeader
        title={t("projects.title")}
        actions={
          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" checked={useAi} onChange={(e) => setUseAi(e.target.checked)} />{t("projects.useAi")}</label>
            <Button onClick={() => gen.mutate()} loading={gen.isPending}>{t("projects.generate")}</Button>
          </div>
        }
      />
      <InlineError error={gen.error} />
      {q.data!.items.length === 0 ? <Empty>{t("projects.noProjects")}</Empty> : (
        <ul className="grid gap-4 md:grid-cols-2">
          {q.data!.items.map((p) => (
            <Card key={p.id} as="li">
              <div className="flex flex-wrap items-center gap-2"><Badge tone={p.status === "completed" ? "ok" : "brand"}>{p.status}</Badge><SourceLabel generatedBy={p.generated_by} /></div>
              <Link href={`/app/projects/${p.id}`} className="mt-2 block text-lg font-semibold hover:text-brand">{p.title}</Link>
              <p className="mt-1 text-sm text-muted">{p.problem_statement}</p>
              <Progress value={p.progress.total ? p.progress.accepted / p.progress.total : 0} label={p.title} className="mt-3" />
              <p className="mt-1 text-xs text-muted">{p.progress.accepted}/{p.progress.total} {t("projects.status_accepted").toLowerCase()}</p>
            </Card>
          ))}
        </ul>
      )}
    </>
  );
}
