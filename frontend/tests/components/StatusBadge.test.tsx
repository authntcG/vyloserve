import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import StatusBadge, { getStatusTheme } from '../../src/components/StatusBadge';

describe('StatusBadge', () => {
    it('returns null when status is empty', () => {
        const { container } = render(<StatusBadge status={null as any} />);
        expect(container.firstChild).toBeNull();
    });

    it.each([
        { status: 'running', expectedClass: 'text-emerald-600' },
        { status: 'error', expectedClass: 'text-red-800' },
        { status: 'native', expectedClass: 'text-primary' },
        { status: 'stopped', expectedClass: 'text-slate-800' },
    ])('renders $status status with $expectedClass theme', ({ status, expectedClass }) => {
        render(<StatusBadge status={status} />);
        const badge = screen.getByTestId('status-badge');
        expect(badge).toHaveTextContent(status);
        expect(badge).toHaveClass(expectedClass);
    });

    it('helper getStatusTheme matches variants correctly', () => {
        expect(getStatusTheme('ACTIVE').dot).toBe('bg-emerald-500');
        expect(getStatusTheme('Aktif').dot).toBe('bg-emerald-500');
        expect(getStatusTheme('FAILED').dot).toBe('bg-red-500');
        expect(getStatusTheme('SYSTEM').dot).toBe('bg-primary');
        expect(getStatusTheme('OTHER').dot).toBe('bg-slate-400');
    });

    it('renders warning amber style when variant="warning" even with Indonesian text', () => {
        render(<StatusBadge status="Konflik" variant="warning" />);
        const badge = screen.getByText('Konflik').closest('span');
        expect(badge).toHaveClass('text-amber-600');
        expect(badge).toHaveClass('bg-amber-500/10');
        expect(badge).toHaveClass('border-amber-500/20');
    });

    it('preserves backward-compatible substring matching when variant is omitted', () => {
        render(<StatusBadge status="Running" />);
        expect(screen.getByText('Running').closest('span')).toHaveClass('text-emerald-600');
    });

    it.each([
        { variant: 'success' as const, status: 'Error Label', expectedBadge: 'text-emerald-600', expectedDot: 'bg-emerald-500' },
        { variant: 'warning' as const, status: 'Running Label', expectedBadge: 'text-amber-600', expectedDot: 'bg-amber-500' },
        { variant: 'danger' as const, status: 'Aktif Label', expectedBadge: 'text-red-800', expectedDot: 'bg-red-500' },
        { variant: 'info' as const, status: 'Terhenti', expectedBadge: 'text-primary', expectedDot: 'bg-primary' },
        { variant: 'neutral' as const, status: 'Running', expectedBadge: 'text-slate-800', expectedDot: 'bg-slate-400' },
    ])('prioritizes explicit variant="$variant" over statusText substring matching', ({ variant, status, expectedBadge, expectedDot }) => {
        render(<StatusBadge status={status} variant={variant} />);
        const badge = screen.getByTestId('status-badge');
        expect(badge).toHaveClass(expectedBadge);
        expect(getStatusTheme(status, variant).dot).toBe(expectedDot);
    });
});
