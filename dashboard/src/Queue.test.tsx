import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { queueRoutes, stubFetch, summaries } from "./fixtures";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("lists every claim with its customer, type, amount and status", async () => {
  stubFetch(queueRoutes(summaries()));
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
  stubFetch(queueRoutes(summaries()));
  render(<Queue />);
  await screen.findByText("CLM-1001");
  const filter = screen.getByRole("group", { name: "Filter by status" });
  const tile = (name: string) => within(filter).getByRole("button", { name });
  expect(tile("25 All claims")).toBeDefined();
  expect(tile("13 Waiting")).toBeDefined();
  expect(tile("4 In progress")).toBeDefined();
  expect(tile("4 Awaiting sign-off")).toBeDefined();
  expect(tile("4 Decided")).toBeDefined();
  expect(tile("0 Left for a handler")).toBeDefined();
});

it("filters the queue by status", async () => {
  stubFetch(queueRoutes(summaries()));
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
    failed_attempts: 1,
  };
  stubFetch(queueRoutes(claims));
  render(<Queue />);
  expect(
    await screen.findByText(/reached its limit of 40 steps/),
  ).toBeDefined();
  expect(screen.getAllByText("Failed")).toHaveLength(1);
  expect(screen.getByText(/once, back in the queue\./)).toBeDefined();
});

it("shows a claim left for a handler, with its message, and filters to it", async () => {
  const claims = summaries(3);
  claims[2] = {
    ...claims[2],
    status: "left_for_handler",
    failure: "RuntimeError: model unavailable",
    failed_attempts: 2,
  };
  stubFetch(queueRoutes(claims));
  render(<Queue />);
  expect(await screen.findByText(/twice, left for a handler\./)).toBeDefined();
  expect(screen.getByText(/RuntimeError: model unavailable/)).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "1 Left for a handler" }));
  expect(screen.getAllByRole("row")).toHaveLength(2);
  expect(screen.getByText("CLM-1003")).toBeDefined();
  expect(screen.queryByText("CLM-1001")).toBeNull();
});

it("tells the handler when the queue cannot be loaded", async () => {
  stubFetch({});
  render(<Queue />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "could not be loaded",
  );
});
