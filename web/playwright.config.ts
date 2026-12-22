import { defineConfig } from "@playwright/test";
import { randomUUID } from "node:crypto";
import { tmpdir } from "node:os";
import path from "node:path";

const state =
  process.env.FIELDATLAS_BROWSER_STATE ||
  path.join(tmpdir(), "fieldatlas-test-" + randomUUID() + ".sqlite");
process.env.FIELDATLAS_BROWSER_STATE = state;
process.env.FIELDATLAS_BROWSER_MARKER = state + ".connected";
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
      command: "cd .. && PYTHONPATH=. .venv/bin/python tests/browser_server.py",
      env: {
        FIELDATLAS_STATE: state,
        TAVILY_API_KEY: "",
        OPENAI_API_KEY: "",
        FIELDATLAS_ALLOW_PAID_OPENAI: "0",
        FIELDATLAS_NO_KEYCHAIN: "1",
        FIELDATLAS_ENV_FILE: state + ".env",
        GEMINI_API_KEY: "",
      },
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
