export type SidebarDensity = 'normal' | 'compact';

export function normalizeSidebarDensity(value: unknown): SidebarDensity {
    return value === 'compact' ? 'compact' : 'normal';
}
