"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { CountrySelect, EducationSelect } from "@/components/profile-selects";
import {
  Badge, Button, Card, CardTitle, Dialog, ErrorState, Field, InlineError, Input, Loading, Notice, PageHeader, Progress, Select,
  SourceLabel, Textarea,
} from "@/components/ui";
import { api, del, get, patch, post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { Track } from "@/lib/types";

type Profile = {
  headline: string | null; country: string | null; education_level: string | null; experience_level: string;
  current_occupation: string | null; career_objective: string | null; target_track_slug: string | null; bio: string | null;
};
type Item = { id: string; kind: string; title: string; organization: string | null; start_date: string | null; end_date: string | null; description: string | null; url: string | null; source: string };
type ExSkill = { name: string; evidence_quote: string; source_refs: string[]; taxonomy_slug: string | null };
type Resume = {
  document: null | {
    document_id: string; filename: string; status: string; notice: string;
    extraction: null | {
      skills: ExSkill[];
      experience: { title: string; organization: string; start_date: string; end_date: string; responsibilities: string[]; achievements: string[]; source_refs: string[] }[];
      education: { qualification: string; institution: string; start_date: string; end_date: string; source_refs: string[] }[];
      projects: { name: string; description: string; url: string; technologies: string[]; source_refs: string[] }[];
      certifications: { name: string; issuer: string; date: string; source_refs: string[] }[];
      missing_information: string[];
    };
    meta: { extractor?: string; issues?: string[] } | null;
    line_index: Record<string, string>;
  };
  analysis?: { completeness: number; checks: { key: string; present: boolean; suggestion: string | null }[]; disclaimer: string };
};

function ProfileForm() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["profile"], queryFn: () => get<Profile>("/profile") });
  const tracks = useQuery({ queryKey: ["careers"], queryFn: () => get<{ items: Track[] }>("/careers") });
  const [f, setF] = useState<Partial<Profile>>({});
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (q.data) setF(q.data);
  }, [q.data]);
  const save = useMutation({
    mutationFn: () =>
      patch("/profile", {
        headline: f.headline || null, country: f.country || null, education_level: f.education_level || null,
        current_occupation: f.current_occupation || null, career_objective: f.career_objective || null, bio: f.bio || null,
        target_track: f.target_track_slug || undefined,
      }),
    onSuccess: () => qc.invalidateQueries(),
  });
  if (q.isLoading) return <Loading />;
  if (q.error) return <ErrorState error={q.error} />;
  const text = (k: keyof Profile) => ({ value: (f[k] as string) ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }) });
  return (
    <Card>
      <CardTitle>{t("profile.details")}</CardTitle>
      <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label={t("profile.targetRole")}>
          {(id) => (
            <Select id={id} value={f.target_track_slug ?? ""} onChange={(e) => setF({ ...f, target_track_slug: e.target.value })}>
              {tracks.data?.items.map((tr) => <option key={tr.slug} value={tr.slug}>{tr.name}</option>)}
            </Select>
          )}
        </Field>
        <Field label={t("profile.headline")} optional>{(id) => <Input id={id} {...text("headline")} />}</Field>
        <Field label={t("onboarding.country")}>{(id) => <CountrySelect id={id} required {...text("country")} />}</Field>
        <Field label={t("onboarding.education")}>{(id) => <EducationSelect id={id} required {...text("education_level")} />}</Field>
        <Field label={t("onboarding.occupation")}>{(id) => <Input id={id} required {...text("current_occupation")} />}</Field>
        <div className="sm:col-span-2">
          <Field label={t("onboarding.objective")}>{(id) => <Textarea id={id} required {...text("career_objective")} />}</Field>
        </div>
        <div className="flex items-center gap-3 sm:col-span-2">
          <Button type="submit" loading={save.isPending}>{t("app.save")}</Button>
          {save.isSuccess && <span role="status" className="text-sm text-ok">{t("app.saved")}</span>}
          <InlineError error={save.error} />
        </div>
      </form>
    </Card>
  );
}

