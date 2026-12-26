import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "@/lib/i18n";
import { hardRedirect } from "@/lib/navigation";
import VerifyEmailPage from "./page";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn(), prefetch: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/navigation", () => ({ hardRedirect: vi.fn() }));

const account = (id: string, required = true) => ({ id, email: `${id}@gmail.com`, email_verification_required: required, onboarding_completed: false });
let session: { authenticated: boolean; user: ReturnType<typeof account> | null };
let client: QueryClient;

beforeEach(() => {
  client = new QueryClient();
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
    const path = String(url).replace("/api/v1/auth/", "");
    if (path === "verify-email") session = { authenticated: true, user: account(session.user!.id, false) };
    const body = path === "session" ? session : { required: true, code_sent: true, resend_in_seconds: 0 };
    return new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
  });
});

function renderPage() {
  render(
    <QueryClientProvider client={client}>
      <I18nProvider>
        <VerifyEmailPage />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  router.replace.mockClear();
});

describe("verify email page", () => {
  it("moves on to the app for a second account after 'Use a different email'", async () => {
    // Next.js keeps the page mounted between the two sign-ups, so the same instance serves both accounts.
    session = { authenticated: true, user: account("first") };
    renderPage();
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText("6-digit code"), "111");
    await u.click(screen.getByRole("button", { name: "Use a different email" }));
    await waitFor(() => expect(hardRedirect).toHaveBeenCalledWith("/register"));

    session = { authenticated: true, user: account("second") };
    await client.invalidateQueries({ queryKey: ["session"] });
    await screen.findByText("second@gmail.com");
    const box = await screen.findByLabelText("6-digit code");
    expect(box).toHaveValue("");

    await u.type(box, "123456");
    await u.click(screen.getByRole("button", { name: "Confirm email" }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/app/onboarding"));
    expect(screen.getByText(/Your email is verified/)).toBeVisible();
    expect(screen.queryByText(/Loading/)).toBeNull();
  });

  it("sends signed-out visitors to the login page", async () => {
    session = { authenticated: false, user: null };
    renderPage();
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login"));
  });
});
