"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { AiStatus } from "@/lib/types";

/** Shown next to boxes whose text goes to an AI service: who may read it, or why AI is off for this person. */
export function AiNotice({ status, className }: { status?: AiStatus; className?: string }) {
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["ai-status"], queryFn: () => get<AiStatus>("/ai/status"), enabled: !status, staleTime: 60_000 });
  const s = status ?? q.data;
  if (!s) return null;
  const text = s.free_plan ? t("ai.freeNotice") : s.reason === "country" ? t("ai.countryOff") : s.reason === "no_country" ? t("ai.noCountry") : null;
  if (!text) return null;
  return (
    <p className={`text-xs text-muted ${className ?? ""}`}>
      {text} {s.reason === "no_country" && <Link href="/app/profile" className="text-brand underline">{t("nav.profile")}</Link>}
    </p>
  );
}