function ResumeSection() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["resume"], queryFn: () => get<Resume>("/resume/latest") });
  const [file, setFile] = useState<File | null>(null);
  const upload = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      return api("/resume", { method: "POST", body: fd });
    },
    onSuccess: () => { setFile(null); qc.invalidateQueries({ queryKey: ["resume"] }); },
  });
  const doc = q.data?.document;
  return (
    <Card>
      <CardTitle>{t("profile.resume")}</CardTitle>
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (file) upload.mutate(); }}>
        <Field label={t("profile.uploadResume")}>
          {(id) => <Input id={id} type="file" accept=".pdf,.docx,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />}
        </Field>
        <Button type="submit" disabled={!file} loading={upload.isPending}><FileUp className="size-4" aria-hidden />{t("profile.upload")}</Button>
      </form>
      <div className="mt-2"><InlineError error={upload.error} /></div>
      {q.isLoading && <Loading />}
      {doc && (
        <div className="mt-5 space-y-4">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-medium">{doc.filename}</span>
            <Badge>{doc.status}</Badge>
            <SourceLabel generatedBy={doc.meta?.extractor === "rule-based" ? "rules" : doc.meta?.extractor} />
          </div>
          {q.data?.analysis && (
            <div>
              <p className="text-sm">{t("profile.completeness")}: {Math.round(q.data.analysis.completeness * 100)}%</p>
              <Progress value={q.data.analysis.completeness} label={t("profile.completeness")} className="mt-1 max-w-sm" />
              <ul className="mt-2 list-disc ps-5 text-xs text-muted">
                {q.data.analysis.checks.filter((c) => !c.present).map((c) => <li key={c.key}>{c.suggestion}</li>)}
              </ul>
              <p className="mt-1 text-xs text-muted">{q.data.analysis.disclaimer}</p>
            </div>
          )}
          {doc.status === "extracted" && doc.extraction && <ResumeReview doc={doc} />}
          {doc.status === "applied" && <Notice tone="ok">{t("profile.applied")}</Notice>}
        </div>
      )}
    </Card>
  );
}

