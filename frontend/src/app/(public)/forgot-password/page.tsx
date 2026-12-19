"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { AuthCard } from "@/components/layout/public-shell";
import { Button, Field, InlineError, Input, Notice } from "@/components/ui";
import { post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function ForgotPage() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const m = useMutation({ mutationFn: () => post("/auth/forgot-password", { email }) });
  return (
    <AuthCard title={t("auth.forgotTitle")}>
      {m.isSuccess ? (
        <Notice tone="ok">{t("auth.forgotSent")}</Notice>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            m.mutate();
          }}
        >
          <Field label={t("auth.email")}>
            {(id) => <Input id={id} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}
          </Field>
          <InlineError error={m.error} />
          <Button type="submit" className="w-full" loading={m.isPending}>
            {t("auth.forgotBtn")}
          </Button>
        </form>
      )}
    </AuthCard>
  );
}
