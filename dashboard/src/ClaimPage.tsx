import { fetchClaim, type Claim } from "./api";
import { FailureChip, StatusChip } from "./Chips";
import { DecisionPanel } from "./DecisionPanel";
import { day, failureFate, label, money } from "./format";
import { CustomerPanel, PolicyPanel } from "./Panels";
import { SignOffPanel } from "./SignOffPanel";
import { ReadPanel, StepsPanel } from "./StepsPanel";
import { useLoad } from "./useLoad";

const isLive = (claim: Claim) => claim.status !== "decided";

function Story({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>The claim</h2>
      <p className="muted">
        {label(claim.claim_type)}, {claim.incident_location}, on{" "}
        {day(claim.incident_date)}. Submitted {day(claim.submitted_on)}.
      </p>
      <p>{claim.story}</p>
      <table className="items">
        <thead>
          <tr>
            <th>Item</th>
            <th>Category</th>
            <th className="amount">Amount</th>
          </tr>
        </thead>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{label(item.category)}</td>
              <td className="mono amount">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td colSpan={2}>Total claimed</td>
            <td className="mono amount">{money(claim.amount_claimed)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  );
}

function Documents({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel">
      <h2>Documents</h2>
      {claim.documents.map((document) => (
        <article key={document.name} className="document">
          <h3>
            {document.name}{" "}
            <span className="muted">{label(document.type)}</span>
          </h3>
          <p>{document.content}</p>
        </article>
      ))}
    </section>
  );
}

function ClaimDetail({
  claim,
  reload,
}: Readonly<{ claim: Claim; reload: () => void }>) {
  return (
    <>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      <h1>
        <span className="mono">{claim.claim_id}</span> {claim.customer_name}{" "}
        <StatusChip status={claim.status} />
      </h1>
      <p className="muted">{claim.summary}</p>
      {claim.failure && (
        <p className="failure" role="alert">
          <FailureChip /> {failureFate(claim)} The last run failed:{" "}
          {claim.failure}
        </p>
      )}
      <div className="columns">
        <div className="column">
          <Story claim={claim} />
          <Documents claim={claim} />
        </div>
        <div className="column">
          <DecisionPanel claim={claim} />
          {claim.status === "awaiting_signoff" && claim.decision && (
            <SignOffPanel
              claimId={claim.claim_id}
              amount={claim.decision.payout}
              onSigned={reload}
            />
          )}
          <ReadPanel claim={claim} />
          <StepsPanel claim={claim} />
          <PolicyPanel claim={claim} />
          <CustomerPanel claim={claim} />
        </div>
      </div>
    </>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const { data: claim, error, reload } = useLoad(fetchClaim, claimId, isLive);
  if (!claim) {
    return error ? (
      <p role="alert" className="notice">
        Claim {claimId} could not be loaded. {error}
      </p>
    ) : (
      <p className="muted">Loading the claim</p>
    );
  }
  return <ClaimDetail claim={claim} reload={reload} />;
}
