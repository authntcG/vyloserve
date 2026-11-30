import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import QRCodeStyling from 'qr-code-styling';
import Modal from '../../../components/Modal';
import Button from '../../../components/Button';
import { useToast } from '../../../context/ToastContext';

export interface TunnelQrModalProps {
    readonly isOpen: boolean;
    readonly onClose: () => void;
    readonly url: string;
    readonly label: string;
}

export default function TunnelQrModal({ isOpen, onClose, url, label }: TunnelQrModalProps) {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const qrContainerRef = useRef<HTMLDivElement | null>(null);
    const [isContainerReady, setIsContainerReady] = useState(false);
    const qrInstanceRef = useRef<QRCodeStyling | null>(null);

    const handleQrRef = useCallback((node: HTMLDivElement | null) => {
        qrContainerRef.current = node;
        setIsContainerReady(Boolean(node));
    }, []);

    useEffect(() => {
        const container = qrContainerRef.current;
        if (!isOpen || !url || !isContainerReady || !container) return;

        container.replaceChildren();
        const qr = new QRCodeStyling({
            width: 220,
            height: 220,
            type: 'canvas',
            data: url,
            margin: 10,
            dotsOptions: {
                color: '#0f172a',
                type: 'rounded',
            },
            backgroundOptions: {
                color: '#ffffff',
            },
            cornersSquareOptions: {
                color: '#0f172a',
                type: 'extra-rounded',
            },
            qrOptions: {
                errorCorrectionLevel: 'M',
            },
        });
        qr.append(container);
        qrInstanceRef.current = qr;

        return () => {
            container.replaceChildren();
            qrInstanceRef.current = null;
        };
    }, [isOpen, url, isContainerReady]);

    const handleCopyUrl = async () => {
        if (!url) return;
        try {
            await navigator.clipboard.writeText(url);
            showToast(t('tools.tunnels.url_copied'), 'success');
        } catch {
            showToast(t('common.copy_failed', 'Failed to copy to clipboard'), 'error');
        }
    };

    const handleCopyImage = async () => {
        const qr = qrInstanceRef.current;
        if (!qr) return;
        try {
            const rawData = await qr.getRawData('png');
            if (!rawData) {
                showToast(t('tools.tunnels.qr_copy_image_failed'), 'error');
                return;
            }
            const blob = rawData instanceof Blob ? rawData : new Blob([rawData as unknown as BlobPart], { type: 'image/png' });
            await navigator.clipboard.write([new ClipboardItem({ 'image/png': blob })]);
            showToast(t('tools.tunnels.qr_image_copied'), 'success');
        } catch {
            showToast(t('tools.tunnels.qr_copy_image_failed'), 'error');
        }
    };

    const handleDownloadPng = () => {
        const qr = qrInstanceRef.current;
        if (!qr) return;
        const safeName = (label || 'tunnel').replaceAll(/[^a-zA-Z0-9._-]+/g, '-').toLowerCase();
        qr.download({ name: `vyloserve-${safeName}-qr`, extension: 'png' });
    };

    return (
        <Modal
            isOpen={isOpen}
            onClose={onClose}
            title={t('tools.tunnels.qr_modal_title')}
            icon="qr_code_2"
            maxWidthClass="sm:w-[420px]"
            customFooter={
                <div className="flex flex-wrap items-center justify-end gap-2 w-full">
                    <Button variant="secondary" size="sm" icon="content_copy" onClick={handleCopyImage}>
                        {t('tools.tunnels.qr_copy_image')}
                    </Button>
                    <Button variant="primary" size="sm" icon="download" onClick={handleDownloadPng}>
                        {t('tools.tunnels.qr_download_png')}
                    </Button>
                </div>
            }
        >
            <div className="flex flex-col items-center gap-4 text-center">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t('tools.tunnels.qr_modal_desc')}
                </p>
                <div className="p-3 bg-white rounded-xl border border-slate-200 shadow-xs inline-flex items-center justify-center">
                    <div ref={handleQrRef} data-testid="tunnel-qr-canvas" />
                </div>
                <div className="w-full flex flex-col gap-1.5 min-w-0">
                    {label && (
                        <span className="text-xs font-semibold text-slate-800 dark:text-slate-200 truncate">
                            {label}
                        </span>
                    )}
                    <div className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800 min-w-0">
                        <span className="font-mono text-xs text-primary break-all text-left flex-1">
                            {url}
                        </span>
                        <button
                            type="button"
                            onClick={handleCopyUrl}
                            title={t('tools.tunnels.copy_url')}
                            aria-label={t('tools.tunnels.copy_url')}
                            className="p-1.5 rounded-md text-slate-500 hover:text-primary hover:bg-slate-200/60 dark:hover:bg-slate-800 transition-colors shrink-0 cursor-pointer"
                        >
                            <span className="material-symbols-outlined text-[16px]">content_copy</span>
                        </button>
                    </div>
                </div>
            </div>
        </Modal>
    );
}
