export interface HeadingItem {
    readonly level: number;
    readonly text: string;
    readonly id: string;
}

/**
 * Extracts Markdown headings for the outline drawer while ignoring lines inside fenced code blocks.
 */
export function parseMarkdownHeadings(mdContent: string): HeadingItem[] {
    if (!mdContent) return [];
    const lines = mdContent.split('\n');
    const result: HeadingItem[] = [];
    let inCodeBlock = false;
    const seenIds = new Map<string, number>();

    for (const line of lines) {
        const trimmed = line.trim();
        if (trimmed.startsWith('```') || trimmed.startsWith('~~~')) {
            inCodeBlock = !inCodeBlock;
            continue;
        }
        if (inCodeBlock) continue;

        const match = /^(#{1,6})\s+(\S.*)$/.exec(line);
        if (match) {
            const level = match[1].length;
            const text = match[2].trim().replace(/[*_`#]/g, '');
            let rawId = text.toLowerCase().replace(/[^\w\s-]/g, '').replace(/\s+/g, '-');
            if (!rawId) rawId = `heading-${result.length + 1}`;
            const count = seenIds.get(rawId) || 0;
            seenIds.set(rawId, count + 1);
            const id = count === 0 ? rawId : `${rawId}-${count}`;
            result.push({ level, text, id });
        }
    }
    return result;
}
