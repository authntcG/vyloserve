// @ts-expect-error node:fs is available in Vitest runtime without @types/node in tsconfig.test.json
import fs from 'node:fs';
// @ts-expect-error node:path is available in Vitest runtime without @types/node in tsconfig.test.json
import path from 'node:path';
import { describe, expect, it } from 'vitest';

const NON_STANDARD_PX_REGEX = /\btext-\[(?:(?:9|10|11|12|13|14|15|17)(?:\.\d+)?|16\.\d+)px\]/g;
const TAILWIND_TEXT_SIZE_TOKEN_REGEX = /^text-(?:xs|sm|base|lg|xl|2xl)$/;
const CLASS_NAME_ATTR_REGEX = /\bclassName\s*=\s*/g;
const ICON_CLASS_NAME = 'material-symbols-outlined';

interface ClassNameBlock {
    raw: string;
    staticOnly: string;
    startOffset: number;
    line: number;
}

/**
 * Menghitung nomor baris 1-based dari indeks karakter pada teks sumber.
 */
function getLineNumber(content: string, offset: number): number {
    let line = 1;
    for (let i = 0; i < offset && i < content.length; i += 1) {
        if (content[i] === '\n') {
            line += 1;
        }
    }
    return line;
}

/**
 * Membaca string literal bertanda kutip (`"` atau `'`) mulai dari indeks pembuka.
 */
function readQuotedLiteral(content: string, openQuoteIndex: number, quote: string): { text: string; endIndex: number } {
    let text = '';
    let i = openQuoteIndex + 1;
    while (i < content.length) {
        const ch = content[i];
        if (ch === '\\' && i + 1 < content.length) {
            text += ch + content[i + 1];
            i += 2;
            continue;
        }
        if (ch === quote) {
            return { text, endIndex: i + 1 };
        }
        text += ch;
        i += 1;
    }
    return { text, endIndex: content.length };
}

/**
 * Melewati isi ekspresi `${...}` di dalam template literal secara seimbang.
 */
function skipTemplateExpression(content: string, exprStartIndex: number): number {
    let depth = 1;
    let i = exprStartIndex;
    while (i < content.length && depth > 0) {
        const ch = content[i];
        if (ch === '\'' || ch === '"') {
            i = readQuotedLiteral(content, i, ch).endIndex;
            continue;
        }
        if (ch === '`') {
            i = readTemplateLiteral(content, i).endIndex;
            continue;
        }
        if (ch === '{') {
            depth += 1;
        } else if (ch === '}') {
            depth -= 1;
        }
        i += 1;
    }
    return i;
}

/**
 * Membaca template literal `` `...` `` dan memisahkan bagian statis dari `${...}`.
 */
function readTemplateLiteral(
    content: string,
    openTickIndex: number,
): { raw: string; staticOnly: string; endIndex: number } {
    let raw = '';
    let staticOnly = '';
    let i = openTickIndex + 1;

    while (i < content.length) {
        const ch = content[i];
        if (ch === '\\' && i + 1 < content.length) {
            const escaped = ch + content[i + 1];
            raw += escaped;
            staticOnly += escaped;
            i += 2;
            continue;
        }
        if (ch === '`') {
            return { raw, staticOnly, endIndex: i + 1 };
        }
        if (ch === '$' && content[i + 1] === '{') {
            const exprEnd = skipTemplateExpression(content, i + 2);
            raw += content.slice(i, exprEnd);
            staticOnly += ' ';
            i = exprEnd;
            continue;
        }
        raw += ch;
        staticOnly += ch;
        i += 1;
    }

    return { raw, staticOnly, endIndex: content.length };
}

/**
 * Mengekstrak seluruh nilai atribut `className="..."`, `className='...'`,
 * atau `className={`...`}` (termasuk multi-baris) dari teks TSX/TS.
 */
