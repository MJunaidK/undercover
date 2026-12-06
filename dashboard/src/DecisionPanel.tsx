import type { Claim } from "./api";
import { OutcomeChip } from "./Chips";
import { dateTime, money } from "./format";

function Payment({ claim }: Readonly<{ claim: Claim }>) {
  const { decision, payment, sign_off: signOff } = claim;
  if (payment) {
    return (
      <p>
        Paid <span className="mono">{money(payment.amount)}</span> on{" "}
        {dateTime(payment.paid_at)}.
      </p>
    );
  }
  if (claim.status === "awaiting_signoff" && decision) {
    return (
      <p className="caution">
        The payment of <span className="mono">{money(decision.payout)}</span>{" "}
        waits for a handler to sign off.
      </p>
    );
  }
  return signOff ? null : <p className="muted">Not paid yet.</p>;
}

export function DecisionPanel({ claim }: Readonly<{ claim: Claim }>) {
  const { decision, sign_off: signOff } = claim;
  if (!decision) {
    return (
      <section className="panel">
        <h2>Decision</h2>
        <p className="muted">
          {claim.status === "in_progress"
            ? "The agent is working on this claim."
            : "No decision yet."}
        </p>
      </section>
    );
  }
  return (
    <section className="panel">
      <h2>Decision</h2>
      <p className="outcome">
        <OutcomeChip outcome={decision.outcome} />
        {decision.outcome === "approve" && (
          <span className="mono amount payout">{money(decision.payout)}</span>
        )}
      </p>
      <blockquote className="reason">{decision.reason}</blockquote>
      <p>
        <span className="muted">Policy section</span> {decision.policy_section}
      </p>
      <p className="muted">Decided {dateTime(decision.decided_at)}</p>
      <Payment claim={claim} />
      {signOff && (
        <p>
          Signed off by {signOff.handler_name} on{" "}
          {dateTime(signOff.signed_off_at)}.
        </p>
      )}
    </section>
  );
}
