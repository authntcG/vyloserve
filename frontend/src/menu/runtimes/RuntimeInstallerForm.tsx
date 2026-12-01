import { useState, forwardRef, useImperativeHandle, useEffect, useContext, useRef, useCallback, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useToast } from '../../context/ToastContext';
import { RuntimesContext } from '../../context/RuntimesContext';
import FieldLabel from '../../components/FieldLabel';
import Button from '../../components/Button';
import RuntimeVersionSelect from './RuntimeVersionSelect';

export interface RuntimeInstallerRef {
    submit: () => Promise<boolean>;
}

export type RuntimeEngineKey = 'node' | 'python' | 'java' | 'go';

export interface RuntimeVersionOption {
    readonly value: string;
    readonly label: string;
}

export interface RuntimeFetchVersionsResponse {
    readonly status?: string;
    readonly data?: RuntimeVersionOption[];
}

export interface RuntimeInstallResponse {
    readonly status?: string;
    readonly message?: string;
    readonly args?: Record<string, unknown>;
}

export interface RuntimeInstallerFormProps {
    readonly engine: RuntimeEngineKey;
    readonly engineDisplayName: string;
    readonly checkboxId: string;
    readonly versionLabelKey: string;
    readonly successToastKey: string;
    readonly errorToastKey: string;
    readonly targetVersion?: string | null;
    readonly defaultVersion?: string;
    readonly requireVersionsList?: boolean;
    readonly fetchVersionsApi: () => Promise<RuntimeFetchVersionsResponse> | undefined;
    readonly installApi: (version: string, setAsActive: boolean) => Promise<RuntimeInstallResponse> | undefined;
    readonly versionHint?: ReactNode;
    readonly advancedContent?: ReactNode;
    readonly advancedMaxHeightClass?: string;
}

/**
 * Shared runtime installer form used by InstallNode, InstallPython, InstallJava, and InstallGo.
 */
const RuntimeInstallerForm = forwardRef<RuntimeInstallerRef, RuntimeInstallerFormProps>(({
    engine,
    engineDisplayName,
    checkboxId,
    versionLabelKey,
    successToastKey,
    errorToastKey,
    targetVersion,
    defaultVersion = '',
    requireVersionsList = false,
    fetchVersionsApi,
    installApi,
    versionHint,
    advancedContent,
    advancedMaxHeightClass = 'max-h-[200px]',
}, ref) => {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const runtimes = useContext(RuntimesContext);
    const isExternal = Boolean(runtimes?.runtimeData?.[engine]?.external?.exists);

    const [version, setVersion] = useState(targetVersion || defaultVersion);
    const [setAsActive, setSetAsActive] = useState(!isExternal);
    const [versionsList, setVersionsList] = useState<RuntimeVersionOption[]>([]);
    const [isLoading, setIsLoading] = useState(true);
    const [isAdvancedOpen, setIsAdvancedOpen] = useState(false);

    const tRef = useRef(t);
    tRef.current = t;
    const showToastRef = useRef(showToast);
    showToastRef.current = showToast;
    const targetVersionRef = useRef(targetVersion);
    targetVersionRef.current = targetVersion;
    const fetchVersionsApiRef = useRef(fetchVersionsApi);
    fetchVersionsApiRef.current = fetchVersionsApi;

    const fetchVersions = useCallback(async () => {
        setIsLoading(true);
        try {
            const res = await fetchVersionsApiRef.current();
            if (res?.status === 'success' && Array.isArray(res.data) && res.data.length > 0) {
                setVersionsList(res.data);
                if (!targetVersionRef.current) setVersion(res.data[0].value);
            } else {
                setVersionsList([]);
            }
        } catch {
            setVersionsList([]);
            showToastRef.current(tRef.current('runtimes.fetch_version_error'), 'error');
        } finally {
            setIsLoading(false);
        }
    }, []);

    useEffect(() => {
        fetchVersions();
    }, [fetchVersions]);

    useImperativeHandle(ref, () => ({
        submit: async () => {
            if (!version || (requireVersionsList && versionsList.length === 0)) {
                return false;
            }
            try {
                const res = await installApi(version, setAsActive);
                if (res?.status === 'success') {
                    showToast((res.message ? t(res.message, res.args || {}) : t(successToastKey)) as string, 'success');
                    return true;
                }
                if (res?.status === 'cancelled') {
                    showToast((res.message ? t(res.message, res.args || {}) : t('backend.runtimes.install_cancelled')) as string, 'info');
                    return false;
                }
                showToast((res?.message ? t(res.message, res.args || {}) : t(errorToastKey)) as string, 'error');
                return false;
            } catch {
                showToast(t('runtimes.sys_error'), 'error');
                return false;
            }
        },
    }));

    const versionSelectId = `runtime-${engine}-version-select`;

    return (
        <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-2">
                <FieldLabel htmlFor={versionSelectId}>{t(versionLabelKey)}</FieldLabel>
                <RuntimeVersionSelect
                    id={versionSelectId}
                    isLoading={isLoading}
                    versionsList={versionsList}
                    version={version}
                    setVersion={setVersion}
                    onRetry={fetchVersions}
                />
                {versionHint}
            </div>

            <div className="flex flex-col gap-1">
                <label
                    htmlFor={checkboxId}
                    className="flex items-start gap-3 p-3 rounded-lg transition-colors glass-card hover:bg-slate-100/70 dark:hover:bg-white/[0.06] cursor-pointer"
                >
                    <input
                        id={checkboxId}
                        type="checkbox"
                        checked={setAsActive}
                        onChange={(e) => setSetAsActive(e.target.checked)}
                        aria-label={t('runtimes.set_as_active_checkbox')}
                        className="mt-1 w-4 h-4 text-primary bg-slate-100 border-slate-300 rounded focus:ring-primary dark:ring-offset-slate-800 dark:bg-slate-700 dark:border-slate-600"
                    />
                    <div className="flex flex-col">
                        <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                            {t('runtimes.set_as_active_checkbox')}
                        </span>
                        <span className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                            {t('runtimes.set_as_active_tooltip')}
                        </span>
                    </div>
                </label>
                {isExternal && (
                    <div className="flex items-center gap-1.5 text-xs text-amber-600 dark:text-amber-500 mt-1 pl-1">
                        <span className="material-symbols-outlined text-[14px] shrink-0">info</span>
                        <span>{t('runtimes.set_as_active_override_hint', { engine: engineDisplayName })}</span>
                    </div>
                )}
            </div>

            {advancedContent && (
                <div className="border-t border-slate-200/80 dark:border-white/[0.08] pt-2">
                    <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setIsAdvancedOpen(!isAdvancedOpen)}
                        className="px-0 hover:bg-transparent hover:text-primary w-fit"
                    >
                        <span className={`material-symbols-outlined text-[18px] transition-transform duration-300 ${isAdvancedOpen ? 'rotate-180' : ''}`}>
                            expand_more
                        </span>
                        {t('runtimes.advanced_settings')}
                    </Button>
                    <div className={`flex flex-col gap-4 overflow-hidden transition-[max-height,opacity] duration-300 ${isAdvancedOpen ? `${advancedMaxHeightClass} opacity-100 mt-4` : 'max-h-0 opacity-0'}`}>
                        {advancedContent}
                    </div>
                </div>
            )}
        </div>
    );
});

export default RuntimeInstallerForm;
