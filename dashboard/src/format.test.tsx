import { expect, it } from "vitest";
import type { Step } from "./api";
import {
  clock,
  dateTime,
  day,
  failureFate,
  label,
  money,
  sectionsRead,
} from "./format";

it("writes money in US dollars", () => {
  expect(money(1250)).toBe("$1,250.00");
  expect(money(0)).toBe("$0.00");
  expect(money(419.5)).toBe("$419.50");
});

it("turns identifiers into labels", () => {
  expect(label("trip_delay")).toBe("Trip delay");
  expect(label("approve")).toBe("Approve");
});

it("writes dates and times in US style", () => {
  expect(day("2026-06-18")).toBe("Jun 18, 2026");
  expect(dateTime("2026-12-05T14:03:11+00:00")).toMatch(/Dec 5/);
  expect(clock("2026-12-05T14:03:11+00:00")).toMatch(/:03:11/);
});

it("says how often a claim failed and where it went", () => {
  const note = (
    status: "waiting" | "left_for_handler",
    failed_attempts: number,
  ) => failureFate({ status, failed_attempts });
  expect(note("waiting", 1)).toBe("once, back in the queue.");
  expect(note("left_for_handler", 2)).toBe("twice, left for a handler.");
  expect(note("waiting", 3)).toBe("3 times, back in the queue.");
});

it("lists each section the agent read once, and skips refused reads", () => {
  const step = (id: number, tool: string, output: string): Step => ({
    id,
    at: "2026-12-05T14:03:11+00:00",
    tool,
    input: "{}",
    output,
  });
  const manual = "Claims manual, section 9: Repeat claims\n\nText";
  const wording = "Policy wording, section 10: How we pay\n\nText";
  const steps = [
    step(1, "get_claim", "{}"),
    step(2, "read_section", manual),
    step(3, "read_section", "Error 404: Unknown section 99 of claims_manual"),
    step(4, "read_section", manual),
    step(5, "read_section", wording),
  ];
  expect(sectionsRead(steps)).toEqual([
    "Claims manual, section 9: Repeat claims",
    "Policy wording, section 10: How we pay",
  ]);
});
