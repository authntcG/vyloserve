import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { act, render, screen, waitFor } from './test-utils';
import App from '../src/App';

vi.mock('../src/components/HeaderMobile', () => ({ default: ({ onMenuClick }: { onMenuClick: () => void }) => <button type="button" onClick={onMenuClick}>header-mobile</button> }));
vi.mock('../src/components/Sidebar', () => ({
    default: ({ onSelectMenu, isDesktopCollapsed, onToggleDesktop, sidebarDensity }: { onSelectMenu: (m: string) => void; isDesktopCollapsed: boolean; onToggleDesktop: () => void; sidebarDensity?: string }) => (
        <div>
            sidebar (collapsed={String(isDesktopCollapsed)}, density={String(sidebarDensity)})
            <button type="button" onClick={() => onSelectMenu('apache')}>go-apache</button>
            <button type="button" onClick={onToggleDesktop}>toggle-desktop</button>
        </div>
    ),
}));
let logsPanelRenderCount = 0;

vi.mock('../src/components/LogsPanel', () => ({
    default: () => {
        logsPanelRenderCount += 1;
        return <div>logs-panel</div>;
    },
}));
vi.mock('../src/menu/apache/Main', () => ({ default: () => <div>apache-main</div> }));
vi.mock('../src/menu/php/Main', () => ({ default: () => <div>php-main</div> }));
vi.mock('../src/menu/database/Main', () => ({ default: () => <div>database-main</div> }));
vi.mock('../src/menu/dashboard/Main', () => ({ default: () => <div>dashboard-main</div> }));
vi.mock('../src/menu/runtimes/Main', () => ({ default: () => <div>runtimes-main</div> }));
vi.mock('../src/menu/tools/git/Main', () => ({ default: () => <div>git-main</div> }));
vi.mock('../src/menu/tools/url-encode-decode/Main', () => ({ default: () => <div>url-main</div> }));
vi.mock('../src/menu/tools/base64-encode-decode/Main', () => ({ default: () => <div>base64-main</div> }));
vi.mock('../src/menu/tools/ai-assistant/Main', () => ({ default: () => <div>ai-assistant-main</div> }));
vi.mock('../src/menu/tools/ai-assistant/components/AiFloatingWidget', () => ({ default: () => <div>ai-floating-widget</div> }));
vi.mock('../src/i18n', () => ({ default: { changeLanguage: vi.fn() } }));

function resetPywebview() {
    delete (window as unknown as { pywebview?: unknown }).pywebview;
}

beforeEach(() => {
    logsPanelRenderCount = 0;
    resetPywebview();
});

afterEach(() => {
    resetPywebview();
});

