import { ImageResponse } from "next/og";
import type { Preview } from "@/lib/passport-preview";

// The built-in font has these letters. Other scripts (Urdu, Arabic, Hindi…) and emoji would be fetched from outside
// services while drawing and can come out wrong, so such text is left out of the picture. The title that LinkedIn and
// WhatsApp print next to the picture still has it.
const DRAWABLE = /^[\u0020-\u007e\u00a0-\u00ac\u00ae-\u0113\u0116-\u012b\u012e-\u0137\u0139-\u013e\u0141-\u0148\u014a-\u014d\u0150-\u017e\u0218-\u021b\u1ea0-\u1ef9\u2013\u2014\u2018-\u201a\u201c-\u201e\u2022\u2026\u20ac\u2122]+$/;
const clip = (s: string, max: number) => (s.length > max ? `${s.slice(0, max - 1).trimEnd()}…` : s);
export const drawable = (s: string | null | undefined, max: number) => {
  const text = s?.normalize("NFC").replace(/\s+/g, " ").trim();
  return text && DRAWABLE.test(text) ? clip(text, max) : null;
};

/** 1200×630 picture for link previews. Without a preview it shows nothing personal. */
export function previewCard(p: Preview | null) {
  const name = drawable(p?.name, 48);
  const sub = p ? drawable(p.headline, 90) ?? drawable(p.target_role, 90) : null;
  const skills = (p?.proven_skills ?? []).map((s) => drawable(s, 28)).filter((s) => s !== null);
  const more = (p?.proven_skills.length ?? 0) - Math.min(skills.length, 4);
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "space-between", padding: 72, background: "#ffffff", color: "#14181f", borderLeft: "24px solid #2546c9" }}>
        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 32, color: "#2546c9" }}>
          <span>ProofPath AI</span>
          {p?.is_demo && <span style={{ color: "#8a5300" }}>Demo profile</span>}
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          {name && <span style={{ fontSize: 34, color: "#525c6b" }}>Career Passport</span>}
          <span style={{ fontSize: name && name.length > 24 ? 64 : 88, lineHeight: 1.15, marginTop: 8 }}>{name ?? "Career Passport"}</span>
          {sub && <span style={{ fontSize: 38, lineHeight: 1.3, marginTop: 16, color: "#525c6b" }}>{sub}</span>}
        </div>
        {skills.length > 0 ? (
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 16, fontSize: 28 }}>
            <span>Proven skills</span>
            {skills.slice(0, 4).map((s) => (
              <span key={s} style={{ padding: "8px 22px", borderRadius: 999, background: "#e3f5ec", color: "#18794e" }}>{s}</span>
            ))}
            {more > 0 && <span style={{ color: "#525c6b" }}>+{more} more</span>}
          </div>
        ) : (
          <span style={{ fontSize: 30, color: "#525c6b" }}>Skills and the evidence behind them</span>
        )}
      </div>
    ),
    // The default is to keep the picture for a year; it has to follow the owner's privacy settings instead.
    { width: 1200, height: 630, headers: { "Cache-Control": "public, max-age=0, must-revalidate" } },
  );
}
