import { defineConfig } from '@playwright/test';
if (process.env.TC_ISOLATED_AUTHORIZED !== '1') throw new Error('Runtime authorization required');
export default defineConfig({
  testDir: './tests/isolated', workers: 1, timeout: 30000,
  use: { baseURL: 'http://127.0.0.1:5181', serviceWorkers: 'block', viewport: { width: 390, height: 844 } },
  webServer: { command: 'npm run dev -- --config vite.isolated.config.mjs', url: 'http://127.0.0.1:5181', reuseExistingServer: false, timeout: 30000 },
});
