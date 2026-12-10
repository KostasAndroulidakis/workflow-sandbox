import { expect, test } from "@playwright/test";

test("page shows the API and the database reachable", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByText("API: reachable", { exact: true })).toBeVisible();
  await expect(page.getByText("Database: reachable", { exact: true })).toBeVisible();
});
