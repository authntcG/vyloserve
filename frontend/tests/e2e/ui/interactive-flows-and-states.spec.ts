import { expect, test, type Locator, type Page } from '@playwright/test';
import { assertNoRawTranslationKeys } from '../fixtures/i18nAssert';
import {
  attachConsoleErrorGuard,
  emitPywebviewEvent,
  installPywebviewMock,
} from '../fixtures/pywebviewMock';

interface Deferred<T> {
  readonly promise: Promise<T>;
  resolve: (value: T) => void;
}

function createDeferred<T>(): Deferred<T> {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

async function waitForDashboardReady(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.locator('nav').first()).toBeVisible();
  await expect(page.locator('#global-control-panel')).toBeVisible();
}

async function navigateToMenu(page: Page, menuLabel: string): Promise<void> {
  const navButton = page
    .locator('nav')
    .locator('button')
    .filter({ has: page.locator('span', { hasText: new RegExp(`^${escapeRegExp(menuLabel)}$`) }) });
  await expect(navButton).toHaveCount(1);
  await navButton.click();
}

async function openSettingsModal(page: Page, settingsLabel = 'Settings'): Promise<void> {
  await page.locator('nav').getByRole('button', { name: settingsLabel, exact: true }).click();
  await page
    .getByRole('menuitem', { name: new RegExp(`${escapeRegExp(settingsLabel)}$`) })
    .click();
  await expect(page.getByRole('dialog')).toBeVisible();
}

async function clickToggleSwitch(page: Page, container: Locator, label: string): Promise<void> {
  await container
    .locator('label')
    .filter({ has: page.getByRole('checkbox', { name: label }) })
    .click();
}

