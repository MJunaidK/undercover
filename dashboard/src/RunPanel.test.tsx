import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Todo } from "./api";
import { Queue } from "./Queue";
import { queueRoutes, run, sequence, stubFetch, summaries } from "./fixtures";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const settle = (ms: number) =>
  act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });

const todos: Todo[] = [
  { task: "Work CLM-1001", status: "done" },
  { task: "Work CLM-1002", status: "in_progress" },
  { task: "Work CLM-1003", status: "todo" },
  { task: "Work CLM-1004", status: "left_for_handler" },
];

it("says there is no run yet", async () => {
  stubFetch(queueRoutes(summaries(2)));
  render(<Queue />);
  expect(await screen.findByText(/No run yet/)).toBeDefined();
});

it("shows the to-do list with a chip for each state and how far it has got", async () => {
  stubFetch(queueRoutes(summaries(2), run({ todos })));
  render(<Queue />);
  const list = await screen.findByRole("list", { name: "To-do list" });
  const items = within(list).getAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    "DoneWork CLM-1001",
    "In progressWork CLM-1002",
    "To doWork CLM-1003",
    "Left for a handlerWork CLM-1004",
  ]);
  expect(screen.getByRole("heading", { name: "Current run" })).toBeDefined();
  expect(screen.getByText("Running")).toBeDefined();
  expect(screen.getByText(/up to 5 claims/)).toBeDefined();
  expect(screen.getByText(/1 of 4 to-do items done/)).toBeDefined();
});

it("says the list is not written yet, before the agent writes it", async () => {
  stubFetch(queueRoutes(summaries(2), run()));
  render(<Queue />);
  expect(
    await screen.findByText(/has not written its to-do list/),
  ).toBeDefined();
});

it("shows the summary once the run is finished", async () => {
  const finished = run({
    todos,
    finished_at: "2026-12-05T14:10:00+00:00",
    summary: "Two claims decided.\nOne left for a handler.",
  });
  stubFetch(queueRoutes(summaries(2), finished));
  render(<Queue />);
  expect(
    await screen.findByRole("heading", { name: "Last run" }),
  ).toBeDefined();
  expect(screen.getByText("Finished")).toBeDefined();
  expect(screen.getByText(/Two claims decided\./)).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Summary for the handlers" }),
  ).toBeDefined();
});

it("keeps refreshing, so a changed list shows without a reload", async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  const working: Todo[] = [{ task: "Work CLM-1001", status: "in_progress" }];
  const finished: Todo[] = [{ task: "Work CLM-1001", status: "done" }];
  stubFetch({
    "/api/claims": summaries(2),
    "/api/runs/current": sequence([
      run({ todos: working }),
      run({ todos: finished }),
      run({
        todos: finished,
        finished_at: "2026-12-05T14:10:00+00:00",
        summary: "One claim decided.",
      }),
    ]),
  });
  render(<Queue />);
  await settle(0);
  expect(screen.getByText("In progress", { selector: ".chip" })).toBeDefined();
  expect(screen.getByText("Running")).toBeDefined();
  await settle(2000);
  expect(screen.getByText("Done", { selector: ".chip" })).toBeDefined();
  expect(screen.queryByText("In progress", { selector: ".chip" })).toBeNull();
  await settle(2000);
  expect(screen.getByText("Finished")).toBeDefined();
  expect(screen.getByText("One claim decided.")).toBeDefined();
});

it("tells the handler when the run cannot be loaded", async () => {
  stubFetch({ "/api/claims": summaries(2) });
  render(<Queue />);
  expect(await screen.findByText("CLM-1001")).toBeDefined();
  expect((await screen.findByRole("alert")).textContent).toContain(
    "The run could not be loaded",
  );
});
