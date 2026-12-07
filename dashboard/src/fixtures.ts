import { vi } from "vitest";
import type {
  Claim,
  ClaimSummary,
  Customer,
  Handler,
  Policy,
  Run,
  Status,
} from "./api";

const STATUS_CYCLE: Status[] = [
  "waiting",
  "waiting",
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "decided",
];

export function summaries(count = 25): ClaimSummary[] {
  return Array.from({ length: count }, (_, index) => ({
    claim_id: `CLM-${String(1001 + index)}`,
    customer_id: `CUS-${String(3001 + index)}`,
    customer_name: `Customer ${String(index + 1)}`,
    claim_type: index % 2 ? "trip_delay" : "baggage",
    summary: `Summary of claim ${String(index + 1)}`,
    amount_claimed: 420 + index,
    status: STATUS_CYCLE[index % STATUS_CYCLE.length] ?? "waiting",
    failure: null,
    failed_attempts: 0,
  }));
}

export function claim(changes: Partial<Claim> = {}): Claim {
  return {
    claim_id: "CLM-1001",
    customer_id: "CUS-3001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled by the airline",
    amount_claimed: 420,
    status: "waiting",
    failure: null,
    failed_attempts: 0,
    policy_id: "POL-2001",
    submitted_on: "2026-06-24",
    incident_date: "2026-06-18",
    incident_location: "Rome, Italy",
    story: "My flight home from Rome was canceled by Meridian Air.",
    items: [
      { description: "Airport hotel", category: "accommodation", amount: 245 },
      { description: "Taxis", category: "transport", amount: 175 },
    ],
    documents: [
      {
        name: "Hotel receipt",
        type: "receipt",
        content: "Hotel Aurelia. One night. Total paid: $245.00.",
      },
    ],
    decision: null,
    payment: null,
    sign_off: null,
    steps: [],
    ...changes,
  };
}

export const decided = claim({
  status: "decided",
  decision: {
    outcome: "approve",
    payout: 420,
    reason: "The delay was long enough and the receipts match.",
    policy_section: "Section 3, Trip Delay",
    decided_at: "2026-12-05T14:03:11+00:00",
  },
  payment: { amount: 420, paid_at: "2026-12-05T14:03:12+00:00" },
});

export const policy: Policy = {
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  plan: {
    plan: "premium",
    name: "UnderCover Premium",
    trip_cancellation_max: 5000,
    trip_delay_waiting_hours: 6,
    trip_delay_max: 800,
    baggage_delay_waiting_hours: 12,
    baggage_delay_max: 300,
    baggage_max: 1500,
    per_item_limit: 300,
    passport_max: 250,
    emergency_medical_max: 100000,
    deductible: 50,
  },
  add_ons: ["electronics_plus"],
  purchased_on: "2026-04-22",
  sold_through: "Meridian Air checkout",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
  status: "active",
};

export const customer: Customer = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      incident_date: "2024-08-09",
      claim_type: "baggage_delay",
      summary: "Checked bag arrived 30 hours late in Lisbon",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

export const handlers: Handler[] = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
  },
  { handler_id: "HND-02", name: "Marcus Oyelaran", role: "Claims Handler" },
  { handler_id: "HND-03", name: "Priya Raman", role: "Claims Handler" },
];

export function run(changes: Partial<Run> = {}): Run {
  return {
    run_id: 1,
    cap: 5,
    started_at: "2026-12-05T14:00:00+00:00",
    finished_at: null,
    todos: [],
    summary: null,
    ...changes,
  };
}

export const queueRoutes = (
  claims: ClaimSummary[],
  current: Run | null = null,
) => ({
  "/api/claims": claims,
  "/api/runs/current": current,
});

export type Routes = Record<string, unknown>;

/** Answers with each item in turn, then keeps answering with the last one. */
export function sequence<T>(items: T[]): () => T {
  let next = 0;
  return () => items[Math.min(next++, items.length - 1)];
}

/**
 * Replaces fetch with answers by path. An answer can be a function, called on
 * each request; text is sent as plain text, and a Response is sent as it is.
 */
export function stubFetch(routes: Routes) {
  const respond = (path: string, init?: RequestInit) => {
    const route = routes[path];
    if (route === undefined) return new Response("not found", { status: 404 });
    const answer =
      typeof route === "function"
        ? (route as (init?: RequestInit) => unknown)(init)
        : route;
    if (answer instanceof Response) return answer;
    return typeof answer === "string"
      ? new Response(answer)
      : new Response(JSON.stringify(answer));
  };
  const fetchMock = vi.fn((path: string, init?: RequestInit) =>
    Promise.resolve(respond(path, init)),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const claimRoutes = (c: Claim): Routes => ({
  [`/api/claims/${c.claim_id}`]: c,
  [`/api/policies/${c.policy_id}`]: policy,
  [`/api/customers/${c.customer_id}`]: customer,
  "/api/handlers": handlers,
});
