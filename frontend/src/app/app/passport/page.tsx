"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Printer } from "lucide-react";
import { useEffect, useState } from "react";
import { PassportQr } from "@/components/passport/passport-qr";
import { PassportView, type PassportData } from "@/components/passport/passport-view";
import { Badge, Button, Card, CardTitle, ErrorState, Field, InlineError, Input, Loading, Notice, PageHeader, Select, Textarea } from "@/components/ui";
import { del, get, patch, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

type Settings = { visibility: "private" | "link" | "public"; public_slug: string | null; headline: string | null; summary: string | null; sections: Record<string, boolean>; hidden_skill_ids: string[] };
type Link = { id: string; label: string | null; token_hint: string; state: string; expires_at: string | null; view_count: number; created_at: string };
const SECTIONS = ["skills", "assessments", "projects", "github", "progress", "country", "email"] as const;

export default function PassportPage() {
  const { t, formatDate } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["passport"], queryFn: () => get<{ settings: Settings; view: PassportData }>("/passport") });
  const links = useQuery({ queryKey: ["passport-links"], queryFn: () => get<{ items: Link[] }>("/passport/links") });
  const [s, setS] = useState<Settings | null>(null);
  // Fill the form once; later reloads (for example after creating a link) must not undo changes that are not saved yet.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => { if (q.data) setS((cur) => cur ?? q.data.settings); }, [q.data]);
  const save = useMutation({
    mutationFn: () => patch("/passport", { visibility: s!.visibility, headline: s!.headline || null, summary: s!.summary || null, sections: s!.sections, hidden_skill_ids: s!.hidden_skill_ids }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["passport"] }),
  });
  const [label, setLabel] = useState("");
  const [days, setDays] = useState(30);
  const [newLink, setNewLink] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const create = useMutation({
    mutationFn: () => post<{ path: string }>("/passport/links", { label: label || null, expires_days: days }),
    onSuccess: (r) => { setNewLink(`${window.location.origin}${r.path}`); setCopied(false); setLabel("");
      // The server opens a private passport for share links; show that in the form too.
      setS((cur) => cur && cur.visibility === "private" ? { ...cur, visibility: "link" } : cur);
      qc.invalidateQueries({ queryKey: ["passport-links"] }); qc.invalidateQueries({ queryKey: ["passport"] }); },
  });
  const revoke = useMutation({ mutationFn: (id: string) => del(`/passport/links/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["passport-links"] }) });

  if (q.isLoading || !s) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const view = q.data!.view;
  // From the saved settings, not the form: the page only opens once "Public page" is saved.
  const saved = q.data!.settings;
  const publicUrl = saved.visibility === "public" && saved.public_slug && typeof window !== "undefined" ? `${window.location.origin}/passport/${saved.public_slug}` : null;
  const copy = async (text: string) => { await navigator.clipboard.writeText(text); setCopied(true); };

  return (
    <>
      <div className="no-print">
        <PageHeader title={t("passport.title")} actions={<Button variant="secondary" onClick={() => window.print()}><Printer className="size-4" aria-hidden />{t("passport.print")}</Button>} />
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardTitle>{t("settings.preferences")}</CardTitle>
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
              <Field label={t("passport.visibility")}>
                {(id) => (
                  <Select id={id} value={s.visibility} onChange={(e) => setS({ ...s, visibility: e.target.value as Settings["visibility"] })}>
                    <option value="private">{t("passport.private")}</option>
                    <option value="link">{t("passport.link")}</option>
                    <option value="public">{t("passport.public")}</option>
                  </Select>
                )}
              </Field>
              {publicUrl ? (
                <>
                  <p className="text-sm">{t("passport.publicUrl")}: <a href={publicUrl} className="break-all text-brand underline" dir="ltr">{publicUrl}</a></p>
                  <PassportQr url={publicUrl} title={t("passport.qrTitle")} help={t("passport.qrHelp")} />
                </>
              ) : <p className="text-sm text-muted">{t("passport.qrNeedsPublic")}</p>}
              <Field label={t("passport.headline")} optional>{(id) => <Input id={id} value={s.headline ?? ""} onChange={(e) => setS({ ...s, headline: e.target.value })} />}</Field>
              <Field label={t("passport.summary")} optional>{(id) => <Textarea id={id} value={s.summary ?? ""} onChange={(e) => setS({ ...s, summary: e.target.value })} />}</Field>
              <fieldset>
                <legend className="mb-1 text-sm font-medium">{t("passport.sections")}</legend>
                <div className="flex flex-wrap gap-4">
                  {SECTIONS.map((k) => (
                    <label key={k} className="inline-flex items-center gap-2 text-sm">
                      <input type="checkbox" checked={!!s.sections[k]} onChange={(e) => setS({ ...s, sections: { ...s.sections, [k]: e.target.checked } })} />
                      {t(`passport.sec_${k}`)}
                    </label>
                  ))}
                </div>
              </fieldset>
              {view.skills && view.skills.length > 0 && (
                <fieldset>
                  <legend className="mb-1 text-sm font-medium">{t("passport.hiddenSkills")}</legend>
                  <div className="flex flex-wrap gap-3">
                    {view.skills.map((sk) => (
                      <label key={sk.skill_id} className="inline-flex items-center gap-2 text-sm">
                        <input type="checkbox" checked={s.hidden_skill_ids.includes(sk.skill_id)}
                          onChange={(e) => setS({ ...s, hidden_skill_ids: e.target.checked ? [...s.hidden_skill_ids, sk.skill_id] : s.hidden_skill_ids.filter((x) => x !== sk.skill_id) })} />
                        {sk.name}
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
              <InlineError error={save.error} />
              <div className="flex items-center gap-3"><Button type="submit" loading={save.isPending}>{t("app.save")}</Button>{save.isSuccess && <span role="status" className="text-sm text-ok">{t("app.saved")}</span>}</div>
            </form>
          </Card>
          <Card>
            <CardTitle>{t("passport.links")}</CardTitle>
            <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
              <Field label={t("passport.label")} optional>{(id) => <Input id={id} value={label} onChange={(e) => setLabel(e.target.value)} />}</Field>
              <Field label={t("passport.expires")}>{(id) => <Input id={id} type="number" min={1} max={365} value={days} onChange={(e) => setDays(Number(e.target.value))} className="w-24" />}</Field>
              <Button type="submit" loading={create.isPending}>{t("passport.createLink")}</Button>
            </form>
            <InlineError error={create.error} />
            {newLink && (
              <div className="mt-3 space-y-2">
                <Notice tone="warn">{t("passport.linkOnce")}</Notice>
                <div className="flex gap-2">
                  <Input readOnly value={newLink} dir="ltr" aria-label={t("passport.links")} onFocus={(e) => e.currentTarget.select()} />
                  <Button variant="secondary" onClick={() => copy(newLink)}><Copy className="size-4" aria-hidden />{copied ? t("passport.copied") : t("passport.copy")}</Button>
                </div>
                <PassportQr url={newLink} title={t("passport.qrLinkTitle")} help={t("passport.qrLinkHelp")} />
              </div>
            )}
            <ul className="mt-4 divide-y divide-border text-sm">
              {links.data?.items.map((l) => (
                <li key={l.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span>
                    {l.label ?? <span dir="ltr">{l.token_hint}…</span>}{" "}
                    <Badge tone={l.state === "active" ? "ok" : "neutral"}>{l.state}</Badge>
                    <span className="block text-xs text-muted">{t("passport.views", { n: l.view_count })} · {formatDate(l.expires_at)}</span>
                  </span>
                  {l.state === "active" && <Button size="sm" variant="ghost" onClick={() => revoke.mutate(l.id)}>{t("passport.revoke")}</Button>}
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <h2 className="mt-8 mb-3 text-lg font-semibold">{t("passport.preview")}</h2>
      </div>
      <PassportView p={view} />
    </>
  );
}
