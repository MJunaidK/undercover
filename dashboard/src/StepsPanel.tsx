import type { Claim, Step } from "./api";
import { clock, sectionsRead } from "./format";

/** What the agent did when the call worked, and when it was refused. */
const ACTIONS: Record<string, [string, string] | undefined> = {
  get_claim: ["Read the claim", "Tried to read the claim"],
  get_policy: ["Read the policy", "Tried to read the policy"],
  get_customer: [
    "Read the customer's history",
    "Tried to read the customer's history",
  ],
  list_sections: [
    "Looked at a document's contents",
    "Tried to look at a document's contents",
  ],
  search_documents: ["Searched the documents", "Tried to search the documents"],
  read_section: ["Read a section", "Tried to read a section"],
  decide_claim: ["Recorded a decision", "Tried to record a decision"],
  pay_claim: ["Paid the claim", "Tried to pay the claim"],
};

function describe(step: Step, refused: boolean): string {
  const labels = ACTIONS[step.tool];
  if (!labels) return step.tool;
  if (step.tool === "read_section" && !refused) {
    return `Read ${step.output.split("\n")[0]}`;
  }
  return labels[refused ? 1 : 0];
}

function StepItem({ step }: Readonly<{ step: Step }>) {
  const refused = step.output.startsWith("Error ");
  return (
    <li>
      <span className="mono clock">{clock(step.at)}</span>
      <div>
        <strong>{describe(step, refused)}</strong>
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

export function ReadPanel({ claim }: Readonly<{ claim: Claim }>) {
  const sections = sectionsRead(claim.steps);
  if (claim.steps.length === 0) return null;
  return (
    <section className="panel">
      <h2>What the agent read</h2>
      {sections.length === 0 ? (
        <p className="muted">
          It has not read a section of the wording or the manual.
        </p>
      ) : (
        <ul className="history">
          {sections.map((heading) => (
            <li key={heading}>{heading}</li>
          ))}
        </ul>
      )}
    </section>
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
