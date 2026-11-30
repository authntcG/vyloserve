import type React from 'react';
import type { TFunction } from 'i18next';
import Select from '../../components/Select';
import FieldLabel from '../../components/FieldLabel';
import {
    type RuntimeEngineType,
    type RuntimesInfoMap,
    type PhpVersionOption,
    type DatabaseInstanceOption,
    buildRuntimeOptions,
} from './newProjectConfig';

export interface SetupModeSelectorProps {
    readonly isExistingLocal: boolean;
    readonly isCreating: boolean;
    readonly onChange: (isExisting: boolean) => void;
    readonly t: TFunction;
}

export function SetupModeSelector({ isExistingLocal, isCreating, onChange, t }: SetupModeSelectorProps) {
    return (
        <div className="flex p-1 bg-slate-100 dark:bg-slate-800/80 rounded-lg">
            <button
                type="button"
                disabled={isCreating}
                onClick={() => onChange(false)}
                className={`flex-1 py-2 text-sm font-semibold rounded-md transition-colors duration-200 outline-none disabled:cursor-not-allowed ${
                    !isExistingLocal
                        ? 'bg-white dark:bg-slate-700 shadow-sm text-primary dark:text-white'
                        : 'text-slate-500 hover:text-slate-700 dark:text-slate-400'
                }`}
            >
                🚀 {t('apache.fresh_install')}
            </button>
            <button
                type="button"
                disabled={isCreating}
                onClick={() => onChange(true)}
                className={`flex-1 py-2 text-sm font-semibold rounded-md transition-colors duration-200 outline-none disabled:cursor-not-allowed ${
                    isExistingLocal
                        ? 'bg-white dark:bg-slate-700 shadow-sm text-primary dark:text-white'
                        : 'text-slate-500 hover:text-slate-700 dark:text-slate-400'
                }`}
            >
                🔗 {t('apache.link_existing')}
            </button>
        </div>
    );
}

export interface PrimaryProjectFieldsProps {
    readonly projectName: string;
    readonly onProjectNameChange: (e: React.ChangeEvent<HTMLInputElement>) => void;
    readonly projectType: RuntimeEngineType;
    readonly onEngineChange: (newEngine: string) => void;
    readonly runtimesInfo: RuntimesInfoMap;
    readonly phpVersions: PhpVersionOption[];
    readonly selectedVersion: string;
    readonly onSelectedVersionChange: (v: string) => void;
    readonly isLoadingVersions: boolean;
    readonly proxyPort: number;
    readonly onProxyPortChange: (port: number) => void;
    readonly isCreating: boolean;
    readonly inputClasses: string;
    readonly t: TFunction;
}

export function PrimaryProjectFields({
    projectName,
    onProjectNameChange,
    projectType,
    onEngineChange,
    runtimesInfo,
    phpVersions,
    selectedVersion,
    onSelectedVersionChange,
    isLoadingVersions,
    proxyPort,
    onProxyPortChange,
    isCreating,
    inputClasses,
    t,
}: PrimaryProjectFieldsProps) {
    return (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 animate-in fade-in zoom-in-95 duration-200">
            <div className="flex flex-col gap-2 sm:col-span-2">
                <FieldLabel htmlFor="apache_new_project_name">{t('apache.project_name')}</FieldLabel>
                <input
                    id="apache_new_project_name"
                    type="text"
                    value={projectName}
                    onChange={onProjectNameChange}
                    disabled={isCreating}
                    placeholder={t('apache.placeholder_project_name')}
                    className={inputClasses}
                />
            </div>

            <div className="flex flex-col gap-2">
                <FieldLabel htmlFor="apache_new_project_environment">{t('apache.environment')}</FieldLabel>
                <Select
                    id="apache_new_project_environment"
                    searchable={false}
                    options={buildRuntimeOptions(runtimesInfo, t)}
                    value={projectType}
                    onChange={onEngineChange}
                    placeholder={t('apache.environment')}
                    disabled={isCreating}
                />
            </div>

            {projectType === 'php' ? (
                <div className="flex flex-col gap-2">
                    <FieldLabel htmlFor="apache_new_project_php_version">{t('apache.php_version_label')}</FieldLabel>
                    <Select
                        id="apache_new_project_php_version"
                        searchable={false}
                        options={phpVersions.map((php) => ({ value: php.version, label: `${php.name} (${php.version})` }))}
                        value={selectedVersion || null}
                        onChange={onSelectedVersionChange}
                        placeholder={t('apache.no_php_installed_exc')}
                        disabled={isCreating}
                        loading={isLoadingVersions}
                        loadingText={t('apache.loading')}
                    />
                </div>
            ) : (
                <div className="flex flex-col gap-2">
                    <FieldLabel htmlFor="apache_new_project_proxy_port">{t('apache.target_localhost_port')}</FieldLabel>
                    <input
                        id="apache_new_project_proxy_port"
                        type="number"
                        min={1024}
                        max={65535}
                        value={proxyPort}
                        onChange={(e) => onProxyPortChange(Number(e.target.value))}
                        disabled={isCreating}
                        placeholder="3000"
                        className={inputClasses}
                    />
                </div>
            )}
        </div>
    );
}

