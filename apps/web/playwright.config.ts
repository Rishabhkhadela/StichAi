import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 220000,
  expect: { timeout: 15000 },
  use: {
    actionTimeout: 9000,
    baseURL: "http://127.0.0.1:3000",
    viewport: { width: 1440, height: 900 },
    launchOptions: {
      executablePath: process.env.STITCHAI_CHROMIUM || undefined,
      args: ["--disable-gpu", "--no-sandbox"],
    },
  },
});
