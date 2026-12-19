import { Suspense } from "react";
import { PublicShell } from "@/components/layout/public-shell";

export default function PublicLayout({ children }: { children: React.ReactNode }) {
  return (
    <PublicShell>
      <Suspense fallback={<div role="status" className="p-10 text-center text-sm">Loading…</div>}>{children}</Suspense>
    </PublicShell>
  );
}
