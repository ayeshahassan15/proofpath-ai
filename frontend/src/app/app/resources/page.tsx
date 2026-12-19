"use client";

import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import { useState } from "react";
import { ResourceItem } from "@/components/learning/resource-item";
import { Badge, Card, CardTitle, Empty, ErrorState, Input, Loading, PageHeader, Select } from "@/components/ui";
import { get } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { CatalogSkill, Resource } from "@/lib/types";

type Hit = { resource_id: string; title: string; url: string; language: string; level: number; score: number; excerpt: string };

export default function ResourcesPage() {
  const { t } = useI18n();
  const [skill, setSkill] = useState("");
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => get<{ items: CatalogSkill[] }>("/skills/catalog") });
  const list = useQuery({ queryKey: ["resources", skill], queryFn: () => get<{ items: Resource[] }>("/resources", { skill, page_size: 100 }) });
  const search = useQuery({ queryKey: ["resource-search", submitted, skill], queryFn: () => get<{ items: Hit[] }>("/resources/search", { q: submitted, skill, k: 8 }), enabled: submitted.length >= 2 });
  return (
    <>
      <PageHeader title={t("nav.resources")} sub={t("learning.searchResources")} />
      <form className="mb-6 flex flex-wrap gap-3" onSubmit={(e) => { e.preventDefault(); setSubmitted(query.trim()); }} role="search">
        <Input type="search" aria-label={t("learning.searchResources")} placeholder={t("learning.searchResources")} value={query} onChange={(e) => setQuery(e.target.value)} className="max-w-md" />
        <Select aria-label={t("assess.skill")} value={skill} onChange={(e) => setSkill(e.target.value)} className="w-auto">
          <option value="">{t("assess.skill")}: {t("skills.all")}</option>
          {catalog.data?.items.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
        </Select>
      </form>
      {submitted && (
        <Card className="mb-6">
          <CardTitle>{t("app.search")}: “{submitted}”</CardTitle>
          {search.isLoading ? <Loading /> : search.error ? <ErrorState error={search.error} /> : search.data?.items.length ? (
            <ul className="space-y-2">
              {search.data.items.map((h) => (
                <li key={h.resource_id} className="text-sm">
                  <a href={h.url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 font-medium text-brand hover:underline">{h.title} <ExternalLink className="size-3" aria-hidden /></a>
                  <Badge className="ms-2">{Math.round(h.score * 100)}%</Badge>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">{t("app.none")}</p>}
        </Card>
      )}
      {list.isLoading ? <Loading /> : list.error ? <ErrorState error={list.error} /> : list.data!.items.length === 0 ? <Empty>{t("app.none")}</Empty> : (
        <ul className="grid gap-3 md:grid-cols-2">{list.data!.items.map((r) => <ResourceItem key={r.id} r={r} invalidate={["resources"]} />)}</ul>
      )}
    </>
  );
}
