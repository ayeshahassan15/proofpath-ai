"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { PassportView, type PassportData } from "@/components/passport/passport-view";
import { Loading, Notice } from "@/components/ui";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function PublicPassport() {
  const { slug } = useParams<{ slug: string }>();
  const { t } = useI18n();
  const q = useQuery({ queryKey: ["public-passport", slug], queryFn: () => get<PassportData>(`/public/passport/${encodeURIComponent(slug)}`), retry: false });
  return (
    <div className="mx-auto max-w-4xl px-4 py-8">
      {q.isLoading ? <Loading /> : q.error ? <Notice tone="bad">{t("passport.notFound")}</Notice> : <PassportView p={q.data!} />}
    </div>
  );
}
