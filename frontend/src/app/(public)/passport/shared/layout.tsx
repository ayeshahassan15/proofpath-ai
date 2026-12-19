import type { Metadata } from "next";

// Share links are private by design: keep them out of search engines.
export const metadata: Metadata = { title: "Career passport", robots: { index: false, follow: false } };

export default function SharedLayout({ children }: { children: React.ReactNode }) {
  return children;
}
