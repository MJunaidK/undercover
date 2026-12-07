import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim, Step } from "./api";
import { ClaimPage } from "./ClaimPage";
import {
  claim,
  claimRoutes,
  decided,
  handlers,
  sequence,
  stubFetch,
} from "./fixtures";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const step = (id: number, tool: string, output = "{}"): Step => ({
  id,
  at: `2026-12-05T14:03:0${String(id)}+00:00`,
  tool,
  input: `{"call": ${String(id)}}`,
  output,
});

const settle = (ms: number) =>
  act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });

const awaiting = claim({
  status: "awaiting_signoff",
  decision: {
    outcome: "approve",
    payout: 1250,
    reason: "Covered in full.",
    policy_section: "Section 5",
    decided_at: "2026-12-05T14:03:11+00:00",
  },
});

const signedOff: Claim = {
  ...awaiting,
  status: "decided",
  payment: { amount: 1250, paid_at: "2026-12-05T15:00:00+00:00" },
  sign_off: {
    handler_id: "HND-02",
    handler_name: "Marcus Oyelaran",
    signed_off_at: "2026-12-05T15:00:00+00:00",
  },
};

it("shows each step as it arrives and stops polling once the claim is decided", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  const first = step(1, "get_claim");
  const second = step(2, "get_policy");
  const third = step(3, "decide_claim");
  const last = step(4, "pay_claim");
  const route = sequence([
    claim({ status: "waiting" }),
    claim({ status: "in_progress", steps: [first] }),
    claim({ status: "in_progress", steps: [first, second] }),
    { ...decided, steps: [first, second, third] },
    { ...decided, steps: [first, second, third, last] },
  ]);
  const fetchMock = stubFetch({
    ...claimRoutes(claim()),
    "/api/claims/CLM-1001": route,
  });
  const claimLoads = () =>
    fetchMock.mock.calls.filter(([path]) => path === "/api/claims/CLM-1001")
      .length;

  render(<ClaimPage claimId="CLM-1001" />);
  await settle(0);
  expect(screen.getByText("No steps recorded yet.")).toBeDefined();

  await settle(2000);
  expect(screen.getByText("Read the claim")).toBeDefined();
  expect(screen.getByText(/The agent is working on this claim/)).toBeDefined();
  expect(screen.queryByText("Read the policy")).toBeNull();

  await settle(2000);
  expect(screen.getByText("Read the policy")).toBeDefined();

  await settle(2000);
  expect(screen.getByText("Recorded a decision")).toBeDefined();
  expect(screen.queryByText("Paid the claim")).toBeNull();

  await settle(2000);
  expect(screen.getByText("Paid the claim")).toBeDefined();

  const loads = claimLoads();
  expect(loads).toBe(5);
  await settle(20000);
  expect(claimLoads()).toBe(loads);
});

it("does not poll a claim that was already decided", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  const fetchMock = stubFetch(claimRoutes(decided));
  render(<ClaimPage claimId="CLM-1001" />);
  await settle(0);
  expect(screen.getByText("Decision")).toBeDefined();
  await settle(20000);
  const loads = fetchMock.mock.calls.filter(
    ([path]) => path === "/api/claims/CLM-1001",
  );
  expect(loads).toHaveLength(1);
});

it("keeps polling a claim that is awaiting sign-off", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  const blocked = step(1, "pay_claim", "Error 409: needs a handler's sign-off");
  const route = sequence([awaiting, { ...awaiting, steps: [blocked] }]);
  stubFetch({ ...claimRoutes(awaiting), "/api/claims/CLM-1001": route });
  render(<ClaimPage claimId="CLM-1001" />);
  await settle(0);
  expect(screen.queryByText("Refused")).toBeNull();
  await settle(2000);
  expect(screen.getByText("Refused")).toBeDefined();
  expect(screen.getByText("Tried to pay the claim")).toBeDefined();
  expect(screen.queryByText("Paid the claim")).toBeNull();
});

it("lists steps with the time, what the agent did and the details", async () => {
  const steps = [step(1, "list_sections"), step(2, "something_else")];
  stubFetch(claimRoutes(claim({ status: "decided", steps })));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText("Looked at a document's contents"),
  ).toBeDefined();
  expect(
    screen.getByText("something_else", { selector: "strong" }),
  ).toBeDefined();
  expect(screen.getByText(/2:03:01 PM|\d{1,2}:03:01/)).toBeDefined();
  expect(screen.getAllByText("Details")).toHaveLength(2);
  expect(screen.getAllByText('{"call": 1}')).toHaveLength(1);
});

