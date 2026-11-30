import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, waitFor } from '../../test-utils';
import { renderWithToast } from '../../test-utils';
import userEvent from '@testing-library/user-event';
import ProjectSslHostsModal from '../../../src/menu/projects/ProjectSslHostsModal';

const mockOverviewData = {
  status: 'success',
  ca: {
    installed: true,
    cert_exists: true,
    cert_path: 'C:/vyloserve/data/ssl/VyloServeRootCA.crt',
    name: 'VyloServe Local Root CA',
  },
  hosts: {
    path: 'C:\\Windows\\System32\\drivers\\etc\\hosts',
    exists: true,
    is_writable: false,
    entries: [
      {
        id: 'proj_1',
        name: 'Laravel Blog',
        domain: 'laravel.test',
        target_ip: '127.0.0.1',
        is_mapped: true,
        project_type: 'php',
        php_version: '8.2',
        ssl_ready: true,
        cert_path: 'C:/vyloserve/data/ssl/laravel.test.crt',
      },
      {
        id: 'proj_2',
        name: 'React App',
        domain: 'react.test',
        target_ip: '127.0.0.1',
        is_mapped: false,
        project_type: 'node',
        proxy_port: 3000,
        ssl_ready: false,
        cert_path: null,
      },
    ],
  },
};

