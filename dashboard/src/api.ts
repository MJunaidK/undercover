export type Status =
  | "waiting"
  | "in_progress"
  | "awaiting_signoff"
  | "decided"
  | "left_for_handler";
export type TodoStatus = "todo" | "in_progress" | "done" | "left_for_handler";
export type Outcome = "approve" | "decline" | "refer";

export interface ClaimSummary {
  claim_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  amount_claimed: number;
  status: Status;
  failure: string | null;
  failed_attempts: number;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Decision {
  outcome: Outcome;
  payout: number;
  reason: string;
  policy_section: string;
  decided_at: string;
}

export interface Payment {
  amount: number;
  paid_at: string;
}

export interface SignOff {
  handler_id: string;
  handler_name: string;
  signed_off_at: string;
}

export interface Step {
  id: number;
  at: string;
  tool: string;
  input: string;
  output: string;
}

export interface Claim extends ClaimSummary {
  policy_id: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  story: string;
  items: Item[];
  documents: ClaimDocument[];
  decision: Decision | null;
  payment: Payment | null;
  sign_off: SignOff | null;
  steps: Step[];
}

export interface Todo {
  task: string;
  status: TodoStatus;
}

export interface Run {
  run_id: number;
  cap: number;
  started_at: string;
  finished_at: string | null;
  todos: Todo[];
  summary: string | null;
}

export interface CurrentRun {
  run: Run | null;
}

export interface Plan {
  plan: string;
  name: string;
  trip_cancellation_max: number;
  trip_delay_waiting_hours: number;
  trip_delay_max: number;
  baggage_delay_waiting_hours: number;
  baggage_delay_max: number;
  baggage_max: number;
  per_item_limit: number;
  passport_max: number;
  emergency_medical_max: number;
  deductible: number;
}

export interface Policy {
  policy_id: string;
  customer_id: string;
  plan: Plan;
  add_ons: string[];
  purchased_on: string;
  sold_through: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  status: string;
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  incident_date: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Customer {
  customer_id: string;
  name: string;
  customer_since: string;
  previous_claims: PreviousClaim[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
}

async function request(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(path, init);
  if (!response.ok) {
    throw new Error(`${path} returned ${String(response.status)}`);
  }
  return response;
}

async function getJson<T>(path: string): Promise<T> {
  const data: unknown = await (await request(path)).json();
  return data as T;
}

export const fetchClaims = () => getJson<ClaimSummary[]>("/api/claims");
export const fetchClaim = (claimId: string) =>
  getJson<Claim>(`/api/claims/${claimId}`);
export const fetchPolicy = (policyId: string) =>
  getJson<Policy>(`/api/policies/${policyId}`);
export const fetchCustomer = (customerId: string) =>
  getJson<Customer>(`/api/customers/${customerId}`);
export const fetchHandlers = () => getJson<Handler[]>("/api/handlers");

export const fetchCurrentRun = async (): Promise<CurrentRun> => ({
  run: await getJson<Run | null>("/api/runs/current"),
});

export interface Instructions {
  queue: string;
  claim: string;
}

export async function fetchInstructions(): Promise<Instructions> {
  const [queue, claim] = await Promise.all(
    ["queue", "claim"].map(async (name) =>
      (await request(`/api/instructions/${name}`)).text(),
    ),
  );
  return { queue, claim };
}

export async function signOff(
  claimId: string,
  handlerId: string,
): Promise<Claim> {
  const response = await request(`/api/claims/${claimId}/sign-off`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handler_id: handlerId }),
  });
  const claim: unknown = await response.json();
  return claim as Claim;
}
