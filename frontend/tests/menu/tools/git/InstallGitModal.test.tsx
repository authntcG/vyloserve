import { createRef } from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { screen, mockPywebviewApi, resetPywebviewApi, renderWithToast } from '../../../test-utils';
import { NetworkProvider } from '../../../../src/context/NetworkContext';
import { type InstallGitRef } from '../../../../src/context/GitContext';
import { InstallGitForm } from '../../../../src/menu/tools/git/InstallGitModal';

describe('InstallGitModal', () => {
    afterEach(() => {
        resetPywebviewApi();
    });

    it('associates release FieldLabel with Select trigger via htmlFor/id', async () => {
        mockPywebviewApi({
            get_available_git_versions: vi.fn().mockResolvedValue({
                status: 'success',
                data: [{ value: 'https://example.com/git.exe', label: 'Git v2.45.1', filename: 'git.exe', version_text: '2.45.1' }],
            }),
        });

        renderWithToast(
            <NetworkProvider>
                <InstallGitForm ref={createRef<InstallGitRef>()} />
            </NetworkProvider>
        );

        expect(await screen.findByText('Git v2.45.1')).toBeInTheDocument();
        expect(screen.getByLabelText('tools.git.select_release')).toHaveAttribute('aria-haspopup', 'listbox');
    });
});