function extractClassNameBlocks(content: string): ClassNameBlock[] {
    const blocks: ClassNameBlock[] = [];
    CLASS_NAME_ATTR_REGEX.lastIndex = 0;

    let match: RegExpExecArray | null;
    while ((match = CLASS_NAME_ATTR_REGEX.exec(content)) !== null) {
        let cursor = match.index + match[0].length;
        const firstChar = content[cursor];

        if (firstChar === '"' || firstChar === '\'') {
            const { text, endIndex } = readQuotedLiteral(content, cursor, firstChar);
            blocks.push({
                raw: text,
                staticOnly: text,
                startOffset: cursor + 1,
                line: getLineNumber(content, match.index),
            });
            CLASS_NAME_ATTR_REGEX.lastIndex = endIndex;
            continue;
        }

        if (firstChar !== '{') {
            continue;
        }

        cursor += 1;
        while (cursor < content.length && /\s/.test(content[cursor])) {
            cursor += 1;
        }

        const innerChar = content[cursor];
        if (innerChar === '"' || innerChar === '\'') {
            const { text, endIndex } = readQuotedLiteral(content, cursor, innerChar);
            blocks.push({
                raw: text,
                staticOnly: text,
                startOffset: cursor + 1,
                line: getLineNumber(content, match.index),
            });
            CLASS_NAME_ATTR_REGEX.lastIndex = endIndex;
        } else if (innerChar === '`') {
            const { raw, staticOnly, endIndex } = readTemplateLiteral(content, cursor);
            blocks.push({
                raw,
                staticOnly,
                startOffset: cursor + 1,
                line: getLineNumber(content, match.index),
            });
            CLASS_NAME_ATTR_REGEX.lastIndex = endIndex;
        }
    }

    return blocks;
}

/**
 * Mengumpulkan seluruh path file `.ts` dan `.tsx` secara rekursif dari direktori target.
 */
export function collectSourceFiles(dir: string): string[] {
    const entries = fs.readdirSync(dir, { withFileTypes: true }) as Array<{
        name: string;
        isDirectory: () => boolean;
        isFile: () => boolean;
    }>;
    const files: string[] = [];

    for (const entry of entries) {
        if (entry.name === 'node_modules') {
            continue;
        }
        const fullPath = path.join(dir, entry.name);
        if (entry.isDirectory()) {
            files.push(...collectSourceFiles(fullPath));
        } else if (entry.isFile() && /\.(?:ts|tsx)$/.test(entry.name)) {
            files.push(fullPath);
        }
    }

    return files.sort();
}

/**
 * Mendeteksi kelas ukuran font pixel non-standar (`text-[9..17]px`, termasuk desimal kecuali `16px`)
 * di dalam atribut `className` di luar elemen ikon `material-symbols-outlined`.
 */
export function findNonStandardTypographyViolations(filePath: string, content: string): string[] {
    const violations: string[] = [];

    for (const block of extractClassNameBlocks(content)) {
        if (block.raw.includes(ICON_CLASS_NAME)) {
            continue;
        }

        NON_STANDARD_PX_REGEX.lastIndex = 0;
        let pxMatch: RegExpExecArray | null;
        while ((pxMatch = NON_STANDARD_PX_REGEX.exec(block.raw)) !== null) {
            const line = getLineNumber(content, block.startOffset + pxMatch.index);
            violations.push(`${filePath}:${line}: non-standard typography class "${pxMatch[0]}"`);
        }
    }

    return violations;
}

/**
 * Mendeteksi dua kelas skala ukuran font Tailwind berbeda (`text-xs`..`text-2xl`)
 * tanpa prefix (`sm:`, `hover:`, dll.) di dalam satu `className` statis yang sama.
 */
export function findConflictingTextSizeViolations(filePath: string, content: string): string[] {
    const violations: string[] = [];

    for (const block of extractClassNameBlocks(content)) {
        const tokens = block.staticOnly.split(/\s+/).filter(Boolean);
        const foundSizes = new Set<string>();

        for (const token of tokens) {
            if (TAILWIND_TEXT_SIZE_TOKEN_REGEX.test(token)) {
                foundSizes.add(token);
            }
        }

        if (foundSizes.size >= 2) {
            violations.push(
                `${filePath}:${block.line}: conflicting text size classes (${[...foundSizes].join(', ')})`,
            );
        }
    }

    return violations;
}

