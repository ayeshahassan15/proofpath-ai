"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, ExternalLink } from "lucide-react";
import { Badge, Button } from "@/components/ui";
import { put } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Resource } from "@/lib/types";

/** A curated resource. URLs come only from the reviewed catalogue, never from model output. */
export function ResourceItem({ r, invalidate }: { r: Resource; invalidate: unknown[] }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const progress = useMutation({
    mutationFn: (status: "started" | "completed") => put(`/resources/${r.id}/progress`, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: invalidate }),
  });
  return (
    <li className="rounded-lg border border-border p-3 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <a
          href={r.url}
          target="_blank"
          rel="noopener noreferrer nofollow"
          className="inline-flex items-center gap-1 font-medium text-brand hover:underline"
          onClick={() => !r.progress && progress.mutate("started")}
        >
          {r.title} <ExternalLink className="size-3" aria-hidden />
        </a>
        <div className="flex flex-wrap gap-1">
          <Badge>{r.type}</Badge>
          <Badge>L{r.level}</Badge>
          {r.free && <Badge tone="ok">{t("learning.free")}</Badge>}
          {r.language !== "en" && <Badge>{r.language}</Badge>}
        </div>
      </div>
      <p className="mt-1 text-muted">{r.description}</p>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <span>
          {r.source}
          {r.minutes ? ` · ${r.minutes} min` : ""}
          {r.license ? ` · ${r.license}` : ""}
        </span>
        {r.progress === "completed" ? (
          <span className="inline-flex items-center gap-1 text-ok">
            <CheckCircle2 className="size-3" aria-hidden /> {t("learning.completed")}
          </span>
        ) : (
          <Button variant="ghost" size="sm" onClick={() => progress.mutate("completed")} loading={progress.isPending}>
            {t("learning.markRead")}
          </Button>
        )}
      </div>
    </li>
  );
}
