"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Card, Empty, ErrorState, Input, Loading, PageHeader, Select, StatusBadge } from "@/components/ui";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { type CatalogSkill, STATUS_ORDER, type SkillStatus, type UserSkill } from "@/lib/types";

export default function SkillsPage() {
  const { t, formatPercent } = useI18n();
  const mine = useQuery({ queryKey: ["my-skills"], queryFn: () => get<{ items: UserSkill[] }>("/me/skills") });
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => get<{ items: CatalogSkill[] }>("/skills/catalog") });
  const [status, setStatus] = useState<SkillStatus | "all">("all");
  const [query, setQuery] = useState("");

  const rows = useMemo(() => {
    const bySlug = new Map((mine.data?.items ?? []).map((u) => [u.skill.slug, u]));
    return (catalog.data?.items ?? [])
      .map((c) => ({ c, u: bySlug.get(c.slug) }))
      .filter(({ u }) => (status === "all" ? true : (u?.status ?? "not_assessed") === status))
      .filter(({ c }) => !query || c.name.toLowerCase().includes(query.toLowerCase()))
      .sort((a, b) => STATUS_ORDER.indexOf(b.u?.status ?? "not_assessed") - STATUS_ORDER.indexOf(a.u?.status ?? "not_assessed") || a.c.name.localeCompare(b.c.name));
  }, [mine.data, catalog.data, status, query]);

  if (mine.isLoading || catalog.isLoading) return <Loading />;
  if (mine.error) return <ErrorState error={mine.error} onRetry={() => mine.refetch()} />;

  return (
    <>
      <PageHeader title={t("skills.title")} sub={t("skills.sub")} />
      <div className="mb-4 flex flex-wrap gap-3">
        <label className="flex items-center gap-2 text-sm">
          <span>{t("skills.filter")}</span>
          <Select value={status} onChange={(e) => setStatus(e.target.value as SkillStatus | "all")} className="w-auto">
            <option value="all">{t("skills.all")}</option>
            {STATUS_ORDER.map((s) => <option key={s} value={s}>{t(`status.${s}`)}</option>)}
          </Select>
        </label>
        <Input type="search" placeholder={t("app.search")} aria-label={t("app.search")} value={query} onChange={(e) => setQuery(e.target.value)} className="max-w-xs" />
      </div>
      {rows.length === 0 ? <Empty>{t("app.none")}</Empty> : (
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {rows.map(({ c, u }) => (
            <Card key={c.slug} as="li" className="p-4">
              <div className="flex items-start justify-between gap-2">
                <Link href={`/app/skills/${c.slug}`} className="font-medium hover:text-brand">{c.name}</Link>
                <StatusBadge status={u?.status ?? "not_assessed"} />
              </div>
              <p className="mt-1 text-xs text-muted">{c.category_name}</p>
              {u?.best_score != null && <p className="mt-2 text-xs">{t("skills.bestScore")}: {formatPercent(u.best_score)}</p>}
            </Card>
          ))}
        </ul>
      )}
    </>
  );
}
