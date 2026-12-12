import { expect, type APIRequestContext } from "@playwright/test";

/** Does what the agent's runner does, through the backend's API. */
export class StubAgent {
  constructor(
    private readonly request: APIRequestContext,
    private readonly claimId: string,
  ) {}

  private async post(path: string, data: object) {
    return this.request.post(`/api/claims/${this.claimId}/${path}`, { data });
  }

  async start() {
    const response = await this.post("start", {});
    expect(response.ok()).toBe(true);
  }

  async step(tool: string, input: string, output: string) {
    const response = await this.post("steps", { tool, input, output });
    expect(response.ok()).toBe(true);
  }

  async decide(
    outcome: string,
    payout: number,
    reason: string,
    section: string,
  ) {
    const response = await this.post("decision", {
      outcome,
      payout,
      reason,
      policy_section: section,
    });
    expect(response.ok()).toBe(true);
  }

  async pay(amount: number) {
    return this.post("payment", { amount });
  }

  async fail(message: string) {
    const response = await this.post("failure", { message });
    expect(response.ok()).toBe(true);
  }
}

/** Does what the queue agent's runner does with a run, through the API. */
export class StubRun {
  private path = "";

  constructor(private readonly request: APIRequestContext) {}

  async start(cap: number) {
    const response = await this.request.post("/api/runs", { data: { cap } });
    expect(response.ok()).toBe(true);
    const run = (await response.json()) as { run_id: number };
    this.path = `/api/runs/${String(run.run_id)}`;
  }

  async todos(items: [task: string, status: string][]) {
    const todos = items.map(([task, status]) => ({ task, status }));
    const response = await this.request.put(`${this.path}/todos`, {
      data: { todos },
    });
    expect(response.ok()).toBe(true);
  }

  async finish(summary: string) {
    const response = await this.request.post(`${this.path}/finish`, {
      data: { summary },
    });
    expect(response.ok()).toBe(true);
  }
}
