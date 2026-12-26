import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import { Countdown } from "./countdown";

describe("Countdown", () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });

  it("counts down, warns in the last minute and ends once", () => {
    const onEnd = vi.fn();
    render(<I18nProvider><Countdown endsAt={Date.now() + 90_000} onEnd={onEnd} /></I18nProvider>);
    expect(screen.getByRole("timer")).toHaveTextContent("1:30");
    expect(screen.queryByText("1 minute left")).toBeNull();
    act(() => { vi.advanceTimersByTime(35_000); });
    expect(screen.getByRole("timer")).toHaveTextContent("0:55");
    expect(screen.getByText("1 minute left")).toBeInTheDocument();
    expect(onEnd).not.toHaveBeenCalled();
    act(() => { vi.advanceTimersByTime(120_000); });
    expect(screen.getByRole("timer")).toHaveTextContent("0:00");
    expect(onEnd).toHaveBeenCalledTimes(1);
  });
});
