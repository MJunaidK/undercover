import { expect, it } from "vitest";
import { clock, dateTime, day, label, money } from "./format";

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
