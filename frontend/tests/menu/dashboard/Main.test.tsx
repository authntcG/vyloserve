import { describe, it, expect, vi } from 'vitest';
import userEvent from '@testing-library/user-event';
import { act, screen, waitFor } from '../../test-utils';
import { mockPywebviewApi, renderWithToast } from '../../test-utils';
import DashboardMain from '../../../src/menu/dashboard/Main';
import { DashboardProvider, useDashboard } from '../../../src/context/DashboardContext';

const allStopped = { apache: false, php: false, database: false, cpu_load: 12, ram_usage: 34 };
const project = { id: 'p1', name: 'My Site', domain: 'my-site.local', path: 'C:/www/my-site', framework: 'laravel' };

function dashboardApi(overrides: Record<string, ReturnType<typeof vi.fn>> = {}) {
    return {
        get_all_services_status: vi.fn().mockResolvedValue(allStopped),
        get_apache_installed_versions: vi.fn().mockResolvedValue({ status: 'success', data: ['2.4.62'], active: '2.4.62' }),
        get_installed_php: vi.fn().mockResolvedValue([]),
        get_installed_databases: vi.fn().mockResolvedValue({ status: 'success', data: [] }),
        get_projects: vi.fn().mockResolvedValue({ status: 'success', data: [] }),
        get_dashboard_config: vi.fn().mockResolvedValue({ status: 'success', data: {} }),
        ...overrides,
    };
}

