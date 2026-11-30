import { useEffect, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import Card from '../../../components/Card';
import EmptyState from '../../../components/EmptyState';
import Modal from '../../../components/Modal';
import ToggleSwitch from '../../../components/ToggleSwitch';
import SkeletonCard from '../../../components/skeleton/SkeletonCard';
import InfoBox from '../../../components/InfoBox';
import type { SelectOption } from '../../../components/Select';
import { useGitLab, type GitLabStatusData, type GitLabIssueItem } from '../../../context/GitLabContext';
import GitLabAccountModal from './GitLabAccountModal';
import { SharedAccountsCard, SharedAssignedProjectsCard, VpnBlockedInfoBox, type SharedAccountCardItem } from './SharedGitCards';

interface GitLabIntegrationTabProps {
    readonly onStatusLoaded?: (status: GitLabStatusData) => void;
}

const getCardStatus = (status: GitLabStatusData, t: TFunction): string => {
    if (status.is_external) return t('tools.gitlab.external', 'System PATH');
    if (status.in_path) return t('tools.gitlab.path_active', 'PATH Active');
    return t('tools.gitlab.isolated', 'Isolated');
};

interface GitLabIssuesContentProps {
    readonly vpnBlocked: boolean;
    readonly vpnHost: string;
    readonly isAuthenticated: boolean;
    readonly issues: GitLabIssueItem[];
    readonly isLoading: boolean;
    readonly onRetry: () => void;
}

function GitLabIssuesContent({
    vpnBlocked,
    vpnHost,
    isAuthenticated,
    issues,
    isLoading,
    onRetry,
}: GitLabIssuesContentProps) {
    const { t } = useTranslation();

    if (vpnBlocked) {
        return <VpnBlockedInfoBox vpnHost={vpnHost} isLoading={isLoading} onRetry={onRetry} />;
    }

    if (!isAuthenticated) {
        return (
            <p className="text-xs text-slate-400 dark:text-slate-500 italic py-2">
                {t('tools.gitlab.connect_to_view_issues', 'Connect your GitLab account to view recent issues in this repository.')}
            </p>
        );
    }

    if (issues.length === 0) {
        return (
            <p className="text-xs text-slate-400 dark:text-slate-500 italic py-2">
                {t('tools.gitlab.no_issues')}
            </p>
        );
    }

    return (
        <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {issues.map((issue, index) => (
                <div key={`${issue.id}-${index}`} className="py-2.5 flex items-center justify-between gap-4">
                    <div className="flex items-center gap-2.5 min-w-0">
                        <span className="font-mono text-xs font-semibold text-orange-600 dark:text-orange-400 shrink-0">
                            #{issue.id}
                        </span>
                        <span className="text-xs text-slate-800 dark:text-slate-200 truncate">
                            {issue.title}
                        </span>
                    </div>
                </div>
            ))}
        </div>
    );
}

export default function GitLabIntegrationTab({ onStatusLoaded }: GitLabIntegrationTabProps) {
    const { t } = useTranslation();

    const {
        statusData,
        isLoadingStatus,
        setIsInstallModalOpen,
        isUninstallModalOpen,
        setIsUninstallModalOpen,
        executeUninstall,
        handleTogglePath,
        updateAvailable,
        handleUpdateClick,
        accounts,
        isAccountModalOpen,
        setIsAccountModalOpen,
        editingAccount,
        setEditingAccount,
        handleRemoveAccount,
        handleSetDefaultAccount,
        issues,
        isLoadingIssues,
        issuesVpnBlocked,
        issuesVpnHost,
        fetchRecentIssues,
        projects,
        isLoadingProjects,
        projectsVpnBlocked,
        projectsVpnHost,
        selectedAccountId,
        setSelectedAccountId,
        fetchProjects,
        handleOpenProjectInBrowser,
        isProcessing,
    } = useGitLab();

    useEffect(() => {
        onStatusLoaded?.(statusData);
    }, [statusData, onStatusLoaded]);

    const accountOptions: ReadonlyArray<SelectOption<string>> = useMemo(() => {
        return accounts.map((acc) => ({
            value: acc.id,
            label: `@${acc.username} (${acc.host})`,
            sublabel: acc.is_default ? t('tools.gitlab.default_badge') : undefined,
        }));
    }, [accounts, t]);

    const accountItems: ReadonlyArray<SharedAccountCardItem> = useMemo(
        () =>
            accounts.map((acc) => ({
                id: acc.id,
                title: `@${acc.username}`,
                secondaryTitle: acc.git_name && acc.git_name !== acc.username ? `(${acc.git_name})` : undefined,
                isDefault: acc.is_default,
                isPushActive: acc.is_push_active,
                requiresVpn: acc.requires_vpn,
                vpnReachable: acc.vpn_reachable,
                subtitleParts: [acc.host, acc.git_email].filter(Boolean) as string[],
                protocolChip: acc.git_protocol,
                authChip: acc.auth_type,
                isSsh: acc.git_protocol === 'ssh',
                showSyncPushIdentity: acc.is_default && !acc.is_push_active,
            })),
        [accounts]
    );

    const projectFilterLabels = useMemo(() => ({
        all: t('tools.gitlab.filter_all'),
        private: t('tools.gitlab.filter_private'),
        public: t('tools.gitlab.filter_public'),
        internal: t('tools.gitlab.filter_internal'),
    }), [t]);

    // 1. Loading State (Golden Standard)
    if (isLoadingStatus) {
        return (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 mt-6 w-full min-w-0" data-testid="gitlab-tab-loading">
                <SkeletonCard gridCols="grid-cols-1" />
                <SkeletonCard gridCols="grid-cols-1" />
            </div>
        );
    }

    // 2. Empty State: Not Installed (Golden Standard)
    if (!statusData.installed && !statusData.is_external) {
        return (
            <div className="mt-6" data-testid="gitlab-tab-empty">
                <EmptyState
                    icon="terminal"
                    title={t('tools.gitlab.not_installed_title')}
                    description={t('tools.gitlab.not_installed_desc')}
                    actionText={t('tools.gitlab.install_cli')}
                    onAction={() => setIsInstallModalOpen(true)}
                />
            </div>
        );
    }

    // 3. Installed State (Standard Card Grid)
    const cardStatus = getCardStatus(statusData, t);

    return (
        <div className="flex flex-col gap-6 mt-6 w-full min-w-0" data-testid="gitlab-tab-installed">
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 w-full min-w-0">
                {/* Card 1: GitLabCoreSystemCard */}
                <Card
                    title={t('tools.gitlab.cli_card_title')}
                    status={updateAvailable ? null : cardStatus}
                    updateVersion={updateAvailable?.version_text || null}
                    gridCols="grid-cols-1 md:grid-cols-2"
                    dropdownActions={
                        !statusData.is_external ? (
                            <>
                                {updateAvailable && (
                                    <button
                                        type="button"
                                        onClick={() => handleUpdateClick(updateAvailable)}
                                        disabled={isProcessing}
                                        className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-primary hover:bg-primary/10 disabled:opacity-50 transition-colors"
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
                                    <span className="truncate">{t('tools.gitlab.uninstall_cli')}</span>
                                </button>
                            </>
                        ) : null
                    }
                >
                    <div className="flex flex-col gap-1 w-full min-w-0">
                        <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.version')}</span>
                        <span className="font-mono text-sm text-slate-900 dark:text-slate-200 truncate">
                            v{statusData.version || t('common.unknown', 'Unknown')}
                        </span>
                    </div>
                    <div className="flex flex-col gap-1 w-full min-w-0">
                        <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.architecture')}</span>
                        <span className="font-mono text-sm text-slate-900 dark:text-slate-200 truncate">
                            {statusData.is_external ? t('tools.gitlab.external') : t('tools.git.arch_portable')}
                        </span>
                    </div>
                    <div className="flex flex-col gap-1 col-span-1 md:col-span-2 w-full min-w-0 mt-1">
                        <span className="text-xs font-medium text-slate-500 uppercase">{t('tools.git.system_path_binary')}</span>
                        <span className="font-mono text-xs text-slate-600 dark:text-slate-400 truncate" title={statusData.path || ''}>
                            {statusData.path || '-'}
                        </span>
                    </div>

                    {/* PATH Toggle */}
                    <div className="col-span-1 md:col-span-2 mt-2 pt-4 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between gap-4 w-full min-w-0">
                        <div className="flex flex-col gap-0.5 flex-1 min-w-0">
                            <span className={`text-sm font-semibold truncate ${statusData.is_external ? 'text-slate-400' : 'text-slate-900 dark:text-white'}`}>
                                {t('tools.gitlab.register_path')}
                            </span>
                            <span className="text-xs text-slate-500 dark:text-slate-400 line-clamp-2 break-words leading-relaxed">
                                {statusData.is_external ? t('tools.gitlab.external_locked') : t('tools.gitlab.register_path_desc')}
                            </span>
                        </div>
                        <div className="shrink-0 ml-4">
                            <ToggleSwitch
                                checked={statusData.is_external ? false : Boolean(statusData.in_path)}
                                onChange={handleTogglePath}
                                disabled={statusData.is_external || isProcessing}
                                label={t('tools.gitlab.register_path')}
                            />
                        </div>
                    </div>

                    {statusData.is_external && (
                        <div data-testid="gitlab-external-alert" className="col-span-1 md:col-span-2 mt-2">
                            <InfoBox
                                tone="warning"
                                icon="warning"
                                title={`${t('tools.gitlab.external_warning_title')} (v${statusData.version})`}
                            >
                                <p className="leading-relaxed">
                                    {t('tools.gitlab.external_warning_desc', { version: statusData.version, path: statusData.path })}
                                </p>
                            </InfoBox>
                        </div>
                    )}
                </Card>

                {/* Card 2: GitLabRecentIssuesCard */}
                <Card
                    title={t('tools.gitlab.recent_issues')}
                    status={statusData.authenticated && issues.length > 0 ? t('tools.gitlab.issues_count', '{{count}} Issues', { count: issues.length }) : null}
                    gridCols="grid-cols-1"
                    dropdownActions={
                        statusData.authenticated ? (
                            <button
                                type="button"
                                onClick={fetchRecentIssues}
                                disabled={isLoadingIssues}
                                className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-50 transition-colors"
                            >
                                <span className="material-symbols-outlined text-[16px] text-primary shrink-0">refresh</span>
                                <span className="truncate">{t('tools.gitlab.refresh_issues')}</span>
                            </button>
                        ) : null
                    }
                >
                    <GitLabIssuesContent
                        vpnBlocked={issuesVpnBlocked}
                        vpnHost={issuesVpnHost}
                        isAuthenticated={Boolean(statusData.authenticated)}
                        issues={issues}
                        isLoading={isLoadingIssues}
                        onRetry={fetchRecentIssues}
                    />
                </Card>
            </div>

            {/* Card 3: Connected GitLab Accounts Directory */}
            <SharedAccountsCard
                title={t('tools.gitlab.accounts_card_title')}
                description={t('tools.gitlab.accounts_card_desc')}
                addAccountLabel={t('tools.gitlab.add_account')}
                emptyIcon="hub"
                emptyTitle={t('tools.gitlab.no_accounts')}
                emptyDescription={t('tools.gitlab.account_not_connected_desc')}
                defaultBadgeLabel={t('tools.gitlab.default_badge')}
                activePushBadgeLabel={t('tools.gitlab.active_push_badge')}
                setDefaultLabel={t('tools.gitlab.set_default')}
                syncPushIdentityLabel={t('tools.gitlab.sync_push_identity')}
                editLabel={t('tools.gitlab.edit_account')}
                deleteLabel={t('tools.gitlab.delete_account')}
                iconAccentClass="bg-orange-500/10 text-orange-600 dark:text-orange-400"
                defaultNonSshIcon="account_tree"
                items={accountItems}
                isProcessing={isProcessing}
                onAddAccount={() => {
                    setEditingAccount(null);
                    setIsAccountModalOpen(true);
                }}
                onSetDefault={(id) => handleSetDefaultAccount(id, true)}
                onSyncPushIdentity={(id) => handleSetDefaultAccount(id, true)}
                onEditAccount={(id) => {
                    const target = accounts.find((a) => a.id === id) || null;
                    setEditingAccount(target);
                    setIsAccountModalOpen(true);
                }}
                onDeleteAccount={handleRemoveAccount}
            />

            {/* Card 4: Assigned Projects & Repositories Card */}
            <SharedAssignedProjectsCard
                title={t('tools.gitlab.projects_card_title')}
                description={t('tools.gitlab.projects_card_desc')}
                refreshLabel={t('tools.gitlab.refresh_projects')}
                accountOptions={accountOptions}
                selectedAccountValue={selectedAccountId || (accounts[0]?.id ?? null)}
                showAccountSelector={accounts.length > 1}
                onSelectAccount={(newId) => {
                    setSelectedAccountId(newId);
                    fetchProjects(newId);
                }}
                onRefresh={() => fetchProjects(selectedAccountId)}
                vpnBlocked={projectsVpnBlocked}
                vpnHost={projectsVpnHost}
                projects={projects}
                isLoading={isLoadingProjects}
                filterLabels={projectFilterLabels}
                filterAriaLabel={t('tools.gitlab.filter_visibility_aria', 'Filter GitLab projects by visibility')}
                emptyTitle={t('tools.gitlab.no_projects')}
                emptyDescription={t('tools.gitlab.no_projects_desc')}
                iconAccentClass="bg-orange-500/10 text-orange-600 dark:text-orange-400"
                onOpenInBrowser={handleOpenProjectInBrowser}
            />

            {/* GitLab Account Multi-Mode Modal */}
            <GitLabAccountModal
                isOpen={isAccountModalOpen}
                onClose={() => {
                    setIsAccountModalOpen(false);
                    setEditingAccount(null);
                }}
                editingAccount={editingAccount}
            />

            {/* Uninstall CLI Confirmation Modal */}
            <Modal
                isOpen={isUninstallModalOpen}
                onClose={() => setIsUninstallModalOpen(false)}
                title={t('tools.gitlab.uninstall_title')}
                icon="delete"
                isDanger
                onApply={executeUninstall}
                applyText={t('tools.git.yes_uninstall')}
            >
                <div>
                    <p className="text-sm text-slate-700 dark:text-slate-300">
                        {t('tools.gitlab.uninstall_confirm')}
                    </p>
                    <p className="text-xs text-slate-500 mt-2 border-l-2 border-amber-500 pl-2">
                        {t('tools.git.uninstall_warning')}
                    </p>
                </div>
            </Modal>
        </div>
    );
}