describe('App', () => {
    it('shows the connecting-engine loader while window.pywebview.api is not yet ready', () => {
        render(<App />);
        expect(screen.getByText('common.connecting_engine')).toBeInTheDocument();
    });

    it('renders the shell once test_connection becomes available, and polls via interval until then', async () => {
        render(<App />);
        expect(screen.getByText('common.connecting_engine')).toBeInTheDocument();

        window.pywebview = { api: { test_connection: vi.fn() } };
        await waitFor(() => {
            expect(screen.getByText('dashboard-main')).toBeInTheDocument();
        }, { timeout: 1000 });
        expect(screen.queryByText('common.connecting_engine')).not.toBeInTheDocument();
    });

    it('becomes ready immediately when window.pywebview!.api!.test_connection is already present on mount', () => {
        window.pywebview = { api: { test_connection: vi.fn() } };
        render(<App />);

        expect(screen.getByText('dashboard-main')).toBeInTheDocument();
    });

    it('becomes ready in response to the pywebviewready event without waiting for the poll interval', async () => {
        render(<App />);
        window.pywebview = { api: { test_connection: vi.fn() } };

        await act(async () => {
            window.dispatchEvent(new Event('pywebviewready'));
        });

        expect(screen.getByText('dashboard-main')).toBeInTheDocument();
    });

    it('applies the saved language from get_app_settings once the API is ready', async () => {
        const getAppSettings = vi.fn().mockResolvedValue({ status: 'success', data: { language: 'id' } });
        window.pywebview = { api: { test_connection: vi.fn(), get_app_settings: getAppSettings } };

        render(<App />);

        await waitFor(() => expect(getAppSettings).toHaveBeenCalledTimes(1));
    });

    it('does not crash when get_app_settings rejects', async () => {
        const getAppSettings = vi.fn().mockRejectedValue(new Error('settings unavailable'));
        window.pywebview = { api: { test_connection: vi.fn(), get_app_settings: getAppSettings } };

        render(<App />);

        await waitFor(() => expect(getAppSettings).toHaveBeenCalledTimes(1));
        await waitFor(() => expect(screen.getByText('dashboard-main')).toBeInTheDocument());
    });

    it('switches the active menu section, keeping the others in the DOM but hidden', async () => {
        window.pywebview = { api: { test_connection: vi.fn() } };
        render(<App />);

        const dashboardWrapper = screen.getByText('dashboard-main').parentElement!;
        expect(dashboardWrapper).toHaveClass('block');

        await act(async () => {
            screen.getByText('go-apache').click();
        });

        expect(screen.getByText('apache-main').parentElement).toHaveClass('block');
        expect(dashboardWrapper).toHaveClass('hidden');
    });

    it('toggles the desktop-collapsed sidebar margin class', async () => {
        window.pywebview = { api: { test_connection: vi.fn() } };
        render(<App />);
        expect(screen.getByText(/collapsed=false/)).toBeInTheDocument();

        await act(async () => {
            screen.getByText('toggle-desktop').click();
        });

        expect(screen.getByText(/collapsed=true/)).toBeInTheDocument();
    });

    it('opens the mobile sidebar when the mobile header menu button is clicked', async () => {
        window.pywebview = { api: { test_connection: vi.fn() } };
        render(<App />);

        await act(async () => {
            screen.getByText('header-mobile').click();
        });

        // Verifikasi tidak throw dan shell tetap ter-render setelah state mobile berubah.
        expect(screen.getByText('dashboard-main')).toBeInTheDocument();
    });

    describe('update-available alert', () => {
        function mockApiWithUpdate(overrides: Record<string, unknown> = {}) {
            return {
                test_connection: vi.fn(),
                get_app_settings: vi.fn().mockResolvedValue({ status: 'success', data: {} }),
                check_for_updates: vi.fn().mockResolvedValue({
                    status: 'success',
                    is_update_available: true,
                    version: 'v2.0.0',
                    changelog: '- Fixed bug X\n- Added feature Y',
                    asset_url: 'https://example.com/installer.exe',
                    asset_name: 'installer.exe',
                    ...overrides,
                }),
                start_download_update: vi.fn().mockResolvedValue(undefined),
            };
        }

        it('shows an alert with the GitHub release changelog when an update is found on startup', async () => {
            window.pywebview = { api: mockApiWithUpdate() };
            render(<App />);

            expect(await screen.findByText('Update Available: v2.0.0')).toBeInTheDocument();
            expect(screen.getByText(/Fixed bug X/)).toBeInTheDocument();
            expect(screen.getByText('Update')).toBeInTheDocument();
            expect(screen.getByText('Close')).toBeInTheDocument();
        });

        it('does not show the alert when no update is available', async () => {
            const api = {
                test_connection: vi.fn(),
                get_app_settings: vi.fn().mockResolvedValue({ status: 'success', data: {} }),
                check_for_updates: vi.fn().mockResolvedValue({ status: 'success', is_update_available: false, message: 'backend.updater.already_latest' }),
            };
            window.pywebview = { api };
            render(<App />);

            await waitFor(() => expect(api.check_for_updates).toHaveBeenCalledTimes(1));
            expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
        });

        it('dismisses the alert without opening Settings or starting a download when Close is clicked', async () => {
            const api = mockApiWithUpdate();
            window.pywebview = { api };
            render(<App />);
            await screen.findByText('Update Available: v2.0.0');

            await act(async () => {
                screen.getByText('Close').click();
            });

            await waitFor(() => expect(screen.queryByText('Update Available: v2.0.0')).not.toBeInTheDocument());
            expect(api.start_download_update).not.toHaveBeenCalled();
        });

        it('opens Settings > Updates and starts the download automatically when Update is clicked', async () => {
            const api = mockApiWithUpdate();
            window.pywebview = { api };

            const openedModals: string[] = [];
            const handler = (e: Event) => {
                const detail = (e as CustomEvent).detail;
                if (detail?.modal) openedModals.push(detail.modal);
            };
            window.addEventListener('vylo_open_settings_modal', handler);

            render(<App />);
            await screen.findByText('Update Available: v2.0.0');

            await act(async () => {
                screen.getByText('Update').click();
            });

            await waitFor(() => expect(openedModals).toContain('updates'));
            expect(api.start_download_update).toHaveBeenCalledWith('https://example.com/installer.exe', 'installer.exe');

            window.removeEventListener('vylo_open_settings_modal', handler);
        });
    });

    it('runs startup health check and displays alert modal if damaged modules were purged', async () => {
        window.pywebview = {
            api: {
                test_connection: vi.fn(),
                get_app_settings: vi.fn().mockResolvedValue({ status: 'success', data: {} }),
                run_startup_health_check: vi.fn().mockResolvedValue({
                    status: 'success',
                    healthy_count: 3,
                    recovered: [],
                    purged: [
                        {
                            module: 'PHP 7.4',
                            reason_key: 'backend.health.purged_version_unavailable',
                            args: { module: 'PHP 7.4' },
                            preserved_data_path: null,
                        }
                    ],
                    deferred_offline: []
                }),
            }
        };

        render(<App />);

        await waitFor(() => {
            expect(screen.getByText(/Startup Health Check & Cleansing Report/i)).toBeInTheDocument();
            expect(screen.getByText(/Damaged & Cleaned Modules/i)).toBeInTheDocument();
        });
    });

    it('does not re-render AppContent or LogsPanel when AI streaming chunks arrive', async () => {
        window.pywebview = {
            api: {
                test_connection: vi.fn(),
                get_app_settings: vi.fn().mockResolvedValue({ status: 'success', data: {} }),
                ai_get_chat_history: vi.fn().mockResolvedValue({ status: 'success', data: [] }),
            },
        };

        await act(async () => {
            render(<App />);
            await Promise.resolve();
        });

        await waitFor(() => {
            expect(screen.getByText('dashboard-main')).toBeInTheDocument();
            expect(window.pywebview!.api!.get_app_settings).toHaveBeenCalled();
        });

        // Allow initial provider effects to settle before counting renders during streaming
        await act(async () => {
            await Promise.resolve();
        });

        const rendersBeforeStream = logsPanelRenderCount;

        await act(async () => {
            window.dispatchEvent(new CustomEvent('vylo_ai_chunk', { detail: { chunk: 'tok1 ', is_done: false } }));
        });
        await act(async () => {
            window.dispatchEvent(new CustomEvent('vylo_ai_chunk', { detail: { chunk: 'tok2 ', is_done: false } }));
        });
        await act(async () => {
            window.dispatchEvent(new CustomEvent('vylo_ai_chunk', { detail: { chunk: 'tok3', is_done: false } }));
        });

        expect(logsPanelRenderCount).toBe(rendersBeforeStream);
    });

    it('applies glass-canvas to the root shell container while preserving layout', () => {
        window.pywebview = { api: { test_connection: vi.fn() } };
        const { container } = render(<App />);
        const rootShell = container.firstElementChild;
        expect(rootShell).toHaveClass('glass-canvas');
        expect(rootShell).toHaveClass('flex', 'flex-col', 'h-screen');
    });

    it('applies md:ml-[220px] on bootstrap when get_app_settings returns sidebar_density compact', async () => {
        const getAppSettings = vi.fn().mockResolvedValue({
            status: 'success',
            data: { sidebar_density: 'compact' },
        });
        window.pywebview = { api: { test_connection: vi.fn(), get_app_settings: getAppSettings } };

        render(<App />);

        const mainWrapper = await waitFor(() => {
            const el = screen.getByText('dashboard-main').closest('.transition-\\[margin\\]');
            expect(el).toHaveClass('md:ml-[220px]');
            return el;
        });
        expect(mainWrapper).not.toHaveClass('md:ml-sidebar-width');
        expect(screen.getByText(/density=compact/)).toBeInTheDocument();
    });

    it('updates main content margin in real-time on vylo_sidebar_density_changed and keeps md:ml-20 when collapsed', async () => {
        window.pywebview = {
            api: {
                test_connection: vi.fn(),
                get_app_settings: vi.fn().mockResolvedValue({ status: 'success', data: { sidebar_density: 'normal' } }),
            },
        };

        render(<App />);
        const mainWrapper = await waitFor(() => {
            const el = screen.getByText('dashboard-main').closest('.transition-\\[margin\\]');
            expect(el).toHaveClass('md:ml-sidebar-width');
            return el!;
        });
        expect(screen.getByText(/density=normal/)).toBeInTheDocument();

        await act(async () => {
            window.dispatchEvent(new CustomEvent('vylo_sidebar_density_changed', { detail: { density: 'compact' } }));
        });
        expect(mainWrapper).toHaveClass('md:ml-[220px]');
        expect(mainWrapper).not.toHaveClass('md:ml-sidebar-width');
        expect(screen.getByText(/density=compact/)).toBeInTheDocument();

        await act(async () => {
            screen.getByText('toggle-desktop').click();
        });
        expect(mainWrapper).toHaveClass('md:ml-20');
        expect(mainWrapper).not.toHaveClass('md:ml-[220px]');

        await act(async () => {
            screen.getByText('toggle-desktop').click();
            window.dispatchEvent(new CustomEvent('vylo_sidebar_density_changed', { detail: { density: 123 } }));
        });
        expect(mainWrapper).toHaveClass('md:ml-sidebar-width');
        expect(screen.getByText(/density=normal/)).toBeInTheDocument();
    });

    it('falls back to normal density when get_app_settings returns non-string sidebar_density', async () => {
        window.pywebview = {
            api: {
                test_connection: vi.fn(),
                get_app_settings: vi.fn().mockResolvedValue({ status: 'success', data: { sidebar_density: 123 } }),
            },
        };

        render(<App />);
        const mainWrapper = await waitFor(() => {
            const el = screen.getByText('dashboard-main').closest('.transition-\\[margin\\]');
            expect(el).toHaveClass('md:ml-sidebar-width');
            return el;
        });
        expect(mainWrapper).not.toHaveClass('md:ml-[220px]');
        expect(screen.getByText(/density=normal/)).toBeInTheDocument();
    });
});
