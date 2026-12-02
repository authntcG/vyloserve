import { Fragment, useState, useMemo, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Card from '../../../components/Card';
import Button from '../../../components/Button';
import InfoBox from '../../../components/InfoBox';
import FilterChips, { type FilterChipItem } from '../../../components/FilterChips';
import Select, { type SelectOption } from '../../../components/Select';
import { useToast } from '../../../context/ToastContext';
import { copyToClipboard } from '../../../utils/clipboard';

export type ProjectVisibilityFilter = 'all' | 'private' | 'public' | 'internal';

export interface SharedAccountCardItem {
    readonly id: string;
    readonly title: string;
    readonly secondaryTitle?: string;
    readonly isDefault: boolean;
    readonly isPushActive: boolean;
    readonly requiresVpn?: boolean;
    readonly vpnReachable?: boolean;
    readonly subtitleParts: ReadonlyArray<string>;
    readonly protocolChip: string;
    readonly authChip: string;
    readonly isSsh: boolean;
    readonly showSyncPushIdentity?: boolean;
}

export interface SharedAccountsCardProps {
    readonly title: string;
    readonly description: string;
    readonly addAccountLabel: string;
    readonly emptyIcon: string;
    readonly emptyTitle: string;
    readonly emptyDescription: string;
    readonly defaultBadgeLabel: string;
    readonly activePushBadgeLabel: string;
    readonly setDefaultLabel: string;
    readonly syncPushIdentityLabel?: string;
    readonly editLabel: string;
    readonly deleteLabel: string;
    readonly iconAccentClass: string;
    readonly defaultNonSshIcon: string;
    readonly items: ReadonlyArray<SharedAccountCardItem>;
    readonly isProcessing: boolean;
    readonly onAddAccount: () => void;
    readonly onSetDefault: (id: string) => void;
    readonly onSyncPushIdentity?: (id: string) => void;
    readonly onEditAccount: (id: string) => void;
    readonly onDeleteAccount: (id: string) => void;
}

export interface SharedGitProjectItem {
    readonly id: string;
    readonly full_name: string;
    readonly visibility: 'private' | 'public' | 'internal';
    readonly web_url: string;
    readonly ssh_url: string;
    readonly http_url: string;
    readonly default_branch: string;
    readonly host: string;
    readonly source: 'remote' | 'local';
}

export interface SharedAssignedProjectsCardProps {
    readonly title: string;
    readonly description: string;
    readonly refreshLabel: string;
    readonly accountOptions: ReadonlyArray<SelectOption<string>>;
    readonly selectedAccountValue: string | null;
    readonly showAccountSelector: boolean;
    readonly onSelectAccount: (accountId: string) => void;
    readonly onRefresh: () => void;
    readonly authWarningSlot?: ReactNode;
    readonly vpnBlocked: boolean;
    readonly vpnHost: string;
    readonly projects: ReadonlyArray<SharedGitProjectItem>;
    readonly isLoading: boolean;
    readonly filterLabels: {
        readonly all: string;
        readonly private: string;
        readonly public: string;
        readonly internal: string;
    };
    readonly filterAriaLabel: string;
    readonly emptyTitle: string;
    readonly emptyDescription: string;
    readonly iconAccentClass: string;
    readonly onOpenInBrowser: (url: string) => void;
}

export function VpnBlockedInfoBox({
    vpnHost,
    isLoading,
    onRetry,
}: {
    readonly vpnHost: string;
    readonly isLoading: boolean;
    readonly onRetry: () => void;
}) {
    const { t } = useTranslation();
    return (
        <InfoBox tone="warning" icon="vpn_lock" title={t('tools.git.vpn_unreachable_title')}>
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <p className="leading-relaxed">
                    {t('tools.git.vpn_unreachable_desc', { host: vpnHost })}
                </p>
                <Button variant="secondary" size="sm" icon="refresh" onClick={onRetry} disabled={isLoading}>
                    {t('tools.git.vpn_retry_btn')}
                </Button>
            </div>
        </InfoBox>
    );
}

function ProjectVisibilityBadge({ visibility }: { readonly visibility: SharedGitProjectItem['visibility'] }) {
    const { t } = useTranslation();
    if (visibility === 'private') {
        return (
            <span className="px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-semibold bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/20 flex items-center gap-1">
                <span className="material-symbols-outlined text-[12px]">lock</span>
                {t('tools.git.visibility_private')}
            </span>
        );
    }
    if (visibility === 'public') {
        return (
            <span className="px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-semibold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20 flex items-center gap-1">
                <span className="material-symbols-outlined text-[12px]">public</span>
                {t('tools.git.visibility_public')}
            </span>
        );
    }
    return (
        <span className="px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-semibold bg-purple-500/10 text-purple-600 dark:text-purple-400 border border-purple-500/20 flex items-center gap-1">
            <span className="material-symbols-outlined text-[12px]">shield</span>
            {t('tools.git.visibility_internal')}
        </span>
    );
}

/**
 * Shared connected-accounts directory card used by GitComponents and GitLabIntegrationTab.
 */
export function SharedAccountsCard({
    title,
    description,
    addAccountLabel,
    emptyIcon,
    emptyTitle,
    emptyDescription,
    defaultBadgeLabel,
    activePushBadgeLabel,
    setDefaultLabel,
    syncPushIdentityLabel,
    editLabel,
    deleteLabel,
    iconAccentClass,
    defaultNonSshIcon,
    items,
    isProcessing,
    onAddAccount,
    onSetDefault,
    onSyncPushIdentity,
    onEditAccount,
    onDeleteAccount,
}: SharedAccountsCardProps) {
    const { t } = useTranslation();

    return (
        <Card
            title={title}
            status={items.length > 0 ? t('tools.git.accounts_count', '{{count}} Accounts', { count: items.length }) : null}
            gridCols="grid-cols-1"
            dropdownActions={
                <button
                    type="button"
                    onClick={onAddAccount}
                    className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-primary hover:bg-primary/10 transition-colors font-medium"
                >
                    <span className="material-symbols-outlined text-[16px]">add_circle</span>
                    <span className="truncate">{addAccountLabel}</span>
                </button>
            }
        >
            <div className="flex flex-col gap-3">
                <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-800">
                    <p className="text-xs text-slate-500 dark:text-slate-400">{description}</p>
                    <Button variant="primary" size="sm" icon="add" onClick={onAddAccount}>
                        {addAccountLabel}
                    </Button>
                </div>

                {items.length === 0 ? (
                    <div className="py-6 text-center flex flex-col items-center justify-center gap-2 text-slate-500">
                        <span className="material-symbols-outlined text-[32px] opacity-40">{emptyIcon}</span>
                        <p className="text-sm font-medium text-slate-700 dark:text-slate-300">{emptyTitle}</p>
                        <p className="text-xs text-slate-500 max-w-2xl mx-auto">{emptyDescription}</p>
                    </div>
                ) : (
                    <div className="divide-y divide-slate-100 dark:divide-slate-800">
                        {items.map((acc) => (
                            <div key={acc.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                                <div className="flex items-start gap-3 min-w-0">
                                    <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 ${iconAccentClass}`}>
                                        <span className="material-symbols-outlined text-[18px]">
                                            {acc.isSsh ? 'key' : defaultNonSshIcon}
                                        </span>
                                    </div>
                                    <div className="flex flex-col min-w-0">
                                        <div className="flex items-center gap-2 flex-wrap">
                                            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                                                {acc.title}
                                            </span>
                                            {acc.secondaryTitle && (
                                                <span className="text-xs text-slate-500 truncate">{acc.secondaryTitle}</span>
                                            )}
                                            {acc.isDefault && (
                                                <span className="px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-semibold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                                                    {defaultBadgeLabel}
                                                </span>
                                            )}
                                            {acc.isPushActive && (
                                                <span className="px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-semibold bg-primary/10 text-primary dark:bg-primary/20 border border-primary/20">
                                                    {activePushBadgeLabel}
                                                </span>
                                            )}
                                            {acc.requiresVpn && (
                                                <span
                                                    className={`px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-semibold border flex items-center gap-1 ${
                                                        acc.vpnReachable
                                                            ? 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20'
                                                            : 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/20'
                                                    }`}
                                                >
                                                    <span className="material-symbols-outlined text-[12px]">vpn_lock</span>
                                                    {acc.vpnReachable ? t('tools.git.vpn_badge') : t('tools.git.vpn_disconnected_badge')}
                                                </span>
                                            )}
                                        </div>
                                        <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 font-mono mt-0.5 truncate">
                                            {acc.subtitleParts.map((part, idx) => (
                                                <Fragment key={`${acc.id}-sub-${idx}`}>
                                                    {idx > 0 && <span>&bull;</span>}
                                                    <span className="truncate">{part}</span>
                                                </Fragment>
                                            ))}
                                        </div>
                                        <div className="flex items-center gap-2 mt-1.5">
                                            <span className="px-1.5 py-0.5 rounded text-xs leading-tight whitespace-nowrap uppercase font-mono bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400">
                                                {acc.protocolChip}
                                            </span>
                                            <span className="px-1.5 py-0.5 rounded text-xs leading-tight whitespace-nowrap uppercase font-mono bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400">
                                                {acc.authChip}
                                            </span>
                                        </div>
                                    </div>
                                </div>

                                <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                                    {!acc.isDefault && (
                                        <Button
                                            variant="secondary"
                                            size="sm"
                                            onClick={() => onSetDefault(acc.id)}
                                            disabled={isProcessing}
                                            title={setDefaultLabel}
                                        >
                                            {setDefaultLabel}
                                        </Button>
                                    )}
                                    {acc.showSyncPushIdentity && onSyncPushIdentity && syncPushIdentityLabel && (
                                        <Button
                                            variant="secondary"
                                            size="sm"
                                            onClick={() => onSyncPushIdentity(acc.id)}
                                            disabled={isProcessing}
                                            title={syncPushIdentityLabel}
                                        >
                                            {syncPushIdentityLabel}
                                        </Button>
                                    )}
                                    <Button
                                        variant="ghost"
                                        size="icon"
                                        icon="edit"
                                        onClick={() => onEditAccount(acc.id)}
                                        disabled={isProcessing}
                                        title={editLabel}
                                        aria-label={editLabel}
                                    />
                                    <Button
                                        variant="danger-ghost"
                                        size="icon"
                                        icon="delete"
                                        onClick={() => onDeleteAccount(acc.id)}
                                        disabled={isProcessing}
                                        title={deleteLabel}
                                        aria-label={deleteLabel}
                                    />
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </Card>
    );
}

/**
 * Shared assigned-repositories card used by GitComponents and GitLabIntegrationTab.
 */
export function SharedAssignedProjectsCard({
    title,
    description,
    refreshLabel,
    accountOptions,
    selectedAccountValue,
    showAccountSelector,
    onSelectAccount,
    onRefresh,
    authWarningSlot,
    vpnBlocked,
    vpnHost,
    projects,
    isLoading,
    filterLabels,
    filterAriaLabel,
    emptyTitle,
    emptyDescription,
    iconAccentClass,
    onOpenInBrowser,
}: SharedAssignedProjectsCardProps) {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const [visibilityFilter, setVisibilityFilter] = useState<ProjectVisibilityFilter>('all');

    const handleCopyUrl = async (url: string) => {
        if (!url) return;
        if (await copyToClipboard(url)) {
            showToast(t('tools.git.copied'), 'success');
        }
    };

    const filteredProjects = useMemo(() => {
        if (visibilityFilter === 'all') return projects;
        return projects.filter((p) => p.visibility === visibilityFilter);
    }, [projects, visibilityFilter]);

    const visibilityChips: ReadonlyArray<FilterChipItem<ProjectVisibilityFilter>> = useMemo(() => {
        const counts = {
            all: projects.length,
            private: projects.filter((p) => p.visibility === 'private').length,
            public: projects.filter((p) => p.visibility === 'public').length,
            internal: projects.filter((p) => p.visibility === 'internal').length,
        };
        return [
            { id: 'all', label: filterLabels.all, count: counts.all },
            { id: 'private', label: filterLabels.private, count: counts.private, icon: 'lock' },
            { id: 'public', label: filterLabels.public, count: counts.public, icon: 'public' },
            { id: 'internal', label: filterLabels.internal, count: counts.internal, icon: 'shield' },
        ];
    }, [projects, filterLabels]);

    return (
        <Card
            title={title}
            status={projects.length > 0 ? t('tools.git.projects_count', '{{count}} Projects', { count: filteredProjects.length }) : null}
            gridCols="grid-cols-1"
            dropdownActions={
                <button
                    type="button"
                    onClick={onRefresh}
                    disabled={isLoading}
                    className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-50 transition-colors"
                >
                    <span className="material-symbols-outlined text-[16px] text-primary shrink-0">refresh</span>
                    <span className="truncate">{refreshLabel}</span>
                </button>
            }
        >
            <div className="flex flex-col gap-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100 dark:border-slate-800">
                    <p className="text-xs text-slate-500 dark:text-slate-400">{description}</p>
                    {showAccountSelector && (
                        <div className="w-full sm:w-64 shrink-0">
                            <Select
                                size="sm"
                                options={accountOptions}
                                value={selectedAccountValue}
                                onChange={onSelectAccount}
                                searchable={false}
                            />
                        </div>
                    )}
                </div>

                {authWarningSlot}

                {vpnBlocked && (
                    <VpnBlockedInfoBox vpnHost={vpnHost} isLoading={isLoading} onRetry={onRefresh} />
                )}

                <FilterChips
                    items={visibilityChips}
                    selectedId={visibilityFilter}
                    onChange={setVisibilityFilter}
                    ariaLabel={filterAriaLabel}
                />

                {isLoading && (
                    <div className="py-8 flex flex-col items-center justify-center gap-2 text-slate-400">
                        <span className="material-symbols-outlined text-[28px] animate-spin">progress_activity</span>
                        <span className="text-xs">{t('common.loading', 'Loading...')}</span>
                    </div>
                )}

                {!isLoading && filteredProjects.length === 0 && (
                    <div className="py-6 text-center flex flex-col items-center justify-center gap-2 text-slate-500">
                        <span className="material-symbols-outlined text-[32px] opacity-40 select-none">folder_open</span>
                        <p className="text-sm font-medium text-slate-700 dark:text-slate-300">{emptyTitle}</p>
                        <p className="text-xs text-slate-500 max-w-2xl mx-auto">{emptyDescription}</p>
                    </div>
                )}

                {!isLoading && filteredProjects.length > 0 && (
                    <div className="divide-y divide-slate-100 dark:divide-slate-800">
                        {filteredProjects.map((p) => (
                            <div key={p.id} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                                <div className="flex items-start gap-3 min-w-0">
                                    <div className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 overflow-hidden select-none ${iconAccentClass}`}>
                                        <span className="material-symbols-outlined text-[18px] leading-none">
                                            {p.source === 'local' ? 'folder_open' : 'folder'}
                                        </span>
                                    </div>
                                    <div className="flex flex-col min-w-0">
                                        <div className="flex items-center gap-2 flex-wrap">
                                            <span className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                                                {p.full_name}
                                            </span>
                                            <ProjectVisibilityBadge visibility={p.visibility} />
                                            {p.source === 'local' && (
                                                <span className="px-1.5 py-0.5 rounded text-xs leading-tight whitespace-nowrap font-medium bg-primary/10 text-primary dark:bg-primary/20 border border-primary/20">
                                                    {t('tools.git.source_local', 'Local')}
                                                </span>
                                            )}
                                        </div>
                                        <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400 font-mono mt-0.5 truncate">
                                            <span>{p.host}</span>
                                            {p.default_branch && (
                                                <>
                                                    <span>&bull;</span>
                                                    <span>{p.default_branch}</span>
                                                </>
                                            )}
                                        </div>
                                    </div>
                                </div>

                                <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                                    <Button variant="secondary" size="sm" icon="open_in_new" onClick={() => onOpenInBrowser(p.web_url)}>
                                        {t('tools.git.open_repo')}
                                    </Button>
                                    <Button
                                        variant="ghost"
                                        size="icon"
                                        icon="content_copy"
                                        onClick={() => handleCopyUrl(p.http_url || p.ssh_url || p.web_url)}
                                        title={t('tools.git.copy_clone_url')}
                                        aria-label={t('tools.git.copy_clone_url')}
                                    />
                                </div>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </Card>
    );
}
