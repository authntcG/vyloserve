import type { StatusBadgeVariant } from '../../../components/StatusBadge';
import type {
    DashboardSummary,
    ProjectData,
    ServiceStatus,
} from '../../../context/DashboardContext';

export type TranslateFn = (key: string, options?: Record<string, unknown>) => string;

export interface SummaryCardConfig {
    readonly id: string;
    readonly icon: string;
    readonly title: string;
    readonly subtitle: string;
    readonly badgeText: string;
    readonly badgeVariant: StatusBadgeVariant;
    readonly ariaLabel: string;
    readonly onClick: () => void;
}

export interface ResolveCardConfigsParams {
    readonly status: ServiceStatus;
    readonly summary: DashboardSummary | null;
    readonly apacheVersions: string[];
    readonly phpInstances: unknown[];
    readonly dbInstances: unknown[];
    readonly projects: ProjectData[];
    readonly t: TranslateFn;
    readonly onNavigateMenu?: (menu: string) => void;
    readonly onScrollToControlPanel?: () => void;
}

export const ICON_ACCENT_BY_VARIANT: Record<StatusBadgeVariant, string> = {
    success: 'text-emerald-600 dark:text-emerald-400 bg-emerald-500/10',
    warning: 'text-amber-600 dark:text-amber-500 bg-amber-500/10',
    danger: 'text-red-600 dark:text-red-400 bg-red-500/10',
    info: 'text-primary bg-primary/10',
    neutral: 'text-slate-500 dark:text-slate-400 bg-slate-500/10',
};

const TOTAL_ENGINES = 3;

export function navigateToMenu(menu: string): void {
    window.dispatchEvent(new CustomEvent('vylo_navigate_menu', { detail: { menu } }));
}

