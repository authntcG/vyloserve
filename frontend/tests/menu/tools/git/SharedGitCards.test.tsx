import { describe, it, expect, vi, beforeEach } from 'vitest';
import userEvent from '@testing-library/user-event';
import { screen, renderWithToast } from '../../../test-utils';
import {
    SharedAccountsCard,
    SharedAssignedProjectsCard,
    type SharedAccountCardItem,
    type SharedGitProjectItem,
} from '../../../../src/menu/tools/git/SharedGitCards';

describe('SharedGitCards', () => {
    beforeEach(() => {
        Object.defineProperty(navigator, 'clipboard', {
            value: { writeText: vi.fn().mockResolvedValue(undefined) },
            configurable: true,
        });
    });

    it('renders SharedAccountsCard empty state and interactive account row buttons including sync push identity', async () => {
        const user = userEvent.setup();
        const onAdd = vi.fn();
        const onSetDefault = vi.fn();
        const onSyncPush = vi.fn();
        const onEdit = vi.fn();
        const onDelete = vi.fn();

        const baseProps = {
            title: 'Accounts',
            description: 'Manage accounts',
            addAccountLabel: 'Add Account',
            emptyIcon: 'hub',
            emptyTitle: 'No accounts',
            emptyDescription: 'Connect an account',
            defaultBadgeLabel: 'Default',
            activePushBadgeLabel: 'Active Push',
            setDefaultLabel: 'Set Default',
            syncPushIdentityLabel: 'Sync Push Identity',
            editLabel: 'Edit Account',
            deleteLabel: 'Delete Account',
            iconAccentClass: 'bg-slate-100',
            defaultNonSshIcon: 'code',
            isProcessing: false,
            onAddAccount: onAdd,
            onSetDefault,
            onSyncPushIdentity: onSyncPush,
            onEditAccount: onEdit,
            onDeleteAccount: onDelete,
        };

        const { rerender } = renderWithToast(<SharedAccountsCard {...baseProps} items={[]} />);
        expect(screen.getByText('No accounts')).toBeInTheDocument();

        const items: SharedAccountCardItem[] = [
            {
                id: 'acc_1',
                title: '@alice',
                secondaryTitle: '(Alice)',
                isDefault: true,
                isPushActive: false,
                showSyncPushIdentity: true,
                requiresVpn: true,
                vpnReachable: true,
                subtitleParts: ['gitlab.com', 'alice@example.com'],
                protocolChip: 'ssh',
                authChip: 'ssh',
                isSsh: true,
            },
            {
                id: 'acc_2',
                title: '@bob',
                isDefault: false,
                isPushActive: false,
                subtitleParts: ['gitlab.com'],
                protocolChip: 'https',
                authChip: 'pat',
                isSsh: false,
            },
        ];

        rerender(<SharedAccountsCard {...baseProps} items={items} />);

        expect(screen.getByText('@alice')).toBeInTheDocument();
        expect(screen.getByText('(Alice)')).toBeInTheDocument();
        await user.click(screen.getByRole('button', { name: 'Sync Push Identity' }));
        expect(onSyncPush).toHaveBeenCalledWith('acc_1');

        await user.click(screen.getByRole('button', { name: 'Set Default' }));
        expect(onSetDefault).toHaveBeenCalledWith('acc_2');

        await user.click(screen.getAllByRole('button', { name: 'Edit Account' })[0]);
        expect(onEdit).toHaveBeenCalledWith('acc_1');

        await user.click(screen.getAllByRole('button', { name: 'Delete Account' })[1]);
        expect(onDelete).toHaveBeenCalledWith('acc_2');
    });

    it('renders SharedAssignedProjectsCard with VPN banner, visibility filtering, copy URL, and open browser', async () => {
        const user = userEvent.setup();
        const writeTextMock = vi.fn().mockResolvedValue(undefined);
        Object.defineProperty(navigator, 'clipboard', {
            value: { writeText: writeTextMock },
            configurable: true,
            writable: true,
        });
        const onRefresh = vi.fn();
        const onOpenInBrowser = vi.fn();
        const onSelectAccount = vi.fn();

        const projects: SharedGitProjectItem[] = [
            {
                id: 'p1',
                full_name: 'org/internal-svc',
                visibility: 'internal',
                web_url: 'https://git.corp/org/internal-svc',
                ssh_url: '',
                http_url: 'https://git.corp/org/internal-svc.git',
                default_branch: 'main',
                host: 'git.corp',
                source: 'remote',
            },
            {
                id: 'p2',
                full_name: 'org/public-docs',
                visibility: 'public',
                web_url: 'https://git.corp/org/public-docs',
                ssh_url: '',
                http_url: '',
                default_branch: 'main',
                host: 'git.corp',
                source: 'local',
            },
        ];

        renderWithToast(
            <SharedAssignedProjectsCard
                title="Projects"
                description="Assigned projects"
                refreshLabel="Refresh"
                accountOptions={[
                    { value: 'a1', label: 'A1' },
                    { value: 'a2', label: 'A2' },
                ]}
                selectedAccountValue="a1"
                showAccountSelector={true}
                onSelectAccount={onSelectAccount}
                onRefresh={onRefresh}
                vpnBlocked={true}
                vpnHost="git.corp"
                projects={projects}
                isLoading={false}
                filterLabels={{ all: 'All', private: 'Private', public: 'Public', internal: 'Internal' }}
                filterAriaLabel="Filter visibility"
                emptyTitle="No projects"
                emptyDescription="None found"
                iconAccentClass="bg-slate-100"
                onOpenInBrowser={onOpenInBrowser}
            />
        );

        expect(screen.getByText('tools.git.vpn_unreachable_title')).toBeInTheDocument();
        await user.click(screen.getByRole('button', { name: 'tools.git.vpn_retry_btn' }));
        expect(onRefresh).toHaveBeenCalledTimes(1);

        await user.click(screen.getByText('Internal'));
        expect(screen.getByText('org/internal-svc')).toBeInTheDocument();
        expect(screen.queryByText('org/public-docs')).not.toBeInTheDocument();

        await user.click(screen.getByRole('button', { name: 'tools.git.copy_clone_url' }));
        expect(writeTextMock).toHaveBeenCalledWith('https://git.corp/org/internal-svc.git');

        await user.click(screen.getByRole('button', { name: /tools\.git\.open_repo/ }));
        expect(onOpenInBrowser).toHaveBeenCalledWith('https://git.corp/org/internal-svc');
    });
});
