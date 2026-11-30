import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import Card from '../../../components/Card';
import ToggleSwitch from '../../../components/ToggleSwitch';
import FieldLabel from '../../../components/FieldLabel';
import Button from '../../../components/Button';
import InstalledBadge from '../../../components/InstalledBadge';
import InfoBox from '../../../components/InfoBox';
import type { SelectOption } from '../../../components/Select';
import { useGit } from '../../../context/GitContext';
import { SharedAccountsCard, SharedAssignedProjectsCard, type SharedAccountCardItem } from './SharedGitCards';

export function GitInstallButton({
    installed,
    isLoading,
    isBlockedByExternal: _isBlockedByExternal,
    onClick,
    t
}: {
    readonly installed: boolean;
    readonly isLoading: boolean;
    readonly isBlockedByExternal: boolean;
    readonly onClick: () => void;
    readonly t: any;
}) {
    if (installed) {
        return <InstalledBadge />;
    }
    return (
        <Button
            variant="primary"
            icon="download"
            onClick={onClick}
            disabled={isLoading}
            className="whitespace-nowrap shrink-0 shadow-sm"
        >
            {t('tools.git.install_git')}
        </Button>
    );
}

export function GitLabInstallButton({
    installed,
    isLoading,
    onClick,
    t
}: {
    readonly installed: boolean;
    readonly isLoading: boolean;
    readonly onClick: () => void;
    readonly t: any;
}) {
    if (installed) {
        return <InstalledBadge />;
    }
    return (
        <Button
            variant="primary"
            icon="download"
            onClick={onClick}
            disabled={isLoading}
            className="whitespace-nowrap shrink-0 shadow-sm"
        >
            {t('tools.gitlab.install_cli')}
        </Button>
    );
}

export function ExternalCard({ gitData, t }: any) {
    if (!gitData.external?.exists || gitData.installed) return null;
    return (
        <div className="mt-6">
            <Card title={t('tools.git.native_os_card_title')} status={t('tools.git.native_os')} gridCols="grid-cols-1 md:grid-cols-2">
                <div className="flex flex-col gap-1 w-full min-w-0">
                    <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.version')}</span>
                    <span className="font-mono text-sm font-semibold text-slate-900 dark:text-slate-200 truncate">
                        {gitData.external.version}
                    </span>
                </div>
                <div className="flex flex-col gap-1 w-full min-w-0">
                    <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.architecture')}</span>
                    <span className="font-mono text-sm text-slate-900 dark:text-slate-200 truncate">
                        {t('tools.git.native_os')}
                    </span>
                </div>
                <div className="flex flex-col gap-1 col-span-1 md:col-span-2 w-full min-w-0">
                    <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.system_path_binary')}</span>
                    <span className="font-mono text-xs text-slate-600 dark:text-slate-400 truncate" title={gitData.external.path}>
                        {gitData.external.path}
                    </span>
                </div>
                <div className="col-span-1 md:col-span-2 mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 w-full min-w-0">
                    <div data-testid="external-git-warning-alert">
                        <InfoBox
                            tone="warning"
                            icon="warning"
                            title={`${t('tools.git.external_overview_title')} (v${gitData.external.version})`}
                        >
                            <div className="flex flex-col gap-1.5 min-w-0">
                                {gitData.external.path && (
                                    <span
                                        className="font-mono text-[11px] text-slate-700 dark:text-slate-300 bg-white/70 dark:bg-slate-950/50 px-2 py-0.5 rounded border border-amber-500/20 truncate"
                                        title={gitData.external.path}
                                    >
                                        {gitData.external.path}
                                    </span>
                                )}
                                <p className="leading-relaxed">
                                    {t('tools.git.external_overview_desc', { version: gitData.external.version, path: gitData.external.path })}
                                </p>
                                <div className="flex items-center gap-1.5 mt-0.5 text-amber-600 dark:text-amber-500 font-medium">
                                    <span className="material-symbols-outlined text-[16px] shrink-0">lock</span>
                                    <span className="leading-relaxed">{t('tools.git.external_locked')}</span>
                                </div>
                            </div>
                        </InfoBox>
                    </div>
                </div>
            </Card>
        </div>
    );
}

