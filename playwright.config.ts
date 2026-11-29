import { defineConfig } from "@playwright/test";

// The end-to-end tests run their own backend and dashboard on their own
// database, so they never touch the claims decided in development.
const backend = "http://127.0.0.1:8001";

export default defineConfig({
  testDir: "e2e",
  outputDir: "e2e/test-results",
  reporter: "list",
  use: { baseURL: "http://localhost:5199" },
  webServer: [
    {
      command:
        "uv run -m backend.seed && uv run -m uvicorn backend.main:app --port 8001",
      url: `${backend}/api/v1/health`,
      env: { UNDERCOVER_DB: "e2e/undercover-e2e.db" },
      reuseExistingServer: false,
    },
    {
      command: "npx vite dashboard --port 5199 --strictPort",
      url: "http://localhost:5199",
      env: { BACKEND_URL: backend },
      reuseExistingServer: false,
    },
  ],
});
