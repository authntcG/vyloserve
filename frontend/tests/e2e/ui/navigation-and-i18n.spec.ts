import { expect, test, type Locator, type Page } from '@playwright/test';
import { assertNoRawTranslationKeys } from '../fixtures/i18nAssert';
import {
  attachConsoleErrorGuard,
  installPywebviewMock,
  type PywebviewLanguage,
} from '../fixtures/pywebviewMock';

type LocalizedText = Readonly<Record<PywebviewLanguage, string>>;

interface SubTabRoute {
  readonly id: string;
  readonly label: LocalizedText;
}

interface MenuRouteSpec {
  readonly slug: string;
  readonly navLabel: LocalizedText;
  readonly heading: LocalizedText;
  readonly subTabs?: ReadonlyArray<SubTabRoute>;
}

interface SettingsTabSpec {
  readonly id: 'general' | 'logs' | 'updates' | 'about';
  readonly tabLabel: LocalizedText;
  readonly verifyVisible: (dialog: Locator, lang: PywebviewLanguage) => Promise<void>;
}

const LANGUAGES: ReadonlyArray<PywebviewLanguage> = ['en', 'id'] as const;

/**
 * Seluruh 21 menu utama VyloServe sesuai urutan verifikasi spesifikasi Task 3,
 * lengkap dengan sub-tab internal untuk memverifikasi ketiadaan raw i18n key
 * maupun runtime console error di setiap tampilan.
 */
