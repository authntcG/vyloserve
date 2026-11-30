import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import NonPhpServerStatusBadge from '../../../src/menu/projects/NonPhpServerStatusBadge';

describe('NonPhpServerStatusBadge', () => {
    it('renders starting state', () => {
        render(<NonPhpServerStatusBadge serverInfo={{ running: false, starting: true }} />);
        expect(screen.getByText('projects.server_starting')).toBeInTheDocument();
    });

    it('renders running state with PID prefix in md size and compact PID in sm size', () => {
        const { rerender } = render(
            <NonPhpServerStatusBadge serverInfo={{ running: true, pid: 4321 }} size="md" />
        );
        expect(screen.getByText('projects.server_running')).toBeInTheDocument();
        expect(screen.getByText('(PID: 4321)')).toBeInTheDocument();

        rerender(<NonPhpServerStatusBadge serverInfo={{ running: true, pid: 4321 }} size="sm" />);
        expect(screen.getByText('(4321)')).toBeInTheDocument();
    });

    it('renders stopped state by default when serverInfo is missing or stopped', () => {
        render(<NonPhpServerStatusBadge />);
        expect(screen.getByText('projects.server_stopped')).toBeInTheDocument();
    });
});
