import { expect, test } from "@playwright/test";

test("the backend is up behind the dashboard", async ({ request }) => {
  const response = await request.get("/api/health");
  expect(await response.json()).toEqual({ status: "ok" });
});

test("the queue lists the claims and filters by status", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.locator("table.queue tbody tr")).toHaveCount(25);
  await expect(page.getByRole("link", { name: "CLM-1001" })).toBeVisible();
  await expect(page.getByRole("link", { name: "CLM-1025" })).toBeVisible();
  const last = page.getByRole("row", { name: /CLM-1025/ });
  await expect(last).toContainText("Curtis Ballard");
  await expect(last).toContainText("$71.00");
  await expect(last).toContainText("Waiting");

  await page.getByRole("button", { name: /Decided/ }).click();
  await expect(page.getByRole("link", { name: "CLM-1025" })).toBeHidden();
  await page.getByRole("button", { name: /All claims/ }).click();
  await expect(page.locator("table.queue tbody tr")).toHaveCount(25);
});
