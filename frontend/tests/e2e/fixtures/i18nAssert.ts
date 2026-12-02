import { expect, type Page } from '@playwright/test';

export const RAW_KEY_REGEX = /\b(backend|ui|components|tools|utilities)\.[a-z0-9_]+\.[a-z0-9_]+/i;

const GLOBAL_RAW_KEY_SCANNER = new RegExp(`${RAW_KEY_REGEX.source}(?:\\.[a-z0-9_]+)*`, 'gi');

/**
 * Pola domain contoh yang sah bila muncul di placeholder URL/dokumentasi,
 * tetapi tidak pernah dipakai sebagai leaf translation key di translation.json.
 */
const DEFAULT_EXCEPTION_PATTERNS: ReadonlyArray<RegExp> = [
  /\.(?:com|org|net|example)$/i,
];

function isAllowedMatch(
  candidate: string,
  extraAllowPatterns: ReadonlyArray<RegExp>,
): boolean {
  return (
    DEFAULT_EXCEPTION_PATTERNS.some((pattern) => pattern.test(candidate)) ||
    extraAllowPatterns.some((pattern) => pattern.test(candidate))
  );
}

export function findRawTranslationKeys(
  visibleText: string,
  allowPatterns: ReadonlyArray<RegExp> = [],
): string[] {
  if (!visibleText) {
    return [];
  }

  const rawMatches = visibleText.match(GLOBAL_RAW_KEY_SCANNER) ?? [];
  const uniqueLeaks = new Set<string>();

  for (const match of rawMatches) {
    if (!isAllowedMatch(match, allowPatterns)) {
      uniqueLeaks.add(match);
    }
  }

  return [...uniqueLeaks];
}

export async function assertNoRawTranslationKeys(
  page: Page,
  allowPatterns: ReadonlyArray<RegExp> = [],
): Promise<void> {
  const visibleText = await page.evaluate(() => document.body?.innerText ?? '');
  const matches = findRawTranslationKeys(visibleText, allowPatterns);

  expect(
    matches,
    `Detected untranslated raw i18n key(s) in visible DOM text: ${matches.join(', ')}`,
  ).toEqual([]);
}
