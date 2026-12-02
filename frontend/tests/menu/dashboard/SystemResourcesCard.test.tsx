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
        diskReadHistory: [1.5, 4.2, 12.45],
        diskWriteHistory: [0.5, 1.2, 3.5],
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

    it('renders RAM GB capacity and 3 realtime glassmorphism flat SVG line charts (CPU, RAM, Disk I/O)', () => {
        setupDashboardMock({
            status: {
                ...baseStatus,
                ram_usage: 65,
                ram_used_gb: 10.4,
                ram_total_gb: 16.0,
                disk_read_mbps: 12.45,
                disk_write_mbps: 3.5,
            },
        });

        const { container } = render(<SystemResourcesCard />);

        expect(screen.getByText('25%')).toBeInTheDocument();
        expect(screen.getByText('65%')).toBeInTheDocument();
        expect(screen.getByText('10.4 / 16.0 GB')).toBeInTheDocument();
        expect(screen.getByText('dashboard.disk_io')).toBeInTheDocument();
        expect(screen.getByText('12.45 MB/s')).toBeInTheDocument();
        expect(screen.getByText('3.50 MB/s')).toBeInTheDocument();

        const svgs = container.querySelectorAll('svg');
        expect(svgs).toHaveLength(3);
        const gradients = container.querySelectorAll('linearGradient');
        expect(gradients).toHaveLength(4);
        gradients.forEach((grad) => {
            expect(grad).toHaveAttribute('gradientUnits', 'userSpaceOnUse');
        });
    });

    it('gracefully falls back when optional RAM GB and Disk I/O fields are missing or non-finite', () => {
        setupDashboardMock({
            status: {
                apache: false,
                php: false,
                database: false,
                cpu_load: 12,
                ram_usage: 34,
                ram_used_gb: Number.NaN,
                ram_total_gb: Number.POSITIVE_INFINITY,
                disk_read_mbps: Number.NaN,
                disk_write_mbps: -5,
            },
        });

        render(<SystemResourcesCard />);

        expect(screen.getByText('12%')).toBeInTheDocument();
        expect(screen.getByText('34%')).toBeInTheDocument();
        expect(screen.queryByText(/\/.*GB$/)).not.toBeInTheDocument();
        expect(screen.getByText('dashboard.disk_io')).toBeInTheDocument();
        expect(screen.getAllByText('0.00 MB/s')).toHaveLength(2);
    });
});

describe('GlobalControlPanel', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        setupDashboardMock();
    });

    it('renders root card with id="global-control-panel", xl:col-span-2, h-full, and batch target footer', () => {
        const { container, rerender } = render(<GlobalControlPanel />);
        const panel = container.querySelector('#global-control-panel');
        expect(panel).not.toBeNull();
        expect(panel?.className).toContain('xl:col-span-2');
        expect(panel?.className).toContain('h-full');
        expect(screen.getByText('dashboard.panel_selected_targets')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'dashboard.quick_ports' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'dashboard.quick_terminal' })).toBeInTheDocument();

        setupDashboardMock({
            includedServices: { apache: false, php: false, database: false },
        });
        rerender(<GlobalControlPanel />);
        expect(screen.getByText('dashboard.panel_no_targets_selected')).toBeInTheDocument();
    });
});
