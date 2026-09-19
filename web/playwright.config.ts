import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  timeout: 45000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8766",
    browserName: "chromium",
    viewport: { width: 1440, height: 1050 },
    trace: "retain-on-failure",
  },
  webServer: {
    command:
      "uv run --no-sync poetry-rhythm serve --port 8766 --data-dir .poetry-rhythm/e2e",
    cwd: "..",
    url: "http://127.0.0.1:8766/api/v1/health",
    reuseExistingServer: false,
    timeout: 45000,
  },
});
