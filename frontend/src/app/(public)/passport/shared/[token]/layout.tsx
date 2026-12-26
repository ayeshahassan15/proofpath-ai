import type { Metadata } from "next";
import { passportMetadata } from "@/lib/passport-preview";

// Share links are private by design: the preview names nobody, and opening it for a preview is not counted as a view.
export async function generateMetadata({ params }: { params: Promise<{ token: string }> }): Promise<Metadata> {
  const { token } = await params;
  return passportMetadata(`/passport/shared/${encodeURIComponent(token)}`, null);
}

export default function SharedTokenLayout({ children }: { children: React.ReactNode }) {
  return children;
}
