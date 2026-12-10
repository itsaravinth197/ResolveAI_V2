import { defineConfig } from "@playwright/test";
// Full-stack E2E: start the backend first (see README, "Testing"), with RESOLVEAI_DEMO_PASSWORD set.
export default defineConfig({ testDir: "./e2e", timeout: 60_000, use: { baseURL: process.env.E2E_BASE_URL || "http://127.0.0.1:8000" } });
