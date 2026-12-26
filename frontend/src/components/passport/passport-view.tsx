"use client";

import { BadgeCheck, ExternalLink } from "lucide-react";
import { Badge, Card, CardTitle, Progress, StatusBadge } from "@/components/ui";
import { useI18n } from "@/lib/i18n";
import type { SkillStatus } from "@/lib/types";

export type PassportData = {
  name: string;
  headline: string | null;
  summary: string | null;
  target_role: string | null;
  is_demo: boolean;
  generated_at: string;
  disclaimer: string;
  audience: string;
  email?: string;
  country?: string | null;
  readiness?: { overall: number; met: number; total: number; formula: string };
  learning?: { title: string; done: number; total: number };
  skills?: {
    skill_id: string; slug: string; name: string; status: SkillStatus; status_label: string; best_score: number | null;
    demonstrated_level: number | null; last_verified_at: string | null; hidden: boolean;
    evidence: { source_type: string; title: string; strength: string; score: number | null; url?: string | null; evaluator?: string | null; is_mock?: boolean; date: string }[];
  }[];
  assessments?: { title: string; type: string; difficulty: number; score: number | null; passed: boolean | null; evaluator: string | null; date: string; try_number?: number }[];
  projects?: { title: string; problem: string; status: string; skills: string[]; repo_url: string | null; accepted: number; milestones: number }[];
  github?: { full_name: string; url: string; languages: string[]; evidence_strength: string | null; private: boolean }[];
};

const VERIFIED: SkillStatus[] = ["demonstrated", "independently_reviewed", "partially_demonstrated"];

export function PassportView({ p }: { p: PassportData }) {
  const { t, formatDate, formatPercent } = useI18n();
  const skills = (p.skills ?? []).filter((s) => !s.hidden || p.audience === "owner");
  const verified = skills.filter((s) => VERIFIED.includes(s.status));
  const other = skills.filter((s) => !VERIFIED.includes(s.status));
  return (
    <article className="space-y-6">
      <header className="rounded-xl border border-border bg-surface p-6">
        {p.is_demo && <Badge tone="warn" className="mb-3">{t("app.demoBanner")}</Badge>}
        <h1 className="text-3xl font-semibold">{p.name}</h1>
        {p.headline && <p className="mt-1 text-lg text-muted">{p.headline}</p>}
        <div className="mt-2 flex flex-wrap gap-3 text-sm text-muted">
          {p.target_role && <span>{t("profile.targetRole")}: {p.target_role}</span>}
          {p.country && <span>{p.country}</span>}
          {p.email && <span dir="ltr">{p.email}</span>}
        </div>
        {p.summary && <p className="mt-4 whitespace-pre-wrap text-sm">{p.summary}</p>}
      </header>

      {p.readiness && (
        <Card>
          <CardTitle>{t("passport.sec_progress")}</CardTitle>
          <p className="text-2xl font-semibold">{formatPercent(p.readiness.overall)}</p>
          <Progress value={p.readiness.overall} label={t("overview.readiness")} className="mt-2 max-w-md" />
          <p className="mt-1 text-sm text-muted">{t("overview.met", { met: p.readiness.met, total: p.readiness.total })}</p>
          <p className="mt-2 font-mono text-[11px] text-muted" dir="ltr">{p.readiness.formula}</p>
          {p.learning && <p className="mt-2 text-sm">{p.learning.title}: {p.learning.done}/{p.learning.total}</p>}
        </Card>
      )}

      {p.skills && (
        <Card>
          <CardTitle>{t("passport.sec_skills")}</CardTitle>
          <ul className="grid gap-3 md:grid-cols-2">
            {verified.map((s) => (
              <li key={s.skill_id} className="rounded-lg border border-border p-3 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1 font-medium"><BadgeCheck className="size-4 text-ok" aria-hidden />{s.name}</span>
                  <StatusBadge status={s.status} />
                </div>
                <p className="mt-1 text-xs text-muted">
                  {s.best_score != null && `${t("skills.bestScore")}: ${formatPercent(s.best_score)} · `}
                  {s.demonstrated_level && `L${s.demonstrated_level} · `}
                  {t("skills.lastVerified")}: {formatDate(s.last_verified_at)}
                </p>
                <ul className="mt-2 space-y-1 text-xs">
                  {s.evidence.slice(0, 4).map((e, i) => (
                    <li key={i} className="flex flex-wrap items-center gap-1">
                      <Badge>{e.source_type}</Badge>
                      {e.url ? <a href={e.url} target="_blank" rel="noopener noreferrer nofollow" className="text-brand underline">{e.title}</a> : <span>{e.title}</span>}
                      {e.evaluator && <span className="text-muted">· {t("passport.verifiedBy")}: {e.evaluator}{e.is_mock ? " (mock)" : ""}</span>}
                    </li>
                  ))}
                </ul>
                {s.hidden && <p className="mt-1 text-xs text-warn">{t("passport.hiddenSkills")}</p>}
              </li>
            ))}
          </ul>
          {other.length > 0 && (
            <p className="mt-4 text-sm text-muted">
              {other.map((s) => `${s.name} (${t(`status.${s.status}`)})`).join(" · ")}
            </p>
          )}
        </Card>
      )}

      {p.assessments && p.assessments.length > 0 && (
        <Card>
          <CardTitle>{t("passport.sec_assessments")}</CardTitle>
          <ul className="divide-y divide-border text-sm">
            {p.assessments.map((a, i) => (
              <li key={i} className="flex flex-wrap justify-between gap-2 py-2">
                <span>{a.title} <span className="text-xs text-muted">· {t(`assess.type_${a.type}` as never)} · L{a.difficulty} · {a.evaluator}{a.try_number != null && ` · ${t("passport.tryNumber", { n: a.try_number })}`}</span></span>
                <span>{a.score != null ? formatPercent(a.score) : "—"} <span className="text-xs text-muted">{a.date}</span></span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {p.projects && p.projects.length > 0 && (
        <Card>
          <CardTitle>{t("passport.sec_projects")}</CardTitle>
          <ul className="space-y-3 text-sm">
            {p.projects.map((pr, i) => (
              <li key={i}>
                <p className="font-medium">{pr.title} <span className="text-xs text-muted">({pr.accepted}/{pr.milestones})</span></p>
                <p className="text-muted">{pr.problem}</p>
                {pr.repo_url && <a href={pr.repo_url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 text-xs text-brand underline" dir="ltr">{pr.repo_url} <ExternalLink className="size-3" aria-hidden /></a>}
              </li>
            ))}
          </ul>
        </Card>
      )}

      {p.github && p.github.length > 0 && (
        <Card>
          <CardTitle>{t("passport.sec_github")}</CardTitle>
          <ul className="space-y-1 text-sm">
            {p.github.map((g) => (
              <li key={g.full_name}>
                <a href={g.url} target="_blank" rel="noopener noreferrer nofollow" className="text-brand underline" dir="ltr">{g.full_name}</a>
                <span className="text-xs text-muted"> · {g.languages.join(", ")} · {t("github.strength")}: {g.evidence_strength}</span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <footer className="text-xs text-muted">
        <p>{p.disclaimer}</p>
        <p className="mt-1">{t("app.name")} · {formatDate(p.generated_at, { dateStyle: "long" })}</p>
      </footer>
    </article>
  );
}
