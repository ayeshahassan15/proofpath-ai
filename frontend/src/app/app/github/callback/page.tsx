"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef } from "react";
import { ErrorState, Loading } from "@/components/ui";
import { post } from "@/lib/api";

function Callback() {
  const params = useSearchParams();
  const router = useRouter();
  const m = useMutation({
    mutationFn: () => post("/github/oauth/callback", { code: params.get("code"), state: params.get("state") }),
    onSuccess: () => router.replace("/app/github"),
  });
  const once = useRef(false);
  useEffect(() => {
    if (!once.current && params.get("code") && params.get("state")) {
      once.current = true;
      m.mutate();
    }
  }, [params, m]);
  if (m.error || params.get("error")) return <ErrorState error={m.error ?? new Error(params.get("error_description") ?? "GitHub authorisation was cancelled.")} />;
  return <Loading />;
}

export default function GithubCallback() {
  return (
    <Suspense fallback={<Loading />}>
      <Callback />
    </Suspense>
  );
}
