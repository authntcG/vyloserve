import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import userEvent from '@testing-library/user-event';
import { render, screen } from '../../test-utils';
import EnvironmentSummaryStrip from '../../../src/menu/dashboard/components/EnvironmentSummaryStrip';
import { resolveCardConfigs } from '../../../src/menu/dashboard/utils/summaryStrip';
import {
    useDashboard,
    type DashboardSummary,
    type ServiceStatus,
} from '../../../src/context/DashboardContext';

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string) => key,
    }),
}));

vi.mock('../../../src/context/DashboardContext', () => ({
    useDashboard: vi.fn(),
}));

const mockedUseDashboard = vi.mocked(useDashboard);

const baseStatus: ServiceStatus = {
    apache: false,
    php: false,
    database: false,
    cpu_load: 10,
    ram_usage: 30,
};

const safeSummary: DashboardSummary = {
    ports: { total_listening: 4, conflicts: [] },
    ssl: { ca_installed: true },
    projects_count: 3,
    tunnels: { active_count: 0 },
    mail: { unread_count: 0 },
    webhooks: { event_count: 0 },
};

function setupDashboardMock(overrides: Record<string, unknown> = {}) {
    mockedUseDashboard.mockReturnValue({
        projects: [],
        status: baseStatus,
        summary: safeSummary,
        cpuHistory: [],
        ramHistory: [],
        diskReadHistory: [],
        diskWriteHistory: [],
        apacheVersions: ['2.4.62'],
        selectedApache: '2.4.62',
        phpInstances: [{ id: 'php1', version: '8.3', status: 'stopped' }],
        selectedPhp: ['8.3'],
        dbInstances: [{ id: 'db1', name: 'MariaDB', status: 'stopped' }],
        selectedDb: ['db1'],
        includedServices: { apache: true, php: true, database: false },
        isGlobalLoading: false,
        isLoadingProjects: false,
        isLoadingSummary: false,
        isTogglingAll: null,
        canStart: true,
        canStop: false,
        setSelectedApache: vi.fn(),
        togglePhpSelection: vi.fn(),
        toggleDbSelection: vi.fn(),
        handleTogglePhpIncluded: vi.fn(),
        handleToggleDbIncluded: vi.fn(),
        setIncludedServices: vi.fn(),
        handleToggleAll: vi.fn(),
        handleOpenBrowser: vi.fn(),
        handleOpenDir: vi.fn(),
        fetchServicesStatus: vi.fn(),
        fetchRecentProjects: vi.fn(),
        refreshSummary: vi.fn(),
        ...overrides,
    } as ReturnType<typeof useDashboard>);
}

