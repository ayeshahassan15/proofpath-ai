"use client";

import { forwardRef, useMemo } from "react";
import { Select } from "@/components/ui";
import { COUNTRIES } from "@/lib/countries";
import { useI18n } from "@/lib/i18n";

const EDUCATION = ["school", "secondary", "higher_secondary", "diploma", "bachelor", "master", "doctorate", "other"] as const;

type Props = Omit<React.SelectHTMLAttributes<HTMLSelectElement>, "children"> & { value: string };

/** A required list that starts empty. Answers typed before the lists existed stay selectable, so saving never loses them. */
const ChoiceSelect = forwardRef<HTMLSelectElement, Props & { choices: { value: string; label: string }[] }>(function ChoiceSelect(
  { choices, value, ...rest },
  ref,
) {
  const { t } = useI18n();
  return (
    <Select ref={ref} value={value} {...rest}>
      <option value="" disabled>
        {t("onboarding.choose")}
      </option>
      {value && !choices.some((c) => c.value === value) && <option value={value}>{value}</option>}
      {choices.map((c) => (
        <option key={c.value} value={c.value}>
          {c.label}
        </option>
      ))}
    </Select>
  );
});

export function CountrySelect(props: Props) {
  const { locale } = useI18n();
  const choices = useMemo(() => {
    const names = new Intl.DisplayNames([locale], { type: "region" });
    return Object.entries(COUNTRIES)
      .map(([code, value]) => ({ value, label: locale === "en" ? value : (names.of(code) ?? value) }))
      .sort((a, b) => a.label.localeCompare(b.label, locale));
  }, [locale]);
  return <ChoiceSelect choices={choices} {...props} />;
}

export function EducationSelect(props: Props) {
  const { t } = useI18n();
  return <ChoiceSelect choices={EDUCATION.map((value) => ({ value, label: t(`onboarding.edu_${value}`) }))} {...props} />;
}