const MENU_ROUTES: ReadonlyArray<MenuRouteSpec> = [
  {
    slug: 'dashboard',
    navLabel: { en: 'Dashboard', id: 'Dasbor' },
    heading: { en: 'Dashboard', id: 'Dasbor' },
  },
  {
    slug: 'apache',
    navLabel: { en: 'Apache Web', id: 'Apache Web' },
    heading: { en: 'Apache Web Server', id: 'Apache Web Server' },
  },
  {
    slug: 'php',
    navLabel: { en: 'PHP FastCGI', id: 'PHP FastCGI' },
    heading: { en: 'PHP Engines', id: 'Mesin PHP' },
  },
  {
    slug: 'database',
    navLabel: { en: 'Database', id: 'Database' },
    heading: { en: 'Database Engine', id: 'Mesin Database' },
  },
  {
    slug: 'runtimes',
    navLabel: { en: 'Runtimes', id: 'Runtimes' },
    heading: { en: 'Runtimes & Engines', id: 'Runtimes & Engines' },
    subTabs: [
      { id: 'node', label: { en: 'Node.js', id: 'Node.js' } },
      { id: 'python', label: { en: 'Python', id: 'Python' } },
      { id: 'java', label: { en: 'Java JDK', id: 'Java JDK' } },
      { id: 'go', label: { en: 'Go Compiler', id: 'Go Compiler' } },
    ],
  },
  {
    slug: 'projects',
    navLabel: { en: 'Projects', id: 'Proyek' },
    heading: { en: 'Projects', id: 'Proyek' },
  },
  {
    slug: 'git',
    navLabel: { en: 'Git Manager', id: 'Manajer Git' },
    heading: { en: 'Git Version Control', id: 'Git Version Control' },
    subTabs: [
      { id: 'core', label: { en: 'Git Repository', id: 'Repositori Git' } },
      { id: 'gitlab', label: { en: 'GitLab Integration', id: 'Integrasi GitLab' } },
    ],
  },
  {
    slug: 'terminal',
    navLabel: { en: 'Terminal', id: 'Terminal' },
    heading: { en: 'Developer Terminal', id: 'Terminal Pengembang' },
  },
  {
    slug: 'tunnels',
    navLabel: { en: 'Tunnels', id: 'Tunnels' },
    heading: { en: 'Tunnels', id: 'Tunnels' },
    subTabs: [
      { id: 'all', label: { en: 'All Tunnels', id: 'Semua Tunnel' } },
      { id: 'zrok', label: { en: 'Zrok (OpenZiti)', id: 'Zrok (OpenZiti)' } },
      { id: 'cloudflare', label: { en: 'Cloudflare', id: 'Cloudflare' } },
    ],
  },
  {
    slug: 'markdown-viewer',
    navLabel: { en: 'Markdown Viewer', id: 'Penampil Markdown' },
    heading: { en: 'Markdown Viewer', id: 'Markdown Viewer' },
  },
  {
    slug: 'mail-sandbox',
    navLabel: { en: 'Mail Sandbox', id: 'Mail Sandbox' },
    heading: { en: 'Mail Sandbox', id: 'Mail Sandbox' },
  },
  {
    slug: 'webhook-inspector',
    navLabel: { en: 'Webhook & API', id: 'Webhook & API' },
    heading: { en: 'Webhook Inspector & API Client', id: 'Inspektor Webhook & Klien API' },
    subTabs: [
      { id: 'catcher', label: { en: 'Webhook Catcher', id: 'Penangkap Webhook' } },
      { id: 'client', label: { en: 'API Client', id: 'Klien API' } },
    ],
  },
  {
    slug: 'port-manager',
    navLabel: { en: 'Port Manager', id: 'Manajer Port' },
    heading: { en: 'Port & Process Manager', id: 'Manajer Port & Proses' },
  },
  {
    slug: 'ai-assistant',
    navLabel: { en: 'AI Assistant', id: 'AI Assistant' },
    heading: { en: 'AI Assistant', id: 'AI Assistant' },
  },
  {
    slug: 'base64-encode-decode',
    navLabel: { en: 'Base64 Encoder', id: 'Enkripsi Base64' },
    heading: { en: 'Base64 Encoder / Decoder', id: 'Encoder / Decoder Base64' },
  },
  {
    slug: 'url-encode-decode',
    navLabel: { en: 'URL Encode/Decode', id: 'URL Enkode/Dekode' },
    heading: { en: 'URL Encode / Decode', id: 'URL Enkode / Dekode' },
  },
  {
    slug: 'json-studio',
    navLabel: { en: 'JSON Studio', id: 'Studio JSON' },
    heading: { en: 'JSON Studio', id: 'Studio JSON' },
    subTabs: [
      { id: 'formatter', label: { en: 'Formatter & Validator', id: 'Pemformat & Validator' } },
      { id: 'tree', label: { en: 'Tree Explorer', id: 'Penjelajah Pohon' } },
      { id: 'diff', label: { en: 'JSON Diff', id: 'Diff JSON' } },
    ],
  },
  {
    slug: 'jwt-debugger',
    navLabel: { en: 'JWT Debugger', id: 'Debugger JWT' },
    heading: { en: 'JWT Decoder & Inspector', id: 'Dekoder & Inspektor JWT' },
  },
  {
    slug: 'crypto-generator',
    navLabel: { en: 'Crypto & UUIDs', id: 'Kripto & UUID' },
    heading: {
      en: 'Crypto, Bcrypt & Identifier Generator',
      id: 'Generator Kripto, Bcrypt & Identifier',
    },
    subTabs: [
      { id: 'bcrypt', label: { en: 'Bcrypt Password', id: 'Password Bcrypt' } },
      { id: 'ids', label: { en: 'UUID & ULID Generator', id: 'Generator UUID & ULID' } },
      { id: 'checksum', label: { en: 'Text Checksum / Hashes', id: 'Checksum / Hash Teks' } },
    ],
  },
  {
    slug: 'regex-epoch',
    navLabel: { en: 'Regex & Epoch', id: 'Regex & Epoch' },
    heading: {
      en: 'Regex Tester & Epoch Converter',
      id: 'Penguji Regex & Konverter Epoch',
    },
    subTabs: [
      { id: 'epoch', label: { en: 'Unix Epoch & Time', id: 'Unix Epoch & Waktu' } },
      { id: 'regex', label: { en: 'Regex Tester', id: 'Penguji Regex' } },
    ],
  },
  {
    slug: 'data-converter',
    navLabel: { en: 'Data & SQL Converter', id: 'Konverter Data & SQL' },
    heading: { en: 'Data & SQL Converter', id: 'Konverter Data & SQL' },
    subTabs: [
      { id: 'csv_to_sql', label: { en: 'CSV to SQL', id: 'CSV ke SQL' } },
      { id: 'json_to_sql', label: { en: 'JSON to SQL', id: 'JSON ke SQL' } },
      { id: 'csv_json', label: { en: 'CSV ↔ JSON', id: 'CSV ↔ JSON' } },
      { id: 'markdown', label: { en: 'Markdown Table', id: 'Tabel Markdown' } },
    ],
  },
];

const SETTINGS_BUTTON_LABEL: LocalizedText = {
  en: 'Settings',
  id: 'Pengaturan',
};

