"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AuthCard } from "@/components/layout/public-shell";
import { Button, Field, InlineError, Input } from "@/components/ui";
import { post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useDemoLogin } from "@/lib/use-demo-login";

function safeNext(n: string | null) {
  return n && n.startsWith("/app") && !n.startsWith("//") ? n : "/app";
}

function LoginForm() {
  const { t } = useI18n();
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const demo = useDemoLogin();
  const login = useMutation({
    mutationFn: () => post("/auth/login", { email, password }),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["session"] });
      router.push(safeNext(params.get("next")));
    },
  });
  return (
    <AuthCard title={t("auth.loginTitle")}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          login.mutate();
        }}
      >
        <Field label={t("auth.email")}>
          {(id) => <Input id={id} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}
        </Field>
        <Field label={t("auth.password")}>
          {(id) => (
            <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          )}
        </Field>
        <InlineError error={login.error} />
        <Button type="submit" className="w-full" loading={login.isPending}>
          {t("auth.loginBtn")}
        </Button>
      </form>
      <div className="mt-4 flex flex-wrap justify-between gap-2 text-sm">
        <Link href="/forgot-password" className="text-brand underline underline-offset-2">
          {t("auth.forgot")}
        </Link>
        <span>
          {t("auth.noAccount")}{" "}
          <Link href="/register" className="text-brand underline underline-offset-2">
            {t("nav.register")}
          </Link>
        </span>
      </div>
      <div className="mt-6 border-t border-border pt-4">
        <Button variant="secondary" className="w-full" onClick={() => demo.mutate()} loading={demo.isPending}>
          {t("landing.demo")}
        </Button>
        <div className="mt-2">
          <InlineError error={demo.error} />
        </div>
      </div>
    </AuthCard>
  );
}

export default function LoginPage() {
  return (
    <Suspense>
      <LoginForm />
    </Suspense>
  );
}
