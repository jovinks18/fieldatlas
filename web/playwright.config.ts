import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { tmpdir } from "node:os";
import path from "node:path";

const state = path.join(
  tmpdir(),
  "fieldatlas-test-" + randomUUID() + ".sqlite",
);
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 90000,
  expect: { timeout: 20000 },
  use: {
    baseURL: "http://127.0.0.1:3011",
    viewport: { width: 1440, height: 900 },
    channel: process.env.PW_CHANNEL || "chrome",
    launchOptions: { args: ["--enable-unsafe-swiftshader"] },
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command:
        "cd .. && .venv/bin/python -m uvicorn fieldatlas.workspace.api:app --host 127.0.0.1 --port 8011",
      env: { FIELDATLAS_STATE: state },
      url: "http://127.0.0.1:8011/api/v1/health",
      reuseExistingServer: false,
    },
    {
      command: "npm run dev -- -p 3011",
      env: {
        NEXT_TELEMETRY_DISABLED: "1",
        API_ORIGIN: "http://127.0.0.1:8011",
      },
      url: "http://127.0.0.1:3011",
      reuseExistingServer: false,
    },
  ],
});
