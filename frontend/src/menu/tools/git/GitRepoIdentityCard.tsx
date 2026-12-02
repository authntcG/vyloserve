import { useState, useMemo, useId } from 'react';
import { useTranslation } from 'react-i18next';
import Card from '../../../components/Card';
import Button from '../../../components/Button';
import StatusBadge from '../../../components/StatusBadge';
import EmptyState from '../../../components/EmptyState';
import Modal from '../../../components/Modal';
import FieldLabel from '../../../components/FieldLabel';
import Select, { type SelectOption } from '../../../components/Select';
import SkeletonCard from '../../../components/skeleton/SkeletonCard';
import { useGit, type GitAccountItem, type LocalGitRepoItem } from '../../../context/GitContext';

interface RepoIdentityRowProps {
    readonly repo: LocalGitRepoItem;
    readonly accounts: ReadonlyArray<GitAccountItem>;
    readonly accountOptions: ReadonlyArray<SelectOption<string>>;
    readonly defaultAccountId: string;
    readonly isProcessing: boolean;
    readonly onApplyAccount: (repoPath: string, account: GitAccountItem) => Promise<boolean>;
    readonly onEditManual: (repo: LocalGitRepoItem) => void;
    readonly onResetGlobal: (repoPath: string) => Promise<boolean>;
}

function RepoIdentityRow({
    repo,
    accounts,
    accountOptions,
    defaultAccountId,
    isProcessing,
    onApplyAccount,
    onEditManual,
    onResetGlobal,
}: RepoIdentityRowProps) {
    const { t } = useTranslation();
    const selectId = useId();
    const [selectedAccountId, setSelectedAccountId] = useState<string>(defaultAccountId);

    const isLocal = repo.source === 'local';
    const selectedAccount =
        accounts.find((acc) => acc.id === selectedAccountId) ??
        accounts.find((acc) => acc.id === defaultAccountId) ??
        accounts[0] ??
        null;

    const effectiveIdentityText =
        repo.effective_name || repo.effective_email
            ? `${repo.effective_name || t('tools.git.repo_identity.not_configured', 'Not configured')} <${repo.effective_email || t('tools.git.repo_identity.not_configured', 'Not configured')}>`
            : t('tools.git.repo_identity.not_configured', 'Not configured');

    return (
        <div
            data-testid={`repo-identity-row-${repo.name}`}
            className="py-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3"
        >
            <div className="flex items-start gap-3 min-w-0">
                <div className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0 mt-0.5 bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                    <span aria-hidden="true" className="material-symbols-outlined text-[18px]">folder_managed</span>
                </div>
                <div className="flex flex-col min-w-0 gap-0.5">
                    <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                            {repo.name}
                        </span>
                        <StatusBadge
                            status={
                                isLocal
                                    ? t('tools.git.repo_identity.badge_local', 'Local Override')
                                    : t('tools.git.repo_identity.badge_global', 'Global Fallback')
                            }
                            variant={isLocal ? 'info' : 'neutral'}
                        />
                    </div>
                    <span className="text-xs text-slate-500 dark:text-slate-400 font-mono truncate" title={repo.path}>
                        {repo.path}
                    </span>
                    <div className="flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-300 mt-0.5 flex-wrap">
                        <span className="font-medium text-slate-500 dark:text-slate-400">
                            {t('tools.git.repo_identity.effective_identity', 'Active Identity')}:
                        </span>
                        <span className="font-mono break-all">{effectiveIdentityText}</span>
                    </div>
                    {repo.remote_url && (
                        <span className="text-xs text-slate-400 dark:text-slate-500 font-mono truncate" title={repo.remote_url}>
                            {repo.remote_url}
                        </span>
                    )}
                </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0 self-end lg:self-center">
                {accounts.length > 0 && (
                    <div className="flex items-center gap-1.5">
                        <FieldLabel htmlFor={selectId} visuallyHidden>
                            {t('tools.git.repo_identity.account_select_label', 'Saved account for {{name}}', { name: repo.name })}
                        </FieldLabel>
                        <div className="w-48">
                            <Select
                                id={selectId}
                                size="sm"
                                options={accountOptions}
                                value={selectedAccount?.id ?? null}
                                onChange={setSelectedAccountId}
                                placeholder={t('tools.git.repo_identity.account_select_placeholder', 'Select saved account...')}
                                searchable={false}
                                disabled={isProcessing}
                            />
                        </div>
                        <Button
                            variant="secondary"
                            size="sm"
                            icon="check"
                            disabled={isProcessing || !selectedAccount}
                            onClick={() => {
                                if (selectedAccount) {
                                    void onApplyAccount(repo.path, selectedAccount);
                                }
                            }}
                        >
                            {t('tools.git.repo_identity.apply_account', 'Apply')}
                        </Button>
                    </div>
                )}

                <Button
                    variant="secondary"
                    size="sm"
                    icon="edit"
                    disabled={isProcessing}
                    onClick={() => onEditManual(repo)}
                >
                    {t('tools.git.repo_identity.edit_manual', 'Edit')}
                </Button>

                <Button
                    variant="ghost"
                    size="sm"
                    icon="restart_alt"
                    disabled={isProcessing || !isLocal}
                    onClick={() => {
                        void onResetGlobal(repo.path);
                    }}
                >
                    {t('tools.git.repo_identity.reset_global', 'Reset to Global')}
                </Button>
            </div>
        </div>
    );
}

