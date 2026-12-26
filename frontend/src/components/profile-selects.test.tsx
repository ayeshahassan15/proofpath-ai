import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import { CountrySelect, EducationSelect } from "./profile-selects";

const wrap = (ui: React.ReactNode) => render(<I18nProvider>{ui}</I18nProvider>);

describe("profile selects", () => {
  afterEach(cleanup);

  it("starts empty and lists every country in order", () => {
    wrap(<CountrySelect aria-label="Country" value="" onChange={() => {}} />);
    expect(screen.getByRole("combobox")).toHaveValue("");
    const names = screen.getAllByRole("option").slice(1).map((o) => o.textContent);
    expect(names).toHaveLength(249);
    expect(names[0]).toBe("Afghanistan");
    expect(names).toContain("Pakistan");
  });

  it("keeps an answer that was typed before the list existed", () => {
    wrap(<EducationSelect aria-label="Education" value="Matric" onChange={() => {}} />);
    expect(screen.getByRole("combobox")).toHaveDisplayValue("Matric");
  });
});
