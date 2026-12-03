import { defineConfig, devices } from '@playwright/test';

const UI_MATRIX_PORT = 55174;
const UI_MATRIX_BASE_URL = `http://127.0.0.1:${UI_MATRIX_PORT}`;
const DEFAULT_TEST_TIMEOUT_MS = 30_000;
const EXPECT_TIMEOUT_MS = 10_000;
const DESKTOP_INTEGRATION_TIMEOUT_MS = 60_000;
const DESKTOP_VIEWPORT = { width: 1280, height: 800 };

function extractSelectedProjects(argv: readonly string[]): string[] {
  const selected: string[] = [];
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg.startsWith('--project=')) {
      selected.push(arg.slice('--project='.length));
    } else if (arg === '--project' && index + 1 < argv.length) {
      selected.push(argv[index + 1]);
      index += 1;
    }
  }
  return selected;
}

function shouldStartWebServer(argv: readonly string[], env: NodeJS.ProcessEnv): boolean {
  if (env.PLAYWRIGHT_SKIP_WEBSERVER === '1') {
    return false;
  }
  const selectedProjects = extractSelectedProjects(argv);
  if (selectedProjects.length > 0) {
    return selectedProjects.some((project) => project !== 'desktop-integration');
  }
  return true;
}

const enableWebServer = shouldStartWebServer(process.argv.slice(2), process.env);

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  timeout: DEFAULT_TEST_TIMEOUT_MS,
  expect: {
    timeout: EXPECT_TIMEOUT_MS,
  },
  projects: [
    {
      name: 'ui-matrix',
      testMatch: /ui\/.*\.spec\.ts/,
      use: {
        ...devices['Desktop Chrome'],
        baseURL: UI_MATRIX_BASE_URL,
        viewport: DESKTOP_VIEWPORT,
      },
    },
    {
      name: 'desktop-integration',
      testMatch: /integration\/.*\.spec\.ts/,
      workers: 1,
      fullyParallel: false,
      timeout: DESKTOP_INTEGRATION_TIMEOUT_MS,
    },
  ],
  webServer: enableWebServer
    ? {
        command: `npm run dev -- --host 127.0.0.1 --port ${UI_MATRIX_PORT} --strictPort`,
        url: UI_MATRIX_BASE_URL,
        reuseExistingServer: !process.env.CI,
      }
    : undefined,
});
