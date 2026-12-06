import type { Claim } from "./api";
import { clock } from "./format";

const ACTIONS: Record<string, string | undefined> = {
  get_claim: "Read the claim",
  get_policy: "Read the policy",
  get_customer: "Read the customer's history",
  get_policy_wording: "Read the policy wording",
  decide_claim: "Recorded a decision",
  pay_claim: "Paid the claim",
};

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
            <li key={step.id}>
              <span className="mono clock">{clock(step.at)}</span>
              <div>
                <strong>{ACTIONS[step.tool] ?? step.tool}</strong>
                {step.output.startsWith("Error ") && (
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
          ))}
        </ol>
      )}
    </section>
  );
}
