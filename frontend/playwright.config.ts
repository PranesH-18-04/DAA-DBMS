import fs from "node:fs";
import { defineConfig, devices } from "@playwright/test";

const systemChromePath = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const useSystemChrome = !process.env.PLAYWRIGHT_CHROMIUM_ONLY && fs.existsSync(systemChromePath);

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  expect: {
    timeout: 12_000,
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://127.0.0.1:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        ...(useSystemChrome ? { channel: "chrome" } : {}),
      },
    },
  ],
});
