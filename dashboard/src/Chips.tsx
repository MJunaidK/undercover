import type { Outcome, Status } from "./api";
import { label, STATUS_LABELS } from "./format";

export function StatusChip({ status }: Readonly<{ status: Status }>) {
  return <span className={`chip ${status}`}>{STATUS_LABELS[status]}</span>;
}

export function OutcomeChip({ outcome }: Readonly<{ outcome: Outcome }>) {
  return <span className={`chip ${outcome}`}>{label(outcome)}</span>;
}

export function FailureChip() {
  return <span className="chip failed">Failed</span>;
}
