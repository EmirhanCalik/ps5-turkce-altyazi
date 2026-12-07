import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { defineConfig } from "@playwright/test";

// The app runs against a throwaway settings folder so tests never touch the
// user's real keys, and without importing keys from .env.
const home = mkdtempSync(join(tmpdir(), "altyazi-e2e-"));
const PORT = 8766;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  reporter: [["list"]],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    channel: "chrome",
    viewport: { width: 1280, height: 840 },
    trace: "retain-on-failure",
  },
  webServer: {
    command: `uv run python -m altyazi.app --dev --no-import --port ${PORT}`,
    cwd: "..",
    url: `http://127.0.0.1:${PORT}/`,
    env: { ALTYAZI_HOME: home },
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
