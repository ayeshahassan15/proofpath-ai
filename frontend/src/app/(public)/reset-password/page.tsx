"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AuthCard } from "@/components/layout/public-shell";
import { Button, Field, InlineError, Input, Notice } from "@/components/ui";
import { post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

function ResetForm() {
  const { t } = useI18n();
  const token = useSearchParams().get("token") ?? "";
  const [password, setPassword] = useState("");
  const m = useMutation({ mutationFn: () => post("/auth/reset-password", { token, password }) });
  return (
    <AuthCard title={t("auth.resetTitle")}>
      {m.isSuccess ? (
        <Notice tone="ok">
          {t("auth.resetDone")}{" "}
          <Link className="underline" href="/login">
            {t("nav.login")}
          </Link>
        </Notice>
      ) : (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            m.mutate();
          }}
        >
          <Field label={t("auth.newPassword")} hint={t("auth.passwordHint")}>
            {(id, d) => (
              <Input id={id} aria-describedby={d} type="password" autoComplete="new-password" minLength={10} required value={password} onChange={(e) => setPassword(e.target.value)} />
            )}
          </Field>
          <InlineError error={m.error} />
          <Button type="submit" className="w-full" loading={m.isPending} disabled={!token}>
            {t("auth.resetBtn")}
          </Button>
        </form>
      )}
    </AuthCard>
  );
}

export default function ResetPage() {
  return (
    <Suspense>
      <ResetForm />
    </Suspense>
  );
}
