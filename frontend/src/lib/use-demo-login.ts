"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { post } from "@/lib/api";

export function useDemoLogin() {
  const qc = useQueryClient();
  const router = useRouter();
  return useMutation({
    mutationFn: () => post("/auth/demo"),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: ["session"] });
      router.push("/app");
    },
  });
}