export function GitCoreSystemCard() {
    const { t } = useTranslation();
    const {
        gitData,
        updateAvailable,
        handleUpdateClick,
        setIsUninstallModalOpen,
        isProcessing,
        handleTogglePath
    } = useGit();

    const getCardStatus = () => {
        if (updateAvailable) return null;
        if (gitData.external?.exists) return t('tools.git.native_os');
        return gitData.in_path ? t('tools.git.path_active') : t('tools.git.isolated');
    };

    return (
        <Card
            title={t('tools.git.core_system_title')}
            status={getCardStatus()}
            updateVersion={updateAvailable?.version_text || null}
            gridCols="grid-cols-1 md:grid-cols-2"
            dropdownActions={
                <>
                    {updateAvailable && (
                        <button
                            type="button"
                            onClick={() => handleUpdateClick(updateAvailable)}
                            className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-primary hover:bg-primary/10 transition-colors"
                        >
                            <span className="material-symbols-outlined text-[16px] text-primary shrink-0">upgrade</span>
                            <span className="truncate">{t('ui.update.update_to_target', { version: updateAvailable.version_text })}</span>
                        </button>
                    )}
                    <button
                        type="button"
                        onClick={() => setIsUninstallModalOpen(true)}
                        disabled={isProcessing}
                        className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/20 disabled:opacity-50 transition-colors"
                    >
                        <span className="material-symbols-outlined text-[16px] text-red-500 shrink-0">delete</span>
                        <span className="truncate">{t('tools.git.uninstall_git')}</span>
                    </button>
                </>
            }
        >
            <div className="flex flex-col gap-1 w-full min-w-0">
                <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.version')}</span>
                <span className="font-mono text-sm text-slate-900 dark:text-slate-200 truncate">{gitData.version}</span>
            </div>
            <div className="flex flex-col gap-1 w-full min-w-0">
                <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.architecture')}</span>
                <span className="font-mono text-sm text-slate-900 dark:text-slate-200 truncate">{t('tools.git.arch_portable')}</span>
            </div>

            <div className="col-span-1 md:col-span-2 mt-2 pt-4 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between gap-4 w-full min-w-0">
                <div className="flex flex-col gap-0.5 flex-1 min-w-0">
                    <span className={`text-sm font-semibold truncate ${gitData.external?.exists ? 'text-slate-400' : 'text-slate-900 dark:text-white'}`}>
                        {t('tools.git.register_path')}
                    </span>
                    <span className="text-xs text-slate-500 dark:text-slate-400 line-clamp-2 break-words leading-relaxed">
                        {gitData.external?.exists ? t('tools.git.external_locked') : t('tools.git.register_path_desc')}
                    </span>
                </div>
                <div className="shrink-0 ml-4">
                    <ToggleSwitch
                        checked={gitData.external?.exists ? false : gitData.in_path}
                        onChange={handleTogglePath}
                        disabled={gitData.external?.exists || isProcessing}
                        label={t('tools.git.register_path')}
                    />
                </div>
            </div>

            {gitData.external?.exists && (
                <div data-testid="git-external-alert" className="col-span-1 md:col-span-2 mt-1">
                    <InfoBox
                        tone="warning"
                        icon="warning"
                        title={`${t('tools.git.external_overview_title')} (v${gitData.external.version})`}
                    >
                        <div className="flex flex-col gap-1.5 min-w-0">
                            {gitData.external.path && (
                                <span
                                    className="font-mono text-[11px] text-slate-700 dark:text-slate-300 bg-white/70 dark:bg-slate-950/50 px-2 py-0.5 rounded border border-amber-500/20 truncate"
                                    title={gitData.external.path}
                                >
                                    {gitData.external.path}
                                </span>
                            )}
                            <p className="leading-relaxed">
                                {t('tools.git.external_overview_desc', { version: gitData.external.version, path: gitData.external.path })}
                            </p>
                        </div>
                    </InfoBox>
                </div>
            )}
        </Card>
    );
}

export function GitGlobalConfigCard() {
    const { t } = useTranslation();
    const { configData, setConfigData, isProcessing, handleSaveConfig } = useGit();

    return (
        <Card title={t('tools.git.global_config')} status={t('tools.git.active')} gridCols="grid-cols-1">
            <div className="flex flex-col gap-4">
                <div className="flex flex-col gap-1 min-w-0">
                    <FieldLabel htmlFor="git_global_user_name_input" size="xs" tone="subtle">
                        {t('tools.git.global_user_name')} (
                        <code className="text-[10px] bg-slate-100 dark:bg-slate-800 px-1 rounded">user.name</code>)
                    </FieldLabel>
                    <input
                        id="git_global_user_name_input"
                        type="text"
                        value={configData.userName}
                        onChange={(e) => setConfigData({ ...configData, userName: e.target.value })}
                        disabled={isProcessing}
                        placeholder={t('tools.git.eg_name')}
                        className="w-full bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-sm outline-none focus:border-primary text-slate-900 dark:text-white disabled:opacity-50"
                    />
                </div>
                <div className="flex flex-col gap-1 min-w-0">
                    <FieldLabel htmlFor="git_global_user_email_input" size="xs" tone="subtle">
                        {t('tools.git.global_email')} (
                        <code className="text-[10px] bg-slate-100 dark:bg-slate-800 px-1 rounded">user.email</code>)
                    </FieldLabel>
                    <input
                        id="git_global_user_email_input"
                        type="email"
                        value={configData.userEmail}
                        onChange={(e) => setConfigData({ ...configData, userEmail: e.target.value })}
                        disabled={isProcessing}
                        placeholder={t('tools.git.eg_email')}
                        className="w-full bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-sm outline-none focus:border-primary text-slate-900 dark:text-white disabled:opacity-50"
                    />
                </div>
                <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex justify-end">
                    <button
                        type="button"
                        onClick={handleSaveConfig}
                        disabled={isProcessing}
                        className="bg-slate-900 dark:bg-white hover:bg-slate-800 disabled:opacity-50 text-white dark:text-slate-900 text-sm font-medium py-2 px-4 rounded-lg transition-colors"
                    >
                        {isProcessing ? t('tools.git.saving') : t('tools.git.save_config')}
                    </button>
                </div>
            </div>
        </Card>
    );
}

