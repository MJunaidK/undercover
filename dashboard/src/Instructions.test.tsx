import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { Instructions } from "./Instructions";
import { Markdown } from "./Markdown";
import { queueRoutes, stubFetch, summaries } from "./fixtures";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

const QUEUE = `# UnderCover Agent: running the queue

You run the queue.
`;

const CLAIM = `# UnderCover Agent: working a claim

You are the agent.

## How to work a claim

1. Call \`get_claim\` for the story.
2. Call \`get_policy\` for the plan.

- **Approve** when covered.
- **Decline** when excluded.
`;

const ROUTES = {
  "/api/instructions/queue": QUEUE,
  "/api/instructions/claim": CLAIM,
};

it("shows both sets of instructions, read only", async () => {
  stubFetch(ROUTES);
  render(<Instructions />);
  expect(
    await screen.findByRole("heading", { name: "How to work a claim" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", {
      name: "UnderCover Agent: running the queue",
    }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "UnderCover Agent: working a claim" }),
  ).toBeDefined();
  expect(screen.getByText("You run the queue.")).toBeDefined();
  expect(screen.getByText("You are the agent.")).toBeDefined();
  expect(screen.getAllByRole("listitem")).toHaveLength(4);
  expect(screen.getByText("get_claim").tagName).toBe("CODE");
  expect(screen.getByText("Approve").tagName).toBe("STRONG");
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.getByText(/read only/)).toBeDefined();
});

it("says when the instructions cannot be loaded", async () => {
  stubFetch({});
  render(<Instructions />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "could not be loaded",
  );
});

it("is reached from the navigation", async () => {
  stubFetch({ ...queueRoutes(summaries(2)), ...ROUTES });
  render(<App />);
  await screen.findByText("Claims queue");
  expect(
    screen.getByRole("link", { name: "Claims" }).getAttribute("aria-current"),
  ).toBe("page");
  act(() => {
    window.location.hash = "#/instructions";
  });
  expect(await screen.findByText("Agent instructions")).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");
  expect(
    screen.getByRole("link", { name: "Claims" }).getAttribute("aria-current"),
  ).toBeNull();
});

it("renders headings, paragraphs and lists", () => {
  render(
    <Markdown text={"# One\n\nText with **bold**.\n\n- a\n- b\n\n1. c"} />,
  );
  expect(screen.getByRole("heading", { level: 1, name: "One" })).toBeDefined();
  expect(screen.getByText("bold").tagName).toBe("STRONG");
  expect(screen.getAllByRole("list")).toHaveLength(2);
  expect(screen.getAllByRole("listitem")).toHaveLength(3);
});
