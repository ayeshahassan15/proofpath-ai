import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import { Field, Input, Progress, SourceLabel, StatusBadge } from "./index";

const wrap = (ui: React.ReactNode) => render(<I18nProvider>{ui}</I18nProvider>);

describe("ui components", () => {
  it("never labels self-reported skills as verified", () => {
    wrap(<StatusBadge status="self_reported" />);
    expect(screen.getByText("Self-reported")).toBeInTheDocument();
    expect(screen.queryByText(/verified|demonstrated/i)).toBeNull();
  });

  it("labels mock, rule-based and AI output distinctly", () => {
    wrap(
      <>
        <SourceLabel generatedBy="mock:mock-1" />
        <SourceLabel generatedBy="planner-rules" />
        <SourceLabel generatedBy="anthropic:claude-sonnet-5-5" />
      </>,
    );
    expect(screen.getByText(/Mock output/)).toBeInTheDocument();
    expect(screen.getByText("Rule-based")).toBeInTheDocument();
    expect(screen.getByText("AI-assisted")).toBeInTheDocument();
  });

  it("connects labels, hints and inputs for assistive technology", () => {
    wrap(<Field label="Email" hint="We never share it">{(id, d) => <Input id={id} aria-describedby={d} />}</Field>);
    const input = screen.getByLabelText("Email");
    expect(input).toHaveAccessibleDescription("We never share it");
  });

  it("exposes progress values", () => {
    wrap(<Progress value={0.426} label="Readiness" />);
    expect(screen.getByRole("progressbar", { name: "Readiness" })).toHaveAttribute("aria-valuenow", "43");
  });
});
