import { createRef } from 'react';
import { describe, it, expect, vi } from 'vitest';
import userEvent from '@testing-library/user-event';
import { act, fireEvent, screen, waitFor } from '../../test-utils';
import { mockPywebviewApi, renderWithToast } from '../../test-utils';
import NewProject, { type NewProjectRef } from '../../../src/menu/projects/NewProject';

const phpVersions = [
    { name: 'PHP', version: '8.2', port: 9002 },
    { name: 'PHP', version: '8.3', port: 9003 },
];

describe('NewProject', () => {
    it('defaults to fresh-install mode and slugifies the project name into the domain', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]) });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);

        await user.type(screen.getByLabelText('apache.project_name'), 'My Cool App!');
        await user.click(screen.getByText('apache.advanced_settings'));

        expect(screen.getByDisplayValue('my-cool-app')).toBeInTheDocument();
    });

    it('auto-selects the last installed PHP version once fetched', async () => {
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue(phpVersions) });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);

        expect(await screen.findByLabelText('apache.php_version_label')).toHaveTextContent('PHP (8.3)');
    });

    it('shows the "no PHP installed" option when there are no PHP versions', async () => {
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]) });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);

        expect(await screen.findByText('apache.no_php_installed_exc')).toBeInTheDocument();
    });

    it('shows the workspace-required warning until an install location is set, then browses and persists it', async () => {
        const user = userEvent.setup();
        const browseDirectory = vi.fn().mockResolvedValue('C:/workspace');
        const saveAppSettings = vi.fn().mockResolvedValue({ status: 'success' });
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue([]),
            browse_directory: browseDirectory,
            save_app_settings: saveAppSettings,
        });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
        expect(screen.getByText('apache.workspace_required')).toBeInTheDocument();

        await user.click(screen.getAllByText('apache.browse')[0]);

        expect(browseDirectory).toHaveBeenCalledTimes(1);
        expect(await screen.findByText('C:/workspace')).toBeInTheDocument();
        expect(saveAppSettings).toHaveBeenCalledWith({ default_apache_install_location: 'C:/workspace' });
    });

    it('restores the last-used install location from backend settings on mount', async () => {
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue([]),
            get_app_settings: vi.fn().mockResolvedValue({ status: 'success', data: { default_apache_install_location: 'C:/remembered' } }),
        });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);

        expect(await screen.findByText('C:/remembered')).toBeInTheDocument();
    });

    it('detects the framework and appends /public for a browsed existing Laravel project', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue([]),
            browse_directory: vi.fn().mockResolvedValue('C:/sites/my-app'),
            detect_framework: vi.fn().mockResolvedValue('laravel'),
        });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
        await user.click(screen.getByRole('button', { name: /apache.link_existing/ }));

        await user.click(screen.getByText('apache.browse'));

        expect(await screen.findByDisplayValue('C:/sites/my-app/public')).toBeInTheDocument();
        expect(screen.getByText(/LARAVEL/)).toBeInTheDocument();
    });

    it('does not append /public for a browsed existing WordPress project', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue([]),
            browse_directory: vi.fn().mockResolvedValue('C:/sites/blog'),
            detect_framework: vi.fn().mockResolvedValue('wordpress'),
        });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
        await user.click(screen.getByRole('button', { name: /apache.link_existing/ }));

        await user.click(screen.getByText('apache.browse'));

        expect(await screen.findByDisplayValue('C:/sites/blog')).toBeInTheDocument();
    });

    it('warns and does not submit when required fields (name/domain/php version) are missing', async () => {
        const create = vi.fn();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]), create_project: create });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);

        const result = await act(async () => ref.current!.submit());

        expect(result).toBe(false);
        expect(create).not.toHaveBeenCalled();
        expect(await screen.findByText('apache.new_project_req_error')).toBeInTheDocument();
    });

    it('warns and does not submit a fresh install without a workspace location', async () => {
        const user = userEvent.setup();
        const create = vi.fn();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue(phpVersions), create_project: create });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');
        await user.type(screen.getByLabelText('apache.project_name'), 'My App');

        const result = await act(async () => ref.current!.submit());

        expect(result).toBe(false);
        expect(create).not.toHaveBeenCalled();
        expect(await screen.findByText('apache.new_project_workspace_error')).toBeInTheDocument();
    });

    it('warns and does not submit an existing-project link without a document root', async () => {
        const user = userEvent.setup();
        const create = vi.fn();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue(phpVersions), create_project: create });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');
        await user.type(screen.getByLabelText('apache.project_name'), 'My App');
        await user.click(screen.getByRole('button', { name: /apache.link_existing/ }));

        const result = await act(async () => ref.current!.submit());

        expect(result).toBe(false);
        expect(create).not.toHaveBeenCalled();
        expect(await screen.findByText('apache.new_project_docroot_error')).toBeInTheDocument();
    });

    it('creates a fresh-install project with the correct payload and dispatches project_list_updated on success', async () => {
        const user = userEvent.setup();
        const create = vi.fn().mockResolvedValue({ status: 'success', message: 'apache.project_created', args: {} });
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue(phpVersions), create_project: create });
        const listener = vi.fn();
        window.addEventListener('project_list_updated', listener);
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');
        await user.type(screen.getByLabelText('apache.project_name'), 'My App');
        await user.click(screen.getByText('apache.advanced_settings'));
        await user.type(screen.getByPlaceholderText('apache.placeholder_workspace_location'), 'C:/workspace');

        const result = await act(async () => ref.current!.submit());

        expect(result).toBe(true);
        expect(create).toHaveBeenCalledWith(expect.objectContaining({
            name: 'My App', domain: 'my-app', php_version: '8.3', php_port: 9003,
            is_existing: false, framework: 'laravel', install_location: 'C:/workspace',
        }));
        expect(listener).toHaveBeenCalledTimes(1);
        expect(await screen.findByText('apache.project_created')).toBeInTheDocument();
        window.removeEventListener('project_list_updated', listener);
    });

    it('shows the API-provided error and resolves false when creation reports failure', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue(phpVersions),
            create_project: vi.fn().mockResolvedValue({ status: 'error', message: 'apache.project_conflict', args: {} }),
        });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');
        await user.type(screen.getByLabelText('apache.project_name'), 'My App');
        await user.click(screen.getByText('apache.advanced_settings'));
        await user.type(screen.getByPlaceholderText('apache.placeholder_workspace_location'), 'C:/workspace');

        const result = await act(async () => ref.current!.submit());

        expect(result).toBe(false);
        expect(await screen.findByText('apache.project_conflict')).toBeInTheDocument();
    });

    it('shows a generic backend-error toast and resolves false when creation throws', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue(phpVersions),
            create_project: vi.fn().mockRejectedValue(new Error('boom')),
        });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');
        await user.type(screen.getByLabelText('apache.project_name'), 'My App');
        await user.click(screen.getByText('apache.advanced_settings'));
        await user.type(screen.getByPlaceholderText('apache.placeholder_workspace_location'), 'C:/workspace');

        const result = await act(async () => ref.current!.submit());

        expect(result).toBe(false);
        expect(await screen.findByText('apache.new_project_backend_error')).toBeInTheDocument();
    });

    it('shows the progress bar only for ProjectManager-sourced events while creating', async () => {
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue(phpVersions),
            create_project: vi.fn().mockReturnValue(new Promise(() => {})),
        });
        const user = userEvent.setup();
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');
        await user.type(screen.getByLabelText('apache.project_name'), 'My App');
        await user.click(screen.getByText('apache.advanced_settings'));
        await user.type(screen.getByPlaceholderText('apache.placeholder_workspace_location'), 'C:/workspace');

        act(() => {
            ref.current!.submit();
        });

        act(() => {
            window.dispatchEvent(new CustomEvent('vylo_progress', { detail: { source: 'ProjectManager', percent: 50, text: 'backend.project.installing_runtime_deps', args: { framework: 'Next.js' } } }));
        });

        expect(await screen.findByText('backend.project.installing_runtime_deps')).toBeInTheDocument();
        expect(screen.getByText('50%')).toBeInTheDocument();
    });

    it('lets the user type the workspace location directly on the fresh-install field', async () => {
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]) });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);

        // Single atomic change: once installLocation is non-empty, the component swaps this
        // input for a read-only "confirmed workspace" label, so per-keystroke typing can't be used here.
        fireEvent.change(screen.getByPlaceholderText('apache.placeholder_workspace'), { target: { value: 'C:/typed-workspace' } });

        expect(screen.getByText('C:/typed-workspace')).toBeInTheDocument();
    });

    it('lets the user type the project directory directly when linking an existing project', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]) });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
        await user.click(screen.getByRole('button', { name: /apache.link_existing/ }));

        await user.type(screen.getByPlaceholderText('apache.placeholder_project_directory'), 'C:/typed-project');

        expect(screen.getByDisplayValue('C:/typed-project')).toBeInTheDocument();
    });

    it('changes the framework-to-install select', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]) });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);

        await user.click(screen.getByLabelText('apache.framework_to_install'));
        await user.click(screen.getByRole('option', { name: 'apache.framework_wordpress' }));

        expect(screen.getByLabelText('apache.framework_to_install')).toHaveTextContent('apache.framework_wordpress');
    });

    it('edits the domain name/extension, specific version, and environment fields in Advanced Settings', async () => {
        const user = userEvent.setup();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]) });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
        await user.click(screen.getByText('apache.advanced_settings'));

        await user.type(screen.getByDisplayValue('.test'), '2');
        await user.type(screen.getByPlaceholderText('apache.placeholder_specific_version'), '8.3.1');
        await user.click(screen.getByLabelText('apache.environment'));
        await user.click(screen.getByRole('option', { name: 'apache.php_engine' }));

        expect(screen.getByDisplayValue('.test2')).toBeInTheDocument();
        expect(screen.getByDisplayValue('8.3.1')).toBeInTheDocument();
    });

    it('does not crash and leaves the PHP version list empty when fetching installed PHP versions throws', async () => {
        mockPywebviewApi({ get_installed_php: vi.fn().mockRejectedValue(new Error('boom')) });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);

        expect(await screen.findByText('apache.no_php_installed_exc')).toBeInTheDocument();
    });

    it('leaves the document root unchanged when the user cancels the browse-existing dialog', async () => {
        const user = userEvent.setup();
        const detectFramework = vi.fn();
        mockPywebviewApi({ get_installed_php: vi.fn().mockResolvedValue([]), browse_directory: vi.fn().mockResolvedValue(''), detect_framework: detectFramework });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
        await user.click(screen.getByRole('button', { name: /apache.link_existing/ }));

        await user.click(screen.getByText('apache.browse'));

        expect(detectFramework).not.toHaveBeenCalled();
        expect(screen.getByPlaceholderText('apache.placeholder_project_directory')).toHaveValue('');
    });

    it('grays out uninstalled runtimes and allows selecting an installed Node.js runtime with live framework versions and proxy port', async () => {
        const user = userEvent.setup();
        const getFrameworkVersions = vi.fn().mockResolvedValue({
            status: 'success',
            data: [{ value: '5.4.8', label: 'v5.4.8 (Node ^18.0.0 || >=20.0.0)' }],
        });
        const create = vi.fn().mockResolvedValue({ status: 'success', message: 'apache.project_created', args: {} });
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue(phpVersions),
            get_project_runtimes_info: vi.fn().mockResolvedValue({
                status: 'success',
                data: {
                    php: { installed: true, version: '8.3', versions: ['8.3'] },
                    node: { installed: true, in_path: true, version: '20.11.0' },
                    python: { installed: true, in_path: false, version: '3.12.0' },
                    go: { installed: false, in_path: false, version: '' },
                    java: { installed: false, in_path: false, version: '' },
                },
            }),
            get_framework_versions: getFrameworkVersions,
            create_project: create,
        });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');

        await user.click(screen.getByLabelText('apache.environment'));
        const pyOption = screen.getByRole('option', { name: /apache\.runtime_python/ });
        expect(pyOption).toHaveAttribute('aria-disabled', 'false');

        const goOption = screen.getByRole('option', { name: /apache\.runtime_go/ });
        expect(goOption).toHaveAttribute('aria-disabled', 'true');

        const nodeOption = screen.getByRole('option', { name: /apache\.runtime_node/ });
        expect(nodeOption).toHaveAttribute('aria-disabled', 'false');
        await user.click(nodeOption);

        expect(await screen.findByLabelText('apache.target_localhost_port')).toHaveValue(5173);
        await waitFor(() => {
            expect(getFrameworkVersions).toHaveBeenCalledWith('node', 'react-vite', '20.11.0');
        });

        await user.click(screen.getByLabelText('apache.framework_version_label'));
        await user.click(screen.getByRole('option', { name: /v5\.4\.8/ }));

        await user.type(screen.getByLabelText('apache.project_name'), 'React Portal');
        fireEvent.change(screen.getByPlaceholderText('apache.placeholder_workspace'), { target: { value: 'C:/workspace' } });

        const result = await act(async () => ref.current!.submit());
        expect(result).toBe(true);
        expect(create).toHaveBeenCalledWith(expect.objectContaining({
            name: 'React Portal',
            domain: 'react-portal',
            project_type: 'node',
            proxy_port: 5173,
            framework: 'react-vite',
            specific_version: '5.4.8',
            install_location: 'C:/workspace',
        }));
    });

    it('supports auto-creating a database instance and passes payload on submit', async () => {
        const user = userEvent.setup();
        const create = vi.fn().mockResolvedValue({ status: 'success', message: 'backend.project.create_success' });
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue({ status: 'success', data: [{ name: 'PHP', version: '8.3' }] }),
            get_installed_databases: vi.fn().mockResolvedValue({
                status: 'success',
                data: [
                    { id: 'db_pg', name: 'Postgres 16', engine: 'postgres', port: 5432 },
                ],
            }),
            create_project: create,
        });
        const ref = createRef<NewProjectRef>();
        renderWithToast(<NewProject ref={ref} />);
        await screen.findByText('PHP (8.3)');

        await user.type(screen.getByLabelText('apache.project_name'), 'E-Commerce');
        fireEvent.change(screen.getByPlaceholderText('apache.placeholder_workspace'), { target: { value: 'C:/workspace' } });

        // Check the auto-create database checkbox
        const checkbox = await screen.findByLabelText('apache.auto_create_db');
        await user.click(checkbox);

        expect(screen.getByLabelText('apache.target_db_instance')).toBeInTheDocument();
        const dbNameInput = screen.getByLabelText('apache.target_db_name');
        expect(dbNameInput).toHaveValue('e_commerce');

        const result = await act(async () => ref.current!.submit());
        expect(result).toBe(true);
        expect(create).toHaveBeenCalledWith(expect.objectContaining({
            auto_create_db: true,
            db_instance_id: 'db_pg',
            target_db_name: 'e_commerce',
        }));
    });

    it('resets detecting state cleanly when detect_framework rejects during browse existing project', async () => {
        const user = userEvent.setup();
        const consoleErrorSpy = vi.spyOn(console, 'error').mockImplementation(() => undefined);
        try {
            mockPywebviewApi({
                get_installed_php: vi.fn().mockResolvedValue([]),
                browse_directory: vi.fn().mockResolvedValue('C:/sites/broken'),
                detect_framework: vi.fn().mockRejectedValue(new Error('scan failed')),
            });
            renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
            await user.click(screen.getByRole('button', { name: /apache.link_existing/ }));

            await user.click(screen.getByText('apache.browse'));

            await waitFor(() => {
                expect(screen.getByDisplayValue('C:/sites/broken')).toBeInTheDocument();
                expect(screen.getByText('apache.browse').closest('button')).not.toBeDisabled();
            });
        } finally {
            consoleErrorSpy.mockRestore();
        }
    });

    it('associates FieldLabel controls with Select triggers via htmlFor/id for getByLabelText', async () => {
        mockPywebviewApi({
            get_installed_php: vi.fn().mockResolvedValue(phpVersions),
            get_framework_versions: vi.fn().mockResolvedValue({ status: 'success', data: [{ value: '11.0', label: 'v11.0' }] }),
        });
        renderWithToast(<NewProject ref={createRef<NewProjectRef>()} />);
        await screen.findByText('PHP (8.3)');

        expect(screen.getByLabelText('apache.environment')).toHaveAttribute('aria-haspopup', 'listbox');
        expect(screen.getByLabelText('apache.php_version_label')).toHaveAttribute('aria-haspopup', 'listbox');
        expect(screen.getByLabelText('apache.framework_to_install')).toHaveAttribute('aria-haspopup', 'listbox');
        expect(screen.getByLabelText('apache.framework_version_label')).toHaveAttribute('aria-haspopup', 'listbox');
    });
});
