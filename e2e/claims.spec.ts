import { expect, test } from "@playwright/test";
import { StubAgent } from "./agent";

const REASON =
  "The flight was canceled for a crew problem and the delay passed the waiting period.";

test("a claim shows the agent's steps and its decision", async ({
  page,
  request,
}) => {
  const agent = new StubAgent(request, "CLM-1001");
  await agent.start();
  await agent.step("get_claim", '{"claim_id": "CLM-1001"}', "the claim");
  await agent.step("get_policy", '{"policy_id": "POL-2001"}', "the policy");
  await agent.decide("approve", 420, REASON, "Section 3, Trip Delay");
  expect((await agent.pay(420)).ok()).toBe(true);
  await agent.step("pay_claim", '{"amount": 420}', "paid");

  await page.goto("/#/claims/CLM-1001");
  await expect(page.getByRole("heading", { name: /CLM-1001/ })).toContainText(
    "Decided",
  );
  const decision = page.locator("section", { hasText: "Decision" }).first();
  await expect(decision).toContainText("Approve");
  await expect(decision).toContainText("$420.00");
  await expect(decision).toContainText(REASON);
  await expect(decision).toContainText("Section 3, Trip Delay");
  await expect(decision).toContainText("Paid $420.00");
  await expect(page.getByText("Read the claim")).toBeVisible();
  await expect(page.getByText("Read the policy")).toBeVisible();
  await expect(page.getByText("Paid the claim")).toBeVisible();
  await expect(page.getByText("Hotel Aurelia Fiumicino")).toBeVisible();
});

test("steps appear on the open page while the agent works", async ({
  page,
  request,
}) => {
  await page.goto("/#/claims/CLM-1002");
  const title = page.getByRole("heading", { name: /CLM-1002/ });
  await expect(title).toContainText("Waiting");

  const agent = new StubAgent(request, "CLM-1002");
  await agent.start();
  await agent.step("get_claim", '{"claim_id": "CLM-1002"}', "the claim");
  await expect(title).toContainText("In progress", { timeout: 10_000 });
  await expect(page.getByText("Read the claim")).toBeVisible();

  await agent.step(
    "get_customer",
    '{"customer_id": "CUS-3002"}',
    "the customer",
  );
  await expect(page.getByText("Read the customer's history")).toBeVisible({
    timeout: 10_000,
  });
  await agent.decide(
    "decline",
    0,
    "The loss is outside the trip.",
    "Section 9",
  );
  await expect(title).toContainText("Decided", { timeout: 10_000 });
  await expect(page.getByText("The loss is outside the trip.")).toBeVisible();
});

test("an over-limit claim waits for sign-off, and signing off pays it", async ({
  page,
  request,
}) => {
  const agent = new StubAgent(request, "CLM-1003");
  await agent.start();
  await agent.decide("approve", 1250, REASON, "Section 7, Emergency Medical");
  expect((await agent.pay(1250)).status()).toBe(409);
  expect((await agent.pay(1)).status()).toBe(409);
  await agent.step(
    "pay_claim",
    '{"amount": 1250}',
    "Error 409: needs a sign-off",
  );

  await page.goto("/#/claims/CLM-1003");
  const title = page.getByRole("heading", { name: /CLM-1003/ });
  await expect(title).toContainText("Awaiting sign-off");
  await expect(page.getByText("waits for a handler to sign off")).toBeVisible();
  await expect(page.getByText("Tried to pay the claim")).toBeVisible();
  await expect(page.getByText("Refused")).toBeVisible();
  await expect(page.getByText(/^Paid/)).toBeHidden();

  const signOff = page.getByRole("button", { name: "Sign off" });
  await expect(signOff).toBeDisabled();
  await page
    .getByLabel("Handler signing off")
    .selectOption({ label: "Dana Whitfield" });
  await signOff.click();

  await expect(title).toContainText("Decided");
  await expect(page.getByText(/Signed off by Dana Whitfield on/)).toBeVisible();
  await expect(page.getByText(/Paid \$1,250\.00 on/)).toBeVisible();
  await expect(signOff).toBeHidden();

  await page.reload();
  await expect(page.getByText(/Signed off by Dana Whitfield on/)).toBeVisible();
  expect((await agent.pay(1250)).status()).toBe(409);
});

test("a failed run shows its failure on the claim and in the queue", async ({
  page,
  request,
}) => {
  const message = "The agent reached its limit of 40 steps without finishing";
  const agent = new StubAgent(request, "CLM-1004");
  await agent.start();
  await agent.step("get_claim", '{"claim_id": "CLM-1004"}', "the claim");
  await agent.fail(message);

  await page.goto("/#/claims/CLM-1004");
  await expect(page.getByRole("alert")).toContainText(message);
  await expect(page.getByRole("heading", { name: /CLM-1004/ })).toContainText(
    "Waiting",
  );
  await expect(page.getByText("Read the claim")).toBeVisible();

  await page.getByRole("link", { name: "Back to the queue" }).click();
  const row = page.getByRole("row", { name: /CLM-1004/ });
  await expect(row).toContainText("Failed");
  await expect(row).toContainText(message);
});
