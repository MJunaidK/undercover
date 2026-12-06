import { rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

// The tests change claims, so they run their own backend on a fresh database
// and their own dashboard, apart from `npm run dev`. Workers load this file
// too and must leave the database alone.
const database = join(tmpdir(), "undercover-e2e.db");
if (process.env.TEST_WORKER_INDEX === undefined) {
  rmSync(database, { force: true });
}

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  workers: 1,
  use: { baseURL: "http://localhost:5174" },
  webServer: [
    {
      command: "uv run -m uvicorn backend.main:app --port 8001",
      url: "http://127.0.0.1:8001/api/health",
      env: { DATABASE_PATH: database },
    },
    {
      command: "npx vite dashboard --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: { BACKEND_URL: "http://127.0.0.1:8001" },
    },
  ],
});