describe('EnvironmentSummaryStrip', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setupDashboardMock();
    });

    afterEach(() => {
        document.body.innerHTML = '';
        vi.restoreAllMocks();
    });

    it('renders 4 SkeletonCards when global or summary loading is active', () => {
        setupDashboardMock({ isGlobalLoading: true });
        render(<EnvironmentSummaryStrip />);
        expect(screen.getAllByRole('status')).toHaveLength(4);
        expect(screen.queryByRole('button')).not.toBeInTheDocument();

        setupDashboardMock({ isGlobalLoading: false, isLoadingSummary: true });
        render(<EnvironmentSummaryStrip />);
        expect(screen.getAllByRole('status').length).toBeGreaterThanOrEqual(4);
    });

    it('renders 4 telemetry cards with accurate badge variants for warning/success/safe states', () => {
        setupDashboardMock({
            status: { ...baseStatus, apache: true, php: false, database: false },
            summary: {
                ports: {
                    total_listening: 6,
                    conflicts: [{ port: 80, process_name: 'nginx.exe' }],
                },
                ssl: { ca_installed: false },
                projects_count: 5,
                tunnels: { active_count: 2 },
                mail: { unread_count: 1 },
                webhooks: { event_count: 4 },
            },
        });

        render(<EnvironmentSummaryStrip />);

        const buttons = screen.getAllByRole('button');
        expect(buttons).toHaveLength(4);

        const badges = screen.getAllByTestId('status-badge');
        expect(badges).toHaveLength(4);

        // Card 1: Services partial (1/3 running) -> warning
        expect(badges[0]).toHaveTextContent('dashboard.strip_status_partial');
        expect(badges[0].className).toContain('bg-amber-500/10');

        // Card 2: Port conflict -> warning
        expect(badges[1]).toHaveTextContent('dashboard.strip_ports_conflict');
        expect(badges[1].className).toContain('bg-amber-500/10');

        // Card 3: SSL CA missing -> warning
        expect(badges[2]).toHaveTextContent('dashboard.strip_ssl_missing');
        expect(badges[2].className).toContain('bg-amber-500/10');

        // Card 4: Tunnel live -> success
        expect(badges[3]).toHaveTextContent('dashboard.strip_tunnels_live');
        expect(badges[3].className).toContain('bg-emerald-500/10');
    });

    it('renders safe/all-running variants and graceful fallback when summary is null', () => {
        setupDashboardMock({
            status: { ...baseStatus, apache: true, php: true, database: true },
            summary: safeSummary,
        });

        const { rerender } = render(<EnvironmentSummaryStrip />);
        let badges = screen.getAllByTestId('status-badge');
        expect(badges[0].className).toContain('bg-emerald-500/10'); // all 3 running -> success
        expect(badges[1].className).toContain('bg-emerald-500/10'); // ports clear -> success
        expect(badges[2].className).toContain('bg-emerald-500/10'); // ssl trusted -> success
        expect(badges[3].className).toContain('bg-slate-100');      // tunnels idle -> neutral

        setupDashboardMock({
            status: baseStatus,
            summary: null,
        });
        rerender(<EnvironmentSummaryStrip />);
        badges = screen.getAllByTestId('status-badge');
        expect(badges[0].className).toContain('bg-slate-100'); // stopped -> neutral
        expect(badges[1].className).toContain('bg-slate-100'); // ports unavailable -> neutral
        expect(badges[2].className).toContain('bg-slate-100'); // ssl unavailable -> neutral
        expect(badges[3].className).toContain('bg-slate-100'); // tunnels idle -> neutral
    });

    it('scrolls to #global-control-panel when clicking Card 1 if >=1 engine is installed, else navigates to apache', async () => {
        const user = userEvent.setup();
        const target = document.createElement('div');
        target.id = 'global-control-panel';
        const scrollIntoViewMock = vi.fn();
        target.scrollIntoView = scrollIntoViewMock;
        document.body.appendChild(target);

        const navListener = vi.fn();
        window.addEventListener('vylo_navigate_menu', navListener);

        setupDashboardMock({
            apacheVersions: ['2.4.62'],
            phpInstances: [],
            dbInstances: [],
        });
        const { rerender } = render(<EnvironmentSummaryStrip />);

        await user.click(screen.getAllByRole('button')[0]);
        expect(scrollIntoViewMock).toHaveBeenCalledWith({ behavior: 'smooth', block: 'start' });
        expect(navListener).not.toHaveBeenCalled();

        // Now with all engines empty -> navigates to 'apache'
        setupDashboardMock({
            apacheVersions: [],
            phpInstances: [],
            dbInstances: [],
        });
        rerender(<EnvironmentSummaryStrip />);

        await user.click(screen.getAllByRole('button')[0]);
        expect(navListener).toHaveBeenCalledTimes(1);
        expect((navListener.mock.calls[0][0] as CustomEvent).detail).toEqual({ menu: 'apache' });

        window.removeEventListener('vylo_navigate_menu', navListener);
    });

    it('dispatches correct vylo_navigate_menu targets for Cards 2, 3, and 4 routing priority', async () => {
        const user = userEvent.setup();
        const dispatchedMenus: string[] = [];
        const navListener = (e: Event) => {
            dispatchedMenus.push((e as CustomEvent<{ menu: string }>).detail.menu);
        };
        window.addEventListener('vylo_navigate_menu', navListener);

        // Case A: tunnels active_count > 0 -> 'tunnels'
        setupDashboardMock({
            summary: {
                ...safeSummary,
                tunnels: { active_count: 1 },
                webhooks: { event_count: 3 },
                mail: { unread_count: 0 },
            },
        });
        const { rerender } = render(<EnvironmentSummaryStrip />);

        const buttons = screen.getAllByRole('button');
        await user.click(buttons[1]); // Card 2 -> port-manager
        await user.click(buttons[2]); // Card 3 -> projects
        await user.click(buttons[3]); // Card 4 -> tunnels
        expect(dispatchedMenus).toEqual(['port-manager', 'projects', 'tunnels']);

        // Case B: tunnels === 0, webhooks > 0, mail === 0 -> 'webhook-inspector'
        dispatchedMenus.length = 0;
        setupDashboardMock({
            summary: {
                ...safeSummary,
                tunnels: { active_count: 0 },
                webhooks: { event_count: 2 },
                mail: { unread_count: 0 },
            },
        });
        rerender(<EnvironmentSummaryStrip />);
        await user.click(screen.getAllByRole('button')[3]);
        expect(dispatchedMenus).toEqual(['webhook-inspector']);

        // Case C: tunnels === 0, webhooks > 0, mail > 0 -> 'mail-sandbox' (default when mail unread > 0)
        dispatchedMenus.length = 0;
        setupDashboardMock({
            summary: {
                ...safeSummary,
                tunnels: { active_count: 0 },
                webhooks: { event_count: 2 },
                mail: { unread_count: 1 },
            },
        });
        rerender(<EnvironmentSummaryStrip />);
        await user.click(screen.getAllByRole('button')[3]);
        expect(dispatchedMenus).toEqual(['mail-sandbox']);

        // Case D: all 0 -> 'mail-sandbox'
        dispatchedMenus.length = 0;
        setupDashboardMock({ summary: safeSummary });
        rerender(<EnvironmentSummaryStrip />);
        await user.click(screen.getAllByRole('button')[3]);
        expect(dispatchedMenus).toEqual(['mail-sandbox']);

        window.removeEventListener('vylo_navigate_menu', navListener);
    });

    it('exposes resolveCardConfigs with accessible labels and clean card config objects', () => {
        const navigateSpy = vi.fn();
        const scrollSpy = vi.fn();
        const configs = resolveCardConfigs({
            status: baseStatus,
            summary: {
                ...safeSummary,
                tunnels: { active_count: 0 },
                mail: { unread_count: 3 },
                webhooks: { event_count: 0 },
            },
            apacheVersions: [],
            phpInstances: [],
            dbInstances: [],
            projects: [],
            t: (key) => key,
            onNavigateMenu: navigateSpy,
            onScrollToControlPanel: scrollSpy,
        });

        expect(configs).toHaveLength(4);
        configs.forEach((card) => {
            expect(card.ariaLabel).toBeTruthy();
            expect(card.title).toBeTruthy();
            expect(card.badgeText).toBeTruthy();
        });
        expect(configs[3].badgeVariant).toBe('info');
    });
});
