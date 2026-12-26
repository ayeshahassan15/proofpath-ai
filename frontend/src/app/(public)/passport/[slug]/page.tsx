import type { Metadata } from "next";
import { PublicPassport } from "@/components/passport/public-passport";
import { getPreview, passportMetadata } from "@/lib/passport-preview";

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  return passportMetadata(`/passport/${encodeURIComponent(slug)}`, await getPreview(slug));
}

export default function Page() {
  return <PublicPassport />;
}
