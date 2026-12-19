"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { PassportView, type PassportData } from "@/components/passport/passport-view";
import { Loading, Notice } from "@/components/ui";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function SharedPassport() {
  const { token } = useParams<{ token: string }>();
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["shared-passport", token], queryFn: () => get<PassportData>(`/public/passport/shared/${encodeURIComponent(token)}`), retry: false, staleTime: Infinity });
  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      {q.isLoading ? <Loading /> : q.error ? <Notice tone="bad">{t("passport.notFound")}</Notice> : <PassportView p={q.data!} />}
    </div>
  );
}
