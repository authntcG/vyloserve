// @ts-expect-error node:child_process is available in Playwright Node runtime without @types/node in tsconfig.test.json
import { spawn, spawnSync } from 'node:child_process';
// @ts-expect-error node:fs is available in Playwright Node runtime without @types/node in tsconfig.test.json
import fs from 'node:fs';
// @ts-expect-error node:net is available in Playwright Node runtime without @types/node in tsconfig.test.json
import net from 'node:net';
// @ts-expect-error node:os is available in Playwright Node runtime without @types/node in tsconfig.test.json
import os from 'node:os';
// @ts-expect-error node:path is available in Playwright Node runtime without @types/node in tsconfig.test.json
import path from 'node:path';
// @ts-expect-error node:url is available in Playwright Node runtime without @types/node in tsconfig.test.json
import { fileURLToPath } from 'node:url';
import { chromium, type Browser, type Page } from '@playwright/test';

interface NodeChildProcess {
  pid?: number;
  exitCode: number | null;
  stdout?: { on(event: 'data', listener: (chunk: unknown) => void): void } | null;
  stderr?: { on(event: 'data', listener: (chunk: unknown) => void): void } | null;
  kill(signal?: string): boolean;
  once(event: 'exit' | 'close', listener: () => void): void;
  off(event: 'exit' | 'close', listener: () => void): void;
}

interface NodeGlobalProcess {
  platform: string;
  env: Record<string, string | undefined>;
}

const nodeProcess = (globalThis as unknown as { process: NodeGlobalProcess }).process;

const REPO_ROOT = path.resolve(fileURLToPath(new URL('../../../../', import.meta.url)));
const PREFERRED_CDP_PORT = 9333;
const CDP_READY_TIMEOUT_MS = 30_000;
const CDP_POLL_INTERVAL_MS = 250;
const GRACEFUL_EXIT_TIMEOUT_MS = 5_000;
const TEMP_CLEANUP_RETRIES = 5;
const TEMP_CLEANUP_DELAY_MS = 250;

export interface DesktopAppSession {
  browser: Browser;
  page: Page;
  dataDir: string;
  close: () => Promise<void>;
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

function tryBindPort(port: number): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on('error', reject);
    server.listen(port, '127.0.0.1', () => {
      const address = server.address();
      const resolvedPort = typeof address === 'object' && address ? address.port : 0;
      server.close((closeErr?: Error) => {
        if (closeErr) {
          reject(closeErr);
          return;
        }
        resolve(resolvedPort);
      });
    });
  });
}

async function allocateFreeCdpPort(): Promise<number> {
  try {
    return await tryBindPort(PREFERRED_CDP_PORT);
  } catch {
    return tryBindPort(0);
  }
}

async function waitForCdpEndpoint(
  port: number,
  child: NodeChildProcess,
  getProcessOutput: () => string,
): Promise<void> {
  const deadline = Date.now() + CDP_READY_TIMEOUT_MS;
  const versionUrl = `http://127.0.0.1:${port}/json/version`;

  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(
        `Desktop app process exited prematurely with code ${child.exitCode} before CDP became ready.\n${getProcessOutput()}`,
      );
    }

    try {
      const response = await fetch(versionUrl);
      if (response.ok) {
        const payload = (await response.json()) as { webSocketDebuggerUrl?: string };
        if (payload.webSocketDebuggerUrl) {
          return;
        }
      }
    } catch {
      // CDP endpoint not listening yet; keep polling until timeout.
    }

    await delay(CDP_POLL_INTERVAL_MS);
  }

  throw new Error(
    `Timed out after ${CDP_READY_TIMEOUT_MS}ms waiting for WebView2 CDP at ${versionUrl}.\n${getProcessOutput()}`,
  );
}

