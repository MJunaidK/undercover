import type { Status, Step, TodoStatus } from "./api";

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

export const money = (amount: number) => dollars.format(amount);

export function label(text: string): string {
  const spaced = text.replaceAll("_", " ");
  return spaced.charAt(0).toUpperCase() + spaced.slice(1);
}

export const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "decided",
  "left_for_handler",
];

export const STATUS_LABELS: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  awaiting_signoff: "Awaiting sign-off",
  decided: "Decided",
  left_for_handler: "Left for a handler",
};

export const TODO_LABELS: Record<TodoStatus, string> = {
  todo: "To do",
  in_progress: "In progress",
  done: "Done",
  left_for_handler: "Left for a handler",
};

export const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });

export const dateTime = (iso: string) =>
  new Date(iso).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });

export const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
  });

const TIMES: Record<number, string> = { 1: "once", 2: "twice" };

/** Say how often a claim has failed and where it went, after the word Failed. */
export function failureFate(claim: {
  status: Status;
  failed_attempts: number;
}): string {
  const times =
    TIMES[claim.failed_attempts] ?? `${String(claim.failed_attempts)} times`;
  const fate =
    claim.status === "left_for_handler"
      ? "left for a handler"
      : "back in the queue";
  return `${times}, ${fate}.`;
}

/** The headings of the sections of the wording and the manual the agent read. */
export function sectionsRead(steps: Step[]): string[] {
  const headings = steps
    .filter((s) => s.tool === "read_section" && !s.output.startsWith("Error "))
    .map((s) => s.output.split("\n")[0] ?? "");
  return [...new Set(headings)];
}
