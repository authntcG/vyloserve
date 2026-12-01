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
});
