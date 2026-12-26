import { useMutation } from "@tanstack/react-query";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { post } from "@/lib/api";
import { useSession } from "@/lib/auth";
import { Providers } from "./providers";

vi.mock("next/navigation", () => ({ useRouter: () => ({}) }));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function Page() {
  const { user } = useSession();
  const save = useMutation({ mutationFn: () => post("/onboarding") });
  return <button onClick={() => save.mutate()}>{user?.name ?? "nobody"}</button>;
}

it("asks who is signed in again when the server says this account must confirm its email", async () => {
  let name = "first";
  vi.spyOn(globalThis, "fetch").mockImplementation(async (url) => {
    const session = String(url).endsWith("/auth/session");
    const body = session ? { authenticated: true, user: { name } } : { error: { code: "email_not_verified", message: "Confirm" } };
    return new Response(JSON.stringify(body), { status: session ? 200 : 403, headers: { "content-type": "application/json" } });
  });
  render(<Providers><Page /></Providers>);
  const button = await screen.findByRole("button", { name: "first" });
  name = "second"; // another tab signs in with a different account
  await userEvent.click(button);
  expect(await screen.findByRole("button", { name: "second" })).toBeVisible();
});