export function GitAccountsCard() {
    const { t } = useTranslation();
    const {
        accounts,
        setIsAccountModalOpen,
        setEditingAccount,
        handleDeleteAccount,
        handleSetDefaultAccount,
        isProcessing
    } = useGit();

    const accountItems: ReadonlyArray<SharedAccountCardItem> = useMemo(
        () =>
            accounts.map((acc) => ({
                id: acc.id,
                title: acc.label || acc.username,
                isDefault: acc.is_default,
                isPushActive: acc.is_push_active,
                requiresVpn: acc.requires_vpn,
                vpnReachable: acc.vpn_reachable,
                subtitleParts: [acc.username, acc.email, acc.endpoint].filter(Boolean),
                protocolChip: acc.protocol,
                authChip: acc.auth_mode,
                isSsh: acc.protocol === 'ssh',
            })),
        [accounts]
    );

    return (
        <SharedAccountsCard
            title={t('tools.git.accounts_card_title')}
            description={t('tools.git.accounts_card_desc')}
            addAccountLabel={t('tools.git.add_account')}
            emptyIcon="manage_accounts"
            emptyTitle={t('tools.git.no_accounts')}
            emptyDescription={t('tools.git.no_accounts_desc')}
            defaultBadgeLabel={t('tools.git.default_badge')}
            activePushBadgeLabel={t('tools.git.active_push_badge')}
            setDefaultLabel={t('tools.git.set_default')}
            editLabel={t('tools.git.edit_account')}
            deleteLabel={t('tools.git.delete_account')}
            iconAccentClass="bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
            defaultNonSshIcon="code"
            items={accountItems}
            isProcessing={isProcessing}
            onAddAccount={() => {
                setEditingAccount(null);
                setIsAccountModalOpen(true);
            }}
            onSetDefault={handleSetDefaultAccount}
            onEditAccount={(id) => {
                const target = accounts.find((a) => a.id === id) || null;
                setEditingAccount(target);
                setIsAccountModalOpen(true);
            }}
            onDeleteAccount={handleDeleteAccount}
        />
    );
}

export function GitAssignedProjectsCard() {
    const { t } = useTranslation();
    const {
        accounts,
        projects,
        isLoadingProjects,
        projectsAuthWarning,
        projectsVpnBlocked,
        projectsVpnHost,
        selectedAccountId,
        setSelectedAccountId,
        fetchProjects,
        handleOpenProjectInBrowser,
        setEditingAccount,
        setIsAccountModalOpen,
    } = useGit();

    const accountOptions: ReadonlyArray<SelectOption<string>> = useMemo(() => {
        return accounts.map((acc) => ({
            value: acc.id,
            label: `${acc.label || acc.username} (${acc.endpoint})`,
            sublabel: acc.is_default ? t('tools.git.default_badge') : undefined,
        }));
    }, [accounts, t]);

    const filterLabels = useMemo(() => ({
        all: t('tools.git.filter_all'),
        private: t('tools.git.filter_private'),
        public: t('tools.git.filter_public'),
        internal: t('tools.git.filter_internal'),
    }), [t]);

    const authWarningSlot = projectsAuthWarning ? (
        <InfoBox tone="warning" icon="warning" title={t('tools.git.github_auth_warning_title')}>
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <p className="leading-relaxed">{t('tools.git.github_auth_warning_desc')}</p>
                <Button
                    variant="secondary"
                    size="sm"
                    icon="key"
                    onClick={() => {
                        const activeAcc = accounts.find((a) => a.id === selectedAccountId) || accounts[0] || null;
                        setEditingAccount(activeAcc);
                        setIsAccountModalOpen(true);
                    }}
                >
                    {t('tools.git.update_token_btn')}
                </Button>
            </div>
        </InfoBox>
    ) : null;

    return (
        <SharedAssignedProjectsCard
            title={t('tools.git.projects_card_title')}
            description={t('tools.git.projects_card_desc')}
            refreshLabel={t('tools.git.refresh_projects')}
            accountOptions={accountOptions}
            selectedAccountValue={selectedAccountId || (accounts[0]?.id ?? null)}
            showAccountSelector={accounts.length > 1}
            onSelectAccount={(newId) => {
                setSelectedAccountId(newId);
                fetchProjects(newId);
            }}
            onRefresh={() => fetchProjects(selectedAccountId)}
            authWarningSlot={authWarningSlot}
            vpnBlocked={projectsVpnBlocked}
            vpnHost={projectsVpnHost}
            projects={projects}
            isLoading={isLoadingProjects}
            filterLabels={filterLabels}
            filterAriaLabel={t('tools.git.filter_visibility_aria', 'Filter Git repositories by visibility')}
            emptyTitle={t('tools.git.no_projects')}
            emptyDescription={t('tools.git.no_projects_desc')}
            iconAccentClass="bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
            onOpenInBrowser={handleOpenProjectInBrowser}
        />
    );
}
