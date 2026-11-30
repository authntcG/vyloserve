import { createRef } from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { act, render, screen } from '../../test-utils';
import { mockPywebviewApi, resetPywebviewApi } from '../../test-utils';
import { ToastProvider } from '../../../src/context/ToastContext';
import { AlertProvider } from '../../../src/context/AlertContext';
import { RuntimesProvider } from '../../../src/context/RuntimesContext';
import RuntimeInstallerForm, { type RuntimeInstallerRef } from '../../../src/menu/runtimes/RuntimeInstallerForm';

describe('RuntimeInstallerForm', () => {
    afterEach(() => {
        resetPywebviewApi();
    });

    it('shows external override hint when system runtime is detected and resolves false on cancelled install', async () => {
        mockPywebviewApi({
            get_node_status: vi.fn().mockResolvedValue({
                installed: false,
                version: '',
                versions: [],
                external: { exists: true, path: 'C:/Program Files/nodejs/node.exe', version: '20.10.0' },
            }),
            get_python_status: vi.fn().mockResolvedValue({ installed: false, versions: [] }),
            get_java_status: vi.fn().mockResolvedValue({ installed: false, versions: [] }),
            get_go_status: vi.fn().mockResolvedValue({ installed: false, versions: [] }),
        });

        const ref = createRef<RuntimeInstallerRef>();
        const installApi = vi.fn().mockResolvedValue({ status: 'cancelled' });

        render(
            <ToastProvider>
                <AlertProvider>
                    <RuntimesProvider>
                        <RuntimeInstallerForm
                            ref={ref}
                            engine="node"
                            engineDisplayName="Node.js"
                            checkboxId="test-active-node"
                            versionLabelKey="runtimes.node_version"
                            successToastKey="runtimes.node_install_success"
                            errorToastKey="runtimes.node_install_error"
                            fetchVersionsApi={() => Promise.resolve({ status: 'success', data: [{ value: '20.11.0', label: 'v20.11.0' }] })}
                            installApi={installApi}
                        />
                    </RuntimesProvider>
                </AlertProvider>
            </ToastProvider>
        );

        expect(await screen.findByText('v20.11.0')).toBeInTheDocument();
        expect(await screen.findByText(/runtimes\.set_as_active_override_hint/)).toBeInTheDocument();

        const checkbox = screen.getByRole('checkbox', { name: 'runtimes.set_as_active_checkbox' });
        expect(checkbox).toBeChecked();

        const result = await act(async () => ref.current!.submit());
        expect(result).toBe(false);
        expect(installApi).toHaveBeenCalledWith('20.11.0', true);
        expect(await screen.findByText('backend.runtimes.install_cancelled')).toBeInTheDocument();
    });

    it('associates version FieldLabel with RuntimeVersionSelect trigger via htmlFor/id', async () => {
        mockPywebviewApi({
            get_node_status: vi.fn().mockResolvedValue({ installed: false, versions: [] }),
            get_python_status: vi.fn().mockResolvedValue({ installed: false, versions: [] }),
            get_java_status: vi.fn().mockResolvedValue({ installed: false, versions: [] }),
            get_go_status: vi.fn().mockResolvedValue({ installed: false, versions: [] }),
        });

        render(
            <ToastProvider>
                <AlertProvider>
                    <RuntimesProvider>
                        <RuntimeInstallerForm
                            ref={createRef<RuntimeInstallerRef>()}
                            engine="node"
                            engineDisplayName="Node.js"
                            checkboxId="test-node-checkbox"
                            versionLabelKey="runtimes.node_version"
                            successToastKey="runtimes.node_install_success"
                            errorToastKey="runtimes.node_install_error"
                            fetchVersionsApi={() => Promise.resolve({ status: 'success', data: [{ value: '20.11.0', label: 'v20.11.0' }] })}
                            installApi={vi.fn()}
                        />
                    </RuntimesProvider>
                </AlertProvider>
            </ToastProvider>
        );

        expect(await screen.findByText('v20.11.0')).toBeInTheDocument();
        expect(screen.getByLabelText('runtimes.node_version')).toHaveAttribute('aria-haspopup', 'listbox');
    });
});