const SETTINGS_TABS: ReadonlyArray<SettingsTabSpec> = [
  {
    id: 'general',
    tabLabel: { en: 'General', id: 'Umum' },
    verifyVisible: async (dialog, lang) => {
      const heading = lang === 'en' ? 'Change Language' : 'Ubah Bahasa';
      await expect(dialog.getByRole('heading', { level: 3, name: heading, exact: true })).toBeVisible();
    },
  },
  {
    id: 'logs',
    tabLabel: { en: 'System Logs', id: 'System Logs' },
    verifyVisible: async (dialog, lang) => {
      const subHeading = lang === 'en' ? 'Log Level' : 'Tingkat Log';
      await expect(dialog.getByRole('heading', { level: 4, name: subHeading, exact: true })).toBeVisible();
    },
  },
  {
    id: 'updates',
    tabLabel: { en: 'Updates', id: 'Pembaruan' },
    verifyVisible: async (dialog, lang) => {
      const versionLabel = lang === 'en' ? 'Current Version' : 'Versi Saat Ini';
      await expect(dialog.getByText(versionLabel, { exact: true })).toBeVisible();
    },
  },
  {
    id: 'about',
    tabLabel: { en: 'About', id: 'Tentang' },
    verifyVisible: async (dialog) => {
      await expect(dialog.getByRole('heading', { level: 2, name: 'VyloServe', exact: true })).toBeVisible();
    },
  },
];

function escapeRegExp(raw: string): string {
  return raw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function exactTextRegex(text: string): RegExp {
  return new RegExp(`^${escapeRegExp(text)}$`);
}

async function waitForAppShellReady(page: Page): Promise<Locator> {
  await expect(page.locator('[role="status"][aria-busy="true"]')).toHaveCount(0);
  const sidebarNav = page.locator('nav');
  await expect(sidebarNav).toBeVisible();
  return sidebarNav;
}

async function verifyMenuAndSubTabs(
  page: Page,
  sidebarNav: Locator,
  route: MenuRouteSpec,
  lang: PywebviewLanguage,
): Promise<void> {
  const navButton = sidebarNav
    .locator('button')
    .filter({ has: page.locator('span', { hasText: exactTextRegex(route.navLabel[lang]) }) });

  await expect(navButton).toHaveCount(1);
  await navButton.click();

  await expect(
    page.getByRole('heading', { level: 2, name: route.heading[lang], exact: true }),
  ).toBeVisible();
  await assertNoRawTranslationKeys(page);

  if (!route.subTabs) {
    return;
  }

  // Tab pertama sudah aktif dan terverifikasi saat menu dibuka; kunjungi tab sisanya.
  for (const subTab of route.subTabs.slice(1)) {
    const tabButton = page.getByRole('button', { name: subTab.label[lang], exact: true });
    await expect(tabButton).toBeVisible();
    await tabButton.click();
    await assertNoRawTranslationKeys(page);
  }
}

async function verifySettingsModalAndTabs(
  page: Page,
  sidebarNav: Locator,
  lang: PywebviewLanguage,
): Promise<void> {
  const settingsLabel = SETTINGS_BUTTON_LABEL[lang];
  await sidebarNav.getByRole('button', { name: settingsLabel, exact: true }).click();
  await page
    .getByRole('menuitem', { name: new RegExp(`${escapeRegExp(settingsLabel)}$`) })
    .click();

  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole('heading', { level: 3, name: settingsLabel, exact: true })).toBeVisible();

  for (const tab of SETTINGS_TABS) {
    const tabButton = dialog.getByRole('button', {
      name: new RegExp(`${escapeRegExp(tab.tabLabel[lang])}$`),
    });
    await expect(tabButton).toBeVisible();
    await tabButton.click();
    await tab.verifyVisible(dialog, lang);
    await assertNoRawTranslationKeys(page);
  }

  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
}

test.describe('Layer 1 Navigation & i18n Matrix (21 Menus + Settings Modal)', () => {
  test.describe.configure({ timeout: 60_000 });
  expect(MENU_ROUTES).toHaveLength(21);

  for (const lang of LANGUAGES) {
    test(`renders all 21 menus, sub-tabs, and Settings modal cleanly in "${lang}" without raw i18n keys`, async ({
      page,
    }) => {
      const assertNoConsoleErrors = attachConsoleErrorGuard(page);
      await installPywebviewMock(page, { language: lang });

      await page.goto('/');
      const sidebarNav = await waitForAppShellReady(page);

      for (const route of MENU_ROUTES) {
        await verifyMenuAndSubTabs(page, sidebarNav, route, lang);
      }

      await verifySettingsModalAndTabs(page, sidebarNav, lang);
      assertNoConsoleErrors();
    });
  }
});