function ResumeReview({ doc }: { doc: NonNullable<Resume["document"]> }) {
  const { t } = useI18n();
  const qc = useQueryClient();
  const ex = doc.extraction!;
  const mappable = ex.skills.filter((s) => s.taxonomy_slug);
  const [skills, setSkills] = useState<Set<number>>(() => new Set(mappable.map((_, i) => i)));
  type Cand = { kind: string; title: string; organization?: string; start_date?: string; end_date?: string; description?: string; url?: string; source_refs: string[] };
  const candidates: Cand[] = [
    ...ex.experience.map((e) => ({ kind: "experience", title: e.title || e.organization, organization: e.organization, start_date: e.start_date, end_date: e.end_date, description: [...e.responsibilities, ...e.achievements].join("\n"), source_refs: e.source_refs })),
    ...ex.education.map((e) => ({ kind: "education", title: e.qualification || e.institution, organization: e.institution, start_date: e.start_date, end_date: e.end_date, source_refs: e.source_refs })),
    ...ex.projects.map((p) => ({ kind: "project", title: p.name, description: p.description, url: p.url, source_refs: p.source_refs })),
    ...ex.certifications.map((c) => ({ kind: "certificate", title: c.name, organization: c.issuer, start_date: c.date, source_refs: c.source_refs })),
  ].filter((c) => c.title);
  const [items, setItems] = useState<Set<number>>(() => new Set(candidates.map((_, i) => i)));
  const review = useMutation({
    mutationFn: (approved: boolean) =>
      post(`/resume/${doc.document_id}/review`, {
        approved,
        skills: approved ? mappable.filter((_, i) => skills.has(i)).map((s) => ({ taxonomy_slug: s.taxonomy_slug, evidence_quote: s.evidence_quote, source_refs: s.source_refs })) : [],
        items: approved
          ? candidates.filter((_, i) => items.has(i)).map((c) => ({ ...c, organization: c.organization || null, start_date: c.start_date || null, end_date: c.end_date || null, description: c.description || null, url: c.url || null }))
          : [],
      }),
    onSuccess: () => qc.invalidateQueries(),
  });
  const toggle = (set: Set<number>, fn: (s: Set<number>) => void, i: number) => { const n = new Set(set); if (n.has(i)) n.delete(i); else n.add(i); fn(n); };
  const refs = (r: string[]) => r.map((x) => `${x}: ${doc.line_index[x] ?? ""}`).join("\n");
  return (
    <div className="rounded-lg border border-border p-4">
      <h3 className="font-semibold">{t("profile.reviewTitle")}</h3>
      <p className="mb-4 text-sm text-muted">{t("profile.reviewHint")}</p>
      {doc.meta?.issues && doc.meta.issues.length > 0 && <Notice tone="warn">{doc.meta.issues.join(" ")}</Notice>}
      <fieldset className="mt-3">
        <legend className="mb-2 text-sm font-medium">{t("nav.skills")}</legend>
        <ul className="grid gap-2 sm:grid-cols-2">
          {ex.skills.map((s, i) => {
            const mi = mappable.indexOf(s);
            return (
              <li key={i} className="rounded-md bg-surface-2 p-2 text-sm">
                <label className="flex items-start gap-2">
                  <input type="checkbox" disabled={mi < 0} checked={mi >= 0 && skills.has(mi)} onChange={() => toggle(skills, setSkills, mi)} className="mt-1" />
                  <span>
                    <span className="font-medium">{s.name}</span>{mi < 0 && <span className="ms-2 text-xs text-muted">({t("profile.unmapped")})</span>}
                    <span className="block text-xs text-muted" title={refs(s.source_refs)}>“{s.evidence_quote}” · {s.source_refs.join(", ")}</span>
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      </fieldset>
      <fieldset className="mt-4">
        <legend className="mb-2 text-sm font-medium">{t("profile.items")}</legend>
        <ul className="space-y-2">
          {candidates.map((c, i) => (
            <li key={i} className="rounded-md bg-surface-2 p-2 text-sm">
              <label className="flex items-start gap-2">
                <input type="checkbox" checked={items.has(i)} onChange={() => toggle(items, setItems, i)} className="mt-1" />
                <span>
                  <Badge>{t(`profile.kind_${c.kind}` as never)}</Badge> <span className="font-medium">{c.title}</span>
                  {c.organization && c.organization !== c.title && <span className="text-muted"> · {c.organization}</span>}
                  <span className="block text-xs text-muted" title={refs(c.source_refs)}>{t("profile.source")}: {c.source_refs.join(", ")}</span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      </fieldset>
      {ex.missing_information.length > 0 && (
        <p className="mt-3 text-xs text-muted">{t("profile.missingInfo")}: {ex.missing_information.join("; ")}</p>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        <Button onClick={() => review.mutate(true)} loading={review.isPending && review.variables}>{t("profile.approve")}</Button>
        <Button variant="secondary" onClick={() => review.mutate(false)} loading={review.isPending && !review.variables}>{t("profile.reject")}</Button>
      </div>
      <InlineError error={review.error} />
      {review.isSuccess && <Notice tone="ok">{t("profile.applied")}</Notice>}
    </div>
  );
}

function ItemsSection() {
  const { t } = useI18n();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["profile-items"], queryFn: () => get<{ items: Item[] }>("/profile/items") });
  const [open, setOpen] = useState(false);
  const empty = { kind: "project", title: "", organization: "", start_date: "", end_date: "", description: "", url: "" };
  const [f, setF] = useState(empty);
  const add = useMutation({
    mutationFn: () => post("/profile/items", { ...f, organization: f.organization || null, start_date: f.start_date || null, end_date: f.end_date || null, description: f.description || null, url: f.url || null }),
    onSuccess: () => { setOpen(false); setF(empty); qc.invalidateQueries({ queryKey: ["profile-items"] }); },
  });
  const remove = useMutation({ mutationFn: (id: string) => del(`/profile/items/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["profile-items"] }) });
  const items = Array.isArray(q.data) ? (q.data as Item[]) : q.data?.items ?? [];
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between">
        <CardTitle className="mb-0">{t("profile.items")}</CardTitle>
        <Button variant="secondary" size="sm" onClick={() => setOpen(true)}>{t("profile.addItem")}</Button>
      </div>
      {q.isLoading ? <Loading /> : items.length === 0 ? <p className="text-sm text-muted">{t("app.none")}</p> : (
        <ul className="divide-y divide-border">
          {items.map((it) => (
            <li key={it.id} className="flex items-start justify-between gap-3 py-3 text-sm">
              <div>
                <Badge>{t(`profile.kind_${it.kind}` as never)}</Badge> <span className="font-medium">{it.title}</span>
                {it.organization && <span className="text-muted"> · {it.organization}</span>}
                {(it.start_date || it.end_date) && <span className="block text-xs text-muted">{it.start_date} – {it.end_date}</span>}
                {it.url && <a href={it.url} rel="noopener noreferrer nofollow" target="_blank" className="block text-xs text-brand underline">{it.url}</a>}
              </div>
              <button className="rounded p-1 text-muted hover:text-bad" aria-label={`${t("app.delete")} ${it.title}`} onClick={() => remove.mutate(it.id)}>
                <Trash2 className="size-4" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <Dialog open={open} onOpenChange={setOpen} title={t("profile.addItem")}>
        <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
          <Field label={t("profile.kind")}>
            {(id) => (
              <Select id={id} value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>
                {["experience", "education", "project", "certificate"].map((k) => <option key={k} value={k}>{t(`profile.kind_${k}` as never)}</option>)}
              </Select>
            )}
          </Field>
          <Field label={t("skills.evTitle")}>{(id) => <Input id={id} required value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />}</Field>
          <Field label={t("profile.organization")} optional>{(id) => <Input id={id} value={f.organization} onChange={(e) => setF({ ...f, organization: e.target.value })} />}</Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("profile.start")} optional>{(id) => <Input id={id} value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} />}</Field>
            <Field label={t("profile.end")} optional>{(id) => <Input id={id} value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} />}</Field>
          </div>
          <Field label={t("skills.evUrl")} optional>{(id) => <Input id={id} type="url" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} />}</Field>
          <Field label={t("skills.evDesc")} optional>{(id) => <Textarea id={id} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} />}</Field>
          <InlineError error={add.error} />
          <Button type="submit" loading={add.isPending}>{t("app.save")}</Button>
        </form>
      </Dialog>
    </Card>
  );
}

export default function ProfilePage() {
  const { t } = useI18n();
  return (
    <>
      <PageHeader title={t("profile.title")} />
      <div className="space-y-6">
        <ProfileForm />
        <ResumeSection />
        <ItemsSection />
      </div>
    </>
  );
}
