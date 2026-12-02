// @ts-expect-error node:fs is available in Vitest runtime without @types/node in tsconfig.test.json
import fs from 'node:fs';
// @ts-expect-error node:path is available in Vitest runtime without @types/node in tsconfig.test.json
import path from 'node:path';
import { describe, expect, it } from 'vitest';

// @ts-expect-error __dirname is injected by Vitest/Node CJS interop
const indexCss = fs.readFileSync(path.resolve(__dirname, '../src/index.css'), 'utf-8');

describe('themeStyles (VyloVault UI Unification)', () => {
  it('defines all glass surface classes and reduced-transparency fallback', () => {
    for (const cls of [
      '.glass-canvas',
      '.glass-panel',
      '.glass-card',
      '.glass-strip',
      '.glass-modal',
      '.tactile-field-card',
    ]) {
      expect(indexCss).toContain(cls);
    }
    expect(indexCss).toContain('@media (prefers-reduced-transparency: reduce)');
  });

  it('configures vyloserve-dark with VyloVault obsidian & indigo palette', () => {
    const match = indexCss.match(/\[data-theme="vyloserve-dark"\]\s*\{([^}]+)\}/);
    expect(match).not.toBeNull();
    const block = match![1];
    expect(block).toContain('--theme-primary: #6366f1');
    expect(block).toContain('--theme-slate-950: #0b0e14');
    expect(block).toContain('--theme-slate-900: #131822');
    expect(block).toContain('--theme-slate-800: #1b2230');
  });

  it('configures vyloserve-light with indigo-600 primary', () => {
    const match = indexCss.match(/\[data-theme="vyloserve-light"\]\s*\{([^}]+)\}/);
    expect(match).not.toBeNull();
    expect(match![1]).toContain('--theme-primary: #4f46e5');
  });

  it('disables backdrop-filter and background-image for high-contrast and XP themes', () => {
    for (const theme of [
      'high-contrast-dark',
      'high-contrast-light',
      'xp-luna-light',
      'xp-zune-dark',
    ]) {
      expect(indexCss).toContain(`[data-theme="${theme}"] .glass-canvas`);
      expect(indexCss).toContain(`[data-theme="${theme}"] .glass-panel`);
      expect(indexCss).toContain(`[data-theme="${theme}"] .glass-modal`);
    }
    expect(indexCss).toMatch(/backdrop-filter:\s*none/);
    expect(indexCss).toMatch(/background-image:\s*none/);
  });

  it('places all @import rules before @plugin and wraps third-party CSS in layer(base)', () => {
    const pluginMatch = indexCss.match(/^@plugin\b/m);
    expect(pluginMatch).not.toBeNull();
    const pluginIdx = pluginMatch!.index!;

    const importLines = indexCss
      .split('\n')
      .map((line: string) => ({ line: line.trim(), pos: indexCss.indexOf(line) }))
      .filter(({ line }: { line: string }) => line.startsWith('@import'));

    expect(importLines.length).toBeGreaterThanOrEqual(3);
    for (const item of importLines) {
      expect(item.pos).toBeLessThan(pluginIdx);
      if (!item.line.includes('"tailwindcss"')) {
        expect(item.line).toContain('layer(base)');
      }
    }
  });

  it('defines --theme-surface on all 15 theme blocks and configures solarized-light canvas contrast', () => {
    const themes = [
      'vyloserve-dark',
      'vyloserve-light',
      'darcula-dark',
      'solarized-dark',
      'solarized-light',
      'high-contrast-dark',
      'high-contrast-light',
      'monokai-dark',
      'dracula-dark',
      'nord-dark',
      'xp-luna-light',
      'xp-zune-dark',
      'catppuccin-dark',
      'tokyo-night-dark',
      'gruvbox-dark',
    ];
    for (const theme of themes) {
      const match = indexCss.match(new RegExp(`\\[data-theme="${theme}"\\]\\s*\\{([^}]+)\\}`));
      expect(match, `Missing theme block for ${theme}`).not.toBeNull();
      expect(match![1], `Missing --theme-surface in ${theme}`).toContain('--theme-surface:');
    }

    const solarizedLight = indexCss.match(/\[data-theme="solarized-light"\]\s*\{([^}]+)\}/);
    expect(solarizedLight![1]).toContain('--theme-surface: #fdf6e3');

    const solarizedCanvas = indexCss.match(/\[data-theme="solarized-light"\]\s+\.glass-canvas\s*\{([^}]+)\}/);
    expect(solarizedCanvas).not.toBeNull();
    expect(solarizedCanvas![1]).toMatch(/var\(--theme-slate-100\)|#eee8d5/);
  });

  it('uses dynamic theme tokens for .glass-canvas ambient glow instead of hardcoded indigo/emerald rgba', () => {
    const canvasMatch = indexCss.match(/\.glass-canvas\s*\{([^}]+)\}/);
    expect(canvasMatch).not.toBeNull();
    const block = canvasMatch![1];
    expect(block).toContain('var(--theme-primary');
    expect(block).toContain('var(--theme-emerald-500');
    expect(block).not.toContain('rgba(99, 102, 241');
    expect(block).not.toContain('rgba(16, 185, 129');
  });

  it('keeps .glass-modal, .glass-card, .glass-strip, and .tactile-field-card flat without blur or inner bevel', () => {
    for (const cls of ['.glass-modal', '.glass-card', '.glass-strip', '.tactile-field-card']) {
      const escaped = cls.replace('.', '\\.');
      const matches = [...indexCss.matchAll(new RegExp(`(?:^|\\n)\\s*(?::where\\(html:not\\(\\.dark\\)\\)\\s+)?${escaped}\\s*\\{([^}]+)\\}`, 'g'))];
      expect(matches.length, `Missing rule for ${cls}`).toBeGreaterThanOrEqual(1);
      for (const m of matches) {
        expect(m[1], `${cls} must not contain backdrop-filter`).not.toContain('backdrop-filter');
        expect(m[1], `${cls} must not contain inset 0 1px 0`).not.toContain('inset 0 1px 0');
      }
    }

    const modalMatch = indexCss.match(/(?:^|\n)\s*\.glass-modal\s*\{([^}]+)\}/);
    expect(modalMatch![1]).toContain('var(--theme-surface');
  });

  it('uses color-mix(--theme-surface) for .glass-panel and .glass-overlay without inner bevel or hardcoded slate rgba', () => {
    for (const cls of ['.glass-panel', '.glass-overlay']) {
      const escaped = cls.replace('.', '\\.');
      const match = indexCss.match(new RegExp(`(?:^|\\n)\\s*${escaped}\\s*\\{([^}]+)\\}`));
      expect(match, `Missing rule for ${cls}`).not.toBeNull();
      const block = match![1];
      expect(block).toContain('color-mix(');
      expect(block).toContain('var(--theme-surface');
      expect(block).not.toContain('inset 0 1px 0');
      expect(block).not.toContain('rgba(15, 23, 42');
      expect(block).not.toContain('rgba(19, 24, 34');
    }
  });

  it('defines .glass-backdrop and disables blur on .glass-overlay and .glass-backdrop in reduced-transparency and solid themes', () => {
    expect(indexCss).toContain('.glass-backdrop');
    expect(indexCss).toContain('.glass-overlay');

    const reducedBlock = indexCss.match(/@media\s*\(prefers-reduced-transparency:\s*reduce\)\s*\{([\s\S]*?)\n\}/);
    expect(reducedBlock).not.toBeNull();
    expect(reducedBlock![1]).toContain('.glass-overlay');
    expect(reducedBlock![1]).toContain('.glass-backdrop');
    expect(reducedBlock![1]).toContain('.glass-panel');

    for (const theme of [
      'high-contrast-dark',
      'high-contrast-light',
      'xp-luna-light',
      'xp-zune-dark',
    ]) {
      expect(indexCss).toContain(`[data-theme="${theme}"] .glass-overlay`);
      expect(indexCss).toContain(`[data-theme="${theme}"] .glass-backdrop`);
    }
  });

  it('preserves XP button bevel on .bg-primary for xp-luna-light and xp-zune-dark', () => {
    const lunaPrimary = indexCss.match(/\[data-theme="xp-luna-light"\]\s+\.bg-primary\s*\{([^}]+)\}/);
    const zunePrimary = indexCss.match(/\[data-theme="xp-zune-dark"\]\s+\.bg-primary\s*\{([^}]+)\}/);
    expect(lunaPrimary).not.toBeNull();
    expect(zunePrimary).not.toBeNull();
    expect(lunaPrimary![1]).toContain('inset 0 1px 0');
    expect(zunePrimary![1]).toContain('inset 0 1px 0');
  });

  it('uses :where(html:not(.dark)) so theme and reduced-transparency overrides win on CSS specificity', () => {
    expect(indexCss).not.toMatch(/(?<!:where\()html:not\(\.dark\)/);
    expect(indexCss).toContain(':where(html:not(.dark)) .glass-canvas');
    expect(indexCss).toContain(':where(html:not(.dark)) .glass-panel');
    expect(indexCss).toContain(':where(html:not(.dark)) .glass-overlay');
  });

  it('places .glass-* surface rules inside @layer components so Tailwind @layer utilities border-* accents win', () => {
    const layerComponentsMatch = indexCss.match(/@layer\s+components\s*\{([\s\S]*)\}\s*$/);
    expect(layerComponentsMatch).not.toBeNull();
    const layerBody = layerComponentsMatch![1];
    for (const cls of ['.glass-canvas', '.glass-panel', '.glass-modal', '.glass-overlay', '.glass-backdrop']) {
      expect(layerBody).toContain(cls);
    }
  });
});
