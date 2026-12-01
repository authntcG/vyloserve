// src/menu/apache/Settings.tsx
import { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { useToast } from '../../context/ToastContext';
import LogFileViewerModal from '../../components/LogFileViewerModal';
import Button from '../../components/Button';
import Select from '../../components/Select';
import FieldLabel from '../../components/FieldLabel';
import Skeleton from '../../components/skeleton/Skeleton';

export default function ApacheSettings() {
    const { t } = useTranslation();
    const { showToast } = useToast();

    const [installedVersions, setInstalledVersions] = useState<string[]>([]);
    const [activeVersion, setActiveVersion] = useState<string>('');
    const [isLoading, setIsLoading] = useState(true);
    const [logViewerType, setLogViewerType] = useState<'error' | 'access' | null>(null);

    useEffect(() => {
        const fetchInstalledVersions = async () => {
            setIsLoading(true);
            try {
                const api = window.pywebview?.api;
                if (api && typeof api.get_apache_installed_versions === 'function') {
                    const response = await api.get_apache_installed_versions();
                    if (response.status === 'success') {
                        setInstalledVersions(response.data);
                        setActiveVersion(response.active || '');
                        // Memicu trigger untuk main.tsx agar judul ikut terganti
                        window.dispatchEvent(new Event('apache_version_changed'));
                    } else {
                        showToast((t(response.message, response.args || {}) as string), 'error');
                    }
                }
            } catch (error){ console.error(error);
                showToast(t('apache.fetch_version_local_error'), "error");
            } finally {
                setIsLoading(false);
            }
        };

        fetchInstalledVersions();
    }, [showToast, t]);

    const handleVersionChange = async (newVersion: string) => {
        setActiveVersion(newVersion);

        try {
            const api = window.pywebview?.api;
            if (api && typeof api.set_apache_active_version === 'function') {
                const response = await api.set_apache_active_version(newVersion);
                if (response.status === 'success') {
                    showToast((t(response.message, response.args || {}) as string), 'success');
                    window.dispatchEvent(new Event('apache_version_changed'));
                } else {
                        showToast((t(response.message, response.args || {}) as string), 'error');
                }
            }
        } catch (error){ console.error(error);
            showToast(t('apache.save_version_settings_error'), "error");
        }
    };

    const handleOpenFile = async (fileType: string) => {
        try {
            const api = window.pywebview?.api;
            if (api && typeof api.open_apache_file === 'function') {
                const response = await api.open_apache_file(fileType);
                if (response.status === 'error') {
                    showToast((t(response.message, response.args || {}) as string), 'error');
                }
            }
        } catch (error){ console.error(error);
            showToast(t('apache.open_file_error'), "error");
        }
    };

    const fetchApacheLogContent = useCallback(async () => {
        const api = window.pywebview?.api;
        return api?.get_apache_log_content(logViewerType);
    }, [logViewerType]);

    return (
        <div className="flex flex-col gap-5">
            {/* Version Selector */}
            <div className="flex flex-col gap-2">
                {isLoading ? (
                    <div role="status" aria-busy="true" aria-live="polite" className="flex flex-col gap-2">
                        <FieldLabel>{t('apache.active_version')}</FieldLabel>
                        <Skeleton className="h-[42px] w-full rounded-lg" />
                    </div>
                ) : (
                    <Select
                        searchable={false}
                        label={t('apache.active_version')}
                        options={installedVersions.map(ver => ({ value: ver, label: t('common.apache_version', 'Apache {{version}}', { version: ver }) }))}
                        value={activeVersion || null}
                        onChange={handleVersionChange}
                        placeholder={t('apache.no_apache_installation_found')}
                        disabled={installedVersions.length === 0}
                    />
                )}

                <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t('apache.change_version_desc')}
                </p>
            </div>

            <hr className="border-slate-200 dark:border-slate-800" />

            {/* Quick Shortcuts */}
            <div className="flex flex-col gap-3">
                <h4 className="text-sm font-medium text-slate-700 dark:text-slate-300">{t('apache.essential_configurations')}</h4>

                {(() => {
                    if (isLoading) return (
                        <div role="status" aria-busy="true" aria-live="polite" className="grid grid-cols-1 md:grid-cols-2 gap-3">
                            <span className="sr-only">{t('common.loading')}</span>
                            {[1, 2, 3].map((item) => (
                                <div key={item} className="flex items-center gap-3 p-3 border border-slate-100 dark:border-slate-800/60 rounded-lg">
                                    <Skeleton className="w-6 h-6 rounded-md shrink-0" />
                                    <div className="flex flex-col gap-1.5 w-full">
                                        <Skeleton className="h-3.5 w-1/2 rounded" />
                                        <Skeleton className="h-2.5 w-3/4 rounded" />
                                    </div>
                                </div>
                            ))}
                        </div>
                    );
                    if (installedVersions.length === 0) return (
                    <div className="text-sm text-slate-500 italic p-3 border-dashed rounded-lg text-center glass-card">
                        {t('apache.install_first_config')}
                    </div>
                    );
                    return (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                        <button type="button" onClick={() => handleOpenFile('httpd')} className="flex items-center gap-3 p-3 glass-card rounded-lg hover:border-primary/60 dark:hover:border-primary/60 hover:bg-slate-100/60 dark:hover:bg-white/[0.06] transition-colors text-left group">
                            <span className="material-symbols-outlined text-slate-400 group-hover:text-primary transition-colors">description</span>
                            <div className="flex flex-col">
                                <span className="text-sm font-medium text-slate-900 dark:text-slate-100">httpd.conf</span>
                                <span className="text-xs text-slate-500">{t('apache.main_configuration')}</span>
                            </div>
                        </button>

                        <button type="button" onClick={() => handleOpenFile('vhosts')} className="flex items-center gap-3 p-3 glass-card rounded-lg hover:border-primary/60 dark:hover:border-primary/60 hover:bg-slate-100/60 dark:hover:bg-white/[0.06] transition-colors text-left group">
                            <span className="material-symbols-outlined text-slate-400 group-hover:text-primary transition-colors">link</span>
                            <div className="flex flex-col">
                                <span className="text-sm font-medium text-slate-900 dark:text-slate-100">vhosts.conf</span>
                                <span className="text-xs text-slate-500">{t('apache.virtual_domains_setup')}</span>
                            </div>
                        </button>

                        <div className="flex items-center gap-1 p-3 glass-card rounded-lg hover:border-primary/60 dark:hover:border-primary/60 hover:bg-slate-100/60 dark:hover:bg-white/[0.06] transition-colors group">
                            <button type="button" onClick={() => setLogViewerType('error')} className="flex items-center gap-3 flex-1 text-left min-w-0">
                                <span className="material-symbols-outlined text-slate-400 group-hover:text-primary transition-colors">bug_report</span>
                                <div className="flex flex-col min-w-0">
                                    <span className="text-sm font-medium text-slate-900 dark:text-slate-100">{t('settings.log_file_error')}</span>
                                    <span className="text-xs text-slate-500 truncate">{t('apache.view_crash_reports')}</span>
                                </div>
                            </button>
                            <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                icon="open_in_new"
                                onClick={() => handleOpenFile('error')}
                                title={t('common.open_externally') as string}
                                aria-label={t('common.open_externally') as string}
                                className="p-1.5 hover:text-primary shrink-0"
                            />
                        </div>

                        <div className="flex items-center gap-1 p-3 glass-card rounded-lg hover:border-primary/60 dark:hover:border-primary/60 hover:bg-slate-100/60 dark:hover:bg-white/[0.06] transition-colors group">
                            <button type="button" onClick={() => setLogViewerType('access')} className="flex items-center gap-3 flex-1 text-left min-w-0">
                                <span className="material-symbols-outlined text-slate-400 group-hover:text-primary transition-colors">receipt_long</span>
                                <div className="flex flex-col min-w-0">
                                    <span className="text-sm font-medium text-slate-900 dark:text-slate-100">{t('settings.log_file_access')}</span>
                                    <span className="text-xs text-slate-500 truncate">{t('apache.view_access_log_desc')}</span>
                                </div>
                            </button>
                        </div>
                    </div>
                    );
                })()}
            </div>

            <LogFileViewerModal
                isOpen={logViewerType !== null}
                onClose={() => setLogViewerType(null)}
                title={logViewerType === 'access' ? t('settings.log_file_access') : t('settings.log_file_error')}
                fetchContent={fetchApacheLogContent}
            />
        </div>
    );
}