async function resolveMainPage(browser: Browser): Promise<Page> {
  const deadline = Date.now() + CDP_READY_TIMEOUT_MS;

  while (Date.now() < deadline) {
    const pages = browser.contexts().flatMap((context) => context.pages());
    const mainPage =
      pages.find((candidate) => candidate.url().includes('index.html')) ??
      pages.find((candidate) => {
        const url = candidate.url();
        return Boolean(url) && !url.startsWith('devtools://');
      });

    if (mainPage) {
      return mainPage;
    }

    await delay(CDP_POLL_INTERVAL_MS);
  }

  throw new Error('Connected to WebView2 CDP, but no main VyloServe page was found.');
}

async function waitForProcessExit(child: NodeChildProcess, timeoutMs: number): Promise<boolean> {
  if (child.exitCode !== null) {
    return true;
  }

  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      cleanup();
      resolve(child.exitCode !== null);
    }, timeoutMs);

    const onExit = (): void => {
      cleanup();
      resolve(true);
    };

    const cleanup = (): void => {
      clearTimeout(timer);
      child.off('exit', onExit);
      child.off('close', onExit);
    };

    child.once('exit', onExit);
    child.once('close', onExit);
  });
}

function forceKillProcessTree(child: NodeChildProcess): void {
  if (child.exitCode !== null || !child.pid) {
    return;
  }

  if (nodeProcess.platform === 'win32') {
    spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], {
      stdio: 'ignore',
      windowsHide: true,
    });
    return;
  }

  child.kill('SIGKILL');
}

async function removeTempDirBestEffort(targetDir: string): Promise<void> {
  for (let attempt = 0; attempt < TEMP_CLEANUP_RETRIES; attempt += 1) {
    try {
      fs.rmSync(targetDir, { recursive: true, force: true });
      return;
    } catch {
      await delay(TEMP_CLEANUP_DELAY_MS);
    }
  }
}

export async function launchDesktopApp(): Promise<DesktopAppSession> {
  const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vyloserve-e2e-data-'));
  const profileDir = fs.mkdtempSync(path.join(os.tmpdir(), 'vyloserve-e2e-wv2-'));
  const cdpPort = await allocateFreeCdpPort();

  const outputChunks: string[] = [];
  const appendOutput = (chunk: unknown): void => {
    outputChunks.push(String(chunk));
  };

  const child = spawn('python', ['main.py'], {
    cwd: REPO_ROOT,
    env: {
      ...nodeProcess.env,
      VYLOSERVE_TEST_MODE: '1',
      VYLOSERVE_TEST_DATA_DIR: dataDir,
      WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: `--remote-debugging-port=${cdpPort}`,
      WEBVIEW2_USER_DATA_FOLDER: profileDir,
    },
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: false,
  }) as NodeChildProcess;

  child.stdout?.on('data', appendOutput);
  child.stderr?.on('data', appendOutput);

  let browser: Browser | null = null;
  let page: Page | null = null;
  let closed = false;

  const close = async (): Promise<void> => {
    if (closed) {
      return;
    }
    closed = true;

    try {
      if (page && !page.isClosed()) {
        await page
          .evaluate(() => {
            const api = (window as unknown as { pywebview?: { api?: { close_app?: () => unknown } } })
              .pywebview?.api;
            api?.close_app?.();
          })
          .catch(() => undefined);
      }

      if (browser) {
        await browser.close().catch(() => undefined);
      }

      const exited = await waitForProcessExit(child, GRACEFUL_EXIT_TIMEOUT_MS);
      if (!exited) {
        forceKillProcessTree(child);
        await waitForProcessExit(child, 2_000);
      }
    } finally {
      await removeTempDirBestEffort(dataDir);
      await removeTempDirBestEffort(profileDir);
    }
  };

  try {
    await waitForCdpEndpoint(cdpPort, child, () => outputChunks.join(''));
    browser = await chromium.connectOverCDP(`http://127.0.0.1:${cdpPort}`);
    page = await resolveMainPage(browser);

    return {
      browser,
      page,
      dataDir,
      close,
    };
  } catch (error) {
    await close();
    throw error;
  }
}
