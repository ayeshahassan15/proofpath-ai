import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

// Automated WCAG 2.1 A/AA checks with axe-core. Automated tools catch only part of the
// accessibility problems; manual keyboard and screen-reader testing is still needed.
const PUBLIC = ["/", "/login", "/register", "/forgot-password"];
const APP = ["/app", "/app/profile", "/app/skills", "/app/gap-analysis", "/app/assessments", "/app/learning",
  "/app/resources", "/app/projects", "/app/github", "/app/strategist", "/app/interviews", "/app/passport", "/app/settings"];

async function audit(page: Page, path: string) {
  await page.goto(path);
  await page.waitForLoadState("networkidle");
  await expect(page.locator("main, #main").first()).toBeVisible();
  const res = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  return res.violations
    .filter((v) => v.impact === "serious" || v.impact === "critical")
    .map((v) => `${path} [${v.impact}] ${v.id}: ${v.help} (${v.nodes.length}) e.g. ${v.nodes[0]?.target.join(" ")}`);
}

test("public pages have no serious accessibility violations", async ({ page }) => {
  const found: string[] = [];
  for (const p of PUBLIC) found.push(...(await audit(page, p)));
  expect(found).toEqual([]);
});

for (const scheme of ["light", "dark"] as const) {
  test(`signed-in pages have no serious violations (${scheme})`, async ({ page }) => {
    test.skip(!process.env.E2E_DEMO, "needs a backend with DEMO_MODE=true (set E2E_DEMO=1)");
    await page.emulateMedia({ colorScheme: scheme });
    await page.goto("/login");
    await page.getByRole("button", { name: /demo/i }).first().click();
    await expect(page).toHaveURL(/\/app/);
    const found: string[] = [];
    for (const p of APP) found.push(...(await audit(page, p)));
    expect(found).toEqual([]);
  });
}

test("right-to-left pages have no serious violations", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("pp_locale", "ar"));
  const found = await audit(page, "/login");
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  expect(found).toEqual([]);
});
