import { Suspense } from "react";
import { AppShell } from "@/components/layout/app-shell";

// The app area is client-rendered per user: routing hooks need a Suspense boundary under Cache Components.
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={<div role="status" className="p-10 text-center text-sm">Loading…</div>}>
      <AppShell>{children}</AppShell>
    </Suspense>
  );
}