test.describe('Layer 1 Interactive Flows, States, Events & Form Accessibility', () => {
  test('renders SkeletonCard during delayed API call and replaces it with loaded data', async ({
    page,
  }) => {
    const assertCleanConsole = attachConsoleErrorGuard(page);
    const mock = await installPywebviewMock(page, { language: 'en' });

    await waitForDashboardReady(page);
    await expect(page.locator('#global-control-panel')).toContainText('Target:');

    mock.setDelay('get_installed_php', 900);
    await navigateToMenu(page, 'PHP FastCGI');

    await expect(page.getByRole('heading', { name: 'PHP Engines' })).toBeVisible();
    const skeletonStatuses = page.locator('[role="status"][aria-busy="true"]');
    await expect(skeletonStatuses.first()).toBeVisible();

    await expect(skeletonStatuses).toHaveCount(0);
    await expect(
      page.getByText('D:/Projects/Python/vyloserve/bin/php/8.3.12', { exact: true }),
    ).toBeVisible();
    await expect(page.getByText('9000', { exact: true })).toBeVisible();

    await assertNoRawTranslationKeys(page);
    assertCleanConsole();
  });

  test('renders EmptyState when backend returns empty collections', async ({ page }) => {
    const assertCleanConsole = attachConsoleErrorGuard(page);
    await installPywebviewMock(page, {
      language: 'en',
      overrides: {
        get_installed_php: [],
        get_projects: { status: 'success', data: [] },
      },
    });

    await waitForDashboardReady(page);

    await navigateToMenu(page, 'PHP FastCGI');
    await expect(page.getByRole('heading', { name: 'No PHP Versions Installed' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Download now' })).toBeVisible();

    await navigateToMenu(page, 'Projects');
    await expect(page.getByRole('heading', { name: 'No projects found' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Create Project' })).toBeVisible();

    await assertNoRawTranslationKeys(page);
    assertCleanConsole();
  });

  for (const scenario of [
    {
      language: 'en',
      stopLabel: 'Stop Server',
      expectedToast: 'Unexpected error: Simulated',
    },
    {
      language: 'id',
      stopLabel: 'Hentikan Server',
      expectedToast: 'Terjadi kesalahan tak terduga: Simulated',
    },
  ] as const) {
    test(`renders translated error toast without raw keys (${scenario.language})`, async ({
      page,
    }) => {
      const assertCleanConsole = attachConsoleErrorGuard(page);
      await installPywebviewMock(page, {
        language: scenario.language,
        overrides: {
          stop_apache_server: {
            status: 'error',
            message: 'backend.error.unexpected',
            args: { e: 'Simulated' },
          },
        },
      });

      await waitForDashboardReady(page);
      await navigateToMenu(page, 'Apache Web');

      await page.getByRole('button', { name: scenario.stopLabel }).click();
      await expect(page.getByText(scenario.expectedToast)).toBeVisible();

      await assertNoRawTranslationKeys(page);
      assertCleanConsole();
    });
  }

  test('displays BackgroundProgressWidget on vylo_progress (50%), auto-hides at 100%, and renders vylo_log', async ({
    page,
  }) => {
    const assertCleanConsole = attachConsoleErrorGuard(page);
    const installGate = createDeferred<{
      status: string;
      message: string;
      args: Record<string, string>;
    }>();

    await installPywebviewMock(page, {
      language: 'en',
      overrides: {
        get_apache_status: {
          status: 'success',
          installed: false,
          running: false,
          path: '',
          system_apache: { exists: false, version: '', path: '', running: false },
        },
        install_apache: () => installGate.promise,
      },
    });

    await waitForDashboardReady(page);
    await navigateToMenu(page, 'Apache Web');

    await page.getByRole('button', { name: 'Install now' }).first().click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();

    const startInstallBtn = dialog.getByRole('button', { name: 'Download & Install' });
    await expect(startInstallBtn).toBeEnabled();
    await startInstallBtn.click();

    await page.keyboard.press('Escape');
    await expect(dialog).toBeHidden();

    const progressWidget = page.getByRole('button', { name: 'Installing Apache...' });
    await expect(progressWidget).toHaveCount(0);

    await emitPywebviewEvent(page, 'vylo_progress', {
      percent: 50,
      text: 'backend.apache.extracting',
    });

    await expect(progressWidget).toBeVisible();
    await expect(progressWidget).toContainText('50%');
    await expect(progressWidget).toContainText('Extracting binary files...');

    await emitPywebviewEvent(page, 'vylo_log', {
      message: 'backend.apache.extracting',
      level: 'info',
      source: 'ApacheManager',
    });

    await emitPywebviewEvent(page, 'vylo_progress', {
      percent: 100,
      text: 'backend.apache.extracting',
    });
    await expect(progressWidget).toHaveCount(0);

    await expect(page.getByText('Extracting binary files...').last()).toBeVisible();

    installGate.resolve({
      status: 'success',
      message: 'backend.apache.install_success',
      args: { version: '2.4.62' },
    });

    await assertNoRawTranslationKeys(page);
    assertCleanConsole();
  });

  test('toggles batch service selection in Dashboard GlobalControlPanel and updates target summary', async ({
    page,
  }) => {
    const assertCleanConsole = attachConsoleErrorGuard(page);
    const mock = await installPywebviewMock(page, { language: 'en' });

    await waitForDashboardReady(page);

    const panel = page.locator('#global-control-panel');
    await expect(panel).toContainText('PHP 8.3.12 · MySQL 8.0.36');

    mock.clearCalls();

    await panel.getByRole('button', { name: 'PHP 8.3.12', exact: true }).click();
    await expect(panel).not.toContainText('Target: PHP 8.3.12');
    await expect(panel).toContainText('MySQL 8.0.36');
    await expect.poll(() => mock.getCalls('save_dashboard_config').length).toBeGreaterThan(0);

    await clickToggleSwitch(page, panel, 'Toggle Apache Web');
    await clickToggleSwitch(page, panel, 'Toggle Database');
    await expect(panel).toContainText('Select at least 1 engine to run');
    await expect(panel.getByRole('button', { name: 'Start Selected' })).toBeDisabled();
    await expect(panel.getByRole('button', { name: 'Stop Selected' })).toBeDisabled();

    await clickToggleSwitch(page, panel, 'Toggle Database');
    await expect(panel).toContainText('Target: MySQL 8.0.36');
    await expect(panel.getByRole('button', { name: 'Start Selected' })).toBeEnabled();

    await assertNoRawTranslationKeys(page);
    assertCleanConsole();
  });

  test('applies saved account and saves manual per-repo Git identity in GitRepoIdentityCard', async ({
    page,
  }) => {
    const assertCleanConsole = attachConsoleErrorGuard(page);
    const mock = await installPywebviewMock(page, { language: 'en' });

    await waitForDashboardReady(page);
    await navigateToMenu(page, 'Git Manager');

    const demoRepoRow = page.getByTestId('repo-identity-row-demo-app');
    await expect(demoRepoRow).toBeVisible();
    await expect(demoRepoRow).toContainText('Global Fallback');

    await page.getByLabel('Saved account for demo-app').click();
    await page.getByRole('listbox').getByRole('option', { name: /Work GitLab/i }).click();

    mock.clearCalls();
    await demoRepoRow.getByRole('button', { name: 'Apply', exact: true }).click();

    await expect.poll(() => mock.getCalls('set_repo_git_config')).toContainEqual([
      'D:/Projects/Python/vyloserve/www/demo-app',
      'work-engineer',
      'engineer@company.example',
    ]);
    await expect(demoRepoRow).toContainText('Local Override');
    await expect(demoRepoRow).toContainText('work-engineer <engineer@company.example>');

    await demoRepoRow.getByRole('button', { name: 'Edit', exact: true }).click();
    const editModal = page.getByRole('dialog');
    await expect(editModal).toBeVisible();

    await page.getByLabel('Repository User Name').fill('Custom Repo Author');
    await page.getByLabel('Repository User Email').fill('author@demo-app.test');

    mock.clearCalls();
    await editModal.getByRole('button', { name: 'Save Identity' }).click();

    await expect(editModal).toBeHidden();
    await expect.poll(() => mock.getCalls('set_repo_git_config')).toContainEqual([
      'D:/Projects/Python/vyloserve/www/demo-app',
      'Custom Repo Author',
      'author@demo-app.test',
    ]);
    await expect(demoRepoRow).toContainText('Custom Repo Author <author@demo-app.test>');
    await expect(
      page.getByText('Repository Git identity updated successfully.').last(),
    ).toBeVisible();

    await assertNoRawTranslationKeys(page);
    assertCleanConsole();
  });

  test('switches language en <-> id in Settings modal, persists settings, and closes on Escape', async ({
    page,
  }) => {
    const assertCleanConsole = attachConsoleErrorGuard(page);
    const mock = await installPywebviewMock(page, { language: 'en' });

    await waitForDashboardReady(page);
    await expect(page.getByRole('heading', { name: 'Dashboard', exact: true })).toBeVisible();

    await openSettingsModal(page, 'Settings');
    mock.clearCalls();

    await page.getByLabel('Bahasa Indonesia').check();
    await expect(page.getByRole('heading', { name: 'Ubah Bahasa' })).toBeVisible();
    await expect.poll(() => mock.getCalls('save_app_settings')).toContainEqual([
      { language: 'id' },
    ]);
    expect(mock.getCalls('save_settings')).toContainEqual([{ language: 'id' }]);
    await assertNoRawTranslationKeys(page);

    await page.getByLabel('English').check();
    await expect(page.getByRole('heading', { name: 'Change Language' })).toBeVisible();
    await expect.poll(() => mock.getCalls('save_app_settings')).toContainEqual([
      { language: 'en' },
    ]);

    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();

    await assertNoRawTranslationKeys(page);
    assertCleanConsole();
  });

  test('associates <label htmlFor> with form controls across Settings, New Project, and Git Identity forms', async ({
    page,
  }) => {
    const assertCleanConsole = attachConsoleErrorGuard(page);
    await installPywebviewMock(page, { language: 'en' });

    await waitForDashboardReady(page);

    // 1. Settings Modal form controls
    await openSettingsModal(page, 'Settings');
    await expect(page.getByLabel('English')).toHaveAttribute('id', 'lang-en');
    await expect(page.getByLabel('Bahasa Indonesia')).toHaveAttribute('id', 'lang-id');
    await expect(page.getByLabel('Theme', { exact: true })).toHaveAttribute('id', 'theme-select');
    await expect(page.getByLabel('Sidebar Menu Size', { exact: true })).toHaveAttribute(
      'id',
      'sidebar-density-select',
    );
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();

    // 2. New Project Modal form controls
    await navigateToMenu(page, 'Projects');
    await page.getByRole('button', { name: 'New Project' }).click();
    await expect(page.getByRole('dialog')).toBeVisible();

    await expect(page.getByLabel('Project Name')).toHaveAttribute('id', 'apache_new_project_name');
    await expect(page.getByLabel('Environment', { exact: true })).toHaveAttribute(
      'id',
      'apache_new_project_environment',
    );
    await expect(page.getByLabel('PHP Version', { exact: true })).toHaveAttribute(
      'id',
      'apache_new_project_php_version',
    );

    const autoDbCheckbox = page.getByLabel('Auto-create database for this project');
    await expect(autoDbCheckbox).toHaveAttribute('id', 'auto_create_db_checkbox');
    await autoDbCheckbox.check();

    await expect(page.getByLabel('Target Database Engine')).toHaveAttribute(
      'id',
      'auto_create_db_select',
    );
    await expect(page.getByLabel('Database Name')).toHaveAttribute('id', 'auto_create_db_name');

    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();

    // 3. Git Per-Repo Identity inline & modal form controls
    await navigateToMenu(page, 'Git Manager');
    await expect(page.getByLabel('Saved account for demo-app')).toHaveAttribute(
      'aria-haspopup',
      'listbox',
    );

    const demoRepoRow = page.getByTestId('repo-identity-row-demo-app');
    await demoRepoRow.getByRole('button', { name: 'Edit', exact: true }).click();
    await expect(page.getByRole('dialog')).toBeVisible();

    await expect(page.getByLabel('Repository User Name')).toHaveAttribute(
      'id',
      'repo_identity_name_input',
    );
    await expect(page.getByLabel('Repository User Email')).toHaveAttribute(
      'id',
      'repo_identity_email_input',
    );

    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();

    await assertNoRawTranslationKeys(page);
    assertCleanConsole();
  });
});