export interface AutoCreateDbSectionProps {
    readonly installedDbs: DatabaseInstanceOption[];
    readonly autoCreateDb: boolean;
    readonly onAutoCreateDbChange: (val: boolean) => void;
    readonly selectedDbId: string;
    readonly onSelectedDbIdChange: (val: string) => void;
    readonly targetDbName: string;
    readonly onTargetDbNameChange: (val: string) => void;
    readonly isCreating: boolean;
    readonly inputClasses: string;
    readonly t: TFunction;
}

export function AutoCreateDbSection({
    installedDbs,
    autoCreateDb,
    onAutoCreateDbChange,
    selectedDbId,
    onSelectedDbIdChange,
    targetDbName,
    onTargetDbNameChange,
    isCreating,
    inputClasses,
    t,
}: AutoCreateDbSectionProps) {
    if (installedDbs.length === 0) return null;

    return (
        <div className="flex flex-col gap-3 p-3.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/40">
            <div className="flex items-center gap-2">
                <input
                    id="auto_create_db_checkbox"
                    type="checkbox"
                    checked={autoCreateDb}
                    onChange={(e) => onAutoCreateDbChange(e.target.checked)}
                    disabled={isCreating}
                    className="rounded border-border text-primary focus:ring-primary h-4 w-4 cursor-pointer"
                />
                <label htmlFor="auto_create_db_checkbox" className="text-xs font-medium text-slate-800 dark:text-slate-200 cursor-pointer select-none">
                    {t('apache.auto_create_db')}
                </label>
            </div>
            {autoCreateDb && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pl-6 pt-1 animate-in fade-in duration-200">
                    <div className="flex flex-col gap-1.5">
                        <FieldLabel htmlFor="auto_create_db_select" size="xs">{t('apache.target_db_instance')}</FieldLabel>
                        <Select
                            id="auto_create_db_select"
                            options={installedDbs.map((db) => ({
                                value: db.id,
                                label: `${db.name || db.engine} (${db.engine.toUpperCase()} - Port ${db.port})`,
                            }))}
                            value={selectedDbId}
                            onChange={onSelectedDbIdChange}
                            disabled={isCreating}
                        />
                    </div>
                    <div className="flex flex-col gap-1.5">
                        <FieldLabel htmlFor="auto_create_db_name" size="xs">{t('apache.target_db_name')}</FieldLabel>
                        <input
                            id="auto_create_db_name"
                            type="text"
                            value={targetDbName}
                            onChange={(e) => onTargetDbNameChange(e.target.value.replace(/\W/g, '_'))}
                            disabled={isCreating}
                            placeholder="project_db"
                            className={inputClasses}
                        />
                    </div>
                </div>
            )}
        </div>
    );
}

export interface AdvancedSettingsSectionProps {
    readonly isOpen: boolean;
    readonly onToggle: () => void;
    readonly domainName: string;
    readonly onDomainNameChange: (v: string) => void;
    readonly domainExtension: string;
    readonly onDomainExtensionChange: (v: string) => void;
    readonly isCreating: boolean;
    readonly isExistingLocal: boolean;
    readonly installLocation: string;
    readonly onInstallLocationChange: (v: string) => void;
    readonly onBrowseFolder: () => void;
    readonly specificVersion: string;
    readonly onSpecificVersionChange: (v: string) => void;
    readonly inputClasses: string;
    readonly t: TFunction;
}