it("lets a handler sign off an over-limit claim", async () => {
  let current = awaiting;
  const fetchMock = stubFetch({
    ...claimRoutes(awaiting),
    "/api/claims/CLM-1001": () => current,
    "/api/claims/CLM-1001/sign-off": () => {
      current = signedOff;
      return signedOff;
    },
  });
  render(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByRole("heading", { name: "Sign-off" }),
  ).toBeDefined();
  expect(screen.getByText(/needs a handler's sign-off/).textContent).toContain(
    "$1,250.00",
  );
  expect(
    await screen.findByRole("option", { name: handlers[1]?.name }),
  ).toBeDefined();
  const button = screen.getByRole<HTMLButtonElement>("button", {
    name: "Sign off",
  });
  expect(button.disabled).toBe(true);

  fireEvent.change(screen.getByLabelText("Handler signing off"), {
    target: { value: "HND-02" },
  });
  expect(button.disabled).toBe(false);
  fireEvent.click(button);

  expect(
    await screen.findByText(/Signed off by Marcus Oyelaran on/),
  ).toBeDefined();
  expect(screen.getByText("Decided", { selector: ".chip" })).toBeDefined();
  expect(screen.getByText(/Paid/).textContent).toContain("$1,250.00");
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  const post = fetchMock.mock.calls.find(
    ([path]) => path === "/api/claims/CLM-1001/sign-off",
  );
  expect(post?.[1]?.method).toBe("POST");
  expect(post?.[1]?.body).toBe('{"handler_id":"HND-02"}');
});

it("says when a sign-off does not go through", async () => {
  stubFetch({
    ...claimRoutes(awaiting),
    "/api/claims/CLM-1001/sign-off": new Response("{}", { status: 409 }),
  });
  render(<ClaimPage claimId="CLM-1001" />);
  await screen.findByRole("option", { name: handlers[0]?.name });
  fireEvent.change(screen.getByLabelText("Handler signing off"), {
    target: { value: "HND-01" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign off" }));
  expect((await screen.findByRole("alert")).textContent).toContain(
    "did not go through",
  );
});

it.each(["waiting", "in_progress", "decided"] as const)(
  "has no sign-off button for a claim that is %s",
  async (status) => {
    stubFetch(claimRoutes(claim({ status })));
    render(<ClaimPage claimId="CLM-1001" />);
    await screen.findByText(/canceled by Meridian Air/);
    expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Sign-off" })).toBeNull();
  },
);

it("lists the sections the agent read, each once, and names them in the steps", async () => {
  const manual = "Claims manual, section 9: Repeat claims\n\nA third claim";
  const steps = [
    step(1, "get_claim"),
    step(2, "read_section", manual),
    step(3, "read_section", manual),
    step(4, "read_section", "Error 404: Unknown section 99 of claims_manual"),
    step(5, "search_documents", "[claims_manual 9] Repeat claims: ..."),
  ];
  stubFetch(claimRoutes(claim({ status: "decided", steps })));
  render(<ClaimPage claimId="CLM-1001" />);
  const heading = await screen.findByText("What the agent read");
  const panel = heading.closest("section");
  if (!panel) throw new Error("no panel");
  expect(within(panel).getAllByRole("listitem")).toHaveLength(1);
  expect(
    within(panel).getByText("Claims manual, section 9: Repeat claims"),
  ).toBeDefined();
  expect(
    screen.getAllByText("Read Claims manual, section 9: Repeat claims"),
  ).toHaveLength(2);
  expect(screen.getByText("Tried to read a section")).toBeDefined();
  expect(screen.getByText("Searched the documents")).toBeDefined();
});

it("says so when the agent worked a claim without reading a section", async () => {
  const steps = [step(1, "get_claim")];
  stubFetch(claimRoutes(claim({ status: "decided", steps })));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(/has not read a section/)).toBeDefined();
});

it("shows no reading panel for a claim the agent has not worked", async () => {
  stubFetch(claimRoutes(claim()));
  render(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("No steps recorded yet.")).toBeDefined();
  expect(screen.queryByText("What the agent read")).toBeNull();
});

it("says where a failed claim went", async () => {
  const failed = claim({
    status: "left_for_handler",
    failure: "RuntimeError: model unavailable",
    failed_attempts: 2,
  });
  stubFetch(claimRoutes(failed));
  render(<ClaimPage claimId="CLM-1001" />);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Failed twice, left for a handler.");
  expect(alert.textContent).toContain("RuntimeError: model unavailable");
  expect(screen.getAllByText("Left for a handler").length).toBeGreaterThan(0);
});
