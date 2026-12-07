import { useState } from "react";
import { fetchClaims, type ClaimSummary, type Status } from "./api";
import { FailureChip, StatusChip } from "./Chips";
import { failureFate, label, money, STATUS_LABELS, STATUSES } from "./format";
import { RunPanel } from "./RunPanel";
import { useLoad } from "./useLoad";

type Filter = Status | "all";

const keepPolling = () => true;

function ClaimRow({ claim }: Readonly<{ claim: ClaimSummary }>) {
  return (
    <tr>
      <td className="mono">
        <a href={`#/claims/${claim.claim_id}`}>{claim.claim_id}</a>
      </td>
      <td>{claim.customer_name}</td>
      <td>
        {label(claim.claim_type)}
        <div className="muted">{claim.summary}</div>
        {claim.failure && (
          <div className="failure-line">
            <FailureChip /> {failureFate(claim)} {claim.failure}
          </div>
        )}
      </td>
      <td className="mono amount">{money(claim.amount_claimed)}</td>
      <td>
        <StatusChip status={claim.status} />
      </td>
    </tr>
  );
}

export function Queue() {
  const { data: claims, error } = useLoad(fetchClaims, null, keepPolling);
  const [filter, setFilter] = useState<Filter>("all");

  if (!claims) {
    return error ? (
      <p role="alert" className="notice">
        The queue could not be loaded. {error}
      </p>
    ) : (
      <p className="muted">Loading the queue</p>
    );
  }

  const count = (status: Status) =>
    claims.filter((claim) => claim.status === status).length;
  const shown =
    filter === "all" ? claims : claims.filter((c) => c.status === filter);

  return (
    <>
      <h1>Claims queue</h1>
      <RunPanel />
      <div className="tiles" role="group" aria-label="Filter by status">
        <button
          type="button"
          className={`tile all${filter === "all" ? " selected" : ""}`}
          aria-pressed={filter === "all"}
          onClick={() => {
            setFilter("all");
          }}
        >
          <span className="count mono">{claims.length}</span>{" "}
          <span>All claims</span>
        </button>
        {STATUSES.map((status) => (
          <button
            key={status}
            type="button"
            className={`tile ${status}${filter === status ? " selected" : ""}`}
            aria-pressed={filter === status}
            onClick={() => {
              setFilter(status);
            }}
          >
            <span className="count mono">{count(status)}</span>{" "}
            <span>{STATUS_LABELS[status]}</span>
          </button>
        ))}
      </div>
      <section className="panel">
        <table className="queue">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th className="amount">Claimed</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((claim) => (
              <ClaimRow key={claim.claim_id} claim={claim} />
            ))}
          </tbody>
        </table>
        {shown.length === 0 && (
          <p className="muted">No claims with this status.</p>
        )}
      </section>
    </>
  );
}
