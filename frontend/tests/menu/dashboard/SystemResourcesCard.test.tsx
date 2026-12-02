import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen } from '../../test-utils';
import SystemResourcesCard from '../../../src/menu/dashboard/components/SystemResourcesCard';
import GlobalControlPanel from '../../../src/menu/dashboard/components/GlobalControlPanel';
import {
    useDashboard,
    type ServiceStatus,
} from '../../../src/context/DashboardContext';

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, opts?: Record<string, unknown>) => {
            if (key === 'dashboard.disk_free_detail' && opts) {
                return `${opts.free} GB free / ${opts.total} GB`;
            }
            return key;
        },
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
    cpu_load: 25,
    ram_usage: 65,
};

function setupDashboardMock(overrides: Record<string, unknown> = {}) {
    mockedUseDashboard.mockReturnValue({
        projects: [],
        status: baseStatus,
        summary: null,
        cpuHistory: [10, 20, 25],
        ramHistory: [60, 62, 65],
        apacheVersions: ['2.4.62'],
        selectedApache: '2.4.62',
        phpInstances: [],
        selectedPhp: [],
        dbInstances: [],
        selectedDb: [],
        includedServices: { apache: true, php: false, database: false },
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

describe('SystemResourcesCard', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setupDashboardMock();
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('renders loading skeletons when isGlobalLoading is true', () => {
        setupDashboardMock({ isGlobalLoading: true });
        render(<SystemResourcesCard />);

        const status = screen.getByRole('status');
        expect(status).toHaveAttribute('aria-busy', 'true');
        expect(screen.queryByText('dashboard.cpu_load')).not.toBeInTheDocument();
    });

    it('renders RAM GB capacity and Disk Usage ProgressBar when metrics are available', () => {
        setupDashboardMock({
            status: {
                ...baseStatus,
                ram_usage: 65,
                ram_used_gb: 10.4,
                ram_total_gb: 16.0,
                disk_usage: 72.5,
                disk_free_gb: 120.4,
                disk_total_gb: 350.0,
            },
        });

        const { container } = render(<SystemResourcesCard />);

        expect(screen.getByText('25%')).toBeInTheDocument();
        expect(screen.getByText('65%')).toBeInTheDocument();
        expect(screen.getByText('10.4 / 16.0 GB')).toBeInTheDocument();
        expect(screen.getByText('dashboard.disk_usage')).toBeInTheDocument();
        expect(screen.getByText('72.5%')).toBeInTheDocument();
        expect(screen.getByText('120.4 GB free / 350.0 GB')).toBeInTheDocument();

        const progressFill = container.querySelector('.bg-primary');
        expect(progressFill).not.toBeNull();
        expect(progressFill).toHaveStyle({ width: '72.5%' });
    });

    it('gracefully falls back when optional RAM GB and Disk GB fields are missing or non-finite', () => {
        setupDashboardMock({
            status: {
                apache: false,
                php: false,
                database: false,
                cpu_load: 12,
                ram_usage: 34,
                ram_used_gb: Number.NaN,
                ram_total_gb: Number.POSITIVE_INFINITY,
                disk_free_gb: Number.NaN,
                disk_total_gb: 100,
            },
        });

        const { container } = render(<SystemResourcesCard />);

        expect(screen.getByText('12%')).toBeInTheDocument();
        expect(screen.getByText('34%')).toBeInTheDocument();
        expect(screen.queryByText(/\/.*GB$/)).not.toBeInTheDocument();
        expect(screen.queryByText(/GB free/)).not.toBeInTheDocument();
        expect(screen.getByText('dashboard.disk_usage')).toBeInTheDocument();
        expect(screen.getByText('0%')).toBeInTheDocument();

        const progressFill = container.querySelector('.bg-primary');
        expect(progressFill).toHaveStyle({ width: '0%' });
    });

    it('clamps disk_usage percentage to [0, 100] for ProgressBar', () => {
        setupDashboardMock({
            status: {
                ...baseStatus,
                disk_usage: 145,
            },
        });

        const { container, rerender } = render(<SystemResourcesCard />);
        expect(container.querySelector('.bg-primary')).toHaveStyle({ width: '100%' });

        setupDashboardMock({
            status: {
                ...baseStatus,
                disk_usage: -15,
            },
        });
        rerender(<SystemResourcesCard />);
        expect(container.querySelector('.bg-primary')).toHaveStyle({ width: '0%' });
    });
});

describe('GlobalControlPanel', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setupDashboardMock();
    });

    it('renders root card with id="global-control-panel", xl:col-span-2, and h-full', () => {
        const { container } = render(<GlobalControlPanel />);
        const panel = container.querySelector('#global-control-panel');
        expect(panel).not.toBeNull();
        expect(panel?.className).toContain('xl:col-span-2');
        expect(panel?.className).toContain('h-full');
    });
});
