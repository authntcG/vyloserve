import { expect, test, type Locator, type Page } from '@playwright/test';
import { attachConsoleErrorGuard, installPywebviewMock } from '../fixtures/pywebviewMock';

interface ThemePresetCase {
  readonly id: string;
  readonly isLight: boolean;
  readonly expectedSurfaceHex: string;
}

interface BoundingBoxRect {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

interface ComputedIconMetrics {
  readonly fontFamily: string;
  readonly fontSize: string;
  readonly className: string;
}

interface ModalStackingAndContrast {
  readonly dialogZIndex: number;
  readonly sidebarZIndex: number;
  readonly bgAlpha: number;
  readonly bgLuminance: number;
  readonly fgLuminance: number;
  readonly contrastRatio: number;
}

const DESKTOP_VIEWPORT = { width: 1280, height: 800 } as const;
const MIN_WCAG_CONTRAST_RATIO = 4.5;

const REPRESENTATIVE_THEMES: readonly ThemePresetCase[] = [
  { id: 'vyloserve-dark', isLight: false, expectedSurfaceHex: '#131822' },
  { id: 'vyloserve-light', isLight: true, expectedSurfaceHex: '#ffffff' },
  { id: 'high-contrast-dark', isLight: false, expectedSurfaceHex: '#000000' },
  { id: 'high-contrast-light', isLight: true, expectedSurfaceHex: '#ffffff' },
  { id: 'xp-luna-light', isLight: true, expectedSurfaceHex: '#faf8f0' },
  { id: 'xp-zune-dark', isLight: false, expectedSurfaceHex: '#1e1e21' },
];

const SUMMARY_STRIP_TITLES = [
  'Services',
  'Port Health',
  'Projects & SSL',
  'Tunnels & Catchers',
] as const;

async function waitForDashboardReady(page: Page): Promise<void> {
  await expect(page.locator('nav')).toBeVisible();

  const controlPanel = page.locator('#global-control-panel');
  await expect(controlPanel).toBeVisible();
  await expect(controlPanel.locator('.glass-card')).toHaveCount(3);

  const systemResourcesHeading = page.getByRole('heading', { name: 'System Resources' });
  await expect(systemResourcesHeading).toBeVisible();

  for (const title of SUMMARY_STRIP_TITLES) {
    await expect(page.locator('button.glass-panel', { hasText: title })).toBeVisible();
  }

  await page.evaluate(() => document.fonts.ready);
}

async function assertPositiveBoundingBox(
  locator: Locator,
  label: string,
): Promise<BoundingBoxRect> {
  await expect(locator, `${label} must be visible`).toBeVisible();
  const box = await locator.boundingBox();
  expect(box, `${label} bounding box must exist`).not.toBeNull();
  const resolved: BoundingBoxRect = box ?? { x: 0, y: 0, width: 0, height: 0 };
  expect(resolved.width, `${label} width must be > 0`).toBeGreaterThan(0);
  expect(resolved.height, `${label} height must be > 0`).toBeGreaterThan(0);
  return resolved;
}

async function readComputedIconMetrics(locator: Locator): Promise<ComputedIconMetrics> {
  await expect(locator).toBeVisible();
  return await locator.evaluate((el) => {
    const style = globalThis.getComputedStyle(el);
    return {
      fontFamily: style.fontFamily,
      fontSize: style.fontSize,
      className: el.className,
    };
  });
}

async function verifyThemeAttributesAndTokens(
  page: Page,
  themeCase: ThemePresetCase,
): Promise<void> {
  const htmlLocator = page.locator('html');
  await expect(htmlLocator).toHaveAttribute('data-theme', themeCase.id);

  if (themeCase.isLight) {
    await expect(htmlLocator).not.toHaveClass(/\bdark\b/);
  } else {
    await expect(htmlLocator).toHaveClass(/\bdark\b/);
  }

  const rootThemeSnapshot = await page.evaluate(() => {
    const docEl = document.documentElement;
    const computed = globalThis.getComputedStyle(docEl);
    return {
      datasetTheme: docEl.dataset.theme ?? '',
      hasDarkClass: docEl.classList.contains('dark'),
      surfaceVar: computed.getPropertyValue('--theme-surface').trim().toLowerCase(),
    };
  });

  expect(rootThemeSnapshot.datasetTheme).toBe(themeCase.id);
  expect(rootThemeSnapshot.hasDarkClass).toBe(!themeCase.isLight);
  expect(rootThemeSnapshot.surfaceVar).toBe(themeCase.expectedSurfaceHex);
}

async function verifyMaterialSymbolsCascade(page: Page): Promise<void> {
  const iconSamples: ReadonlyArray<{
    readonly label: string;
    readonly locator: Locator;
    readonly expectedFontSize: string;
  }> = [
    {
      label: 'SystemResourcesCard CPU icon (text-[15px])',
      locator: page.locator('.material-symbols-outlined', { hasText: /^speed$/ }).first(),
      expectedFontSize: '15px',
    },
    {
      label: 'Sidebar footer Settings icon (text-[18px])',
      locator: page
        .locator('nav')
        .getByRole('button', { name: 'Settings', exact: true })
        .locator('.material-symbols-outlined'),
      expectedFontSize: '18px',
    },
    {
      label: 'Sidebar search icon (text-[20px])',
      locator: page.locator('nav .material-symbols-outlined', { hasText: /^search$/ }).first(),
      expectedFontSize: '20px',
    },
    {
      label: 'Sidebar Dashboard nav icon (text-[24px])',
      locator: page
        .locator('nav .material-symbols-outlined', { hasText: /^space_dashboard$/ })
        .first(),
      expectedFontSize: '24px',
    },
  ];

  await Promise.all(
    iconSamples.map(async (sample) => {
      const metrics = await readComputedIconMetrics(sample.locator);
      expect(metrics.fontFamily, `${sample.label} fontFamily`).toMatch(/Material Symbols/i);
      expect(metrics.fontSize, `${sample.label} fontSize should respect utility class`).toBe(
        sample.expectedFontSize,
      );
    }),
  );
}

async function verifyDashboardBentoGridLayout(page: Page): Promise<void> {
  const overflowSnapshot = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
    innerHeight: window.innerHeight,
  }));

  expect(overflowSnapshot.innerWidth).toBe(DESKTOP_VIEWPORT.width);
  expect(overflowSnapshot.innerHeight).toBe(DESKTOP_VIEWPORT.height);
  expect(overflowSnapshot.scrollWidth).toBeLessThanOrEqual(overflowSnapshot.innerWidth);

  await Promise.all(
    SUMMARY_STRIP_TITLES.map(async (title) => {
      const stripCard = page.locator('button.glass-panel', { hasText: title });
      await assertPositiveBoundingBox(stripCard, `EnvironmentSummaryStrip card "${title}"`);
    }),
  );

  const globalControlPanel = page.locator('#global-control-panel');
  await assertPositiveBoundingBox(globalControlPanel, 'GlobalControlPanel');

  const serviceCards = globalControlPanel.locator('.glass-card');
  const serviceCardCount = await serviceCards.count();
  expect(serviceCardCount).toBe(3);
  await Promise.all(
    [0, 1, 2].map(async (index) => {
      await assertPositiveBoundingBox(
        serviceCards.nth(index),
        `GlobalControlPanel service card #${index + 1}`,
      );
    }),
  );

  const systemResourcesPanel = page
    .locator('.glass-panel')
    .filter({ has: page.getByRole('heading', { name: 'System Resources' }) })
    .first();
  await assertPositiveBoundingBox(systemResourcesPanel, 'SystemResourcesCard');

  const metricCards = systemResourcesPanel.locator('.glass-card');
  const metricCardCount = await metricCards.count();
  expect(metricCardCount).toBe(3);

  const charts = systemResourcesPanel.locator('svg');
  const chartCount = await charts.count();
  expect(chartCount).toBe(3);
  await Promise.all(
    [0, 1, 2].map(async (index) => {
      await assertPositiveBoundingBox(
        metricCards.nth(index),
        `SystemResourcesCard metric card #${index + 1}`,
      );
      await assertPositiveBoundingBox(charts.nth(index), `SystemResourcesCard chart #${index + 1}`);
    }),
  );
}

