import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithToast } from '../../../test-utils';
import { ActiveSharesCard } from '../../../../src/menu/tools/tunnels/TunnelsComponents';
import TunnelQrModal from '../../../../src/menu/tools/tunnels/TunnelQrModal';

const { mockAppend, mockDownload, mockGetRawData, MockQRCodeStyling } = vi.hoisted(() => {
    const mockAppend = vi.fn((container: HTMLElement) => {
        const canvas = document.createElement('canvas');
        container.appendChild(canvas);
    });
    const mockDownload = vi.fn();
    const mockGetRawData = vi.fn().mockResolvedValue(new Blob(['png'], { type: 'image/png' }));
    const MockQRCodeStyling = vi.fn().mockImplementation(function () {
        return {
            append: mockAppend,
            download: mockDownload,
            getRawData: mockGetRawData,
        };
    });
    return { mockAppend, mockDownload, mockGetRawData, MockQRCodeStyling };
});

vi.mock('qr-code-styling', () => ({
    default: MockQRCodeStyling,
}));

describe('TunnelQrModal & ActiveSharesCard QR Integration', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        (globalThis as any).ClipboardItem = vi.fn().mockImplementation(function (items: Record<string, Blob>) {
            return items;
        });
        Object.defineProperty(navigator, 'clipboard', {
            value: {
                writeText: vi.fn().mockResolvedValue(undefined),
                write: vi.fn().mockResolvedValue(undefined),
            },
            configurable: true,
        });
    });

    it('opens TunnelQrModal from ActiveSharesCard and copies share URL', async () => {
        const user = userEvent.setup();
        const writeTextSpy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined);
        const onStop = vi.fn();

        renderWithToast(
            <ActiveSharesCard
                shares={[
                    { id: 'share-1', project_id: 'proj-1', url: 'https://demo-app.trycloudflare.com' },
                ]}
                projects={[{ id: 'proj-1', domain: 'demo-app.local', name: 'Demo App' }]}
                onStop={onStop}
            />
        );

        await user.click(screen.getByRole('button', { name: 'tools.tunnels.copy_url' }));
        expect(writeTextSpy).toHaveBeenCalledWith('https://demo-app.trycloudflare.com');

        await user.click(screen.getByRole('button', { name: 'tools.tunnels.show_qr' }));
        expect(await screen.findByText('tools.tunnels.qr_modal_title')).toBeInTheDocument();
        await waitFor(() => {
            expect(MockQRCodeStyling).toHaveBeenCalledWith(
                expect.objectContaining({
                    data: 'https://demo-app.trycloudflare.com',
                })
            );
            expect(mockAppend).toHaveBeenCalledTimes(1);
        });
    });

    it('supports Copy URL, Copy Image, and Download PNG inside TunnelQrModal', async () => {
        const user = userEvent.setup();
        const writeTextSpy = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue(undefined);
        const writeSpy = vi.fn().mockResolvedValue(undefined);
        Object.defineProperty(navigator.clipboard, 'write', {
            value: writeSpy,
            configurable: true,
        });

        renderWithToast(
            <TunnelQrModal
                isOpen={true}
                onClose={vi.fn()}
                url="https://api-test.shares.zrok.io"
                label="api-test.local"
            />
        );

        expect(screen.getByText('api-test.local')).toBeInTheDocument();
        expect(screen.getByText('https://api-test.shares.zrok.io')).toBeInTheDocument();

        await user.click(screen.getByRole('button', { name: 'tools.tunnels.copy_url' }));
        expect(writeTextSpy).toHaveBeenCalledWith('https://api-test.shares.zrok.io');

        await user.click(screen.getByRole('button', { name: 'tools.tunnels.qr_copy_image' }));
        await waitFor(() => {
            expect(mockGetRawData).toHaveBeenCalledWith('png');
            expect(writeSpy).toHaveBeenCalledTimes(1);
        });

        await user.click(screen.getByRole('button', { name: 'tools.tunnels.qr_download_png' }));
        expect(mockDownload).toHaveBeenCalledWith({
            name: 'vyloserve-api-test.local-qr',
            extension: 'png',
        });
    });

    it('shows error toast when Copy Image fails', async () => {
        const user = userEvent.setup();
        mockGetRawData.mockResolvedValueOnce(null);

        renderWithToast(
            <TunnelQrModal
                isOpen={true}
                onClose={vi.fn()}
                url="https://fail.trycloudflare.com"
                label="fail.local"
            />
        );

        await user.click(screen.getByRole('button', { name: 'tools.tunnels.qr_copy_image' }));
        expect(await screen.findByText('tools.tunnels.qr_copy_image_failed')).toBeInTheDocument();
    });
});
