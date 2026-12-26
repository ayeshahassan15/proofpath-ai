"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthCard } from "@/components/layout/public-shell";
import { Button, Field, InlineError, Input, Loading, Notice } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";

type Status = { required: boolean; code_sent: boolean; resend_in_seconds: number };

/** Seconds until `until` (a timestamp in ms), updated every second. */
function useCountdown(until: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  return Math.max(0, Math.ceil((until - now) / 1000));
}

export default function VerifyEmailPage() {
  const { t } = useI18n();
  const router = useRouter();
  const qc = useQueryClient();
  const { user, isLoading } = useSession();
  const mustVerify = !!user?.email_verification_required;
  const [code, setCode] = useState("");

  const status = useQuery({
    queryKey: ["email-verification"],
    queryFn: () => get<Status>("/auth/email-verification"),
    enabled: mustVerify,
    staleTime: 0,
  });
  const wait = useCountdown(status.dataUpdatedAt + (status.data?.resend_in_seconds ?? 0) * 1000);

  const verify = useMutation({
    mutationFn: () => post("/auth/verify-email", { code }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["session"] }), // the effect below then moves on
  });
  const resend = useMutation({
    mutationFn: () => post("/auth/resend-verification"),
    onSuccess: () => {
      setCode("");
      verify.reset();
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ["email-verification"] }),
  });
  const startOver = useMutation({
    mutationFn: () => post("/auth/logout"),
    onSuccess: () => {
      qc.clear();
      router.replace("/register");
    },
  });

  useEffect(() => {
    if (isLoading || startOver.isPending || startOver.isSuccess) return;
    if (!user) router.replace("/login");
    else if (!mustVerify) router.replace("/app");
  }, [isLoading, user, mustVerify, router, startOver.isPending, startOver.isSuccess]);

  if (!user || !mustVerify || status.isLoading) {
    return (
      <AuthCard title={t("auth.verifyTitle")}>
        <Loading />
      </AuthCard>
    );
  }

  const sent = !!status.data?.code_sent;
  // The address stays left-to-right inside right-to-left sentences.
  const [before, after] = t(sent ? "auth.verifyIntro" : "auth.verifyNotSent", { email: "\u0000" }).split("\u0000");
  return (
    <AuthCard title={t("auth.verifyTitle")}>
      <p className="mb-4 text-sm">
        {before}
        <bdi className="font-medium break-all">{user.email}</bdi>
        {after}
      </p>
      {sent && (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            verify.mutate();
          }}
        >
          <Field label={t("auth.verifyCode")} hint={t("auth.verifyHelp")}>
            {(id, d) => (
              <Input
                id={id}
                aria-describedby={d}
                className="text-center text-lg tracking-[0.4em]"
                dir="ltr"
                inputMode="numeric"
                autoComplete="one-time-code"
                autoFocus
                required
                maxLength={12}
                value={code}
                onChange={(e) => setCode(e.target.value)}
              />
            )}
          </Field>
          <InlineError error={verify.error} />
          <Button type="submit" className="w-full" loading={verify.isPending}>
            {t("auth.verifyBtn")}
          </Button>
        </form>
      )}
      <div className="mt-4 space-y-3">
        <div role="status">{resend.isSuccess && sent && !verify.error && <Notice tone="ok">{t("auth.verifyResent")}</Notice>}</div>
        <InlineError error={resend.error} />
        <Button
          variant={sent ? "secondary" : "primary"}
          className="w-full"
          onClick={() => resend.mutate()}
          loading={resend.isPending}
          disabled={wait > 0}
        >
          {t(sent ? "auth.verifyResend" : "auth.verifySend")}
        </Button>
        {wait > 0 && <p className="text-xs text-muted">{t("auth.verifyWait", { s: wait })}</p>}
        <button
          type="button"
          className="text-sm text-brand underline underline-offset-2"
          onClick={() => startOver.mutate()}
        >
          {t("auth.verifyOther")}
        </button>
      </div>
    </AuthCard>
  );
}
