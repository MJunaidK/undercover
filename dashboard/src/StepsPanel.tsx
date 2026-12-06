import type { Claim, Step } from "./api";
import { clock } from "./format";

/** What the agent did when the call worked, and when it was refused. */
const ACTIONS: Record<string, [string, string] | undefined> = {
  get_claim: ["Read the claim", "Tried to read the claim"],
  get_policy: ["Read the policy", "Tried to read the policy"],
  get_customer: [
    "Read the customer's history",
    "Tried to read the customer's history",
  ],
  get_policy_wording: [
    "Read the policy wording",
    "Tried to read the policy wording",
  ],
  decide_claim: ["Recorded a decision", "Tried to record a decision"],
  pay_claim: ["Paid the claim", "Tried to pay the claim"],
};

function describe(tool: string, refused: boolean): string {
  const labels = ACTIONS[tool];
  if (!labels) return tool;
  return labels[refused ? 1 : 0];
}

function StepItem({ step }: Readonly<{ step: Step }>) {
  const refused = step.output.startsWith("Error ");
  return (
    <li>
      <span className="mono clock">{clock(step.at)}</span>
      <div>
        <strong>{describe(step.tool, refused)}</strong>
        {refused && (
          <>
            {" "}
            <span className="chip failed">Refused</span>
          </>
        )}
        <details>
          <summary>Details</summary>
          <p className="muted">
            <span className="mono">{step.tool}</span> was called with
          </p>
          <pre>{step.input}</pre>
          <p className="muted">and returned</p>
          <pre>{step.output}</pre>
        </details>
      </div>
    </li>
  );
}

export function StepsPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>What the agent did</h2>
      {claim.status === "in_progress" && (
        <p className="muted">
          The agent is working on this claim. New steps appear here as it goes.
        </p>
      )}
      {claim.steps.length === 0 ? (
        <p className="muted">No steps recorded yet.</p>
      ) : (
        <ol className="steps">
          {claim.steps.map((step) => (
            <StepItem key={step.id} step={step} />
          ))}
        </ol>
      )}
    </section>
  );
}
