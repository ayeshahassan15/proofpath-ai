import { expect, test } from "@playwright/test";
import path from "node:path";

// The 12-step learner journey from the product specification, run against the real backend.
// All data is fictional; the resume fixture is the evaluation sample in backend/evaluation/data.
const RESUME = path.resolve(__dirname, "../../backend/evaluation/data/resumes/sample_data_analyst.txt");

test("learner journey: sign up to shareable passport", async ({ page, browser }) => {
  const email = `e2e-${Date.now()}@example.com`;

  await test.step("1. sign up", async () => {
    await page.goto("/");
    await page.getByRole("link", { name: "Get started free", exact: true }).click();
    await page.getByLabel("Full name").fill("Test Learner");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill("Correct-Horse-42!");
    await page.getByRole("button", { name: "Create account", exact: true }).click();
    await expect(page).toHaveURL(/\/app\/onboarding/);
  });

  await test.step("2. onboarding", async () => {
    await page.getByRole("radio", { name: /^Data Analyst/ }).check({ force: true });
    const next = page.getByRole("button", { name: "Next", exact: true });
    await next.click();
    await next.click(); // empty answers keep the learner on this step
    await expect(page.getByText("Please fill this in")).toHaveCount(4);
    await expect(page.getByLabel("Country")).toBeFocused();
    await page.getByLabel("Country").selectOption("Pakistan");
    await page.getByLabel("Education level").selectOption("Bachelor's degree");
    await page.getByLabel("Current occupation").fill("Student");
    await page.getByLabel("Career objective").fill("Get my first job as a data analyst");
    await next.click();
    await next.click(); // no skill picked and "none yet" not ticked
    await expect(page.getByText("Choose at least one skill, or tick the box above.")).toBeVisible();
    await page.getByRole("button", { name: "SQL", exact: true }).click();
    await next.click();
    await page.getByRole("button", { name: "Finish setup", exact: true }).click();
    await expect(page.getByText("Platform readiness")).toBeVisible();
  });

  await test.step("3. right-to-left language switch", async () => {
    await page.getByRole("combobox", { name: "Language" }).selectOption("ur");
    await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
    await expect(page.locator("html")).toHaveAttribute("lang", "ur");
    await page.getByRole("combobox").first().selectOption("en");
    await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  });

  await test.step("4. upload and review a resume", async () => {
    await page.getByRole("link", { name: "Profile", exact: true }).click();
    await page.getByLabel(/Upload resume/).setInputFiles(RESUME);
    await page.getByRole("button", { name: "Upload", exact: true }).click();
    await expect(page.getByText("Review what we found")).toBeVisible();
    await expect(page.getByText(/Python, SQL, Excel/).first()).toBeVisible();
    await page.getByRole("button", { name: "Approve selected", exact: true }).click();
    await expect(page.getByText("Saved to your profile.")).toBeVisible();
  });

  await test.step("5. resume skills are self-reported, not verified", async () => {
    await page.goto("/app/skills/excel");
    await expect(page.getByText("Self-reported").first()).toBeVisible();
    await expect(page.getByText(/Listed in resume/)).toBeVisible();
  });

  await test.step("6. transparent gap analysis", async () => {
    await page.getByRole("link", { name: "Gap analysis", exact: true }).click();
    await expect(page.getByText("How the score is calculated")).toBeVisible();
    await expect(page.getByRole("table", { name: "Gap analysis" })).toContainText("SQL");
  });

  await test.step("7. take an assessment", async () => {
    await page.getByRole("link", { name: "Assessments", exact: true }).click();
    await page.getByRole("link", { name: "Pick the right chart", exact: true }).first().click();
    await page.getByRole("button", { name: "Start", exact: true }).click();
    await page.getByText("Line chart").click();
    await page.getByRole("button", { name: "Submit answer", exact: true }).click();
  });

  await test.step("8. see a deterministic result", async () => {
    await expect(page).toHaveURL(/\/attempts\//);
    await expect(page.getByText("Passed", { exact: true })).toBeVisible();
    await expect(page.getByText("deterministic")).toBeVisible();
  });

  await test.step("9. the assessment becomes skill evidence", async () => {
    await page.goto("/app/skills/data-visualization");
    await expect(page.getByText("Demonstrated").first()).toBeVisible();
  });

  await test.step("10. generate an adaptive learning plan", async () => {
    await page.getByRole("link", { name: "Learning plan", exact: true }).click();
    await page.getByRole("button", { name: /Generate my plan|Regenerate plan/ }).click();
    await expect(page.getByText("Why this plan")).toBeVisible();
    await expect(page.getByRole("heading", { level: 2, name: /^1\. / })).toBeVisible();
  });

  await test.step("11. start a portfolio project", async () => {
    await page.getByRole("link", { name: "Projects", exact: true }).click();
    await page.getByRole("button", { name: "Suggest a project", exact: true }).click();
    await expect(page.getByText("Acceptance criteria").first()).toBeVisible();
  });

  await test.step("12. share and revoke a passport link", async () => {
    await page.getByRole("link", { name: "Career passport", exact: true }).click();
    await page.getByRole("button", { name: "Create share link", exact: true }).click();
    const url = await page.getByRole("textbox", { name: "Share links" }).inputValue();
    expect(url).toContain("/passport/shared/");

    const visitor = await browser.newContext();
    const v = await visitor.newPage();
    await v.goto(url);
    await expect(v.getByRole("heading", { name: "Test Learner" })).toBeVisible();
    await expect(v.getByText(email)).toHaveCount(0); // email is hidden by default

    await page.getByRole("button", { name: "Revoke", exact: true }).first().click();
    await v.reload();
    await expect(v.getByText("This passport is not available.")).toBeVisible();
    await visitor.close();
  });

  await test.step("13. link preview and QR code follow the privacy setting", async () => {
    const preview = async (url: string) => {
      const html = await (await page.request.get(url, { headers: { "User-Agent": "LinkedInBot/1.0" } })).text();
      const head = html.slice(0, html.indexOf("</head>"));
      const tag = (name: string) => head.match(new RegExp(`<meta property="${name}" content="([^"]*)"`))?.[1];
      return { title: tag("og:title"), image: tag("og:image"), html };
    };
    await page.getByRole("button", { name: "Create share link", exact: true }).click();
    const shareInput = page.getByRole("textbox", { name: "Share links" });
    await expect(shareInput).toBeVisible();
    const shared = await preview(await shareInput.inputValue());
    expect(shared.title).toBe("Career Passport");
    expect(shared.html).not.toContain("Test Learner");

    await page.getByLabel("Visibility").selectOption("public");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    const link = page.getByRole("link", { name: /\/passport\/test-learner-/ });
    const publicUrl = (await link.getAttribute("href"))!;
    await expect(page.getByRole("img", { name: `QR code that opens ${publicUrl}` })).toBeVisible();
    const open = await preview(publicUrl);
    expect(open.title).toBe("Test Learner: Career Passport");
    const picture = await page.request.get(open.image!);
    expect(picture.headers()["content-type"]).toBe("image/png");
    expect((await picture.body()).length).toBeLessThan(600_000); // WhatsApp's limit

    await page.getByLabel("Visibility").selectOption("private");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(link).toHaveCount(0);
    expect((await preview(publicUrl)).html).not.toContain("Test Learner:");
  });
});
