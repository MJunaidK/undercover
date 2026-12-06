import { expect, test } from "@playwright/test";

test("the instructions page shows the agent's instructions, read only", async ({
  page,
  request,
}) => {
  const text = await (await request.get("/api/instructions")).text();
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "How to work a claim" }),
  ).toBeVisible();
  await expect(page.locator(".markdown")).toContainText(
    text.split("\n\n")[1].slice(0, 60),
  );
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
  await expect(page.locator("[contenteditable], textarea, input")).toHaveCount(
    0,
  );
});
