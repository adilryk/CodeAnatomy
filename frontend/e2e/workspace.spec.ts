import { expect, test } from "@playwright/test";

// Acceptance tests from docs/UX_FLOWS.md. Run against `docker compose up`:
//   pnpm e2e                                    # uses the demo repo (needs GitHub access)
//   E2E_SNAPSHOT_ID=<uuid> pnpm e2e             # reuse an already indexed snapshot
const SNAPSHOT = process.env.E2E_SNAPSHOT_ID;

async function openWorkspace(page: import("@playwright/test").Page) {
  if (SNAPSHOT) {
    await page.goto(`/repo/${SNAPSHOT}`);
  } else {
    await page.goto("/");
    await page.getByRole("button", { name: "Try a demo repo" }).click();
    await page.waitForURL(/\/repo\//, { timeout: 180_000 });
  }
  await expect(page.getByTestId("repo-name")).toBeVisible();
}

test("F1: invalid URL is blocked without a request", async ({ page }) => {
  let posted = false;
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url().includes("/api/proxy/repos")) posted = true;
  });
  await page.goto("/");
  await page.getByLabel("Paste a GitHub repo URL").fill("https://gitlab.com/foo/bar");
  await page.getByRole("button", { name: "Analyze" }).click();
  await expect(page.locator("#repo-url-help")).toContainText("isn't a GitHub repository URL");
  expect(posted).toBe(false);
});

test("F2: ask → streamed cited answer → chip highlights code; trace stepper jumps", async ({ page }) => {
  await openWorkspace(page);
  await page.getByLabel("Your question").fill("What happens when `create_app` is called? Trace it.");
  await page.getByRole("button", { name: "Send" }).click();
  const answer = page.getByTestId("assistant-message").last();
  await expect(answer.getByTestId("citation-chip").first()).toBeVisible({ timeout: 60_000 });
  await answer.getByTestId("citation-chip").first().click();
  await expect(page.locator(".cv-cited-line").first()).toBeVisible();
  const trace = answer.getByTestId("trace-path");
  if (await trace.count()) {
    await trace.getByRole("button").first().click();
    await expect(page.locator(".cv-cited-line").first()).toBeVisible();
  }
  await page.getByRole("radio", { name: "Viva-ready" }).click();
  await expect(page.getByRole("radio", { name: "Viva-ready" })).toHaveAttribute("aria-checked", "true");
});

test("F3: 5-question viva session completes with report and exports", async ({ page }) => {
  await openWorkspace(page);
  await page.getByTestId("examiner-button").click();
  await page.getByRole("button", { name: "Start session" }).click();
  await page.waitForURL(/\/viva\//);
  for (let i = 0; i < 5; i++) {
    const card = page.getByTestId("question-card");
    await expect(card).toBeVisible();
    if (i % 2 === 0) {
      await page.getByLabel("Your answer").fill("It validates input, calls its helpers and returns the result; errors are raised to the caller.");
      await page.getByRole("button", { name: "Submit" }).click();
    } else {
      await page.getByRole("button", { name: "Skip" }).click();
    }
    await expect(page.getByTestId("feedback-card")).toBeVisible();
    await page.getByRole("button", { name: /Next question|See your report/ }).click();
  }
  await page.waitForURL(/\/report$/);
  await expect(page.getByTestId("viva-report")).toContainText("Score by category");
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByText("Export report (.md)").click()]);
  expect(download.suggestedFilename()).toMatch(/viva-report\.md$/);
});
