import { expect, test } from "@playwright/test";
import { StubAgent, StubRun } from "./agent";

test("the to-do list fills in and is ticked off while the agent works", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await expect(page.getByText(/No run yet/)).toBeVisible();

  const run = new StubRun(request);
  await run.start(3);
  await expect(page.getByRole("heading", { name: "Current run" })).toBeVisible({
    timeout: 10_000,
  });
  await expect(page.getByText(/has not written its to-do list/)).toBeVisible();

  const list = page.getByRole("list", { name: "To-do list" });
  await run.todos([
    ["Work CLM-1010", "in_progress"],
    ["Work CLM-1011", "todo"],
    ["Write the summary", "todo"],
  ]);
  await expect(list.getByRole("listitem")).toHaveCount(3, { timeout: 10_000 });
  await expect(list.getByRole("listitem").first()).toContainText("In progress");
  await expect(page.getByText(/0 of 3 to-do items done/)).toBeVisible();

  await run.todos([
    ["Work CLM-1010", "done"],
    ["Work CLM-1011", "left_for_handler"],
    ["Write the summary", "in_progress"],
  ]);
  await expect(list.getByRole("listitem").first()).toContainText("Done", {
    timeout: 10_000,
  });
  await expect(list.getByRole("listitem").nth(1)).toContainText(
    "Left for a handler",
  );
  await expect(page.getByText(/1 of 3 to-do items done/)).toBeVisible();

  await run.finish("One claim decided and one left for a handler.");
  await expect(page.getByRole("heading", { name: "Last run" })).toBeVisible({
    timeout: 10_000,
  });
  await expect(page.getByText("Finished")).toBeVisible();
  await expect(
    page.getByText("One claim decided and one left for a handler."),
  ).toBeVisible();
});

test("a claim that fails twice is left for a handler", async ({
  page,
  request,
}) => {
  const agent = new StubAgent(request, "CLM-1011");
  await agent.start();
  await agent.step("get_claim", '{"claim_id": "CLM-1011"}', "the claim");
  await agent.fail("RuntimeError: model unavailable");

  await page.goto("/#/claims/CLM-1011");
  await expect(page.getByRole("alert")).toContainText(
    "once, back in the queue",
  );
  await expect(page.getByRole("heading", { name: /CLM-1011/ })).toContainText(
    "Waiting",
  );

  await agent.start();
  await agent.fail("RuntimeError: model unavailable");
  await expect(page.getByRole("alert")).toContainText(
    "twice, left for a handler",
    { timeout: 10_000 },
  );
  await expect(page.getByRole("heading", { name: /CLM-1011/ })).toContainText(
    "Left for a handler",
  );
  await expect(page.getByText("Read the claim")).toBeVisible();

  await page.getByRole("link", { name: "Back to the queue" }).click();
  const row = page.getByRole("row", { name: /CLM-1011/ });
  await expect(row).toContainText("Left for a handler");
  await expect(row).toContainText("RuntimeError: model unavailable");
  await page.getByRole("button", { name: /Left for a handler/ }).click();
  await expect(page.getByRole("link", { name: "CLM-1011" })).toBeVisible();
  await expect(page.getByRole("link", { name: "CLM-1025" })).toBeHidden();
  expect((await request.post("/api/claims/CLM-1011/start")).status()).toBe(409);
});

test("a failed claim goes back to waiting and is then decided", async ({
  page,
  request,
}) => {
  const agent = new StubAgent(request, "CLM-1012");
  await agent.start();
  await agent.fail("The agent ended without recording a decision");

  await page.goto("/#/claims/CLM-1012");
  const title = page.getByRole("heading", { name: /CLM-1012/ });
  await expect(title).toContainText("Waiting");
  await expect(page.getByRole("alert")).toContainText(
    "The agent ended without recording a decision",
  );

  await agent.start();
  await agent.decide(
    "decline",
    0,
    "The loss is outside the trip.",
    "Section 9",
  );
  await expect(title).toContainText("Decided", { timeout: 10_000 });
  await expect(page.getByRole("alert")).toBeHidden();
  await expect(page.getByText("The loss is outside the trip.")).toBeVisible();
});

test("a claim page shows the sections the agent read", async ({
  page,
  request,
}) => {
  const manual = "Claims manual, section 9: Repeat claims\n\nA third claim";
  const wording =
    "Policy wording, section 3: Trip Delay\n\nWe pay for a delay.";
  const agent = new StubAgent(request, "CLM-1013");
  await agent.start();
  await agent.step(
    "read_section",
    '{"document": "claims_manual", "section": "9"}',
    manual,
  );
  await agent.step(
    "read_section",
    '{"document": "policy_wording", "section": "3"}',
    wording,
  );
  await agent.step(
    "search_documents",
    '{"query": "delay"}',
    "[policy_wording 3]",
  );

  await page.goto("/#/claims/CLM-1013");
  const panel = page.locator("section", { hasText: "What the agent read" });
  await expect(panel.getByRole("listitem")).toHaveText([
    "Claims manual, section 9: Repeat claims",
    "Policy wording, section 3: Trip Delay",
  ]);
  await expect(page.getByText("Searched the documents")).toBeVisible();
  await expect(
    page.getByText("Read Claims manual, section 9: Repeat claims"),
  ).toBeVisible();
});
