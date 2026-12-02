export const MARGIN = 16;
export const FAB_SIZE = 48;
export const MIN_VIEWPORT = 300;
export const DEFAULT_VIEWPORT_WIDTH = 1280;
export const DEFAULT_VIEWPORT_HEIGHT = 800;

export interface FloatingRatio {
    readonly rx: number;
    readonly ry: number;
}

export interface FloatingPoint {
    readonly x: number;
    readonly y: number;
}

export const DEFAULT_FLOATING_RATIO: FloatingRatio = { rx: 1, ry: 1 };

function clampUnit(value: number): number {
    if (!Number.isFinite(value)) return 1;
    return Math.max(0, Math.min(1, value));
}

function resolveSafeViewport(vw?: number, vh?: number): { safeVw: number; safeVh: number } {
    const hasWindow = typeof window !== 'undefined';
    const fallbackVw = hasWindow && window.innerWidth >= MIN_VIEWPORT ? window.innerWidth : DEFAULT_VIEWPORT_WIDTH;
    const fallbackVh = hasWindow && window.innerHeight >= MIN_VIEWPORT ? window.innerHeight : DEFAULT_VIEWPORT_HEIGHT;

    const resolvedVw = vw !== undefined && Number.isFinite(vw) ? vw : fallbackVw;
    const resolvedVh = vh !== undefined && Number.isFinite(vh) ? vh : fallbackVh;

    return {
        safeVw: Math.max(MIN_VIEWPORT, resolvedVw),
        safeVh: Math.max(MIN_VIEWPORT, resolvedVh),
    };
}

/**
 * Batasi koordinat FAB agar selalu berada di dalam viewport yang aman dan dapat dijangkau
 * (tidak pernah terdorong ke luar layar atau terpotong overflow container).
 */
export function clampFloatingPosition(
    pos: FloatingPoint,
    vw?: number,
    vh?: number
): FloatingPoint {
    const { safeVw, safeVh } = resolveSafeViewport(vw, vh);

    const rawX = Number.isFinite(pos?.x) ? pos.x : safeVw - FAB_SIZE - MARGIN;
    const rawY = Number.isFinite(pos?.y) ? pos.y : safeVh - FAB_SIZE - MARGIN;

    const x = Math.max(MARGIN, Math.min(safeVw - FAB_SIZE - MARGIN, rawX));
    const y = Math.max(MARGIN, Math.min(safeVh - FAB_SIZE - MARGIN, rawY));

    return { x, y };
}

/**
 * Konversi koordinat piksel FAB menjadi rasio ternormalisasi [0, 1] terhadap area gerak aman.
 */
export function pixelsToRatio(
    pos: FloatingPoint,
    vw?: number,
    vh?: number
): FloatingRatio {
    const { safeVw, safeVh } = resolveSafeViewport(vw, vh);
    const clamped = clampFloatingPosition(pos, safeVw, safeVh);
    const usableW = Math.max(1, safeVw - FAB_SIZE - 2 * MARGIN);
    const usableH = Math.max(1, safeVh - FAB_SIZE - 2 * MARGIN);

    return {
        rx: clampUnit((clamped.x - MARGIN) / usableW),
        ry: clampUnit((clamped.y - MARGIN) / usableH),
    };
}

/**
 * Konversi rasio ternormalisasi [0, 1] menjadi koordinat piksel ter-clamp untuk viewport tertentu.
 */
export function ratioToPixels(
    ratio: FloatingRatio,
    vw?: number,
    vh?: number
): FloatingPoint {
    const { safeVw, safeVh } = resolveSafeViewport(vw, vh);
    const rx = clampUnit(ratio?.rx);
    const ry = clampUnit(ratio?.ry);
    const usableW = Math.max(1, safeVw - FAB_SIZE - 2 * MARGIN);
    const usableH = Math.max(1, safeVh - FAB_SIZE - 2 * MARGIN);

    return clampFloatingPosition(
        {
            x: Math.round(MARGIN + rx * usableW),
            y: Math.round(MARGIN + ry * usableH),
        },
        safeVw,
        safeVh
    );
}

/**
 * Baca posisi FAB dari localStorage sekaligus melaporkan apakah terjadi migrasi dari format lama { x, y }.
 */
export function parseStoredFloatingRatioWithMigration(
    raw: string | null,
    vw?: number,
    vh?: number
): { ratio: FloatingRatio; migrated: boolean } {
    if (!raw) return { ratio: DEFAULT_FLOATING_RATIO, migrated: false };
    try {
        const parsed: unknown = JSON.parse(raw);
        if (typeof parsed !== 'object' || parsed === null) {
            return { ratio: DEFAULT_FLOATING_RATIO, migrated: false };
        }
        const record = parsed as Record<string, unknown>;
        if (typeof record.rx === 'number' && Number.isFinite(record.rx) && typeof record.ry === 'number' && Number.isFinite(record.ry)) {
            return {
                ratio: {
                    rx: clampUnit(record.rx),
                    ry: clampUnit(record.ry),
                },
                migrated: false,
            };
        }
        if (typeof record.x === 'number' && Number.isFinite(record.x) && typeof record.y === 'number' && Number.isFinite(record.y)) {
            return {
                ratio: pixelsToRatio({ x: record.x, y: record.y }, vw, vh),
                migrated: true,
            };
        }
    } catch {
        // Ignore corrupted localStorage data and fallback to default ratio
    }
    return { ratio: DEFAULT_FLOATING_RATIO, migrated: false };
}

/**
 * Baca posisi FAB dari localStorage dengan dukungan migrasi otomatis format piksel lama { x, y }
 * ke rasio ternormalisasi { rx, ry }.
 */
export function parseStoredFloatingRatio(
    raw: string | null,
    vw?: number,
    vh?: number
): FloatingRatio {
    return parseStoredFloatingRatioWithMigration(raw, vw, vh).ratio;
}
