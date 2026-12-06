import { fetchCustomer, fetchPolicy, type Claim } from "./api";
import { day, label, money } from "./format";
import { useLoad } from "./useLoad";

export function PolicyPanel({ claim }: Readonly<{ claim: Claim }>) {
  const { data: policy, error } = useLoad(fetchPolicy, claim.policy_id);
  return (
    <section className="panel">
      <h2>Policy</h2>
      {error && <p role="alert">The policy could not be loaded.</p>}
      {policy && (
        <dl>
          <dt>Policy</dt>
          <dd className="mono">{policy.policy_id}</dd>
          <dt>Plan</dt>
          <dd>{policy.plan.name}</dd>
          <dt>Add-ons</dt>
          <dd>
            {policy.add_ons.length
              ? policy.add_ons.map(label).join(", ")
              : "None"}
          </dd>
          <dt>Trip</dt>
          <dd>
            {policy.trip.destination}, {day(policy.trip.departs_on)} to{" "}
            {day(policy.trip.returns_on)}
          </dd>
          <dt>Trip cost</dt>
          <dd className="mono">{money(policy.trip.trip_cost)}</dd>
          <dt>Travelers</dt>
          <dd>{policy.travelers.join(", ")}</dd>
          <dt>Bought</dt>
          <dd>{day(policy.purchased_on)}</dd>
          <dt>Trip delay</dt>
          <dd>
            <span className="mono">{money(policy.plan.trip_delay_max)}</span>{" "}
            after {policy.plan.trip_delay_waiting_hours} hours
          </dd>
          <dt>Baggage delay</dt>
          <dd>
            <span className="mono">{money(policy.plan.baggage_delay_max)}</span>{" "}
            after {policy.plan.baggage_delay_waiting_hours} hours
          </dd>
          <dt>Baggage</dt>
          <dd>
            <span className="mono">{money(policy.plan.baggage_max)}</span>, up
            to <span className="mono">{money(policy.plan.per_item_limit)}</span>{" "}
            an item
          </dd>
          <dt>Trip cancellation</dt>
          <dd className="mono">{money(policy.plan.trip_cancellation_max)}</dd>
          <dt>Passport</dt>
          <dd className="mono">{money(policy.plan.passport_max)}</dd>
          <dt>Emergency medical</dt>
          <dd className="mono">{money(policy.plan.emergency_medical_max)}</dd>
          <dt>Deductible</dt>
          <dd className="mono">{money(policy.plan.deductible)}</dd>
        </dl>
      )}
    </section>
  );
}

export function CustomerPanel({ claim }: Readonly<{ claim: Claim }>) {
  const { data: customer, error } = useLoad(fetchCustomer, claim.customer_id);
  return (
    <section className="panel">
      <h2>Customer</h2>
      {error && <p role="alert">The customer could not be loaded.</p>}
      {customer && (
        <>
          <p>
            {customer.name}{" "}
            <span className="muted">
              <span className="mono">{customer.customer_id}</span>, customer
              since {day(customer.customer_since)}
            </span>
          </p>
          {customer.previous_claims.length === 0 ? (
            <p className="muted">No earlier claims.</p>
          ) : (
            <ul className="history">
              {customer.previous_claims.map((previous) => (
                <li key={previous.claim_id}>
                  <span className="mono">{previous.claim_id}</span>,{" "}
                  {day(previous.filed_on)}: {previous.summary}.{" "}
                  {label(previous.outcome)},{" "}
                  <span className="mono">{money(previous.amount_paid)}</span>.
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  );
}