async function openSettingsModalAndVerifyContrast(
  page: Page,
  themeCase: ThemePresetCase,
): Promise<void> {
  const settingsTrigger = page.locator('nav').getByRole('button', { name: 'Settings', exact: true });
  await settingsTrigger.click();

  const settingsMenuItem = page.getByRole('menuitem', { name: /\bSettings$/ });
  await expect(settingsMenuItem).toBeVisible();
  await settingsMenuItem.click();

  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect
    .poll(async () => await dialog.evaluate((el) => globalThis.getComputedStyle(el).opacity))
    .toBe('1');

  const modalCard = dialog.locator('.glass-modal');
  await assertPositiveBoundingBox(modalCard, 'Settings Modal container');

  const metrics: ModalStackingAndContrast = await page.evaluate(() => {
    const dialogEl = document.querySelector<HTMLElement>('[role="dialog"]');
    const sidebarEl = document.querySelector<HTMLElement>('nav');
    const modalSurfaceEl = dialogEl?.querySelector<HTMLElement>('.glass-modal') ?? null;
    const modalTitleEl = modalSurfaceEl?.querySelector<HTMLElement>('h3') ?? null;

    if (!dialogEl || !sidebarEl || !modalSurfaceEl || !modalTitleEl) {
      throw new Error('Required Settings modal or sidebar elements not found in DOM');
    }

    const resolveRgba = (cssColor: string): [number, number, number, number] => {
      const canvas = document.createElement('canvas');
      canvas.width = 1;
      canvas.height = 1;
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) {
        throw new Error('2D canvas context unavailable');
      }
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = cssColor;
      ctx.fillRect(0, 0, 1, 1);
      const pixel = ctx.getImageData(0, 0, 1, 1).data;
      return [pixel[0], pixel[1], pixel[2], pixel[3] / 255];
    };

    const channelToLinear = (value255: number): number => {
      const normalized = value255 / 255;
      return normalized <= 0.03928
        ? normalized / 12.92
        : Math.pow((normalized + 0.055) / 1.055, 2.4);
    };

    const computeRelativeLuminance = (rgba: [number, number, number, number]): number => {
      const r = channelToLinear(rgba[0]);
      const g = channelToLinear(rgba[1]);
      const b = channelToLinear(rgba[2]);
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };

    const dialogZIndex = Number.parseInt(globalThis.getComputedStyle(dialogEl).zIndex, 10);
    const sidebarZIndex = Number.parseInt(globalThis.getComputedStyle(sidebarEl).zIndex, 10);

    const bgRgba = resolveRgba(globalThis.getComputedStyle(modalSurfaceEl).backgroundColor);
    const fgRgba = resolveRgba(globalThis.getComputedStyle(modalTitleEl).color);

    const bgLuminance = computeRelativeLuminance(bgRgba);
    const fgLuminance = computeRelativeLuminance(fgRgba);
    const lighter = Math.max(bgLuminance, fgLuminance);
    const darker = Math.min(bgLuminance, fgLuminance);
    const contrastRatio = (lighter + 0.05) / (darker + 0.05);

    return {
      dialogZIndex,
      sidebarZIndex,
      bgAlpha: bgRgba[3],
      bgLuminance,
      fgLuminance,
      contrastRatio,
    };
  });

  expect(Number.isFinite(metrics.dialogZIndex)).toBe(true);
  expect(Number.isFinite(metrics.sidebarZIndex)).toBe(true);
  expect(metrics.dialogZIndex).toBeGreaterThan(metrics.sidebarZIndex);
  expect(metrics.bgAlpha).toBeGreaterThanOrEqual(0.95);
  expect(metrics.contrastRatio).toBeGreaterThanOrEqual(MIN_WCAG_CONTRAST_RATIO);

  if (themeCase.isLight) {
    expect(metrics.bgLuminance).toBeGreaterThan(0.5);
  } else {
    expect(metrics.bgLuminance).toBeLessThan(0.2);
  }

  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
}

test.describe('Layer 1 Themes, Computed CSS & Dashboard Bento Grid Layout', () => {
  for (const themeCase of REPRESENTATIVE_THEMES) {
    test(`verifies theme "${themeCase.id}", Material Symbols cascade, Bento Grid 1280x800, and Settings Modal contrast`, async ({
      page,
    }) => {
      await page.setViewportSize(DESKTOP_VIEWPORT);
      const assertNoConsoleErrors = attachConsoleErrorGuard(page);
      await installPywebviewMock(page, {
        language: 'en',
        theme: themeCase.id,
      });

      await page.goto('/');
      await waitForDashboardReady(page);

      await verifyThemeAttributesAndTokens(page, themeCase);
      await verifyMaterialSymbolsCascade(page);
      await verifyDashboardBentoGridLayout(page);
      await openSettingsModalAndVerifyContrast(page, themeCase);

      assertNoConsoleErrors();
    });
  }
});