interface RepoIdentityEditModalProps {
    readonly repo: LocalGitRepoItem | null;
    readonly isProcessing: boolean;
    readonly onClose: () => void;
    readonly onSave: (repoPath: string, name: string, email: string) => Promise<boolean>;
}

function RepoIdentityEditForm({
    repo,
    name,
    email,
    isProcessing,
    onNameChange,
    onEmailChange,
    onSubmit,
}: {
    readonly repo: LocalGitRepoItem;
    readonly name: string;
    readonly email: string;
    readonly isProcessing: boolean;
    readonly onNameChange: (value: string) => void;
    readonly onEmailChange: (value: string) => void;
    readonly onSubmit: (e: React.SyntheticEvent<HTMLFormElement>) => void;
}) {
    const { t } = useTranslation();

    return (
        <form onSubmit={onSubmit} className="space-y-4">
            <p className="text-xs font-mono text-slate-500 dark:text-slate-400 break-all">
                {repo.path}
            </p>
            <div className="flex flex-col gap-1 min-w-0">
                <FieldLabel htmlFor="repo_identity_name_input" size="xs" tone="subtle">
                    {t('tools.git.repo_identity.name_label', 'Repository User Name')}
                </FieldLabel>
                <input
                    id="repo_identity_name_input"
                    type="text"
                    value={name}
                    onChange={(e) => onNameChange(e.target.value)}
                    disabled={isProcessing}
                    placeholder={t('tools.git.repo_identity.name_placeholder', 'e.g. Jane Doe')}
                    className="w-full bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-sm outline-none focus:border-primary text-slate-900 dark:text-white disabled:opacity-50"
                />
            </div>
            <div className="flex flex-col gap-1 min-w-0">
                <FieldLabel htmlFor="repo_identity_email_input" size="xs" tone="subtle">
                    {t('tools.git.repo_identity.email_label', 'Repository User Email')}
                </FieldLabel>
                <input
                    id="repo_identity_email_input"
                    type="email"
                    value={email}
                    onChange={(e) => onEmailChange(e.target.value)}
                    disabled={isProcessing}
                    placeholder={t('tools.git.repo_identity.email_placeholder', 'e.g. jane@example.com')}
                    className="w-full bg-slate-50 dark:bg-slate-950 border border-slate-300 dark:border-slate-700 rounded-lg p-2 text-sm outline-none focus:border-primary text-slate-900 dark:text-white disabled:opacity-50"
                />
            </div>
        </form>
    );
}

function RepoIdentityEditModal({ repo, isProcessing, onClose, onSave }: RepoIdentityEditModalProps) {
    const { t } = useTranslation();
    const [name, setName] = useState(repo ? repo.local_name || repo.effective_name || '' : '');
    const [email, setEmail] = useState(repo ? repo.local_email || repo.effective_email || '' : '');

    const handleSubmit = async (e?: React.SyntheticEvent<HTMLFormElement>) => {
        if (e) e.preventDefault();
        if (!repo || (!name.trim() && !email.trim())) return;
        const ok = await onSave(repo.path, name.trim(), email.trim());
        if (ok) onClose();
    };

    return (
        <Modal
            isOpen={Boolean(repo)}
            onClose={onClose}
            title={t('tools.git.repo_identity.modal_title', 'Edit Repository Git Identity')}
            icon="badge"
            onApply={() => {
                void handleSubmit();
            }}
            applyText={t('tools.git.repo_identity.save_btn', 'Save Identity')}
            isLoading={isProcessing}
            isApplyDisabled={isProcessing || (!name.trim() && !email.trim())}
        >
            {repo && (
                <RepoIdentityEditForm
                    repo={repo}
                    name={name}
                    email={email}
                    isProcessing={isProcessing}
                    onNameChange={setName}
                    onEmailChange={setEmail}
                    onSubmit={(e) => {
                        void handleSubmit(e);
                    }}
                />
            )}
        </Modal>
    );
}

