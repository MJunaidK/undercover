import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { claim, claimRoutes, stubFetch, summaries } from "./fixtures";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

it("opens on the queue", async () => {
  stubFetch({ "/api/claims": summaries(3) });
  render(<App />);
  expect(await screen.findByText("Claims queue")).toBeDefined();
  expect(screen.getByRole("link", { name: "UnderCover" })).toBeDefined();
});

it("opens a claim from its link and returns to the queue", async () => {
  stubFetch({ "/api/claims": summaries(3), ...claimRoutes(claim()) });
  render(<App />);
  await screen.findByText("Claims queue");
  act(() => {
    window.location.hash = "#/claims/CLM-1001";
  });
  expect(await screen.findByText(/canceled by Meridian Air/)).toBeDefined();
  act(() => {
    window.location.hash = "#/";
  });
  expect(await screen.findByText("Claims queue")).toBeDefined();
});
