import type { Metadata } from "next";
import { headers } from "next/headers";

// Server side only: what LinkedIn, WhatsApp and other apps show when somebody posts a passport link.

export type Preview = { name: string; headline: string | null; target_role: string | null; is_demo: boolean; proven_skills: string[] };

/** Null when the passport is not public or cannot be loaded; callers then show nothing personal. */
export async function getPreview(slug: string): Promise<Preview | null> {
  try {
    const res = await fetch(`${process.env.BACKEND_URL ?? "http://localhost:8000"}/api/v1/public/passport/${encodeURIComponent(slug)}/preview`, {
      cache: "no-store", // a passport made private must stop showing at once
      signal: AbortSignal.timeout(8000),
    });
    return res.ok ? ((await res.json()) as Preview) : null;
  } catch {
    return null;
  }
}

export function describe(p: Preview): string {
  const n = p.proven_skills.length;
  const skills = n ? `Proven skills: ${p.proven_skills.slice(0, 3).join(", ")}${n > 3 ? ` and ${n - 3} more` : ""}` : null;
  return [p.headline ?? p.target_role, skills].filter(Boolean).join(" · ") || "Skills and projects, with the evidence behind them.";
}

/** `path` is the passport's own address. Without a preview the texts stay general and search engines are kept out. */
export async function passportMetadata(path: string, p: Preview | null): Promise<Metadata> {
  // Social apps need full addresses, and the site runs under more than one (live, preview, local).
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host") ?? "localhost:3000";
  const proto = h.get("x-forwarded-proto") ?? (/^(localhost|127\.)/.test(host) ? "http" : "https");
  const origin = `${proto.split(",")[0]}://${host.split(",")[0].trim()}`;

  const title = p ? `${p.name}: Career Passport` : "Career Passport";
  const description = p ? describe(p) : "Open the link to see this person's skills and the evidence behind them.";
  const image = {
    url: `${origin}${p ? path : "/passport"}/card.png`, width: 1200, height: 630, type: "image/png",
    alt: p ? `Career Passport of ${p.name}` : "Career Passport on ProofPath AI",
  };
  return {
    title,
    description,
    ...(p ? {} : { robots: { index: false, follow: false } }),
    openGraph: { type: "website", siteName: "ProofPath AI", title, description, url: `${origin}${path}`, images: [image] },
    twitter: { card: "summary_large_image", title, description, images: [image] },
  };
}
