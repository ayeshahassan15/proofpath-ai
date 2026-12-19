import { describe, expect, it } from "vitest";
import ar from "./ar";
import de from "./de";
import en from "./en";
import es from "./es";
import fr from "./fr";
import hi from "./hi";
import { dir, LOCALES, translate } from "./index";
import ur from "./ur";

function keys(obj: object, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) => (typeof v === "object" && v ? keys(v, `${prefix}${k}.`) : [`${prefix}${k}`]));
}

// The admin console is staff-only and intentionally English, and the product name is not translated;
// every other learner-facing string must be.
const ENGLISH_ONLY = ["admin.", "app.name"];
const dicts = { ar, de, es, fr, hi, ur };

describe("translations", () => {
  const required = keys(en).filter((k) => !ENGLISH_ONLY.some((p) => k.startsWith(p)));

  it.each(Object.entries(dicts))("%s has every learner-facing key", (_, d) => {
    const have = new Set(keys(d));
    expect(required.filter((k) => !have.has(k))).toEqual([]);
  });

  it.each(Object.entries(dicts))("%s has no keys that English lacks", (_, d) => {
    const all = new Set(keys(en));
    expect(keys(d).filter((k) => !all.has(k))).toEqual([]);
  });

  it.each(Object.entries(dicts))("%s keeps the same {placeholders}", (_, d) => {
    for (const k of keys(d)) {
      const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort().join(",");
      expect(ph(translate(_ as never, k)), `${_}:${k}`).toBe(ph(translate("en", k)));
    }
  });

  it("uses right-to-left only for Urdu and Arabic", () => {
    expect(LOCALES.filter((l) => dir(l) === "rtl")).toEqual(["ur", "ar"]);
  });

  it("interpolates and falls back to English", () => {
    expect(translate("en", "overview.greeting", { name: "Sam" })).toBe("Hello, Sam");
    expect(translate("ar", "admin.title")).toBe("Administration");
    expect(translate("es", "missing.key")).toBe("missing.key");
  });
});