describe('ProjectSslHostsModal Component', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    (window as any).pywebview = {
      api: {
        get_ssl_hosts_overview: vi.fn().mockResolvedValue(mockOverviewData),
        reinstall_root_ca: vi.fn().mockResolvedValue({
          status: 'success',
          message: 'backend.ssl.ca_trusted_success',
        }),
        sync_all_hosts: vi.fn().mockResolvedValue({
          status: 'success',
          message: 'backend.project.hosts_all_synced',
        }),
        open_browser: vi.fn().mockResolvedValue({
          status: 'success',
        }),
      },
    };
  });

  afterEach(() => {
    delete (window as any).pywebview;
  });

  it('renders modal with trusted CA status and enhanced diagnostic columns', async () => {
    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      // CA Information
      expect(screen.getByText('VyloServe Local Root CA')).toBeInTheDocument();
      expect(screen.getByText('Trusted by OS')).toBeInTheDocument();

      // Table diagnostic headers
      expect(screen.getByText('Domain & Project')).toBeInTheDocument();
      expect(screen.getByText('Local DNS (Hosts)')).toBeInTheDocument();
      expect(screen.getByText('SSL Certificate')).toBeInTheDocument();
      expect(screen.getByText('Actions')).toBeInTheDocument();

      // Project rows and domains
      expect(screen.getByText('laravel.test')).toBeInTheDocument();
      expect(screen.getByText('Laravel Blog')).toBeInTheDocument();
      expect(screen.getByText('PHP 8.2')).toBeInTheDocument();

      expect(screen.getByText('react.test')).toBeInTheDocument();
      expect(screen.getByText('React App')).toBeInTheDocument();
      expect(screen.getByText(/node :3000/i)).toBeInTheDocument();

      // DNS mapping status
      expect(screen.getByText('Mapped')).toBeInTheDocument();
      expect(screen.getByText('Not Mapped')).toBeInTheDocument();

      // SSL Certificate badges
      expect(screen.getByText('HTTPS Ready')).toBeInTheDocument();
      expect(screen.getByText('Cert Missing')).toBeInTheDocument();

      // Overview status summary badge
      expect(screen.getByText(/needs_sync|Needs Sync/i)).toBeInTheDocument();
    });

    // Verifies single close button in modal footer alongside refresh (not duplicate close)
    const modalFooter = document.querySelector('.rounded-b-xl');
    expect(modalFooter).not.toBeNull();
    const footerButtons = modalFooter?.querySelectorAll('button');
    expect(footerButtons?.length).toBe(2); // Refresh and Close
    const closeButtons = Array.from(footerButtons || []).filter((b) => b.textContent?.includes('Close'));
    expect(closeButtons).toHaveLength(1);
  });

  it('copies certificate path to clipboard when clicking copy path button', async () => {
    const user = userEvent.setup();
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
      writable: true,
    });

    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('VyloServe Local Root CA')).toBeInTheDocument();
    });

    const copyButtons = screen.getAllByTitle(/Copy Path/i);
    expect(copyButtons.length).toBeGreaterThanOrEqual(1);
    await user.click(copyButtons[0]);

    expect(writeTextMock).toHaveBeenCalledWith('C:/vyloserve/data/ssl/VyloServeRootCA.crt');
    expect(await screen.findByText('Copied to clipboard')).toBeInTheDocument();
  });

  it('does not show copied toast when copyToClipboard fails', async () => {
    const user = userEvent.setup();
    const originalExecCommand = document.execCommand;
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockRejectedValue(new Error('denied')) },
      configurable: true,
      writable: true,
    });
    document.execCommand = vi.fn().mockReturnValue(false);

    try {
      renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

      await waitFor(() => {
        expect(screen.getByText('VyloServe Local Root CA')).toBeInTheDocument();
      });

      const copyButtons = screen.getAllByTitle(/Copy Path/i);
      await user.click(copyButtons[0]);

      expect(screen.queryByText('Copied to clipboard')).not.toBeInTheDocument();
    } finally {
      document.execCommand = originalExecCommand;
    }
  });

  it('copies hosts mapping entry to clipboard when clicking copy hosts entry button', async () => {
    const user = userEvent.setup();
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: writeTextMock },
      configurable: true,
      writable: true,
    });

    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('laravel.test')).toBeInTheDocument();
    });

    const copyEntryButtons = screen.getAllByTitle(/Copy Hosts Entry/i);
    expect(copyEntryButtons.length).toBeGreaterThanOrEqual(1);
    await user.click(copyEntryButtons[0]);

    expect(writeTextMock).toHaveBeenCalledWith('127.0.0.1 laravel.test');
  });

  it('launches browser with HTTPS domain on clicking test browser button', async () => {
    const user = userEvent.setup();
    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('laravel.test')).toBeInTheDocument();
    });

    const openBrowserButtons = screen.getAllByTitle(/Test HTTPS in Browser/i);
    expect(openBrowserButtons.length).toBeGreaterThanOrEqual(1);
    await user.click(openBrowserButtons[0]);

    expect((window as any).pywebview.api.open_browser).toHaveBeenCalledWith('https://laravel.test');
  });

  it('displays CA Untrusted badge when domain cert exists but Root CA is not installed', async () => {
    (window as any).pywebview.api.get_ssl_hosts_overview.mockResolvedValueOnce({
      ...mockOverviewData,
      ca: { ...mockOverviewData.ca, installed: false },
    });

    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Not Trusted')).toBeInTheDocument();
      expect(screen.getByText('CA Untrusted')).toBeInTheDocument();
    });
  });

  it('triggers reinstall_root_ca on clicking Trust CA button', async () => {
    const user = userEvent.setup();
    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Trust / Re-install CA')).toBeInTheDocument();
    });

    await user.click(screen.getByText('Trust / Re-install CA'));

    expect((window as any).pywebview.api.reinstall_root_ca).toHaveBeenCalledTimes(1);
  });

  it('triggers sync_all_hosts on clicking Sync Hosts button', async () => {
    const user = userEvent.setup();
    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Sync All Domains to Hosts')).toBeInTheDocument();
    });

    await user.click(screen.getByText('Sync All Domains to Hosts'));

    expect((window as any).pywebview.api.sync_all_hosts).toHaveBeenCalledTimes(1);
  });

  it('calls fetchOverview when clicking Refresh button', async () => {
    const user = userEvent.setup();
    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Refresh')).toBeInTheDocument();
    });

    await user.click(screen.getByText('Refresh'));

    expect((window as any).pywebview.api.get_ssl_hosts_overview).toHaveBeenCalledTimes(2);
  });

  it('renders educational empty state without create project button when no domains configured', async () => {
    (window as any).pywebview.api.get_ssl_hosts_overview.mockResolvedValueOnce({
      ...mockOverviewData,
      hosts: {
        ...mockOverviewData.hosts,
        entries: [],
      },
    });

    renderWithToast(
      <ProjectSslHostsModal
        isOpen={true}
        onClose={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByText(/No Project Domains Configured/i)).toBeInTheDocument();
    });

    // Ensures "Create New Project" button is completely removed from the technical inspector
    expect(screen.queryByText(/Create New Project/i)).not.toBeInTheDocument();
  });

  it('shows error toast when get_ssl_hosts_overview returns error status', async () => {
    (window as any).pywebview.api.get_ssl_hosts_overview.mockResolvedValueOnce({
      status: 'error',
      message: 'projects.fetch_projects_error',
    });

    renderWithToast(
      <ProjectSslHostsModal
        isOpen={true}
        onClose={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(screen.getByText(/Failed to load SSL & hosts data/i)).toBeInTheDocument();
    });
  });

  it('ignores stale get_ssl_hosts_overview response when reopening rapidly', async () => {
    let resolveSlow!: (val: typeof mockOverviewData) => void;
    const slowOverview = new Promise<typeof mockOverviewData>((resolve) => {
      resolveSlow = resolve;
    });
    const freshOverview = {
      ...mockOverviewData,
      hosts: {
        ...mockOverviewData.hosts,
        entries: [{ id: 'proj_new', name: 'Fresh App', domain: 'fresh.test', target_ip: '127.0.0.1', is_mapped: true, project_type: 'php', php_version: '8.2', ssl_ready: false, cert_path: '' }],
      },
    };
    const staleOverview = {
      ...mockOverviewData,
      hosts: {
        ...mockOverviewData.hosts,
        entries: [{ id: 'proj_old', name: 'Stale App', domain: 'stale.test', target_ip: '127.0.0.1', is_mapped: true, project_type: 'php', php_version: '8.2', ssl_ready: false, cert_path: '' }],
      },
    };

    const getOverview = vi.fn()
      .mockReturnValueOnce(slowOverview)
      .mockResolvedValueOnce(freshOverview);
    (window as any).pywebview.api.get_ssl_hosts_overview = getOverview;

    const onClose = vi.fn();
    const { rerender } = renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={onClose} />);
    rerender(<ProjectSslHostsModal isOpen={false} onClose={onClose} />);
    rerender(<ProjectSslHostsModal isOpen={true} onClose={onClose} />);

    expect(await screen.findByText('fresh.test')).toBeInTheDocument();

    resolveSlow(staleOverview);
    await waitFor(() => {
      expect(screen.getByText('fresh.test')).toBeInTheDocument();
    });
    expect(screen.queryByText('stale.test')).not.toBeInTheDocument();
  });

  it('shows Readable and Read-only badges when hosts exists and is_writable is false', async () => {
    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Readable')).toBeInTheDocument();
      expect(screen.getByText('Read-only')).toBeInTheDocument();
    });
    expect(screen.queryByText('Missing')).not.toBeInTheDocument();
  });

  it('shows only Readable badge when hosts exists and is_writable is true', async () => {
    (window as any).pywebview.api.get_ssl_hosts_overview.mockResolvedValueOnce({
      ...mockOverviewData,
      hosts: {
        ...mockOverviewData.hosts,
        exists: true,
        is_writable: true,
      },
    });

    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Readable')).toBeInTheDocument();
    });
    expect(screen.queryByText('Read-only')).not.toBeInTheDocument();
    expect(screen.queryByText('Missing')).not.toBeInTheDocument();
  });

  it('does NOT show the green Readable badge and shows Missing when hosts.exists is false', async () => {
    (window as any).pywebview.api.get_ssl_hosts_overview.mockResolvedValueOnce({
      ...mockOverviewData,
      hosts: {
        ...mockOverviewData.hosts,
        exists: false,
        is_writable: false,
      },
    });

    renderWithToast(<ProjectSslHostsModal isOpen={true} onClose={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText('Missing')).toBeInTheDocument();
    });
    expect(screen.queryByText('Readable')).not.toBeInTheDocument();
  });
});
