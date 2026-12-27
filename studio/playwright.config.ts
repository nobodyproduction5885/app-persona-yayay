import { defineConfig } from '@playwright/test';
import { lstatSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = dirname(fileURLToPath(import.meta.url));
const ownedParent = resolve(root, 'reports/acceptance');
const supplied = process.env.TEMPLATE_ACCEPTANCE_DIR;
if (!supplied) throw new Error('Use pnpm accept to establish a fresh built target and evidence root.');
const runDir = resolve(supplied);
const child = relative(ownedParent, runDir);
if (!child.startsWith('run-') || child.includes(sep) || lstatSync(runDir).isSymbolicLink()) {
  throw new Error('Expected the fresh acceptance-owned evidence directory.');
}

export default defineConfig({
  testDir: './tests/acceptance',
  forbidOnly: true,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 15_000,
  globalTimeout: 60_000,
  expect: { timeout: 5_000 },
  outputDir: join(runDir, 'artifacts'),
  reporter: [['line'], ['json', { outputFile: join(runDir, 'playwright.json') }]],
  use: {
    browserName: 'chromium',
    channel: 'msedge',
    baseURL: 'http://127.0.0.1:4173',
    viewport: { width: 1280, height: 800 },
    storageState: { cookies: [], origins: [] },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'off',
    actionTimeout: 5_000,
    navigationTimeout: 10_000,
  },
  webServer: {
    command: 'pnpm run preview',
    cwd: root,
    url: 'http://127.0.0.1:4173/',
    reuseExistingServer: false,
    timeout: 15_000,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5_000 },
    stdout: 'pipe',
    stderr: 'pipe',
  },
});
