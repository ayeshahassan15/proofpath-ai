"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AuthCard } from "@/components/layout/public-shell";
import { Button, Field, InlineError, Input } from "@/components/ui";
import { post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import type { User } from "@/lib/types";

export default function RegisterPage() {
  const { t, locale } = useI18n();
  const router = useRouter();
  const qc = useQueryClient();
  const [form, setForm] = useState({ name: "", email: "", password: "" });
  const register = useMutation({
    mutationFn: () => post<{ user: User }>("/auth/register", { ...form, language: locale }),
    onSuccess: async ({ user }) => {
      await qc.invalidateQueries({ queryKey: ["session"] });
      router.push(user.email_verification_required ? "/verify-email" : "/app/onboarding");
    },
  });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));
  return (
    <AuthCard title={t("auth.registerTitle")}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          register.mutate();
        }}
      >
        <Field label={t("auth.name")}>{(id) => <Input id={id} autoComplete="name" required value={form.name} onChange={set("name")} />}</Field>
        <Field label={t("auth.email")}>
          {(id) => <Input id={id} type="email" autoComplete="email" required value={form.email} onChange={set("email")} />}
        </Field>
        <Field label={t("auth.password")} hint={t("auth.passwordHint")}>
          {(id, d) => (
            <Input id={id} aria-describedby={d} type="password" autoComplete="new-password" minLength={10} required value={form.password} onChange={set("password")} />
          )}
        </Field>
        <InlineError error={register.error} />
        <Button type="submit" className="w-full" loading={register.isPending}>
          {t("auth.registerBtn")}
        </Button>
      </form>
      <p className="mt-4 text-sm">
        {t("auth.haveAccount")}{" "}
        <Link href="/login" className="text-brand underline underline-offset-2">
          {t("nav.login")}
        </Link>
      </p>
    </AuthCard>
  );
}
