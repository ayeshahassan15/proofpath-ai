"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AuthCard } from "@/components/layout/public-shell";
import { Button, Field, InlineError, Input, Loading, Notice } from "@/components/ui";
import { get, post } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { useI18n } from "@/lib/i18n";
import { hardRedirect } from "@/lib/navigation";
import type { User } from "@/lib/types";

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
  const { user, isLoading } = useSession();
  const mustVerify = !!user?.email_verification_required;

  useEffect(() => {
    if (isLoading) return;
    if (!user) router.replace("/login");
    else if (!mustVerify) router.replace(user.onboarding_completed ? "/app" : "/app/onboarding");
  }, [isLoading, user, mustVerify, router]);

  return (
    <AuthCard title={t("auth.verifyTitle")}>
      {/* Next.js keeps visited pages and their state in memory (cacheComponents). The key gives every account a fresh
          form, so nothing typed or clicked for one account carries over to the next. */}
      {!user && <Loading />}
      {user && mustVerify && <VerifyForm key={user.id} user={user} />}
      {user && !mustVerify && (
        <div role="status">
          <Notice tone="ok">{t("auth.verifyDone")}</Notice>
        </div>
      )}
    </AuthCard>
  );
}

function VerifyForm({ user }: { user: User }) {
  const { t } = useI18n();
  const router = useRouter();
  const qc = useQueryClient();
  const [code, setCode] = useState("");

  // Get the next page and its (public) lists ready while the person types, so it opens without a loading screen.
  useEffect(() => {
    if (user.onboarding_completed) return router.prefetch("/app");
    router.prefetch("/app/onboarding");
    qc.prefetchQuery({ queryKey: ["careers"], queryFn: () => get("/careers") });
    qc.prefetchQuery({ queryKey: ["catalog"], queryFn: () => get("/skills/catalog") });
  }, [user.onboarding_completed, router, qc]);

  const statusKey = ["email-verification", user.id];
  const status = useQuery({
    queryKey: statusKey,
    queryFn: () => get<Status>("/auth/email-verification"),
    staleTime: 0,
  });
  const wait = useCountdown(status.dataUpdatedAt + (status.data?.resend_in_seconds ?? 0) * 1000);

  const verify = useMutation({
    mutationFn: () => post("/auth/verify-email", { code }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["session"] }), // the page above then moves on
  });
  const resend = useMutation({
    mutationFn: () => post("/auth/resend-verification"),
    onSuccess: () => {
      setCode("");
      verify.reset();
    },
    onSettled: () => qc.invalidateQueries({ queryKey: statusKey }),
  });
  const startOver = useMutation({
    mutationFn: () => post("/auth/logout"),
    // A full page load, not router.replace: it also empties the sign-up form, which still holds the old password.
    onSuccess: () => hardRedirect("/register"),
  });

  if (status.isLoading) return <Loading />;

  const sent = !!status.data?.code_sent;
  // The address stays left-to-right inside right-to-left sentences.
  const [before, after] = t(sent ? "auth.verifyIntro" : "auth.verifyNotSent", { email: "\u0000" }).split("\u0000");
  return (
    <>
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
          <Notice>{t("auth.verifyHelp")}</Notice>
          <Field label={t("auth.verifyCode")}>
            {(id) => (
              <Input
                id={id}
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
          disabled={startOver.isPending || startOver.isSuccess}
        >
          {t("auth.verifyOther")}
        </button>
      </div>
    </>
  );
}
