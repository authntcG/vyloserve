import type { TFunction } from 'i18next';
import { useNetworkStatus } from '../../context/NetworkContext';
import Select, { type SelectOption } from '../../components/Select';
import FieldLabel from '../../components/FieldLabel';
import InfoBox from '../../components/InfoBox';
import OfflineBanner from '../../components/OfflineBanner';
import Button from '../../components/Button';
import {
    type RuntimeEngineType,
    RAW_FRAMEWORKS,
    RAW_FRAMEWORK_BY_ENGINE,
    getFrameworkOptionsForEngine,
} from './newProjectConfig';

export interface FreshInstallFieldsProps {
    readonly projectType: RuntimeEngineType;
    readonly frameworkToInstall: string;
    readonly onFrameworkChange: (v: string) => void;
    readonly specificVersion: string;
    readonly onSpecificVersionChange: (v: string) => void;
    readonly frameworkVersions: SelectOption<string>[];
    readonly isLoadingFrameworkVersions: boolean;
    readonly isCreating: boolean;
    readonly installLocation: string;
    readonly onInstallLocationChange: (v: string) => void;
    readonly onBrowseFolder: () => void;
    readonly onOpenAdvanced: () => void;
    readonly useVenv: boolean;
    readonly onUseVenvChange: (v: boolean) => void;
    readonly t: TFunction;
}

