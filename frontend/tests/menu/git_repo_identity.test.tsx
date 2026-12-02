import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import userEvent from '@testing-library/user-event';
import { screen, waitFor, within } from '@testing-library/react';
import { GitProvider, type GitAccountItem, type LocalGitRepoItem } from '../../src/context/GitContext';
import GitRepoIdentityCard from '../../src/menu/tools/git/GitRepoIdentityCard';
import { mockPywebviewApi, resetPywebviewApi, renderWithToast } from '../test-utils';

const sampleAccounts: GitAccountItem[] = [
    {
        id: 'acc_work',
        label: 'Work GitHub',
        endpoint: 'github.com',
        username: 'work-dev',
        email: 'work@company.com',
        protocol: 'https',
        auth_mode: 'pat',
        has_token: true,
        masked_token: 'ghp_****',
        ssh_key_path: '',
        is_default: true,
        is_push_active: true,
    },
    {
        id: 'acc_personal',
        label: 'Personal GitLab',
        endpoint: 'gitlab.com',
        username: 'personal-dev',
        email: 'personal@example.com',
        protocol: 'ssh',
        auth_mode: 'ssh',
        has_token: false,
        masked_token: '',
        ssh_key_path: '/path/id_ed25519',
        is_default: false,
        is_push_active: false,
    },
];

const sampleRepos: LocalGitRepoItem[] = [
    {
        name: 'client-portal',
        path: 'D:\\Projects\\www\\client-portal',
        remote_url: 'https://github.com/company/client-portal.git',
        local_name: 'work-dev',
        local_email: 'work@company.com',
        global_name: 'Global User',
        global_email: 'global@example.com',
        effective_name: 'work-dev',
        effective_email: 'work@company.com',
        source: 'local',
    },
    {
        name: 'sandbox-app',
        path: 'D:\\Projects\\www\\sandbox-app',
        remote_url: 'git@gitlab.com:personal/sandbox-app.git',
        local_name: '',
        local_email: '',
        global_name: 'Global User',
        global_email: 'global@example.com',
        effective_name: 'Global User',
        effective_email: 'global@example.com',
        source: 'global',
    },
];

describe('GitRepoIdentityCard', () => {
    let mockApi: ReturnType<typeof mockPywebviewApi>;

    beforeEach(() => {
        mockApi = mockPywebviewApi({
            get_git_status: vi.fn().mockResolvedValue({
                installed: true,
                version: '2.44.0',
                in_path: true,
                external: { exists: false, path: '', version: '' },
            }),
            get_git_config: vi.fn().mockResolvedValue({
                status: 'success',
                data: { name: 'Global User', email: 'global@example.com' },
            }),
            get_git_accounts: vi.fn().mockResolvedValue({
                status: 'success',
                accounts: sampleAccounts,
            }),
            get_ssh_keys: vi.fn().mockResolvedValue({ status: 'success', data: [] }),
            get_git_account_projects: vi.fn().mockResolvedValue({ status: 'success', data: { projects: [] } }),
            list_local_git_repos: vi.fn().mockResolvedValue({
                status: 'success',
                repos: sampleRepos,
            }),
            set_repo_git_config: vi.fn().mockResolvedValue({
                status: 'success',
                message: 'backend.git.repo_config_updated',
            }),
            reset_repo_git_config: vi.fn().mockResolvedValue({
                status: 'success',
                message: 'backend.git.repo_config_reset',
            }),
        });
    });

    afterEach(() => {
        resetPywebviewApi();
    });

    const renderCard = () =>
        renderWithToast(
            <GitProvider>
                <GitRepoIdentityCard />
            </GitProvider>
        );

    it('renders local repositories with Local Override vs Global Fallback badges and effective identity', async () => {
        renderCard();

        expect(await screen.findByText('client-portal')).toBeInTheDocument();
        expect(screen.getByText('sandbox-app')).toBeInTheDocument();

        const badges = screen.getAllByTestId('status-badge').map((el) => el.textContent);
        expect(badges).toEqual(expect.arrayContaining([
            expect.stringContaining('Local Override'),
            expect.stringContaining('Global Fallback'),
        ]));

        expect(screen.getByText(/work-dev/)).toBeInTheDocument();
        expect(screen.getByText(/work@company\.com/)).toBeInTheDocument();
        expect(screen.getByText(/Global User/)).toBeInTheDocument();
        expect(screen.getByText(/global@example\.com/)).toBeInTheDocument();
    });

    it('selects a saved account and calls set_repo_git_config when clicking apply', async () => {
        const user = userEvent.setup();
        renderCard();

        await screen.findByText('sandbox-app');

        const accountSelectTrigger = screen.getByLabelText('Saved account for sandbox-app');
        await user.click(accountSelectTrigger);
        await user.click(screen.getByRole('option', { name: /Personal GitLab/i }));

        const sandboxRow = screen.getByTestId('repo-identity-row-sandbox-app');
        const applyBtn = within(sandboxRow).getByRole('button', { name: 'Apply' });
        await user.click(applyBtn);

        await waitFor(() => {
            expect(mockApi.set_repo_git_config).toHaveBeenCalledWith(
                'D:\\Projects\\www\\sandbox-app',
                'personal-dev',
                'personal@example.com'
            );
        });
    });

    it('calls reset_repo_git_config when clicking Reset to Global on a local-override repo', async () => {
        const user = userEvent.setup();
        renderCard();

        await screen.findByText('client-portal');

        const clientRow = screen.getByTestId('repo-identity-row-client-portal');
        const resetBtn = within(clientRow).getByRole('button', { name: 'Reset to Global' });
        expect(resetBtn).not.toBeDisabled();
        await user.click(resetBtn);

        await waitFor(() => {
            expect(mockApi.reset_repo_git_config).toHaveBeenCalledWith(
                'D:\\Projects\\www\\client-portal'
            );
        });

        const sandboxRow = screen.getByTestId('repo-identity-row-sandbox-app');
        expect(within(sandboxRow).getByRole('button', { name: 'Reset to Global' })).toBeDisabled();
    });

    it('associates manual edit form labels via htmlFor/id and submits manual identity', async () => {
        const user = userEvent.setup();
        renderCard();

        await screen.findByText('sandbox-app');

        const sandboxRow = screen.getByTestId('repo-identity-row-sandbox-app');
        await user.click(within(sandboxRow).getByRole('button', { name: 'Edit' }));

        const nameInput = await screen.findByLabelText('Repository User Name');
        const emailInput = screen.getByLabelText('Repository User Email');

        expect(nameInput).toHaveAttribute('id');
        expect(emailInput).toHaveAttribute('id');

        await user.clear(nameInput);
        await user.type(nameInput, 'Custom Author');
        await user.clear(emailInput);
        await user.type(emailInput, 'custom@domain.dev');

        await user.click(screen.getByRole('button', { name: 'Save Identity' }));

        await waitFor(() => {
            expect(mockApi.set_repo_git_config).toHaveBeenCalledWith(
                'D:\\Projects\\www\\sandbox-app',
                'Custom Author',
                'custom@domain.dev'
            );
        });
    });

    it('renders empty state when no local Git repositories exist', async () => {
        mockApi.list_local_git_repos.mockResolvedValue({ status: 'success', repos: [] });
        renderCard();

        expect(await screen.findByText('No local Git repositories found')).toBeInTheDocument();
    });
});
