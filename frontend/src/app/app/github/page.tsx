"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Lock, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Card, CardTitle, Empty, ErrorState, Field, InlineError, Input, Loading, Notice, PageHeader } from "@/components/ui";
import { del, get, post, put } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

type Status = { oauth_configured: boolean; connected: boolean; login: string | null; allow_private: boolean; last_synced_at: string | null };
type Report = {
  skills: { skill: string; reasons: string[] }[];
  quality: Record<string, number | boolean | null>;
  evidence_strength: string;
  limitations: string[];
};
type Repo = {
  id: string; full_name: string; html_url: string; description: string | null; is_private: boolean; is_fork: boolean; selected: boolean;
  languages: Record<string, number> | null; pushed_at: string | null; analysis_status: string | null; analysis: Report | null;
};

function RepoCard({ r }: { r: Repo }) {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const analyze = useMutation({ mutationFn: () => post(`/github/repos/${r.id}/analyze`), onSuccess: () => qc.invalidateQueries({ queryKey: ["gh-repos"] }) });
  const langs = Object.keys(r.languages ?? {}).slice(0, 5);
  return (
    <Card as="li" className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <a href={r.html_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 font-medium text-brand hover:underline" dir="ltr">
          {r.full_name} <ExternalLink className="size-3" aria-hidden />
        </a>
        <div className="flex gap-1">
          {r.is_private && <Badge><Lock className="size-3" aria-hidden /> private</Badge>}
          {r.is_fork && <Badge tone="warn">fork</Badge>}
        </div>
      </div>
      {r.description && <p className="mt-1 text-sm text-muted">{r.description}</p>}
      <p className="mt-1 text-xs text-muted">{langs.join(" · ")} {r.pushed_at && `· ${formatDate(r.pushed_at)}`}</p>
      <div className="mt-3"><Button size="sm" variant="secondary" onClick={() => analyze.mutate()} loading={analyze.isPending}>{t("github.analyze")}</Button></div>
      <InlineError error={analyze.error} />
      {r.analysis && (
        <div className="mt-3 space-y-2 border-t border-border pt-3 text-sm">
          <p>{t("github.strength")}: <Badge tone={r.analysis.evidence_strength === "moderate" ? "ok" : "warn"}>{r.analysis.evidence_strength}</Badge></p>
          {r.analysis.skills.length > 0 && (
            <div><p className="font-medium">{t("github.signals")}</p><ul className="list-disc ps-5 text-xs text-muted">{r.analysis.skills.map((s) => <li key={s.skill}><b>{s.skill}</b>: {s.reasons.join("; ")}</li>)}</ul></div>
          )}
          <div className="flex flex-wrap gap-1 text-xs">
            {(["has_readme", "has_tests", "has_ci", "has_docker", "has_license"] as const).map((k) => <Badge key={k} tone={r.analysis!.quality[k] ? "ok" : "neutral"}>{k.replace("has_", "")}</Badge>)}
          </div>
          <div><p className="font-medium">{t("github.limitations")}</p><ul className="list-disc ps-5 text-xs text-muted">{r.analysis.limitations.map((l) => <li key={l}>{l}</li>)}</ul></div>
        </div>
      )}
    </Card>
  );
}

export default function GithubPage() {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ["gh-status"], queryFn: () => get<Status>("/github/status") });
  const repos = useQuery({ queryKey: ["gh-repos"], queryFn: () => get<{ items: Repo[] }>("/github/repos"), enabled: !!status.data?.connected });
  const [allowPrivate, setAllowPrivate] = useState(false);
  const [token, setToken] = useState("");
  const refresh = () => { qc.invalidateQueries({ queryKey: ["gh-status"] }); qc.invalidateQueries({ queryKey: ["gh-repos"] }); };
  const oauth = useMutation({ mutationFn: () => post<{ url: string }>("/github/oauth/start", { allow_private: allowPrivate }), onSuccess: (r) => { window.location.href = r.url; } });
  const connectToken = useMutation({ mutationFn: () => post("/github/token", { token, allow_private: allowPrivate }), onSuccess: () => { setToken(""); refresh(); } });
  const sync = useMutation({ mutationFn: () => post("/github/sync"), onSuccess: refresh });
  const disconnect = useMutation({ mutationFn: () => del("/github/connection"), onSuccess: refresh });
  const select = useMutation({ mutationFn: (ids: string[]) => put("/github/repos/selection", { repo_ids: ids }), onSuccess: refresh });

  if (status.isLoading) return <Loading />;
  if (status.error) return <ErrorState error={status.error} />;
  const s = status.data!;
  const items = repos.data?.items ?? [];
  const selected = items.filter((r) => r.selected);

  return (
    <>
      <PageHeader title={t("github.title")} sub={t("github.sub")} />
      {!s.connected ? (
        <Card>
          <label className="mb-4 flex items-center gap-2 text-sm"><input type="checkbox" checked={allowPrivate} onChange={(e) => setAllowPrivate(e.target.checked)} />{t("github.allowPrivate")}</label>
          {s.oauth_configured ? (
            <Button onClick={() => oauth.mutate()} loading={oauth.isPending}>{t("github.connectOAuth")}</Button>
          ) : <Notice tone="neutral">{t("github.notConfigured")}</Notice>}
          <InlineError error={oauth.error} />
          <form className="mt-6 space-y-3 border-t border-border pt-4" onSubmit={(e) => { e.preventDefault(); connectToken.mutate(); }}>
            <h2 className="font-semibold">{t("github.connectToken")}</h2>
            <Field label={t("github.token")} hint={t("github.tokenHint")}>
              {(id, d) => <Input id={id} aria-describedby={d} type="password" autoComplete="off" value={token} onChange={(e) => setToken(e.target.value)} minLength={20} required />}
            </Field>
            <InlineError error={connectToken.error} />
            <Button type="submit" variant="secondary" loading={connectToken.isPending}>{t("github.connectToken")}</Button>
          </form>
        </Card>
      ) : (
        <>
          <Card className="mb-6 flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="font-medium">{t("github.connectedAs", { login: s.login ?? "" })}</p>
              <p className="text-xs text-muted">{s.last_synced_at ? formatDate(s.last_synced_at, { dateStyle: "medium", timeStyle: "short" }) : ""}</p>
            </div>
            <div className="flex gap-2">
              <Button variant="secondary" onClick={() => sync.mutate()} loading={sync.isPending}><RefreshCw className="size-4" aria-hidden />{t("github.sync")}</Button>
              <Button variant="danger" onClick={() => { if (confirm(t("github.disconnect") + "?")) disconnect.mutate(); }} loading={disconnect.isPending}>{t("github.disconnect")}</Button>
            </div>
          </Card>
          <InlineError error={sync.error ?? disconnect.error} />
          {repos.isLoading ? <Loading /> : items.length === 0 ? <Empty>{t("app.none")}</Empty> : (
            <>
              <Card className="mb-6">
                <CardTitle>{t("nav.github")}</CardTitle>
                <fieldset>
                  <legend className="sr-only">{t("github.analyze")}</legend>
                  <ul className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3">
                    {items.map((r) => (
                      <li key={r.id}>
                        <label className="flex items-center gap-2 text-sm" dir="ltr">
                          <input type="checkbox" checked={r.selected} disabled={select.isPending}
                            onChange={(e) => select.mutate(e.target.checked ? [...selected.map((x) => x.id), r.id] : selected.filter((x) => x.id !== r.id).map((x) => x.id))} />
                          {r.full_name}{r.is_private && <Lock className="size-3" aria-label="private" />}
                        </label>
                      </li>
                    ))}
                  </ul>
                </fieldset>
                <InlineError error={select.error} />
              </Card>
              <ul className="grid gap-4 md:grid-cols-2">{selected.map((r) => <RepoCard key={r.id} r={r} />)}</ul>
            </>
          )}
        </>
      )}
    </>
  );
}
