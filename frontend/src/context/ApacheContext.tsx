import React, { createContext, useContext, useState, useEffect, useRef, useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useToast } from './ToastContext';
import { useAlert } from './AlertContext';
import { clampPercent } from '../utils/progress';
import type { ApacheVersionData } from '../menu/apache/InstallWizard';

export interface PortsStatusData {
    http: { port: number; status: 'listening' | 'ready' | 'conflict' };
    https: { port: number; status: 'listening' | 'ready' | 'conflict' };
}

export interface ApacheContextValue {
    // Status
    isFetchingApacheStatus: boolean;
    isApacheInstalled: boolean;
    installedApacheVersion: string | null;
    updateAvailable: string | null;
    apachePath: string;
    isApacheRunning: boolean;
    isTogglingServer: boolean;
    portsStatus: PortsStatusData | null;
    systemApache: { exists: boolean; version: string; path: string; running: boolean } | null;

    // Installation
    isInstallServerOpen: boolean;
    availableVersions: ApacheVersionData[];
    isFetchingVersions: boolean;
    installVersion: string;
    installUrl: string;
    httpPort: number;
    httpsPort: number;
    isInstalling: boolean;
    isCancelling: boolean;
    progress: number;
    progressText: string;
    setInstallVersion: React.Dispatch<React.SetStateAction<string>>;
    setInstallUrl: React.Dispatch<React.SetStateAction<string>>;
    setHttpPort: React.Dispatch<React.SetStateAction<number>>;
    setHttpsPort: React.Dispatch<React.SetStateAction<number>>;

    // Modal Visibility
    isOptionsOpen: boolean;

    // Modal Control
    openInstallModal: () => void;
    closeInstallModal: () => void;
    openOptionsModal: () => void;
    closeOptionsModal: () => void;
    restoreProgressWidget: () => void;

    // Actions
    fetchApacheStatus: () => Promise<void>;
    fetchAvailableVersions: () => Promise<void>;
    handleToggleServer: () => Promise<void>;
    handleInstallApache: () => Promise<void>;
    handleCancelInstall: () => Promise<void>;
    handleUpdateApacheClick: () => Promise<void>;
    handleUninstall: () => Promise<void>;
    openConfigFile: () => void;
    openDirectory: () => void;
    openLocalhost: () => void;
    openHtdocs: () => void;
    openConfDir: () => void;
    openLogsDir: () => void;
    openHttpdConf: () => void;
    openVhostsConf: () => void;
}

const ApacheContext = createContext<ApacheContextValue | undefined>(undefined);

