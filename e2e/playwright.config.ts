import { defineConfig, devices } from "@playwright/test";

import { readPort } from "../frontend/readPort.ts";

// Run through the Makefile, which exports the ports declared in the repository's .env.
const REPOSITORY_ROOT = "..";
// Answers 200 whether or not the database is up, so a database failure shows in the test, not as a start-up timeout.
const API_READY_PATH = "/openapi.json";

const apiUrl = `http://localhost:${String(readPort("API_PORT"))}`;
const webUrl = `http://localhost:${String(readPort("WEB_PORT"))}`;

export default defineConfig({
  testDir: "tests",
  use: { baseURL: webUrl },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    { command: "make api", cwd: REPOSITORY_ROOT, url: `${apiUrl}${API_READY_PATH}`, reuseExistingServer: false },
    { command: "make web", cwd: REPOSITORY_ROOT, url: webUrl, reuseExistingServer: false },
  ],
});
