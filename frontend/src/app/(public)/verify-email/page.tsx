"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef } from "react";
import { AuthCard } from "@/components/layout/public-shell";
import { Loading, Notice } from "@/components/ui";
import { post } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

function Verify() {
  const { t } = useI18n();
  const token = useSearchParams().get("token") ?? "";
  const m = useMutation({ mutationFn: () => post("/auth/verify-email", { token }) });
  const started = useRef(false);
  useEffect(() => {
    if (token && !started.current) {
      started.current = true;
      m.mutate();
    }
  }, [token, m]);
  return (
    <AuthCard title={t("auth.verifyTitle")}>
      {m.isPending && <Loading />}
      {m.isSuccess && (
        <Notice tone="ok">
          {t("auth.verifyDone")}{" "}
          <Link className="underline" href="/app">
            {t("nav.overview")}
          </Link>
        </Notice>
      )}
      {(m.isError || !token) && <Notice tone="bad">{t("auth.verifyFail")}</Notice>}
    </AuthCard>
  );
}

export default function VerifyPage() {
  return (
    <Suspense>
      <Verify />
    </Suspense>
  );
}
