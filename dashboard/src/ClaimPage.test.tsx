import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ClaimPage } from "./ClaimPage";
import { claim, claimRoutes, customer, decided, stubFetch } from "./fixtures";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the story, items, documents, policy and customer history", async () => {
  stubFetch(claimRoutes(claim()));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(/canceled by Meridian Air/)).toBeDefined();
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("Total claimed")).toBeDefined();
  expect(screen.getAllByText("$420.00").length).toBeGreaterThan(0);
  expect(screen.getByText("Hotel receipt")).toBeDefined();
  expect(screen.getByText(/One night. Total paid/)).toBeDefined();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(screen.getByText("Electronics plus")).toBeDefined();
  expect(screen.getByText("$100,000.00")).toBeDefined();
  expect(
    await screen.findByText(/Checked bag arrived 30 hours late/),
  ).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
});

it("shows the decision, payout, reason and policy section once decided", async () => {
  stubFetch(claimRoutes(decided));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText(
      "The delay was long enough and the receipts match.",
    ),
  ).toBeDefined();
  expect(screen.getByText("Approve")).toBeDefined();
  expect(
    screen.getByText("Section 3, Trip Delay", { exact: false }),
  ).toBeDefined();
  expect(screen.getByText(/Paid/).textContent).toContain("$420.00");
});

it("shows a decline without a payout", async () => {
  const declined = claim({
    status: "decided",
    decision: {
      outcome: "decline",
      payout: 0,
      reason: "The loss is outside the covered trip.",
      policy_section: "Section 9, General exclusions",
      decided_at: "2026-12-05T14:03:11+00:00",
    },
  });
  stubFetch(claimRoutes(declined));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Decline")).toBeDefined();
  expect(screen.queryByText("$0.00")).toBeNull();
  expect(screen.getByText("Not paid yet.")).toBeDefined();
});

it("shows a failed run in the alert color, with the message", async () => {
  stubFetch(
    claimRoutes(
      claim({ failure: "The agent ended without recording a decision" }),
    ),
  );
  render(<ClaimPage claimId="CLM-1001" />);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(
    "The agent ended without recording a decision",
  );
  expect(alert.querySelector(".chip.failed")).not.toBeNull();
});

it("says when the customer has no earlier claims", async () => {
  const routes = claimRoutes(claim());
  routes["/api/customers/CUS-3001"] = { ...customer, previous_claims: [] };
  stubFetch(routes);
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("No earlier claims.")).toBeDefined();
});

it("says when the claim cannot be loaded", async () => {
  stubFetch({});
  render(<ClaimPage claimId="CLM-0000" />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "CLM-0000 could not be loaded",
  );
});

it("tells the handler when the policy or the customer cannot be loaded", async () => {
  stubFetch({ "/api/claims/CLM-1001": claim() });
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText("The policy could not be loaded."),
  ).toBeDefined();
  expect(screen.getByText("The customer could not be loaded.")).toBeDefined();
});