export function FreshInstallFields({
    projectType,
    frameworkToInstall,
    onFrameworkChange,
    specificVersion,
    onSpecificVersionChange,
    frameworkVersions,
    isLoadingFrameworkVersions,
    isCreating,
    installLocation,
    onInstallLocationChange,
    onBrowseFolder,
    onOpenAdvanced,
    useVenv,
    onUseVenvChange,
    t,
}: FreshInstallFieldsProps) {
    const { isOnline } = useNetworkStatus();
    const isRawFramework = RAW_FRAMEWORKS.has(frameworkToInstall);
    const versionOptions: SelectOption<string>[] = [
        { value: '', label: t('apache.framework_version_latest') },
        ...frameworkVersions,
    ];

    return (
        <div className="flex flex-col gap-4 animate-in fade-in">
            {!isOnline && !isRawFramework && (
                <OfflineBanner
                    description={t('apache.offline_framework_desc', { framework: frameworkToInstall })}
                    actionButton={
                        <Button
                            variant="primary"
                            size="sm"
                            icon="code"
                            onClick={() => onFrameworkChange(RAW_FRAMEWORK_BY_ENGINE[projectType])}
                            disabled={isCreating}
                            className="text-xs px-2.5 py-1.5"
                        >
                            {t('apache.switch_to_raw_offline')}
                        </Button>
                    }
                />
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="flex flex-col gap-2">
                    <FieldLabel htmlFor="apache_new_project_framework" tone="primary">{t('apache.framework_to_install')}</FieldLabel>
                    <Select
                        id="apache_new_project_framework"
                        searchable={false}
                        options={getFrameworkOptionsForEngine(projectType, t)}
                        value={frameworkToInstall}
                        onChange={onFrameworkChange}
                        placeholder={t('apache.framework_to_install')}
                        disabled={isCreating}
                    />
                </div>

                <div className="flex flex-col gap-2">
                    <FieldLabel htmlFor="apache_new_project_framework_version">{t('apache.framework_version_label')}</FieldLabel>
                    <Select
                        id="apache_new_project_framework_version"
                        searchable={versionOptions.length > 5}
                        options={versionOptions}
                        value={specificVersion}
                        onChange={onSpecificVersionChange}
                        placeholder={t('apache.framework_version_latest')}
                        disabled={isCreating || isRawFramework}
                        loading={isLoadingFrameworkVersions}
                        loadingText={t('apache.loading')}
                    />
                </div>
            </div>

            {projectType === 'python' && (
                <div className="flex items-center gap-2 pt-1">
                    <input
                        id="apache_new_project_use_venv"
                        type="checkbox"
                        checked={useVenv}
                        onChange={(e) => onUseVenvChange(e.target.checked)}
                        disabled={isCreating}
                        className="rounded border-border text-primary focus:ring-primary h-4 w-4 cursor-pointer"
                    />
                    <label htmlFor="apache_new_project_use_venv" className="text-xs text-text-secondary select-none cursor-pointer">
                        {t('apache.use_python_venv')}
                    </label>
                </div>
            )}

            {installLocation ? (
                <div className="text-xs text-slate-500 flex items-center justify-between bg-slate-50 dark:bg-slate-900/50 p-2.5 rounded-lg border border-slate-200 dark:border-slate-800">
                    <span className="truncate flex items-center gap-1.5">
                        <span className="material-symbols-outlined text-[16px]">folder_open</span>
                        {t('apache.workspace_label')}<strong className="text-slate-700 dark:text-slate-300">{installLocation}</strong>
                    </span>
                    <button type="button" onClick={onOpenAdvanced} className="text-primary font-medium hover:underline shrink-0 outline-none">{t('apache.change')}</button>
                </div>
            ) : (
                <InfoBox tone="warning" icon="folder_special" title={t('apache.workspace_required')} className="animate-in fade-in zoom-in-95">
                    <span className="leading-relaxed">{t('apache.workspace_desc')}</span>
                    <div className="flex gap-2">
                        <input
                            id="apache_new_project_workspace_quick"
                            aria-label={t('apache.workspace_location')}
                            type="text"
                            value={installLocation}
                            onChange={(e) => onInstallLocationChange(e.target.value)}
                            disabled={isCreating}
                            placeholder={t('apache.placeholder_workspace')}
                            className="w-full bg-white dark:bg-slate-950 border border-amber-500/50 text-slate-900 dark:text-slate-100 text-sm rounded-lg focus:ring-amber-500 focus:border-amber-500 block p-2.5 outline-none transition-colors disabled:opacity-50"
                        />
                        <button
                            type="button"
                            onClick={onBrowseFolder}
                            disabled={isCreating}
                            className="px-4 border rounded-lg bg-amber-500/10 hover:bg-amber-500/20 dark:bg-slate-800 dark:hover:bg-slate-700 border-amber-500/50 text-amber-600 dark:text-amber-500 text-sm font-medium outline-none transition-colors"
                        >
                            {t('apache.browse')}
                        </button>
                    </div>
                </InfoBox>
            )}
        </div>
    );
}

export interface ExistingProjectFieldsProps {
    readonly documentRoot: string;
    readonly onDocumentRootChange: (v: string) => void;
    readonly isCreating: boolean;
    readonly isDetecting: boolean;
    readonly detectedFramework: string | null;
    readonly onBrowseExisting: () => void;
    readonly inputClasses: string;
    readonly t: TFunction;
}

export function ExistingProjectFields({
    documentRoot,
    onDocumentRootChange,
    isCreating,
    isDetecting,
    detectedFramework,
    onBrowseExisting,
    inputClasses,
    t,
}: ExistingProjectFieldsProps) {
    const isStandardDocroot = detectedFramework !== 'laravel' && detectedFramework !== 'codeigniter';
    return (
        <div className="flex flex-col gap-2 animate-in fade-in">
            <FieldLabel htmlFor="apache_existing_project_dir">{t('apache.project_directory')}</FieldLabel>
            <div className="flex gap-2">
                <input
                    id="apache_existing_project_dir"
                    type="text"
                    value={documentRoot}
                    onChange={(e) => onDocumentRootChange(e.target.value)}
                    disabled={isCreating}
                    placeholder={t('apache.placeholder_project_directory')}
                    className={inputClasses}
                />
                <button
                    type="button"
                    onClick={onBrowseExisting}
                    disabled={isCreating || isDetecting}
                    className={`px-4 font-medium text-sm border rounded-lg transition-colors outline-none ${
                        isCreating || isDetecting
                            ? 'bg-slate-50 text-slate-400 dark:bg-slate-900 border-slate-200'
                            : 'bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-300 border-slate-300 dark:border-slate-700'
                    }`}
                >
                    {t('apache.browse')}
                </button>
            </div>

            <div className="min-h-[28px]">
                {isDetecting && (
                    <span className="text-xs font-medium text-primary flex items-center gap-2 animate-pulse">
                        <span className="material-symbols-outlined text-[16px] animate-spin">sync</span> {t('apache.analyzing_directory')}
                    </span>
                )}
                {(!isDetecting && detectedFramework) && (
                    <div
                        className={`text-xs flex items-center gap-1.5 p-2 rounded-md border ${
                            detectedFramework === 'wordpress'
                                ? 'text-primary bg-primary/10 border-primary/20 dark:bg-primary/20 dark:border-primary/30'
                                : 'text-emerald-600 bg-emerald-500/10 border-emerald-500/20 dark:text-emerald-400 dark:bg-emerald-500/20 dark:border-emerald-500/30'
                        }`}
                    >
                        <span className="material-symbols-outlined text-[16px]">check_circle</span>
                        <span>
                            <strong>{detectedFramework.toUpperCase()}{t('apache.detected')}</strong>{' '}
                            {!isStandardDocroot ? t('apache.docroot_auto_public') : t('apache.docroot_standard')}
                        </span>
                    </div>
                )}
            </div>
        </div>
    );
}