export function scrollToGlobalControlPanel(): void {
    const panel = document.getElementById('global-control-panel');
    if (panel && typeof panel.scrollIntoView === 'function') {
        panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
}

function resolveServicesBadge(runningCount: number, t: TranslateFn): {
    variant: StatusBadgeVariant;
    text: string;
} {
    if (runningCount === TOTAL_ENGINES) {
        return { variant: 'success', text: t('dashboard.strip_status_running') };
    }
    if (runningCount > 0) {
        return { variant: 'warning', text: t('dashboard.strip_status_partial') };
    }
    return { variant: 'neutral', text: t('dashboard.strip_status_stopped') };
}

function resolveServicesSubtitle(runningCount: number, installedCount: number, t: TranslateFn): string {
    if (installedCount === 0) {
        return t('dashboard.strip_services_none_installed');
    }
    if (installedCount < TOTAL_ENGINES) {
        return t('dashboard.strip_services_subtitle_missing', {
            running: runningCount,
            total: TOTAL_ENGINES,
            missing: TOTAL_ENGINES - installedCount,
        });
    }
    return t('dashboard.strip_services_subtitle', {
        running: runningCount,
        total: TOTAL_ENGINES,
    });
}

function buildServicesCard(
    params: ResolveCardConfigsParams,
    navigate: (menu: string) => void,
    scrollToPanel: () => void
): SummaryCardConfig {
    const { status, apacheVersions, phpInstances, dbInstances, t } = params;
    const runningCount = [status.apache, status.php, status.database].filter(Boolean).length;
    const installedCount =
        (apacheVersions.length > 0 ? 1 : 0) +
        (phpInstances.length > 0 ? 1 : 0) +
        (dbInstances.length > 0 ? 1 : 0);

    const title = t('dashboard.strip_services_title');
    const subtitle = resolveServicesSubtitle(runningCount, installedCount, t);
    const badge = resolveServicesBadge(runningCount, t);

    return {
        id: 'services',
        icon: 'dns',
        title,
        subtitle,
        badgeText: badge.text,
        badgeVariant: badge.variant,
        ariaLabel: `${title} - ${badge.text}: ${subtitle}`,
        onClick: () => (installedCount > 0 ? scrollToPanel() : navigate('apache')),
    };
}

function buildPortsCard(
    summary: DashboardSummary | null,
    t: TranslateFn,
    navigate: (menu: string) => void
): SummaryCardConfig {
    const title = t('dashboard.strip_ports_title');
    let badgeVariant: StatusBadgeVariant = 'neutral';
    let badgeText = t('dashboard.strip_status_unavailable');
    let subtitle = t('dashboard.strip_ports_unavailable');

    if (summary !== null) {
        const conflicts = summary.ports.conflicts;
        if (conflicts.length > 0) {
            const first = conflicts[0];
            badgeVariant = 'warning';
            badgeText = t('dashboard.strip_ports_conflict', { count: conflicts.length });
            subtitle = t('dashboard.strip_ports_conflict_detail', {
                port: first.port,
                process: first.process_name,
                count: conflicts.length,
            });
        } else {
            badgeVariant = 'success';
            badgeText = t('dashboard.strip_ports_clear');
            subtitle = t('dashboard.strip_ports_listening', {
                count: summary.ports.total_listening,
            });
        }
    }

    return {
        id: 'ports',
        icon: 'lan',
        title,
        subtitle,
        badgeText,
        badgeVariant,
        ariaLabel: `${title} - ${badgeText}: ${subtitle}`,
        onClick: () => navigate('port-manager'),
    };
}

function buildProjectsCard(
    summary: DashboardSummary | null,
    projects: ProjectData[],
    t: TranslateFn,
    navigate: (menu: string) => void
): SummaryCardConfig {
    const title = t('dashboard.strip_projects_title');
    const projectsCount = summary?.projects_count ?? projects.length;
    const subtitle = t('dashboard.strip_projects_count', { count: projectsCount });

    let badgeVariant: StatusBadgeVariant = 'neutral';
    let badgeText = t('dashboard.strip_status_unavailable');

    if (summary !== null) {
        if (summary.ssl.ca_installed) {
            badgeVariant = 'success';
            badgeText = t('dashboard.strip_ssl_trusted');
        } else {
            badgeVariant = 'warning';
            badgeText = t('dashboard.strip_ssl_missing');
        }
    }

    return {
        id: 'projects',
        icon: summary?.ssl?.ca_installed === false ? 'folder_special' : 'verified_user',
        title,
        subtitle,
        badgeText,
        badgeVariant,
        ariaLabel: `${title} - ${badgeText}: ${subtitle}`,
        onClick: () => navigate('projects'),
    };
}

function resolveTunnelsTarget(activeTunnels: number, webhookEvents: number, unreadMail: number): string {
    if (activeTunnels > 0) return 'tunnels';
    if (webhookEvents > 0 && unreadMail === 0) return 'webhook-inspector';
    return 'mail-sandbox';
}

function resolveTunnelsBadge(
    activeTunnels: number,
    unreadMail: number,
    webhookEvents: number,
    t: TranslateFn
): { variant: StatusBadgeVariant; text: string } {
    if (activeTunnels > 0) {
        return { variant: 'success', text: t('dashboard.strip_tunnels_live', { count: activeTunnels }) };
    }
    if (unreadMail > 0 || webhookEvents > 0) {
        return { variant: 'info', text: t('dashboard.strip_catchers_active') };
    }
    return { variant: 'neutral', text: t('dashboard.strip_tunnels_idle') };
}

function buildTunnelsCard(
    summary: DashboardSummary | null,
    t: TranslateFn,
    navigate: (menu: string) => void
): SummaryCardConfig {
    const title = t('dashboard.strip_tunnels_title');
    const activeTunnels = summary?.tunnels?.active_count ?? 0;
    const unreadMail = summary?.mail?.unread_count ?? 0;
    const webhookEvents = summary?.webhooks?.event_count ?? 0;

    const badge = resolveTunnelsBadge(activeTunnels, unreadMail, webhookEvents, t);
    const subtitle = t('dashboard.strip_tunnels_subtitle', {
        tunnels: activeTunnels,
        mail: unreadMail,
        webhooks: webhookEvents,
    });
    const targetMenu = resolveTunnelsTarget(activeTunnels, webhookEvents, unreadMail);

    return {
        id: 'tunnels',
        icon: 'podcasts',
        title,
        subtitle,
        badgeText: badge.text,
        badgeVariant: badge.variant,
        ariaLabel: `${title} - ${badge.text}: ${subtitle}`,
        onClick: () => navigate(targetMenu),
    };
}

export function resolveCardConfigs(params: ResolveCardConfigsParams): SummaryCardConfig[] {
    const navigate = params.onNavigateMenu ?? navigateToMenu;
    const scrollToPanel = params.onScrollToControlPanel ?? scrollToGlobalControlPanel;

    return [
        buildServicesCard(params, navigate, scrollToPanel),
        buildPortsCard(params.summary, params.t, navigate),
        buildProjectsCard(params.summary, params.projects, params.t, navigate),
        buildTunnelsCard(params.summary, params.t, navigate),
    ];
}