export function ApacheProvider({ children }: { readonly children: React.ReactNode }) {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const { confirm } = useAlert();

    const tRef = useRef(t);
    tRef.current = t;

    // State Global & Instalasi
    const [isFetchingApacheStatus, setIsFetchingApacheStatus] = useState(true);
    const [isApacheInstalled, setIsApacheInstalled] = useState(false);
    const [installedApacheVersion, setInstalledApacheVersion] = useState<string | null>(null);
    const [apachePath, setApachePath] = useState<string>(t('apache.not_installed'));
    const [isApacheRunning, setIsApacheRunning] = useState(false);
    const [isTogglingServer, setIsTogglingServer] = useState(false);
    const [updateAvailable, setUpdateAvailable] = useState<string | null>(null);
    const [portsStatus, setPortsStatus] = useState<PortsStatusData | null>(null);
    const [systemApache, setSystemApache] = useState<{ exists: boolean; version: string; path: string; running: boolean } | null>(null);

    const [isInstallServerOpen, setIsInstallServerOpen] = useState(false);
    const isInstallServerOpenRef = useRef(isInstallServerOpen);
    isInstallServerOpenRef.current = isInstallServerOpen;
    const [availableVersions, setAvailableVersions] = useState<ApacheVersionData[]>([]);
    const [isFetchingVersions, setIsFetchingVersions] = useState(false);
    const [installVersion, setInstallVersion] = useState('');
    const [installUrl, setInstallUrl] = useState('');
    const [httpPort, setHttpPort] = useState(80);
    const [httpsPort, setHttpsPort] = useState(443);
    const [isInstalling, setIsInstalling] = useState(false);
    const [isCancelling, setIsCancelling] = useState(false);
    const [isOptionsOpen, setIsOptionsOpen] = useState(false);

    const [progress, setProgress] = useState(0);
    const [progressText, setProgressText] = useState('');
    const hideProgressTimeoutRef = useRef<number | null>(null);

    const openConfigFile = useCallback(() => {
        window.pywebview?.api?.open_apache_config?.();
    }, []);

    const openDirectory = useCallback(() => {
        window.pywebview?.api?.open_apache_directory?.();
    }, []);

    const openLocalhost = useCallback(() => {
        const port = portsStatus?.http?.port || httpPort || 80;
        const url = port === 80 ? 'http://localhost' : `http://localhost:${port}`;
        window.pywebview?.api?.open_browser?.(url);
    }, [portsStatus, httpPort]);

    const openHtdocs = useCallback(() => {
        window.pywebview?.api?.open_apache_htdocs?.();
    }, []);

    const openConfDir = useCallback(() => {
        window.pywebview?.api?.open_apache_conf_dir?.();
    }, []);

    const openLogsDir = useCallback(() => {
        window.pywebview?.api?.open_apache_logs_dir?.();
    }, []);

    const openHttpdConf = useCallback(() => {
        window.pywebview?.api?.open_apache_file?.('httpd');
    }, []);

    const openVhostsConf = useCallback(() => {
        window.pywebview?.api?.open_apache_file?.('vhosts');
    }, []);

    const fetchPortsStatus = async () => {
        try {
            const pRes = await window.pywebview?.api?.get_apache_ports_status?.();
            if (pRes?.status === 'success') {
                setPortsStatus(pRes.data);
            }
        } catch {
            // ignore
        }
    };

    const syncApacheVersions = async (installed: boolean) => {
        if (!installed) {
            setInstalledApacheVersion(null);
            setUpdateAvailable(null);
            return;
        }

        let activeVersion: string | null = null;
        const ver = await window.pywebview?.api?.get_apache_installed_versions?.();
        if (ver?.status === 'success') {
            activeVersion = ver.active || ver.data?.[0] || null;
            setInstalledApacheVersion(activeVersion);
        }

        if (!activeVersion) {
            setUpdateAvailable(null);
            return;
        }

        const avail = await window.pywebview?.api?.get_available_apache?.();
        if (avail?.status === 'success') {
            const filtered = (avail.data || []).filter((v: ApacheVersionData) => v.version !== activeVersion);
            setAvailableVersions(filtered);
            setUpdateAvailable(filtered[0]?.version ?? null);
        } else {
            setUpdateAvailable(null);
        }
    };

    const fetchApacheStatus = useCallback(async () => {
        setIsFetchingApacheStatus(true);
        try {
            const res = await window.pywebview?.api?.get_apache_status();
            const isInstalled = Boolean(res?.status === 'success' && res.installed);
            if (res?.status === 'success') {
                setIsApacheInstalled(res.installed);
                setApachePath(res.path || tRef.current('apache.not_installed'));
                setIsApacheRunning(res.running || false);
                setSystemApache(res.system_apache || null);
                if (res.system_apache?.exists && isInstallServerOpenRef.current) {
                    showToast(tRef.current('apache.system_installed_success'), 'success');
                    setIsInstallServerOpen(false);
                }
            }
            await fetchPortsStatus();
            await syncApacheVersions(isInstalled);
        } catch (e) {
            console.error(e);
        } finally {
            setIsFetchingApacheStatus(false);
        }
    }, [showToast]);

    const fetchApacheStatusRef = useRef(fetchApacheStatus);
    fetchApacheStatusRef.current = fetchApacheStatus;

    useEffect(() => {
        fetchApacheStatusRef.current();
        const handleVersionChanged = () => { fetchApacheStatusRef.current(); };
        window.addEventListener('apache_version_changed', handleVersionChanged);
        return () => window.removeEventListener('apache_version_changed', handleVersionChanged);
    }, []);

    useEffect(() => {
        const handleStatus = (e: any) => {
            const service = e.detail?.service;
            if (service !== 'apache' && service !== 'all') return;
            if (typeof e.detail.running === 'boolean') {
                setIsApacheRunning(e.detail.running);
            } else {
                fetchApacheStatusRef.current();
            }
        };

        const handleProg = (e: any) => {
            if (e.detail?.source && e.detail.source !== 'ApacheManager') return;
            if (e.detail) {
                const text = e.detail.text || '';
                const args = e.detail.args || {};
                const pct = clampPercent(e.detail.percent);
                setProgress(pct);
                setProgressText(tRef.current(text, args) as string);

                if (hideProgressTimeoutRef.current) {
                    window.clearTimeout(hideProgressTimeoutRef.current);
                    hideProgressTimeoutRef.current = null;
                }
                if (pct >= 100 || pct === 0) {
                    hideProgressTimeoutRef.current = window.setTimeout(() => {
                        setProgress(0);
                    }, 3000);
                }
            }
        };

        window.addEventListener('service_status_changed', handleStatus);
        window.addEventListener('vylo_progress', handleProg);
        return () => {
            window.removeEventListener('service_status_changed', handleStatus);
            window.removeEventListener('vylo_progress', handleProg);
            if (hideProgressTimeoutRef.current) window.clearTimeout(hideProgressTimeoutRef.current);
        };
    }, []);

    const handleToggleServer = useCallback(async () => {
        setIsTogglingServer(true);
        try {
            const api = window.pywebview?.api;
            const res = isApacheRunning ? await api?.stop_apache_server() : await api?.start_apache_server();
            if (res?.status === 'success') {
                showToast(tRef.current(res.message || '', res.args || {}) as string, 'success');
                setIsApacheRunning(!isApacheRunning);
                window.dispatchEvent(new CustomEvent('service_status_changed', { detail: { service: 'apache', running: !isApacheRunning } }));
            } else {
                showToast(tRef.current(res?.message || '', res?.args || {}) as string, 'error');
            }
        } catch (e) {
            console.error(e);
            showToast(tRef.current('apache.toggle_error'), 'error');
        } finally {
            setIsTogglingServer(false);
        }
    }, [isApacheRunning, showToast]);

    const fetchAvailableVersions = useCallback(async () => {
        setIsFetchingVersions(true);
        try {
            const res = await window.pywebview?.api?.get_available_apache();
            if (res?.status === 'success') {
                const filtered = res.data.filter((v: ApacheVersionData) => v.version !== installedApacheVersion);
                setAvailableVersions(filtered);
                if (filtered.length > 0) {
                    setInstallVersion(filtered[0].version);
                    setInstallUrl(filtered[0].url);
                }
            } else {
                showToast(tRef.current(res?.message || '', res?.args || {}) as string, 'error');
            }
        } catch (e) {
            console.error(e);
            showToast(tRef.current('apache.fetch_versions_error'), 'error');
        } finally {
            setIsFetchingVersions(false);
        }
    }, [installedApacheVersion, showToast]);

    const openInstallModal = useCallback(() => {
        setIsInstallServerOpen(true);
        if (availableVersions.length === 0) fetchAvailableVersions();
    }, [availableVersions.length, fetchAvailableVersions]);

    const closeInstallModal = useCallback(() => {
        setIsInstallServerOpen(false);
    }, []);

    const openOptionsModal = useCallback(() => {
        setIsOptionsOpen(true);
    }, []);

    const closeOptionsModal = useCallback(() => {
        setIsOptionsOpen(false);
    }, []);

    const restoreProgressWidget = useCallback(() => {
        if (isInstalling) setIsInstallServerOpen(true);
    }, [isInstalling]);

    const handleInstallApache = useCallback(async () => {
        if (!installVersion || !installUrl) return;
        setIsInstalling(true);
        setIsCancelling(false);
        setProgress(0);
        setProgressText(tRef.current('apache.installing_start'));
        try {
            const res = await window.pywebview?.api?.install_apache(installVersion, installUrl, httpPort);
            if (res?.status === 'cancelled') {
                showToast(tRef.current(res?.message || '', res?.args || {}) as string, 'info');
            } else {
                showToast(tRef.current(res?.message || '', res?.args || {}) as string, res?.status === 'success' ? 'success' : 'error');
            }
            if (res?.status === 'success') {
                setIsInstallServerOpen(false);
                fetchApacheStatus();
            }
        } catch (e) {
            console.error(e);
            showToast(tRef.current('apache.system_error'), 'error');
        } finally {
            setIsInstalling(false);
            setIsCancelling(false);
        }
    }, [installVersion, installUrl, httpPort, showToast, fetchApacheStatus]);

    const handleCancelInstall = useCallback(async () => {
        const ok = await confirm({
            title: tRef.current('common.cancel_install_title'),
            message: tRef.current('common.cancel_install_confirm'),
            type: 'danger',
            confirmText: tRef.current('common.cancel_install'),
            cancelText: tRef.current('common.continue_install')
        });
        if (!ok) return;

        setIsCancelling(true);
        try {
            await window.pywebview?.api?.cancel_installation('apache');
        } catch (e) {
            console.error(e);
            setIsCancelling(false);
        }
    }, [confirm]);

    const handleUpdateApacheClick = useCallback(async () => {
        if (!updateAvailable) return;

        let target = availableVersions.find(v => v.version === updateAvailable);
        if (!target) {
            setIsFetchingVersions(true);
            try {
                const res = await window.pywebview?.api?.get_available_apache();
                if (res?.status === 'success') {
                    const filtered = res.data.filter((v: ApacheVersionData) => v.version !== installedApacheVersion);
                    setAvailableVersions(filtered);
                    target = filtered.find((v: ApacheVersionData) => v.version === updateAvailable) || filtered[0];
                }
            } catch (e) {
                console.error(e);
            } finally {
                setIsFetchingVersions(false);
            }
        }

        if (!target) return;

        const isConfirmed = await confirm({
            title: tRef.current('apache.confirm_update'),
            message: `${tRef.current('apache.update_prefix')}${installedApacheVersion || ''}${tRef.current('apache.update_middle')}${target.version}${tRef.current('apache.update_suffix')}`,
            type: 'warning',
            confirmText: tRef.current('apache.yes_update'),
        });

        if (!isConfirmed) return;

        setInstallVersion(target.version);
        setInstallUrl(target.url);
        setIsInstallServerOpen(false);
        setIsInstalling(true);
        setProgress(0);
        setProgressText(tRef.current('apache.updating_start', { version: target.version }));

        try {
            const res = await window.pywebview?.api?.install_apache(target.version, target.url, httpPort);
            showToast(tRef.current(res?.message || '', res?.args || {}) as string, res?.status === 'success' ? 'success' : 'error');
            if (res?.status === 'success') {
                fetchApacheStatus();
                fetchAvailableVersions();
            }
        } catch (e) {
            console.error(e);
            showToast(tRef.current('apache.system_error'), 'error');
        } finally {
            setIsInstalling(false);
            setProgress(0);
            setIsInstallServerOpen(false);
        }
    }, [updateAvailable, availableVersions, installedApacheVersion, confirm, httpPort, showToast, fetchApacheStatus, fetchAvailableVersions]);

    const handleUninstall = useCallback(async () => {
        if (!await confirm({
            title: tRef.current('apache.uninstall_apache'),
            message: <p className="text-slate-700 dark:text-slate-300">{tRef.current('apache.confirm_uninstall')} <strong className="text-slate-900 dark:text-white">Apache Web Server</strong>?</p>,
            type: 'danger',
            confirmText: tRef.current('apache.yes_uninstall'),
        })) return;

        try {
            const res = await window.pywebview?.api?.uninstall_apache();
            showToast(tRef.current(res?.message || '', res?.args || {}) as string, res?.status === 'success' ? 'success' : 'error');
            if (res?.status === 'success') {
                fetchApacheStatus();
            }
        } catch (e) {
            console.error(e);
            showToast(tRef.current('apache.uninstall_error'), 'error');
        }
    }, [confirm, showToast, fetchApacheStatus]);

    const value = useMemo<ApacheContextValue>(() => ({
        isFetchingApacheStatus,
        isApacheInstalled,
        installedApacheVersion,
        updateAvailable,
        apachePath,
        isApacheRunning,
        isTogglingServer,
        isInstallServerOpen,
        availableVersions,
        isFetchingVersions,
        installVersion,
        installUrl,
        httpPort,
        httpsPort,
        isInstalling,
        isCancelling,
        progress,
        progressText,
        setInstallVersion,
        setInstallUrl,
        setHttpPort,
        setHttpsPort,
        isOptionsOpen,
        openInstallModal,
        closeInstallModal,
        openOptionsModal,
        closeOptionsModal,
        restoreProgressWidget,
        fetchApacheStatus,
        fetchAvailableVersions,
        handleToggleServer,
        handleInstallApache,
        handleCancelInstall,
        handleUpdateApacheClick,
        handleUninstall,
        portsStatus,
        systemApache,
        openConfigFile,
        openDirectory,
        openLocalhost,
        openHtdocs,
        openConfDir,
        openLogsDir,
        openHttpdConf,
        openVhostsConf,
    }), [
        isFetchingApacheStatus,
        isApacheInstalled,
        installedApacheVersion,
        updateAvailable,
        apachePath,
        isApacheRunning,
        isTogglingServer,
        portsStatus,
        isInstallServerOpen,
        availableVersions,
        isFetchingVersions,
        installVersion,
        installUrl,
        httpPort,
        httpsPort,
        isInstalling,
        isCancelling,
        progress,
        progressText,
        isOptionsOpen,
        openInstallModal,
        closeInstallModal,
        openOptionsModal,
        closeOptionsModal,
        restoreProgressWidget,
        fetchApacheStatus,
        fetchAvailableVersions,
        handleToggleServer,
        handleInstallApache,
        handleCancelInstall,
        handleUpdateApacheClick,
        handleUninstall,
        systemApache,
        openConfigFile,
        openDirectory,
        openLocalhost,
        openHtdocs,
        openConfDir,
        openLogsDir,
        openHttpdConf,
        openVhostsConf,
    ]);

    return <ApacheContext.Provider value={value}>{children}</ApacheContext.Provider>;
}

export function useApache(): ApacheContextValue {
    const ctx = useContext(ApacheContext);
    if (!ctx) {
        throw new Error('useApache must be used within an ApacheProvider');
    }
    return ctx;
}