export function AdvancedSettingsSection({
    isOpen,
    onToggle,
    domainName,
    onDomainNameChange,
    domainExtension,
    onDomainExtensionChange,
    isCreating,
    isExistingLocal,
    installLocation,
    onInstallLocationChange,
    onBrowseFolder,
    specificVersion,
    onSpecificVersionChange,
    inputClasses,
    t,
}: AdvancedSettingsSectionProps) {
    return (
        <div className="border-t border-slate-200 dark:border-slate-800/60 pt-2">
            <button type="button" onClick={onToggle} className="flex items-center gap-2 text-sm font-medium text-slate-500 hover:text-primary transition-colors outline-none w-fit">
                <span className={`material-symbols-outlined text-[18px] transition-transform duration-300 ${isOpen ? 'rotate-180' : ''}`}>expand_more</span>
                {t('apache.advanced_settings')}
            </button>

            <div className={`flex flex-col gap-4 overflow-hidden transition-[max-height,opacity] duration-300 ${isOpen ? 'max-h-[600px] opacity-100 mt-4' : 'max-h-0 opacity-0'}`}>
                <div className="flex flex-col gap-2">
                    <FieldLabel htmlFor="apache_custom_domain_name" size="xs" tone="muted">{t('apache.custom_local_domain')}</FieldLabel>
                    <div className="flex shadow-sm rounded-lg">
                        <input id="apache_custom_domain_name" type="text" value={domainName} onChange={(e) => onDomainNameChange(e.target.value)} disabled={isCreating} className={`${inputClasses} rounded-r-none focus:ring-primary`} />
                        <input id="apache_custom_domain_ext" aria-label={t('apache.custom_local_domain')} type="text" value={domainExtension} onChange={(e) => onDomainExtensionChange(e.target.value)} disabled={isCreating} className="w-24 bg-slate-50 dark:bg-slate-900 border border-l-0 border-slate-300 dark:border-slate-700 text-slate-600 dark:text-slate-400 text-center font-medium text-sm rounded-r-lg outline-none disabled:opacity-50" />
                    </div>
                </div>

                {!isExistingLocal && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 border p-3 rounded-lg border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/30">
                        <div className="flex flex-col gap-2 col-span-1 sm:col-span-2">
                            <FieldLabel htmlFor="apache_adv_workspace_loc" size="xs" tone="muted" className="flex justify-between">
                                {t('apache.workspace_location')}
                                {installLocation && <span className="text-[10px] text-emerald-600 dark:text-emerald-400">{t('apache.saved')}</span>}
                            </FieldLabel>
                            <div className="flex gap-2">
                                <input id="apache_adv_workspace_loc" type="text" value={installLocation} onChange={(e) => onInstallLocationChange(e.target.value)} disabled={isCreating} placeholder={t('apache.placeholder_workspace_location')} className={inputClasses} />
                                <button type="button" onClick={onBrowseFolder} disabled={isCreating} className="px-3 border rounded-lg bg-white hover:bg-slate-100 dark:bg-slate-800 border-slate-300 dark:border-slate-700 text-sm outline-none transition-colors">{t('apache.browse')}</button>
                            </div>
                            <span className="text-[11px] text-slate-500">{t('apache.project_extracted_to')}<strong>{installLocation ? `${installLocation}\\${domainName}`.replaceAll('\\', '/') : '...'}</strong></span>
                        </div>

                        <div className="flex flex-col gap-2 col-span-1 sm:col-span-2">
                            <FieldLabel htmlFor="apache_adv_specific_version" size="xs" tone="muted">{t('apache.specific_version')}</FieldLabel>
                            <input id="apache_adv_specific_version" type="text" value={specificVersion} onChange={(e) => onSpecificVersionChange(e.target.value)} disabled={isCreating} placeholder={t('apache.placeholder_specific_version')} className={inputClasses} />
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}
