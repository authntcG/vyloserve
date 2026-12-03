// @ts-expect-error node:fs is available in Playwright Node runtime without @types/node in tsconfig.test.json
import fs from 'node:fs';
// @ts-expect-error node:path is available in Playwright Node runtime without @types/node in tsconfig.test.json
import path from 'node:path';
import { expect, test } from '@playwright/test';
import { launchDesktopApp, type DesktopAppSession } from '../fixtures/desktopLauncher';
import { assertNoRawTranslationKeys } from '../fixtures/i18nAssert';
import { attachConsoleErrorGuard } from '../fixtures/pywebviewMock';

interface PywebviewBridge {
  get_app_settings: () => Promise<{ status: string; data?: Record<string, unknown> }>;
  save_app_settings: (data: Record<string, unknown>) => Promise<{ status: string }>;
  get_dashboard_summary: () => Promise<{ status: string; data?: Record<string, unknown> }>;
  get_all_services_status: () => Promise<Record<string, unknown>>;
  get_startup_health_report: () => Promise<{
    status: string;
    test_mode?: boolean;
    healed?: unknown[];
    issues?: unknown[];
  }>;
}

type WindowWithBridge = {
  pywebview?: {
    api?: PywebviewBridge;
  };
};

async function waitForPywebviewAndDashboard(
  page: DesktopAppSession['page'],
  expectedHeading: string,
): Promise<void> {
  await page.waitForFunction(
    () => Boolean((window as unknown as WindowWithBridge).pywebview?.api?.get_app_settings),
    undefined,
    { timeout: 20_000 },
  );
  await expect(page.getByRole('heading', { name: expectedHeading, exact: true })).toBeVisible({
    timeout: 20_000,
  });
}

test.describe.serial('Desktop WebView2 CDP Integration Smoke Suite', () => {
  let session: DesktopAppSession | null = null;
  let assertNoConsoleErrors: (() => void) | null = null;

  test.beforeAll(async () => {
    session = await launchDesktopApp();
    assertNoConsoleErrors = attachConsoleErrorGuard(session.page);
    await waitForPywebviewAndDashboard(session.page, 'Dashboard');
  });

  test.afterAll(async () => {
    try {
      await session?.close();
    } finally {
      session = null;
    }
  });

  test('exposes real window.pywebview.api and boots from skeleton to Dashboard', async () => {
    expect(session).not.toBeNull();
    const { page } = session!;

    const hasApi = await page.evaluate(() => {
      const api = (window as unknown as WindowWithBridge).pywebview?.api;
      return (
        typeof api?.get_app_settings === 'function' &&
        typeof api?.save_app_settings === 'function' &&
        typeof api?.get_dashboard_summary === 'function' &&
        typeof api?.get_all_services_status === 'function' &&
        typeof api?.get_startup_health_report === 'function'
      );
    });

    expect(hasApi).toBe(true);
    await expect(page.getByRole('heading', { name: 'Dashboard', exact: true })).toBeVisible();
    await assertNoRawTranslationKeys(page);
    assertNoConsoleErrors?.();
  });

  test('persists language switch en -> id -> en via real settings API and isolated dataDir', async () => {
    expect(session).not.toBeNull();
    const { page, dataDir } = session!;
    const settingsPath = path.join(dataDir, 'settings.json');

    const initialSettings = await page.evaluate(() =>
      (window as unknown as WindowWithBridge).pywebview!.api!.get_app_settings(),
    );
    expect(initialSettings.status).toBe('success');
    expect(initialSettings.data?.language).toBe('en');

    const saveIdResult = await page.evaluate(() =>
      (window as unknown as WindowWithBridge).pywebview!.api!.save_app_settings({ language: 'id' }),
    );
    expect(saveIdResult.status).toBe('success');

    expect(fs.existsSync(settingsPath)).toBe(true);
    const savedIdJson = JSON.parse(fs.readFileSync(settingsPath, 'utf-8')) as { language?: string };
    expect(savedIdJson.language).toBe('id');

    await page.reload({ waitUntil: 'domcontentloaded' });
    await waitForPywebviewAndDashboard(page, 'Dasbor');
    await assertNoRawTranslationKeys(page);

    const restoreEnResult = await page.evaluate(() =>
      (window as unknown as WindowWithBridge).pywebview!.api!.save_app_settings({ language: 'en' }),
    );
    expect(restoreEnResult.status).toBe('success');

    const restoredJson = JSON.parse(fs.readFileSync(settingsPath, 'utf-8')) as { language?: string };
    expect(restoredJson.language).toBe('en');

    await page.reload({ waitUntil: 'domcontentloaded' });
    await waitForPywebviewAndDashboard(page, 'Dashboard');
    await assertNoRawTranslationKeys(page);
    assertNoConsoleErrors?.();
  });

  test('executes read-only dashboard, resource, and startup health APIs cleanly', async () => {
    expect(session).not.toBeNull();
    const { page } = session!;

    const results = await page.evaluate(async () => {
      const api = (window as unknown as WindowWithBridge).pywebview!.api!;
      const [summary, servicesStatus, healthReport] = await Promise.all([
        api.get_dashboard_summary(),
        api.get_all_services_status(),
        api.get_startup_health_report(),
      ]);
      return { summary, servicesStatus, healthReport };
    });

    expect(results.summary.status).toBe('success');
    expect(results.summary.data).toBeTruthy();

    expect(typeof results.servicesStatus.apache).toBe('boolean');
    expect(typeof results.servicesStatus.php).toBe('boolean');
    expect(typeof results.servicesStatus.database).toBe('boolean');
    expect(typeof results.servicesStatus.cpu_load).toBe('number');
    expect(typeof results.servicesStatus.ram_usage).toBe('number');

    expect(results.healthReport).toEqual({
      status: 'success',
      test_mode: true,
      healed: [],
      issues: [],
    });

    await assertNoRawTranslationKeys(page);
    assertNoConsoleErrors?.();
  });
});
