import type { Outcome, Status, TodoStatus } from "./api";
import { label, STATUS_LABELS, TODO_LABELS } from "./format";

export function StatusChip({ status }: Readonly<{ status: Status }>) {
  return <span className={`chip ${status}`}>{STATUS_LABELS[status]}</span>;
}

export function TodoChip({ status }: Readonly<{ status: TodoStatus }>) {
  return <span className={`chip ${status}`}>{TODO_LABELS[status]}</span>;
}

export function OutcomeChip({ outcome }: Readonly<{ outcome: Outcome }>) {
  return <span className={`chip ${outcome}`}>{label(outcome)}</span>;
}

export function FailureChip() {
  return <span className="chip failed">Failed</span>;
}