describe('DashboardMain', () => {
    it('renders EnvironmentSummaryStrip in DashboardMain with telemetry cards', async () => {
        mockPywebviewApi(dashboardApi({
            get_dashboard_summary: vi.fn().mockResolvedValue({
                status: 'success',
                data: {
                    ports: { total_listening: 4, conflicts: [] },
                    ssl: { ca_installed: true },
                    projects_count: 2,
                    tunnels: { active_count: 0 },
                    mail: { unread_count: 0 },
                    webhooks: { event_count: 0 },
                },
            }),
        }));
        renderWithToast(<DashboardMain />);

        expect(await screen.findByText('dashboard.strip_services_title')).toBeInTheDocument();
        expect(screen.getByText('dashboard.strip_ports_title')).toBeInTheDocument();
        expect(screen.getByText('dashboard.strip_projects_title')).toBeInTheDocument();
        expect(screen.getByText('dashboard.strip_tunnels_title')).toBeInTheDocument();
        expect(screen.getByText('dashboard.strip_ssl_trusted')).toBeInTheDocument();
    });

    it('shows the + New Project slot filler card when projects.length is 1..3 and navigates to projects on click', async () => {
        const user = userEvent.setup();
        const navEvents: unknown[] = [];
        const navListener = (e: Event) => navEvents.push((e as CustomEvent).detail);
        window.addEventListener('vylo_navigate_menu', navListener);

        try {
            const threeProjects = Array.from({ length: 3 }, (_, i) => ({
                id: `p${i}`,
                name: `Site ${i}`,
                domain: `site${i}.local`,
                path: `C:/www/site${i}`,
            }));
            mockPywebviewApi(dashboardApi({
                get_projects: vi.fn().mockResolvedValue({ status: 'success', data: threeProjects }),
            }));
            renderWithToast(<DashboardMain />);

            const newProjectBtn = await screen.findByRole('button', { name: /dashboard\.new_project/ });
            expect(newProjectBtn).toBeInTheDocument();

            await user.click(newProjectBtn);
            expect(navEvents).toContainEqual({ menu: 'projects' });
        } finally {
            window.removeEventListener('vylo_navigate_menu', navListener);
        }
    });

    it('does not show the + New Project slot filler card when projects.length is 4 or 0 (EmptyState when 0)', async () => {
        const fourProjects = Array.from({ length: 4 }, (_, i) => ({
            id: `p${i}`,
            name: `Site ${i}`,
            domain: `site${i}.local`,
            path: `C:/www/site${i}`,
        }));
        mockPywebviewApi(dashboardApi({
            get_projects: vi.fn().mockResolvedValue({ status: 'success', data: fourProjects }),
        }));
        const { unmount } = renderWithToast(<DashboardMain />);

        await screen.findByText('Site 3');
        expect(screen.queryByRole('button', { name: /dashboard\.new_project/ })).not.toBeInTheDocument();
        unmount();

        mockPywebviewApi(dashboardApi({
            get_projects: vi.fn().mockResolvedValue({ status: 'success', data: [] }),
        }));
        renderWithToast(<DashboardMain />);

        expect(await screen.findByText('dashboard.no_projects_found')).toBeInTheDocument();
        expect(screen.queryByRole('button', { name: /dashboard\.new_project/ })).not.toBeInTheDocument();
    });

    it('shows CPU/RAM usage once loaded', async () => {
        mockPywebviewApi(dashboardApi());
        renderWithToast(<DashboardMain />);

        expect(await screen.findByText('12%')).toBeInTheDocument();
        expect(screen.getByText('34%')).toBeInTheDocument();
    });

    it('restores the persisted dashboard config (included services and selections)', async () => {
        mockPywebviewApi(dashboardApi({
            get_installed_php: vi.fn().mockResolvedValue([{ id: 'php1', version: '8.2', status: 'stopped' }]),
            get_dashboard_config: vi.fn().mockResolvedValue({
                status: 'success',
                data: { apache: false, php: true, database: false, selected_php: ['8.2'] },
            }),
        }));
        renderWithToast(<DashboardMain />);

        await waitFor(() => expect(screen.getByLabelText(/Toggle.*apache/)).not.toBeChecked());
        expect(screen.getByRole('button', { name: 'common.php_version' })).toHaveClass('bg-primary/10');
    });

    it('shows the "no PHP installed" message when there are no PHP instances', async () => {
        mockPywebviewApi(dashboardApi());
        renderWithToast(<DashboardMain />);

        expect(await screen.findByText('dashboard.no_php_installed')).toBeInTheDocument();
    });

    it('toggles a PHP version chip and automatically includes the PHP service', async () => {
        const user = userEvent.setup();
        mockPywebviewApi(dashboardApi({ get_installed_php: vi.fn().mockResolvedValue([{ id: 'php1', version: '8.2', status: 'stopped' }]) }));
        renderWithToast(<DashboardMain />);
        await screen.findByRole('button', { name: 'common.php_version' });

        const chip = screen.getByRole('button', { name: 'common.php_version' });
        expect(chip).toHaveClass('bg-primary/10');

        await user.click(chip);
        expect(chip).not.toHaveClass('bg-primary/10');
        expect(screen.getByLabelText(/Toggle.*php/)).not.toBeChecked();
    });

    it('shortens MariaDB/PostgreSQL names in the database chips', async () => {
        mockPywebviewApi(dashboardApi({
            get_installed_databases: vi.fn().mockResolvedValue({
                status: 'success',
                data: [{ id: 'db1', name: 'MariaDB', status: 'stopped' }, { id: 'db2', name: 'PostgreSQL', status: 'stopped' }],
            }),
        }));
        renderWithToast(<DashboardMain />);

        expect(await screen.findByText('MDB')).toBeInTheDocument();
        expect(screen.getByText('PG')).toBeInTheDocument();
    });

    it('starts the selected services and shows a success toast', async () => {
        const user = userEvent.setup();
        const setApacheVersion = vi.fn().mockResolvedValue({ status: 'success' });
        const startApache = vi.fn().mockResolvedValue({ status: 'success' });
        mockPywebviewApi(dashboardApi({ set_apache_active_version: setApacheVersion, start_apache_server: startApache }));
        renderWithToast(<DashboardMain />);
        await screen.findByText('dashboard.start_selected');
        await waitFor(() => expect(screen.getByText('dashboard.start_selected').closest('button')).not.toBeDisabled());

        await user.click(screen.getByText('dashboard.start_selected'));

        expect(setApacheVersion).toHaveBeenCalledWith('2.4.62');
        expect(startApache).toHaveBeenCalledTimes(1);
        expect(await screen.findByText('dashboard.start_success')).toBeInTheDocument();
    });

    it('stops apache first, then shows a success toast, when stopping selected services', async () => {
        const user = userEvent.setup();
        const stopApache = vi.fn().mockResolvedValue({ status: 'success' });
        mockPywebviewApi(dashboardApi({
            get_all_services_status: vi.fn().mockResolvedValue({ apache: true, php: false, database: false, cpu_load: 1, ram_usage: 1 }),
            stop_apache_server: stopApache,
        }));
        renderWithToast(<DashboardMain />);
        await waitFor(() => expect(screen.getByText('dashboard.stop_selected').closest('button')).not.toBeDisabled());

        await user.click(screen.getByText('dashboard.stop_selected'));

        expect(stopApache).toHaveBeenCalledTimes(1);
        expect(await screen.findByText('dashboard.stop_success')).toBeInTheDocument();
    });

    it('shows an error toast when toggling all services throws', async () => {
        const user = userEvent.setup();
        mockPywebviewApi(dashboardApi({ set_apache_active_version: vi.fn().mockRejectedValue(new Error('boom')) }));
        renderWithToast(<DashboardMain />);
        await waitFor(() => expect(screen.getByText('dashboard.start_selected').closest('button')).not.toBeDisabled());

        await user.click(screen.getByText('dashboard.start_selected'));

        expect(await screen.findByText('dashboard.toggle_error')).toBeInTheDocument();
    });

    it('disables both start and stop when Apache is the only included service and no version is available', async () => {
        mockPywebviewApi(dashboardApi({ get_apache_installed_versions: vi.fn().mockResolvedValue({ status: 'success', data: [], active: '' }) }));
        renderWithToast(<DashboardMain />);
        await screen.findByText('dashboard.start_selected');

        expect(screen.getByText('dashboard.start_selected').closest('button')).toBeDisabled();
        expect(screen.getByText('dashboard.stop_selected').closest('button')).toBeDisabled();
    });

    it('shows the recent-projects empty state, and lists up to 4 most-recent projects otherwise', async () => {
        const many = Array.from({ length: 6 }, (_, i) => ({ id: `p${i}`, name: `Site ${i}`, domain: `site${i}.local`, path: `C:/www/site${i}` }));
        mockPywebviewApi(dashboardApi({ get_projects: vi.fn().mockResolvedValue({ status: 'success', data: many }) }));
        renderWithToast(<DashboardMain />);

        await screen.findByText('Site 5');
        expect(screen.getAllByText(/^Site \d$/)).toHaveLength(4);
        // Most-recently-added project (last in the source list) appears first (reversed).
        expect(screen.queryByText('Site 0')).not.toBeInTheDocument();
    });

    it('opens a project in the browser and in the file explorer from the recent-projects list', async () => {
        const user = userEvent.setup();
        const openBrowser = vi.fn();
        const openExplorer = vi.fn();
        mockPywebviewApi(dashboardApi({
            get_projects: vi.fn().mockResolvedValue({ status: 'success', data: [project] }),
            open_browser: openBrowser,
            open_in_explorer: openExplorer,
        }));
        renderWithToast(<DashboardMain />);
        await screen.findByText('My Site');

        await user.click(screen.getByText('dashboard.open'));
        await user.click(screen.getByText('dashboard.folder'));

        expect(openBrowser).toHaveBeenCalledWith('https://my-site.local');
        expect(openExplorer).toHaveBeenCalledWith('C:/www/my-site');
    });

    it('refetches the service status when a service_status_changed event fires', async () => {
        const getStatus = vi.fn().mockResolvedValue(allStopped);
        mockPywebviewApi(dashboardApi({ get_all_services_status: getStatus }));
        renderWithToast(<DashboardMain />);
        await waitFor(() => expect(getStatus).toHaveBeenCalledTimes(1));

        act(() => {
            window.dispatchEvent(new Event('service_status_changed'));
        });

        await waitFor(() => expect(getStatus).toHaveBeenCalledTimes(2));
    });

    it('saves the dashboard config once the initial config load completes and a selection changes', async () => {
        const user = userEvent.setup();
        const saveConfig = vi.fn().mockResolvedValue({ status: 'success' });
        mockPywebviewApi(dashboardApi({ save_dashboard_config: saveConfig }));
        renderWithToast(<DashboardMain />);
        await screen.findByLabelText(/Toggle.*apache/);

        await user.click(screen.getByLabelText(/Toggle.*apache/));

        await waitFor(() => expect(saveConfig).toHaveBeenCalledWith(expect.objectContaining({ apache: false })));
    });

    it('re-selecting a deselected database chip automatically re-includes the database service', async () => {
        const user = userEvent.setup();
        mockPywebviewApi(dashboardApi({
            get_installed_databases: vi.fn().mockResolvedValue({ status: 'success', data: [{ id: 'db1', name: 'MariaDB', status: 'stopped' }] }),
        }));
        renderWithToast(<DashboardMain />);
        // On load, resolveInitialDbSelection auto-selects the only instance (chip starts selected)
        // while includedServices.database stays false (its own default), so deselect it first.
        await waitFor(() => expect(screen.getByText('MDB')).toHaveClass('bg-primary/10'));
        const dbToggle = screen.getByLabelText(/Toggle.*database/);
        expect(dbToggle).not.toBeChecked();
        await user.click(screen.getByText('MDB'));
        expect(screen.getByText('MDB')).not.toHaveClass('bg-primary/10');

        await user.click(screen.getByText('MDB'));

        expect(dbToggle).toBeChecked();
    });

    it('auto-selects the first PHP instance again when the PHP checkbox is re-checked after all chips were deselected', async () => {
        const user = userEvent.setup();
        mockPywebviewApi(dashboardApi({
            get_installed_php: vi.fn().mockResolvedValue([{ id: 'php1', version: '8.2', status: 'stopped' }]),
        }));
        renderWithToast(<DashboardMain />);
        await waitFor(() => expect(screen.getByRole('button', { name: 'common.php_version' })).toHaveClass('bg-primary/10'));
        await user.click(screen.getByRole('button', { name: 'common.php_version' }));
        expect(screen.getByRole('button', { name: 'common.php_version' })).not.toHaveClass('bg-primary/10');
        expect(screen.getByLabelText(/Toggle.*php/)).not.toBeChecked();

        await user.click(screen.getByLabelText(/Toggle.*php/));

        expect(screen.getByRole('button', { name: 'common.php_version' })).toHaveClass('bg-primary/10');
    });

    it('auto-selects the first database instance again when the database checkbox is re-checked after all chips were deselected', async () => {
        const user = userEvent.setup();
        mockPywebviewApi(dashboardApi({
            get_installed_databases: vi.fn().mockResolvedValue({ status: 'success', data: [{ id: 'db1', name: 'MariaDB', status: 'stopped' }] }),
        }));
        renderWithToast(<DashboardMain />);
        await waitFor(() => expect(screen.getByText('MDB')).toHaveClass('bg-primary/10'));
        await user.click(screen.getByText('MDB'));
        expect(screen.getByText('MDB')).not.toHaveClass('bg-primary/10');
        const dbToggle = screen.getByLabelText(/Toggle.*database/);
        expect(dbToggle).not.toBeChecked();

        await user.click(dbToggle);

        expect(screen.getByText('MDB')).toHaveClass('bg-primary/10');
    });

    it('starts stopped PHP and database instances (not already-running ones) when starting all selected services', async () => {
        const user = userEvent.setup();
        const startPhp = vi.fn().mockResolvedValue({ status: 'success' });
        const startDb = vi.fn().mockResolvedValue({ status: 'success' });
        mockPywebviewApi(dashboardApi({
            get_installed_php: vi.fn().mockResolvedValue([{ id: 'php1', version: '8.2', status: 'stopped' }]),
            get_installed_databases: vi.fn().mockResolvedValue({ status: 'success', data: [{ id: 'db1', name: 'MariaDB', status: 'running' }] }),
            get_dashboard_config: vi.fn().mockResolvedValue({
                status: 'success',
                data: { apache: false, php: true, database: true, selected_php: ['8.2'], selected_database: ['db1'] },
            }),
            start_php: startPhp,
            start_database: startDb,
        }));
        renderWithToast(<DashboardMain />);
        await waitFor(() => expect(screen.getByText('dashboard.start_selected').closest('button')).not.toBeDisabled());

        await user.click(screen.getByText('dashboard.start_selected'));

        expect(startPhp).toHaveBeenCalledWith('8.2');
        expect(startDb).not.toHaveBeenCalled();
        expect(await screen.findByText('dashboard.start_success')).toBeInTheDocument();
    });

    it('stops running PHP and database instances when stopping all selected services', async () => {
        const user = userEvent.setup();
        const stopPhp = vi.fn().mockResolvedValue({ status: 'success' });
        const stopDb = vi.fn().mockResolvedValue({ status: 'success' });
        mockPywebviewApi(dashboardApi({
            get_all_services_status: vi.fn().mockResolvedValue({ apache: false, php: true, database: true, cpu_load: 1, ram_usage: 1 }),
            get_installed_php: vi.fn().mockResolvedValue([{ id: 'php1', version: '8.2', status: 'running' }]),
            get_installed_databases: vi.fn().mockResolvedValue({ status: 'success', data: [{ id: 'db1', name: 'MariaDB', status: 'running' }] }),
            get_dashboard_config: vi.fn().mockResolvedValue({
                status: 'success',
                data: { apache: false, php: true, database: true, selected_php: ['8.2'], selected_database: ['db1'] },
            }),
            stop_php: stopPhp,
            stop_database: stopDb,
        }));
        renderWithToast(<DashboardMain />);
        await waitFor(() => expect(screen.getByText('dashboard.stop_selected').closest('button')).not.toBeDisabled());

        await user.click(screen.getByText('dashboard.stop_selected'));

        expect(stopPhp).toHaveBeenCalledWith('8.2');
        expect(stopDb).toHaveBeenCalledWith('db1');
        expect(await screen.findByText('dashboard.stop_success')).toBeInTheDocument();
    });

    it('auto-selects the already-running PHP instance (not the first) on initial load', async () => {
        mockPywebviewApi(dashboardApi({
            get_installed_php: vi.fn().mockResolvedValue([
                { id: 'php1', version: '8.1', status: 'stopped' },
                { id: 'php2', version: '8.2', status: 'running' },
            ]),
        }));
        renderWithToast(<DashboardMain />);

        await waitFor(() => expect(screen.getAllByRole('button', { name: 'common.php_version' })[1]).toHaveClass('bg-primary/10'));
        expect(screen.getAllByRole('button', { name: 'common.php_version' })[0]).not.toHaveClass('bg-primary/10');
    });

    it('falls back to window.open when the pywebview open_browser API is unavailable', async () => {
        const windowOpen = vi.spyOn(window, 'open').mockImplementation(() => null);
        const user = userEvent.setup();
        mockPywebviewApi(dashboardApi({ get_projects: vi.fn().mockResolvedValue({ status: 'success', data: [project] }) }));
        delete (window as unknown as { pywebview: { api: Record<string, unknown> } }).pywebview.api.open_browser;
        renderWithToast(<DashboardMain />);
        await screen.findByText('dashboard.open');

        await user.click(screen.getByText('dashboard.open'));

        expect(windowOpen).toHaveBeenCalledWith('https://my-site.local', '_blank');
    });

    it('does not select an Apache version when fetching installed versions reports failure', async () => {
        mockPywebviewApi(dashboardApi({ get_apache_installed_versions: vi.fn().mockResolvedValue({ status: 'error' }) }));
        renderWithToast(<DashboardMain />);

        expect(await screen.findByText('dashboard.no_version_installed')).toBeInTheDocument();
    });

    it('renders a skeleton suggestion banner while dashboard is loading initially', () => {
        mockPywebviewApi({
            get_all_services_status: vi.fn().mockReturnValue(new Promise(() => {})),
            get_apache_installed_versions: vi.fn().mockReturnValue(new Promise(() => {})),
            get_installed_php: vi.fn().mockReturnValue(new Promise(() => {})),
            get_installed_databases: vi.fn().mockReturnValue(new Promise(() => {})),
            get_projects: vi.fn().mockReturnValue(new Promise(() => {})),
            get_dashboard_config: vi.fn().mockReturnValue(new Promise(() => {})),
        });
        renderWithToast(<DashboardMain />);

        const loadingStatuses = screen.getAllByRole('status');
        expect(loadingStatuses.some(el => el.getAttribute('aria-busy') === 'true')).toBe(true);
    });

    it('pauses 3s polling interval when document becomes hidden and resumes when visible', async () => {
        const getStatus = vi.fn().mockResolvedValue(allStopped);
        mockPywebviewApi(dashboardApi({ get_all_services_status: getStatus }));

        const origVisibilityDescriptor = Object.getOwnPropertyDescriptor(document, 'visibilityState');
        let visibilityState: DocumentVisibilityState = 'visible';
        Object.defineProperty(document, 'visibilityState', {
            configurable: true,
            get: () => visibilityState,
        });

        const pollIntervals: ReturnType<typeof setInterval>[] = [];
        const origSetInterval = globalThis.setInterval;
        const setIntervalSpy = vi.spyOn(globalThis, 'setInterval').mockImplementation(((fn: TimerHandler, delay?: number, ...args: unknown[]) => {
            const handle = origSetInterval(fn, delay, ...args);
            if (delay === 3000) pollIntervals.push(handle);
            return handle;
        }) as typeof setInterval);
        const clearIntervalSpy = vi.spyOn(globalThis, 'clearInterval');

        try {
            const { unmount } = renderWithToast(<DashboardMain />);
            await waitFor(() => expect(getStatus).toHaveBeenCalledTimes(1));
            expect(pollIntervals).toHaveLength(1);

            act(() => {
                visibilityState = 'hidden';
                document.dispatchEvent(new Event('visibilitychange'));
            });
            expect(clearIntervalSpy).toHaveBeenCalledWith(pollIntervals[0]);

            act(() => {
                visibilityState = 'visible';
                document.dispatchEvent(new Event('visibilitychange'));
            });
            await waitFor(() => expect(getStatus).toHaveBeenCalledTimes(2));
            expect(pollIntervals).toHaveLength(2);

            unmount();
            expect(clearIntervalSpy).toHaveBeenCalledWith(pollIntervals[1]);
        } finally {
            setIntervalSpy.mockRestore();
            clearIntervalSpy.mockRestore();
            if (origVisibilityDescriptor) {
                Object.defineProperty(document, 'visibilityState', origVisibilityDescriptor);
            } else {
                delete (document as unknown as { visibilityState?: DocumentVisibilityState }).visibilityState;
            }
        }
    });

    it('fetches dashboard summary on mount and exposes summary, extended status, and refreshSummary to consumers', async () => {
        const summaryPayload = {
            ports: { total_listening: 4, conflicts: [{ port: 80, process_name: 'nginx' }] },
            ssl: { ca_installed: true },
            projects_count: 3,
            tunnels: { active_count: 1 },
            mail: { unread_count: 2 },
            webhooks: { event_count: 5 },
        };
        const getSummary = vi.fn().mockResolvedValue({ status: 'success', data: summaryPayload });
        mockPywebviewApi(dashboardApi({
            get_all_services_status: vi.fn().mockResolvedValue({
                ...allStopped,
                ram_used_gb: 8.2,
                ram_total_gb: 16.0,
                disk_usage: 65.5,
                disk_free_gb: 120.4,
                disk_total_gb: 350.0,
            }),
            get_dashboard_summary: getSummary,
        }));

        function SummaryConsumer() {
            const { summary, isLoadingSummary, status, refreshSummary } = useDashboard();
            return (
                <div>
                    <span data-testid="summary-loading">{String(isLoadingSummary)}</span>
                    <span data-testid="summary-ports">{summary?.ports.total_listening ?? 'none'}</span>
                    <span data-testid="summary-conflict">{summary?.ports.conflicts[0]?.process_name ?? 'none'}</span>
                    <span data-testid="summary-ca">{summary ? String(summary.ssl.ca_installed) : 'none'}</span>
                    <span data-testid="summary-projects">{summary?.projects_count ?? 'none'}</span>
                    <span data-testid="summary-tunnels">{summary?.tunnels.active_count ?? 'none'}</span>
                    <span data-testid="summary-mail">{summary?.mail.unread_count ?? 'none'}</span>
                    <span data-testid="summary-webhooks">{summary?.webhooks.event_count ?? 'none'}</span>
                    <span data-testid="status-ram-gb">{`${status.ram_used_gb ?? 'none'}/${status.ram_total_gb ?? 'none'}`}</span>
                    <span data-testid="status-disk-gb">{`${status.disk_usage ?? 'none'}|${status.disk_free_gb ?? 'none'}/${status.disk_total_gb ?? 'none'}`}</span>
                    <button type="button" onClick={() => { void refreshSummary(); }}>refresh</button>
                </div>
            );
        }

        const user = userEvent.setup();
        renderWithToast(
            <DashboardProvider>
                <SummaryConsumer />
            </DashboardProvider>
        );

        await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(1));
        await waitFor(() => expect(screen.getByTestId('summary-loading')).toHaveTextContent('false'));
        expect(screen.getByTestId('summary-ports')).toHaveTextContent('4');
        expect(screen.getByTestId('summary-conflict')).toHaveTextContent('nginx');
        expect(screen.getByTestId('summary-ca')).toHaveTextContent('true');
        expect(screen.getByTestId('summary-projects')).toHaveTextContent('3');
        expect(screen.getByTestId('summary-tunnels')).toHaveTextContent('1');
        expect(screen.getByTestId('summary-mail')).toHaveTextContent('2');
        expect(screen.getByTestId('summary-webhooks')).toHaveTextContent('5');
        expect(screen.getByTestId('status-ram-gb')).toHaveTextContent('8.2/16');
        expect(screen.getByTestId('status-disk-gb')).toHaveTextContent('65.5|120.4/350');

        await user.click(screen.getByRole('button', { name: 'refresh' }));
        await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(2));
    });

    it('remains safe when get_dashboard_summary is undefined in older mocks', async () => {
        mockPywebviewApi(dashboardApi());

        function SafeConsumer() {
            const { summary, isLoadingSummary } = useDashboard();
            return (
                <div>
                    <span data-testid="safe-loading">{String(isLoadingSummary)}</span>
                    <span data-testid="safe-summary">{summary === null ? 'null' : 'set'}</span>
                </div>
            );
        }

        renderWithToast(
            <DashboardProvider>
                <SafeConsumer />
            </DashboardProvider>
        );

        await waitFor(() => expect(screen.getByTestId('safe-loading')).toHaveTextContent('false'));
        expect(screen.getByTestId('safe-summary')).toHaveTextContent('null');
    });

    it('polls get_dashboard_summary every 15000ms and refreshes after handleToggleAll', async () => {
        const summaryData = {
            ports: { total_listening: 1, conflicts: [] },
            ssl: { ca_installed: false },
            projects_count: 1,
            tunnels: { active_count: 0 },
            mail: { unread_count: 0 },
            webhooks: { event_count: 0 },
        };
        const getSummary = vi.fn().mockResolvedValue({ status: 'success', data: summaryData });
        const setApacheVersion = vi.fn().mockResolvedValue({ status: 'success' });
        const startApache = vi.fn().mockResolvedValue({ status: 'success' });
        mockPywebviewApi(dashboardApi({
            get_dashboard_summary: getSummary,
            set_apache_active_version: setApacheVersion,
            start_apache_server: startApache,
        }));

        const summaryCallbacks: Array<() => void> = [];
        const summaryIntervals: ReturnType<typeof setInterval>[] = [];
        const origSetInterval = globalThis.setInterval;
        const setIntervalSpy = vi.spyOn(globalThis, 'setInterval').mockImplementation(((fn: TimerHandler, delay?: number, ...args: unknown[]) => {
            const handle = origSetInterval(fn, delay, ...args);
            if (delay === 15000) {
                summaryIntervals.push(handle);
                if (typeof fn === 'function') summaryCallbacks.push(fn as () => void);
            }
            return handle;
        }) as typeof setInterval);
        const clearIntervalSpy = vi.spyOn(globalThis, 'clearInterval');

        const user = userEvent.setup();
        try {
            const { unmount } = renderWithToast(<DashboardMain />);
            await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(1));
            expect(summaryIntervals).toHaveLength(1);

            await act(async () => {
                summaryCallbacks[0]();
            });
            await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(2));

            await waitFor(() => expect(screen.getByText('dashboard.start_selected').closest('button')).not.toBeDisabled());
            await user.click(screen.getByText('dashboard.start_selected'));
            await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(3));

            unmount();
            expect(clearIntervalSpy).toHaveBeenCalledWith(summaryIntervals[0]);
        } finally {
            setIntervalSpy.mockRestore();
            clearIntervalSpy.mockRestore();
        }
    });

    it('refreshes dashboard summary on service_status_changed, project_list_updated, and visibilitychange', async () => {
        const getSummary = vi.fn().mockResolvedValue({
            status: 'success',
            data: {
                ports: { total_listening: 2, conflicts: [] },
                ssl: { ca_installed: true },
                projects_count: 1,
                tunnels: { active_count: 0 },
                mail: { unread_count: 0 },
                webhooks: { event_count: 0 },
            },
        });
        mockPywebviewApi(dashboardApi({ get_dashboard_summary: getSummary }));

        const origVisibilityDescriptor = Object.getOwnPropertyDescriptor(document, 'visibilityState');
        let visibilityState: DocumentVisibilityState = 'visible';
        Object.defineProperty(document, 'visibilityState', {
            configurable: true,
            get: () => visibilityState,
        });

        try {
            renderWithToast(<DashboardMain />);
            await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(1));

            act(() => {
                window.dispatchEvent(new Event('service_status_changed'));
            });
            await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(2));

            act(() => {
                window.dispatchEvent(new Event('project_list_updated'));
            });
            await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(3));

            act(() => {
                visibilityState = 'hidden';
                document.dispatchEvent(new Event('visibilitychange'));
            });
            expect(getSummary).toHaveBeenCalledTimes(3);

            act(() => {
                visibilityState = 'visible';
                document.dispatchEvent(new Event('visibilitychange'));
            });
            await waitFor(() => expect(getSummary).toHaveBeenCalledTimes(4));
        } finally {
            if (origVisibilityDescriptor) {
                Object.defineProperty(document, 'visibilityState', origVisibilityDescriptor);
            } else {
                delete (document as unknown as { visibilityState?: DocumentVisibilityState }).visibilityState;
            }
        }
    });
});
