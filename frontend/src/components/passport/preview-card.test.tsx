import { describe, expect, it } from "vitest";
import { describe as describePreview } from "@/lib/passport-preview";
import { drawable } from "./preview-card";

const base = { name: "Ada", headline: null, target_role: null, is_demo: false, proven_skills: [] };

describe("link preview", () => {
  it("leaves text the picture font cannot draw to the title", () => {
    expect(drawable("  Zoë  Łukasz ", 48)).toBe("Zoë Łukasz");
    for (const s of ["عائشہ حسن", "आयशा", "Analyst 🚀", "", null]) expect(drawable(s, 48)).toBeNull();
  });
  it("shortens long text", () => {
    expect(drawable("abcdefghij", 5)).toBe("abcd…");
  });
  it("describes the passport in one line", () => {
    expect(describePreview({ ...base, headline: "Junior analyst", proven_skills: ["A", "B", "C", "D"] }))
      .toBe("Junior analyst · Proven skills: A, B, C and 1 more");
    expect(describePreview({ ...base, target_role: "Data Analyst" })).toBe("Data Analyst");
    expect(describePreview(base)).toContain("evidence");
  });
});