export default function GitRepoIdentityCard() {
    const { t } = useTranslation();
    const {
        localRepos,
        isLoadingRepos,
        accounts,
        isProcessing,
        refreshLocalRepos,
        setRepoGitConfig,
        resetRepoGitConfig,
    } = useGit();

    const [editingRepo, setEditingRepo] = useState<LocalGitRepoItem | null>(null);

    const accountOptions: ReadonlyArray<SelectOption<string>> = useMemo(
        () =>
            accounts.map((acc) => ({
                value: acc.id,
                label: acc.label || acc.username,
                sublabel: acc.email || undefined,
            })),
        [accounts]
    );

    const defaultAccountId = useMemo(
        () => accounts.find((acc) => acc.is_default)?.id ?? accounts[0]?.id ?? '',
        [accounts]
    );

    const handleApplyAccount = (repoPath: string, account: GitAccountItem) =>
        setRepoGitConfig(repoPath, account.username, account.email);

    return (
        <>
            <Card
                title={t('tools.git.repo_identity.title', 'Local Repository Git Identities')}
                status={
                    localRepos.length > 0
                        ? t('tools.git.repo_identity.repos_count', '{{count}} Repositories', { count: localRepos.length })
                        : null
                }
                gridCols="grid-cols-1"
                dropdownActions={
                    <button
                        type="button"
                        onClick={() => {
                            void refreshLocalRepos();
                        }}
                        disabled={isLoadingRepos || isProcessing}
                        className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 disabled:opacity-50 transition-colors"
                    >
                        <span aria-hidden="true" className="material-symbols-outlined text-[16px] text-primary shrink-0">refresh</span>
                        <span className="truncate">{t('tools.git.repo_identity.refresh', 'Refresh Repositories')}</span>
                    </button>
                }
            >
                <div className="flex flex-col gap-3">
                    <div className="flex items-center justify-between gap-3 pb-2 border-b border-slate-100 dark:border-slate-800">
                        <p className="text-xs text-slate-500 dark:text-slate-400">
                            {t(
                                'tools.git.repo_identity.description',
                                'Configure per-repository user.name and user.email overrides inside www/ without altering your global identity.'
                            )}
                        </p>
                        <Button
                            variant="secondary"
                            size="sm"
                            icon="refresh"
                            loading={isLoadingRepos}
                            disabled={isProcessing}
                            onClick={() => {
                                void refreshLocalRepos();
                            }}
                        >
                            {t('tools.git.repo_identity.refresh', 'Refresh Repositories')}
                        </Button>
                    </div>

                    {isLoadingRepos && <SkeletonCard gridCols="grid-cols-1" />}

                    {!isLoadingRepos && localRepos.length === 0 && (
                        <EmptyState
                            icon="folder_off"
                            title={t('tools.git.repo_identity.empty_title', 'No local Git repositories found')}
                            description={t(
                                'tools.git.repo_identity.empty_desc',
                                'Initialize or clone a Git repository inside the www/ directory to manage its commit identity here.'
                            )}
                        />
                    )}

                    {!isLoadingRepos && localRepos.length > 0 && (
                        <div className="divide-y divide-slate-100 dark:divide-slate-800">
                            {localRepos.map((repo) => (
                                <RepoIdentityRow
                                    key={repo.path}
                                    repo={repo}
                                    accounts={accounts}
                                    accountOptions={accountOptions}
                                    defaultAccountId={defaultAccountId}
                                    isProcessing={isProcessing}
                                    onApplyAccount={handleApplyAccount}
                                    onEditManual={setEditingRepo}
                                    onResetGlobal={resetRepoGitConfig}
                                />
                            ))}
                        </div>
                    )}
                </div>
            </Card>

            <RepoIdentityEditModal
                key={editingRepo?.path ?? 'empty'}
                repo={editingRepo}
                isProcessing={isProcessing}
                onClose={() => setEditingRepo(null)}
                onSave={setRepoGitConfig}
            />
        </>
    );
}