describe('typography guard helpers', () => {
    it('ignores multi-line JSX material-symbols-outlined icons with text-[Npx]', () => {
        const sample = `
            export function IconSample({ active }: { active: boolean }) {
                return (
                    <div>
                        <span
                            aria-hidden="true"
                            className="material-symbols-outlined text-[15px] text-primary shrink-0"
                            title="Terminal"
                        >
                            terminal
                        </span>
                        <span
                            className={\`
                                material-symbols-outlined
                                \${active ? 'text-[14px]' : 'text-[13px]'}
                                text-amber-500
                            \`}
                        >
                            bolt
                        </span>
                    </div>
                );
            }
        `;

        expect(findNonStandardTypographyViolations('Sample.tsx', sample)).toEqual([]);
    });

    it('detects conflicting static Tailwind text size classes while allowing prefixed variants and ternaries', () => {
        const sample = `
            export function ConflictSample({ isCompact }: { isCompact: boolean }) {
                return (
                    <div>
                        <div className="text-sm text-slate-700 font-mono text-xs p-2">bad</div>
                        <div className="text-xs sm:text-sm md:text-base hover:text-lg">responsive ok</div>
                        <div className={\`px-2 \${isCompact ? 'text-xs' : 'text-sm'} text-slate-500\`}>ternary ok</div>
                    </div>
                );
            }
        `;

        const violations = findConflictingTextSizeViolations('ConflictSample.tsx', sample);
        expect(violations).toHaveLength(1);
        expect(violations[0]).toContain('text-sm, text-xs');
    });

    it('detects non-icon text-[11px] and other non-standard px sizes while allowing standard scale classes', () => {
        const sample = `
            export function NonStandardSample({ highlight }: { highlight: boolean }) {
                return (
                    <div>
                        <p className="text-[11px] text-slate-500">bad 11px</p>
                        <span
                            className={\`
                                px-2 py-1
                                \${highlight ? 'text-[10px]' : 'text-xs'}
                            \`}
                        >
                            bad 10px
                        </span>
                        <p className="text-xs text-slate-600">ok xs</p>
                        <span className="text-[16px]">ok 16px</span>
                    </div>
                );
            }
        `;

        const violations = findNonStandardTypographyViolations('NonStandardSample.tsx', sample);
        expect(violations).toHaveLength(2);
        expect(violations[0]).toContain('text-[11px]');
        expect(violations[1]).toContain('text-[10px]');
    });

    it('detects decimal non-standard px sizes such as text-[10.5px] and text-[16.5px]', () => {
        const sample = `
            export function DecimalSample() {
                return (
                    <div>
                        <span className="text-[10.5px]">bad 10.5px</span>
                        <span className="text-[9.5px]">bad 9.5px</span>
                        <span className="text-[16.5px]">bad 16.5px</span>
                        <span className="text-[16px]">ok 16px</span>
                    </div>
                );
            }
        `;

        const violations = findNonStandardTypographyViolations('DecimalSample.tsx', sample);
        expect(violations).toHaveLength(3);
        expect(violations[0]).toContain('text-[10.5px]');
        expect(violations[1]).toContain('text-[9.5px]');
        expect(violations[2]).toContain('text-[16.5px]');
    });

    it('collectSourceFiles returns .ts and .tsx files from frontend/src', () => {
        // @ts-expect-error __dirname is injected by Vitest/Node CJS interop
        const srcDir = path.resolve(__dirname, '../src');
        const files = collectSourceFiles(srcDir);

        expect(files.length).toBeGreaterThan(0);
        expect(files.every((file) => /\.(?:ts|tsx)$/.test(file))).toBe(true);
    });
});

describe('typography scale consistency across frontend/src', () => {
    // @ts-expect-error __dirname is injected by Vitest/Node CJS interop
    const srcDir = path.resolve(__dirname, '../src');
    const sourceFiles = collectSourceFiles(srcDir);

    it('uses no non-standard text-[Npx] classes outside material-symbols-outlined icons', () => {
        const violations = sourceFiles.flatMap((file) => {
            const content = fs.readFileSync(file, 'utf-8');
            const relativePath = path.relative(srcDir, file).replace(/\\/g, '/');
            return findNonStandardTypographyViolations(relativePath, content);
        });

        expect(violations, `Ditemukan pelanggaran skala tipografi:\n${violations.join('\n')}`).toEqual([]);
    });

    it('has no conflicting Tailwind text size scale classes in the same static className', () => {
        const violations = sourceFiles.flatMap((file) => {
            const content = fs.readFileSync(file, 'utf-8');
            const relativePath = path.relative(srcDir, file).replace(/\\/g, '/');
            return findConflictingTextSizeViolations(relativePath, content);
        });

        expect(violations, `Ditemukan konflik kelas ukuran teks:\n${violations.join('\n')}`).toEqual([]);
    });
});
