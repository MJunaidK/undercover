import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { stubFetch, summaries } from "./fixtures";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lists every claim with its customer, type, amount and status", async () => {
  stubFetch({ "/api/claims": summaries() });
  render(<Queue />);
  expect(await screen.findByText("CLM-1001")).toBeDefined();
  expect(screen.getAllByRole("row")).toHaveLength(26);
  const row = screen.getByText("CLM-1001").closest("tr");
  if (!row) throw new Error("no row");
  expect(within(row).getByText("Customer 1")).toBeDefined();
  expect(within(row).getByText("Baggage")).toBeDefined();
  expect(within(row).getByText("$420.00")).toBeDefined();
  expect(within(row).getByText("Waiting")).toBeDefined();
});

it("counts the claims in each status", async () => {
  stubFetch({ "/api/claims": summaries() });
  render(<Queue />);
  await screen.findByText("CLM-1001");
  const filter = screen.getByRole("group", { name: "Filter by status" });
  const tile = (name: string) => within(filter).getByRole("button", { name });
  expect(tile("25 All claims")).toBeDefined();
  expect(tile("13 Waiting")).toBeDefined();
  expect(tile("4 In progress")).toBeDefined();
  expect(tile("4 Awaiting sign-off")).toBeDefined();
  expect(tile("4 Decided")).toBeDefined();
});

it("filters the queue by status", async () => {
  stubFetch({ "/api/claims": summaries() });
  render(<Queue />);
  await screen.findByText("CLM-1001");
  fireEvent.click(screen.getByRole("button", { name: "4 Awaiting sign-off" }));
  expect(screen.getAllByRole("row")).toHaveLength(5);
  expect(screen.queryByText("CLM-1001")).toBeNull();
  expect(screen.getByText("CLM-1005")).toBeDefined();
  expect(
    screen
      .getByRole("button", { name: "4 Awaiting sign-off" })
      .getAttribute("aria-pressed"),
  ).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "25 All claims" }));
  expect(screen.getAllByRole("row")).toHaveLength(26);
});

it("shows a failed run on the claim, with the message", async () => {
  const claims = summaries(3);
  claims[1] = {
    ...claims[1],
    failure: "The agent reached its limit of 40 steps",
  };
  stubFetch({ "/api/claims": claims });
  render(<Queue />);
  expect(
    await screen.findByText(/reached its limit of 40 steps/),
  ).toBeDefined();
  expect(screen.getAllByText("Failed")).toHaveLength(1);
});

it("tells the handler when the queue cannot be loaded", async () => {
  stubFetch({});
  render(<Queue />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "could not be loaded",
  );
});
