"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useMemo, useRef, useState } from "react";
import { CountrySelect, EducationSelect } from "@/components/profile-selects";
import { Button, Card, Field, InlineError, Input, Loading, Select, Textarea, cx } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type { CatalogSkill, Track } from "@/lib/types";
import { LOCALE_NAMES, LOCALES, type Locale } from "@/i18n";

const STYLES = ["reading", "video", "hands_on", "projects"] as const;
const DIFFS = ["easy", "medium", "hard", "adaptive"] as const;
const ABOUT = ["name", "country", "education_level", "current_occupation", "career_objective"] as const;
const EXP = ["none", "beginner", "intermediate", "advanced"] as const;

export default function OnboardingPage() {
  const { t, locale, setLocale } = useI18n();
  const { user } = useSession();
  const router = useRouter();
  const qc = useQueryClient();
  const tracks = useQuery({ queryKey: ["careers"], queryFn: () => get<{ items: Track[] }>("/careers") });
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => get<{ items: CatalogSkill[] }>("/skills/catalog") });
  const [step, setStep] = useState(0);
  const [showErrors, setShowErrors] = useState(false);
  const card = useRef<HTMLDivElement>(null);
  const [f, setF] = useState({
    name: user?.name ?? "",
    preferred_language: locale as Locale,
    explanation_language: locale as Locale,
    country: "",
    education_level: "",
    experience_level: "beginner" as (typeof EXP)[number],
    current_occupation: "",
    career_objective: "",
    target_track: "",
    skills: {} as Record<string, number>,
    no_skills: false,
    learning_styles: ["hands_on"] as string[],
    weekly_hours: 6,
    assessment_difficulty: "adaptive" as (typeof DIFFS)[number],
  });
  const submit = useMutation({
    mutationFn: () =>
      post("/onboarding", {
        name: f.name.trim(),
        preferred_language: f.preferred_language,
        explanation_language: f.explanation_language,
        country: f.country.trim(),
        education_level: f.education_level.trim(),
        experience_level: f.experience_level,
        current_occupation: f.current_occupation.trim(),
        career_objective: f.career_objective.trim(),
        target_track: f.target_track,
        existing_skills: Object.entries(f.skills).map(([slug, level]) => ({ slug, level })),
        learning_styles: f.learning_styles,
        weekly_hours: f.weekly_hours,
        assessment_difficulty: f.assessment_difficulty,
      }),
    onSuccess: async () => {
      setLocale(f.preferred_language);
      await qc.invalidateQueries();
      router.replace("/app");
    },
  });

  const grouped = useMemo(() => {
    const m = new Map<string, CatalogSkill[]>();
    for (const s of catalog.data?.items ?? []) m.set(s.category_name, [...(m.get(s.category_name) ?? []), s]);
    return [...m.entries()];
  }, [catalog.data]);

  if (tracks.isLoading || catalog.isLoading) return <Loading />;
  const total = 4;
  const blank = (k: (typeof ABOUT)[number]) => !f[k].trim();
  const hoursOk = Number.isInteger(f.weekly_hours) && f.weekly_hours >= 1 && f.weekly_hours <= 60;
  const skillsOk = f.no_skills || Object.keys(f.skills).length > 0;
  const stylesOk = f.learning_styles.length > 0;
  const stepOk = [!!f.target_track, !ABOUT.some(blank), skillsOk, hoursOk && stylesOk][step];
  const fieldError = (k: (typeof ABOUT)[number]) => (showErrors && blank(k) ? t("onboarding.fieldRequired") : undefined);

  const about = (k: (typeof ABOUT)[number], describedBy?: string) => ({
    required: true,
    value: f[k],
    "aria-describedby": describedBy,
    "aria-invalid": !!fieldError(k) || undefined,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }),
  });

  const go = (to: number) => {
    setShowErrors(false);
    setStep(to);
  };
  const forward = () => {
    if (!stepOk) {
      setShowErrors(true);
      requestAnimationFrame(() => card.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus());
    } else if (step < total - 1) go(step + 1);
    else submit.mutate();
  };

  return (
    <div ref={card} className="mx-auto max-w-3xl">
      <h1 className="text-2xl font-semibold">{t("onboarding.title")}</h1>
      <p className="mt-1 text-sm text-muted" aria-live="polite">
        {t("onboarding.step", { n: step + 1, total })}
      </p>
      <Card className="mt-6">
        {step === 0 && (
          <fieldset>
            <legend className="mb-4 font-semibold">{t("onboarding.role")}</legend>
            <div className="grid gap-3 md:grid-cols-3">
              {tracks.data?.items.map((tr) => (
                <label
                  key={tr.slug}
                  className={cx(
                    "rounded-lg border p-4 text-sm transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-brand",
                    f.target_track === tr.slug ? "border-brand bg-brand-soft" : "border-border hover:border-brand hover:bg-brand-soft",
                  )}
                >
                  <input
                    type="radio"
                    name="track"
                    className="sr-only"
                    value={tr.slug}
                    checked={f.target_track === tr.slug}
                    onChange={() => setF({ ...f, target_track: tr.slug })}
                  />
                  <span className="block font-semibold">{tr.name}</span>
                  <span className="mt-1 block text-muted">{tr.summary}</span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {step === 1 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <h2 className="font-semibold">{t("onboarding.about")}</h2>
              <p className="text-sm text-muted">{t("onboarding.allRequired")}</p>
            </div>
            <Field label={t("auth.name")} error={fieldError("name")}>
              {(id, d) => <Input id={id} maxLength={120} {...about("name", d)} />}
            </Field>
            <Field label={t("onboarding.country")} error={fieldError("country")}>
              {(id, d) => <CountrySelect id={id} {...about("country", d)} />}
            </Field>
            <Field label={t("onboarding.education")} error={fieldError("education_level")}>
              {(id, d) => <EducationSelect id={id} {...about("education_level", d)} />}
            </Field>
            <Field label={t("onboarding.experience")}>
              {(id) => (
                <Select id={id} value={f.experience_level} onChange={(e) => setF({ ...f, experience_level: e.target.value as (typeof EXP)[number] })}>
                  {EXP.map((x) => (
                    <option key={x} value={x}>
                      {t(`onboarding.exp_${x}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("onboarding.occupation")} hint={t("onboarding.occupationHint")} error={fieldError("current_occupation")}>
              {(id, d) => <Input id={id} maxLength={120} {...about("current_occupation", d)} />}
            </Field>
            <div className="sm:col-span-2">
              <Field label={t("onboarding.objective")} error={fieldError("career_objective")}>
                {(id, d) => <Textarea id={id} maxLength={2000} {...about("career_objective", d)} />}
              </Field>
            </div>
          </div>
        )}

        {step === 2 && (
          <div>
            <h2 className="font-semibold">{t("onboarding.skills")}</h2>
            <p className="mb-4 text-sm text-muted">{t("onboarding.skillsHint")}</p>
            <div className="space-y-5">
              {grouped.map(([cat, skills]) => (
                <fieldset key={cat}>
                  <legend className="mb-2 text-sm font-medium text-muted">{cat}</legend>
                  <div className="flex flex-wrap gap-2">
                    {skills.map((s) => {
                      const on = s.slug in f.skills;
                      return (
                        <span
                          key={s.slug}
                          className={cx("inline-flex items-center rounded-full border text-sm transition-colors hover:border-brand hover:bg-brand-soft", on ? "border-brand bg-brand-soft" : "border-border")}
                        >
                          <button
                            type="button"
                            aria-pressed={on}
                            className="px-3 py-1"
                            onClick={() => {
                              const next = { ...f.skills };
                              if (on) delete next[s.slug];
                              else next[s.slug] = 1;
                              setF({ ...f, skills: next, no_skills: false });
                            }}
                          >
                            {s.name}
                          </button>
                          {on && (
                            <select
                              aria-label={`${s.name} — ${t("onboarding.level")}`}
                              value={f.skills[s.slug]}
                              onChange={(e) => setF({ ...f, skills: { ...f.skills, [s.slug]: Number(e.target.value) } })}
                              className="me-1 rounded bg-transparent text-xs"
                            >
                              {[1, 2, 3, 4].map((l) => (
                                <option key={l} value={l}>
                                  L{l}
                                </option>
                              ))}
                            </select>
                          )}
                        </span>
                      );
                    })}
                  </div>
                </fieldset>
              ))}
            </div>
            <label className="mt-6 inline-flex items-center gap-2 text-sm font-medium transition-colors hover:text-brand">
              <input
                type="checkbox"
                checked={f.no_skills}
                aria-invalid={(showErrors && !skillsOk) || undefined}
                aria-describedby="skills-error"
                onChange={(e) => setF({ ...f, no_skills: e.target.checked, skills: e.target.checked ? {} : f.skills })}
              />
              {t("onboarding.noSkills")}
            </label>
            <p id="skills-error" role="alert" className="mt-1 text-xs text-bad">
              {showErrors && !skillsOk && t("onboarding.skillsRequired")}
            </p>
          </div>
        )}

        {step === 3 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <h2 className="font-semibold sm:col-span-2">{t("onboarding.prefs")}</h2>
            <Field label={t("onboarding.weeklyHours")} error={showErrors && !hoursOk ? t("onboarding.hoursRequired") : undefined}>
              {(id, d) => (
                <Input
                  id={id}
                  type="number"
                  min={1}
                  max={60}
                  required
                  aria-describedby={d}
                  aria-invalid={(showErrors && !hoursOk) || undefined}
                  value={f.weekly_hours || ""}
                  onChange={(e) => setF({ ...f, weekly_hours: Number(e.target.value) })}
                />
              )}
            </Field>
            <Field label={t("onboarding.difficulty")}>
              {(id) => (
                <Select id={id} value={f.assessment_difficulty} onChange={(e) => setF({ ...f, assessment_difficulty: e.target.value as (typeof DIFFS)[number] })}>
                  {DIFFS.map((d) => (
                    <option key={d} value={d}>
                      {t(`onboarding.diff_${d}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("onboarding.uiLang")}>
              {(id) => (
                <Select id={id} value={f.preferred_language} onChange={(e) => setF({ ...f, preferred_language: e.target.value as Locale })}>
                  {LOCALES.map((l) => (
                    <option key={l} value={l}>
                      {LOCALE_NAMES[l]}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("onboarding.explLang")}>
              {(id) => (
                <Select id={id} value={f.explanation_language} onChange={(e) => setF({ ...f, explanation_language: e.target.value as Locale })}>
                  {LOCALES.map((l) => (
                    <option key={l} value={l}>
                      {LOCALE_NAMES[l]}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <fieldset className="sm:col-span-2">
              <legend className="mb-2 text-sm font-medium">{t("onboarding.styles")}</legend>
              <div className="flex flex-wrap gap-4">
                {STYLES.map((s) => (
                  <label key={s} className="inline-flex items-center gap-2 text-sm transition-colors hover:text-brand">
                    <input
                      type="checkbox"
                      checked={f.learning_styles.includes(s)}
                      aria-invalid={(showErrors && !stylesOk) || undefined}
                      aria-describedby="styles-error"
                      onChange={(e) =>
                        setF({ ...f, learning_styles: e.target.checked ? [...f.learning_styles, s] : f.learning_styles.filter((x) => x !== s) })
                      }
                    />
                    {t(`onboarding.style_${s}`)}
                  </label>
                ))}
              </div>
              <p id="styles-error" role="alert" className="mt-1 text-xs text-bad">
                {showErrors && !stylesOk && t("onboarding.stylesRequired")}
              </p>
            </fieldset>
          </div>
        )}

        <InlineError error={submit.error} />
        <div className="mt-6 flex justify-between">
          <Button variant="secondary" onClick={() => go(step - 1)} disabled={step === 0}>
            {t("app.back")}
          </Button>
          {step < total - 1 ? (
            <Button onClick={forward} disabled={step === 0 && !stepOk}>
              {t("app.next")}
            </Button>
          ) : (
            <Button onClick={forward} loading={submit.isPending}>
              {t("onboarding.finish")}
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}
