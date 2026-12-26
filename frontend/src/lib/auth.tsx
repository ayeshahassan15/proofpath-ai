"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { get, post } from "@/lib/api";
import type { User } from "@/lib/types";

type SessionResponse = { authenticated: boolean; user: User | null };

export function useSession() {
  const q = useQuery({
    queryKey: ["session"],
    queryFn: () => get<SessionResponse>("/auth/session"),
    staleTime: 60_000,
    refetchOnWindowFocus: "always", // another tab may have signed in with a different account
    retry: false,
  });
  return { ...q, user: q.data?.user ?? null, authenticated: !!q.data?.authenticated };
}

export function useLogout() {
  const qc = useQueryClient();
  const router = useRouter();
  return async () => {
    try {
      await post("/auth/logout");
    } finally {
      // Drop every cached response so nothing from this account stays in memory.
      qc.clear();
      router.replace("/login");
    }
  };
}

export function hasRole(user: User | null, role: string) {
  return !!user?.roles.includes(role);
}
