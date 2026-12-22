import { defineConfig, devices } from "@playwright/test";

const python = process.env.CI ? "uv run python" : ".venv/bin/python";
const operatorKey = process.env.ADMIN_API_KEY ?? "local-operator-key";
const database = process.env.E2E_DATABASE_URL ?? "sqlite:////tmp/protein-envelopes-e2e.db";
const reset = process.env.E2E_DATABASE_URL ? "true" : "rm -f /tmp/protein-envelopes-e2e.db";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: "http://localhost:3100",
    trace: "retain-on-failure",
    channel: process.env.PLAYWRIGHT_CHANNEL,
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
  webServer: [
    {
      command: `${reset} && ${python} -m alembic upgrade head && ${python} -m app.seed && ${python} -m uvicorn app.main:app --port 8100`,
      cwd: "../api",
      url: "http://localhost:8100/api/v1/health",
      env: {
        ENVIRONMENT: "test",
        DATABASE_URL: database,
        ADMIN_API_KEY: operatorKey,
        RATE_LIMIT_PER_MINUTE: "1000",
      },
    },
    {
      command: "npm run build && npm run start -- --port 3100",
      url: "http://localhost:3100",
      timeout: 180_000,
      env: { API_URL: "http://localhost:8100", ALLOW_INSECURE_COOKIES: "true" },
    },
  ],
});
