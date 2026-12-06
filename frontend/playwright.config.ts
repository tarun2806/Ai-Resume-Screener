import { defineConfig } from '@playwright/test';

// E2E runs against DEDICATED servers on isolated ports with a throwaway
// database — test jobs/users must never pollute the dev database
// (backend/ai_screenx.db) that powers local browsing.
//   API:  http://127.0.0.1:8001  (sqlite:///tmp/aiscreenx-e2e.db, recreated each run)
//   Web:  http://127.0.0.1:5174  (Vite dev server pointed at the e2e API)
const E2E_API_PORT = 8001;
const E2E_WEB_PORT = 5174;

export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  retries: 0,
  workers: 1,
  use: {
    baseURL: `http://127.0.0.1:${E2E_WEB_PORT}`,
    headless: true,
  },
  webServer: [
    {
      command: 'rm -f /tmp/aiscreenx-e2e.db && rm -rf /tmp/aiscreenx-e2e-storage && python3 -m uvicorn main:app --host 127.0.0.1 --port 8001',
      cwd: '../backend',
      url: `http://127.0.0.1:${E2E_API_PORT}/health`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        DATABASE_URL: 'sqlite:////tmp/aiscreenx-e2e.db',
        JWT_SECRET: 'e2e-test-secret-not-for-production',
        ENVIRONMENT: 'development',
        // Dev CORS defaults only allow :5173 — the e2e web server uses :5174.
        ALLOWED_ORIGINS: `http://127.0.0.1:${E2E_WEB_PORT},http://localhost:${E2E_WEB_PORT}`,
        STORAGE_DIR: '/tmp/aiscreenx-e2e-storage',
        WORKER_ENABLED: 'false',
        RATE_LIMIT_ENABLED: 'false',
        // Deterministic uploads: no live clamd dependency in e2e.
        // Scanner behavior itself is covered by backend tests.
        CLAMAV_HOST: '',
        CLAMAV_REQUIRED: 'false',
        UPLOADS_ENABLED: 'true',
      },
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${E2E_WEB_PORT} --strictPort`,
      url: `http://127.0.0.1:${E2E_WEB_PORT}`,
      timeout: 60_000,
      reuseExistingServer: false,
      env: {
        VITE_API_BASE_URL: `http://127.0.0.1:${E2E_API_PORT}/api/v1`,
      },
    },
  ],
});
