import { expect, test } from "@playwright/test";

// The admin logs in here, so this spec starts without the customer's saved session.
test.use({ storageState: { cookies: [], origins: [] } });

test("admin sees the AI models, the AI usage and the behavior analytics", async ({ page }) => {
  await page.goto("/login");
  await page.locator("#login-identifier").fill("admin");
  await page.locator("#login-password").fill("Admin@123");
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 30_000 });

  await page.goto("/admin/ai-models");
  await expect(page.getByRole("heading", { name: "Face shape detection" })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Product recommendations (PreferenceScore)" }),
  ).toBeVisible();
  const cards = page.locator(".admin-model-card");
  await expect(cards).toHaveCount(2);
  // Scoped to the stat-tile labels: each card also holds a versions table ("Version name",
  // "Use this version"), which a card-wide getByText("Version") would match too.
  for (const card of await cards.all()) {
    await expect(
      card.locator(".admin-stat-card__label").getByText("Version", { exact: true }),
    ).toBeVisible();
  }
  // The app's ErrorState; a bare [role=alert] would also match Next.js's route announcer.
  const errorState = page.locator("p[role=alert].error-state");
  await expect(errorState).toHaveCount(0);

  await page.goto("/admin/ai-usage");
  for (const heading of ["Cost per day", "Details per day"]) {
    await expect(page.getByRole("heading", { name: heading })).toBeVisible();
  }
  await expect(errorState).toHaveCount(0);

  await page.goto("/admin/analytics");
  for (const heading of ["Events per day", "Conversion funnel", "Face shape distribution"]) {
    await expect(page.getByRole("heading", { name: heading })).toBeVisible();
  }
  await expect(errorState).toHaveCount(0);
  await expect(
    page
      .getByRole("img")
      .or(page.getByText("No data in this period."))
      .first(),
  ).toBeVisible();
});
