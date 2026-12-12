import { expect, test } from "@playwright/test";

test("the instructions page shows both sets of instructions, read only", async ({
  page,
  request,
}) => {
  const queue = await (await request.get("/api/instructions/queue")).text();
  const claim = await (await request.get("/api/instructions/claim")).text();
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "UnderCover Agent: running the queue" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "UnderCover Agent: working a claim" }),
  ).toBeVisible();
  await expect(page.locator(".markdown").first()).toContainText(
    queue.split("\n\n")[1].slice(0, 60),
  );
  await expect(page.locator(".markdown").nth(1)).toContainText(
    claim.split("\n\n")[1].slice(0, 60),
  );
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await expect(page.getByRole("button")).toHaveCount(0);
  await expect(page.locator("[contenteditable], textarea, input")).toHaveCount(
    0,
  );
});
