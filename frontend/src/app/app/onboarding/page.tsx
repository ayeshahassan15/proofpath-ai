"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Button, Card, Field, InlineError, Input, Loading, Select, Textarea, cx } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import type { CatalogSkill, Track } from "@/lib/types";
import { LOCALE_NAMES, LOCALES, type Locale } from "@/i18n";

const STYLES = ["reading", "video", "hands_on", "projects"] as const;
const DIFFS = ["easy", "medium", "hard", "adaptive"] as const;
const EXP = ["none", "beginner", "intermediate", "advanced"] as const;

export default function OnboardingPage() {
  const { t, locale, setLocale } = useI18n();
  const { user } = useSession();
  const router = useRouter();
  const qc = useQueryClient();
  const tracks = useQuery({ queryKey: ["careers"], queryFn: () => get<{ items: Track[] }>("/careers") });
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => get<{ items: CatalogSkill[] }>("/skills/catalog") });
  const [step, setStep] = useState(0);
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
    learning_styles: ["hands_on"] as string[],
    weekly_hours: 6,
    assessment_difficulty: "adaptive" as (typeof DIFFS)[number],
  });
  const submit = useMutation({
    mutationFn: () =>
      post("/onboarding", {
        name: f.name || null,
        preferred_language: f.preferred_language,
        explanation_language: f.explanation_language,
        country: f.country || null,
        education_level: f.education_level || null,
        experience_level: f.experience_level,
        current_occupation: f.current_occupation || null,
        career_objective: f.career_objective || null,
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
  const canNext = step !== 0 || !!f.target_track;

  return (
    <div className="mx-auto max-w-3xl">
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
                    "cursor-pointer rounded-lg border p-4 text-sm",
                    f.target_track === tr.slug ? "border-brand bg-brand-soft" : "border-border hover:bg-surface-2",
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
            <h2 className="font-semibold sm:col-span-2">{t("onboarding.about")}</h2>
            <Field label={t("auth.name")}>{(id) => <Input id={id} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />}</Field>
            <Field label={t("onboarding.country")} optional>
              {(id) => <Input id={id} value={f.country} onChange={(e) => setF({ ...f, country: e.target.value })} />}
            </Field>
            <Field label={t("onboarding.education")} optional>
              {(id) => <Input id={id} value={f.education_level} onChange={(e) => setF({ ...f, education_level: e.target.value })} />}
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
            <Field label={t("onboarding.occupation")} optional>
              {(id) => <Input id={id} value={f.current_occupation} onChange={(e) => setF({ ...f, current_occupation: e.target.value })} />}
            </Field>
            <div className="sm:col-span-2">
              <Field label={t("onboarding.objective")} optional>
                {(id) => <Textarea id={id} value={f.career_objective} onChange={(e) => setF({ ...f, career_objective: e.target.value })} />}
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
                        <span key={s.slug} className={cx("inline-flex items-center rounded-full border text-sm", on ? "border-brand bg-brand-soft" : "border-border")}>
                          <button
                            type="button"
                            aria-pressed={on}
                            className="px-3 py-1"
                            onClick={() => {
                              const next = { ...f.skills };
                              if (on) delete next[s.slug];
                              else next[s.slug] = 1;
                              setF({ ...f, skills: next });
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
          </div>
        )}

        {step === 3 && (
          <div className="grid gap-4 sm:grid-cols-2">
            <h2 className="font-semibold sm:col-span-2">{t("onboarding.prefs")}</h2>
            <Field label={t("onboarding.weeklyHours")}>
              {(id) => (
                <Input id={id} type="number" min={1} max={60} value={f.weekly_hours} onChange={(e) => setF({ ...f, weekly_hours: Number(e.target.value) })} />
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
                  <label key={s} className="inline-flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={f.learning_styles.includes(s)}
                      onChange={(e) =>
                        setF({ ...f, learning_styles: e.target.checked ? [...f.learning_styles, s] : f.learning_styles.filter((x) => x !== s) })
                      }
                    />
                    {t(`onboarding.style_${s}`)}
                  </label>
                ))}
              </div>
            </fieldset>
          </div>
        )}

        <InlineError error={submit.error} />
        <div className="mt-6 flex justify-between">
          <Button variant="secondary" onClick={() => setStep((s) => s - 1)} disabled={step === 0}>
            {t("app.back")}
          </Button>
          {step < total - 1 ? (
            <Button onClick={() => setStep((s) => s + 1)} disabled={!canNext}>
              {t("app.next")}
            </Button>
          ) : (
            <Button onClick={() => submit.mutate()} loading={submit.isPending}>
              {t("onboarding.finish")}
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}
