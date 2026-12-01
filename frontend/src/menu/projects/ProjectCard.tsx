import { useTranslation } from 'react-i18next';
import Button from '../../components/Button';
import Card from '../../components/Card';
import InfoBox from '../../components/InfoBox';
import NonPhpServerStatusBadge from './NonPhpServerStatusBadge';
import type { ProjectData, RunningServerInfo } from '../../context/ProjectContext';

export interface ProjectCardProps {
    readonly project: ProjectData;
    readonly serverInfo?: RunningServerInfo;
    readonly onStartServer?: (id: string) => void;
    readonly onStopServer?: (id: string) => void;
    readonly onViewLogs?: (id: string) => void;
    readonly onOpenDocumentRoot: (path: string) => void;
    readonly onOpenSettings: (id: string) => void;
    readonly onOpenEnv?: (id: string) => void;
    readonly onViewAppLogs?: (project: ProjectData) => void;
    readonly onSyncHost: (id: string) => void;
    readonly onDeleteClick: (id: string) => void;
    readonly onOpenBrowser: (domain: string) => void;
}

interface ProjectCardDropdownProps {
    readonly project: ProjectData;
    readonly t: (key: string, args?: any) => string;
    readonly onOpenDocumentRoot: (path: string) => void;
    readonly onOpenSettings: (id: string) => void;
    readonly onOpenEnv?: (id: string) => void;
    readonly onViewAppLogs?: (project: ProjectData) => void;
    readonly onViewLogs?: (id: string) => void;
    readonly onSyncHost: (id: string) => void;
    readonly onDeleteClick: (id: string) => void;
}

function ProjectCardDropdown({ project, t, onOpenDocumentRoot, onOpenSettings, onOpenEnv, onViewAppLogs, onViewLogs, onSyncHost, onDeleteClick }: ProjectCardDropdownProps) {
    const isNonPhp = Boolean(project.project_type && project.project_type !== 'php');
    return (
        <>
            <button
                type="button"
                onClick={() => onOpenDocumentRoot(project.path)}
                className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/70 transition-colors"
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">folder_open</span>
                <span className="truncate">{t('apache.open_document_root')}</span>
            </button>
            <button
                type="button"
                onClick={() => {
                    window.dispatchEvent(new CustomEvent('vylo_open_terminal_project', {
                        detail: {
                            cwd: project.path,
                            title: project.domain || project.name
                        }
                    }));
                }}
                className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/70 transition-colors"
            >
                <span className="material-symbols-outlined text-[16px] text-primary shrink-0">terminal</span>
                <span className="truncate">{t('apache.open_in_terminal')}</span>
            </button>
            <button
                type="button"
                onClick={() => onOpenEnv?.(project.id)}
                className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/70 transition-colors"
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">tune</span>
                <span className="truncate">{t('projects.btn_manage_env', 'Manage .env')}</span>
            </button>
            <button
                type="button"
                onClick={() => onViewAppLogs?.(project)}
                className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/70 transition-colors"
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">receipt_long</span>
                <span className="truncate">{t('projects.btn_view_app_logs', 'Application Logs')}</span>
            </button>
            <button
                type="button"
                onClick={() => onOpenSettings(project.id)}
                className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/70 transition-colors"
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">tune</span>
                <span className="truncate">{t('apache.vhost_settings')}</span>
            </button>
            {isNonPhp && (
                <button
                    type="button"
                    onClick={() => onViewLogs?.(project.id)}
                    className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700/70 transition-colors"
                >
                    <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">terminal</span>
                    <span className="truncate">{t('projects.view_server_logs')}</span>
                </button>
            )}
            {project.host_synced === false && (
                <button
                    type="button"
                    onClick={() => onSyncHost(project.id)}
                    className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-amber-600 dark:text-amber-400 hover:bg-amber-500/10 dark:hover:bg-amber-500/20 transition-colors"
                >
                    <span className="material-symbols-outlined text-[16px] text-amber-500 shrink-0">sync</span>
                    <span className="truncate">{t('apache.retry_host_sync')}</span>
                </button>
            )}
            <div className="border-t border-slate-200/70 dark:border-white/[0.07] my-1" />
            <button
                type="button"
                onClick={() => onDeleteClick(project.id)}
                className="w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-red-600 dark:text-red-400 hover:bg-red-500/10 dark:hover:bg-red-500/20 transition-colors"
            >
                <span className="material-symbols-outlined text-[16px] text-red-500 shrink-0">delete</span>
                <span className="truncate">{t('apache.delete_project')}</span>
            </button>
        </>
    );
}

interface ProjectCardFooterProps {
    readonly project: ProjectData;
    readonly serverInfo?: RunningServerInfo;
    readonly t: (key: string, args?: any) => string;
    readonly onStartServer?: (id: string) => void;
    readonly onStopServer?: (id: string) => void;
    readonly onOpenBrowser: (domain: string) => void;
    readonly onOpenSettings: (id: string) => void;
}

function NonPhpServerToggleButton({
    project,
    serverInfo,
    t,
    onStartServer,
    onStopServer
}: {
    readonly project: ProjectData;
    readonly serverInfo?: { running: boolean; starting?: boolean; stopping?: boolean; port?: number; pid?: number };
    readonly t: (key: string, args?: any) => string;
    readonly onStartServer?: (id: string) => void;
    readonly onStopServer?: (id: string) => void;
}) {
    if (serverInfo?.running) {
        return (
            <button
                type="button"
                onClick={() => onStopServer?.(project.id)}
                title={t('projects.stop_server')}
                aria-label={t('projects.stop_server')}
                className="flex-1 min-w-0 bg-rose-500/10 dark:bg-rose-500/15 border border-rose-500/25 text-rose-600 dark:text-rose-400 hover:bg-rose-500/20 text-sm font-medium py-2 px-3 rounded-md transition-all active:scale-[0.98] flex items-center justify-center gap-1.5 shadow-sm"
            >
                <span className="material-symbols-outlined text-[18px] shrink-0">stop_circle</span>
                <span className="truncate">{t('projects.stop_server')}</span>
            </button>
        );
    }
    return (
        <button
            type="button"
            disabled={serverInfo?.starting}
            onClick={() => onStartServer?.(project.id)}
            title={serverInfo?.starting ? t('projects.server_starting') : t('projects.start_server')}
            aria-label={serverInfo?.starting ? t('projects.server_starting') : t('projects.start_server')}
            className="flex-1 min-w-0 bg-emerald-500/10 dark:bg-emerald-500/15 border border-emerald-500/25 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/20 disabled:opacity-60 text-sm font-medium py-2 px-3 rounded-md transition-all active:scale-[0.98] flex items-center justify-center gap-1.5 shadow-sm"
        >
            <span className={`material-symbols-outlined text-[18px] shrink-0 ${serverInfo?.starting ? 'animate-spin' : ''}`}>
                {serverInfo?.starting ? 'progress_activity' : 'play_circle'}
            </span>
            <span className="truncate">{serverInfo?.starting ? t('projects.server_starting') : t('projects.start_server')}</span>
        </button>
    );
}

function ProjectCardFooter({
    project,
    serverInfo,
    t,
    onStartServer,
    onStopServer,
    onOpenBrowser,
    onOpenSettings
}: ProjectCardFooterProps) {
    if (project.project_type && project.project_type !== 'php') {
        return (
            <>
                <NonPhpServerToggleButton
                    project={project}
                    serverInfo={serverInfo}
                    t={t}
                    onStartServer={onStartServer}
                    onStopServer={onStopServer}
                />
                <Button
                    variant="secondary"
                    icon="open_in_browser"
                    onClick={() => onOpenBrowser(project.domain)}
                    title={t('apache.open_in_browser')}
                    aria-label={t('apache.open_in_browser')}
                    className="flex-1 min-w-0"
                >
                    <span className="truncate">{t('apache.open_in_browser')}</span>
                </Button>
            </>
        );
    }

    return (
        <>
            <Button
                variant="secondary"
                icon="open_in_browser"
                onClick={() => onOpenBrowser(project.domain)}
                title={t('apache.open_in_browser')}
                aria-label={t('apache.open_in_browser')}
                className="flex-1 min-w-0"
            >
                <span className="truncate">{t('apache.open_in_browser')}</span>
            </Button>
            <Button
                variant="secondary"
                icon="settings"
                onClick={() => onOpenSettings(project.id)}
                title={t('apache.setup')}
                aria-label={t('apache.setup')}
                className="flex-1 min-w-0"
            >
                <span className="truncate">{t('apache.setup')}</span>
            </Button>
        </>
    );
}

export default function ProjectCard({
    project,
    serverInfo,
    onStartServer,
    onStopServer,
    onViewLogs,
    onOpenDocumentRoot,
    onOpenSettings,
    onOpenEnv,
    onViewAppLogs,
    onSyncHost,
    onDeleteClick,
    onOpenBrowser,
}: ProjectCardProps) {
    const { t } = useTranslation();

    const getRuntimeBadge = () => {
        if (project.project_type && project.project_type !== 'php') {
            return (
                <span className="text-sm font-medium text-primary font-mono uppercase">
                    {project.project_type} <span className="text-slate-400 text-xs lowercase">(127.0.0.1:{project.proxy_port || 3000})</span>
                </span>
            );
        }
        return (
            <span className="text-sm font-medium text-primary font-mono">
                {project.php_version || t('common.unknown')} <span className="text-slate-400 text-xs">(Port {project.php_port || t('common.not_available')})</span>
            </span>
        );
    };

    return (
        <Card
            title={project.name || t('apache.untitled_project')}
            gridCols="grid-cols-1"
            dropdownActions={
                <ProjectCardDropdown
                    project={project}
                    t={t}
                    onOpenDocumentRoot={onOpenDocumentRoot}
                    onOpenSettings={onOpenSettings}
                    onOpenEnv={onOpenEnv}
                    onViewAppLogs={onViewAppLogs}
                    onViewLogs={onViewLogs}
                    onSyncHost={onSyncHost}
                    onDeleteClick={onDeleteClick}
                />
            }
            footerActions={
                <ProjectCardFooter
                    project={project}
                    serverInfo={serverInfo}
                    t={t}
                    onStartServer={onStartServer}
                    onStopServer={onStopServer}
                    onOpenBrowser={onOpenBrowser}
                    onOpenSettings={onOpenSettings}
                />
            }
        >
            <div className="flex flex-col w-full gap-4">
                <div className="grid grid-cols-2 gap-y-4 gap-x-3 w-full">
                    <div className="flex flex-col gap-1">
                        <span className="text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">{t('apache.framework')}</span>
                        <span className="text-sm font-medium text-slate-900 dark:text-slate-200 capitalize">{project.framework || t('common.unknown')}</span>
                    </div>
                    <div className="flex flex-col gap-1">
                        <span className="text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                            {project.project_type && project.project_type !== 'php' ? t('apache.runtime_proxy_target') : t('apache.php_engine')}
                        </span>
                        {getRuntimeBadge()}
                    </div>
                    {project.project_type && project.project_type !== 'php' && (
                        <div className="flex flex-col gap-1 col-span-2">
                            <span className="text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">
                                {t('projects.dev_server_status')}
                            </span>
                            <NonPhpServerStatusBadge serverInfo={serverInfo} size="md" />
                        </div>
                    )}
                    <div className="flex flex-col gap-1 col-span-2">
                        <span className="text-xs font-medium text-slate-500 dark:text-slate-400 uppercase tracking-wider">{t('apache.local_domain')}</span>
                        <button
                            type="button"
                            onClick={() => onOpenBrowser(project.domain)}
                            className="font-mono text-sm text-slate-700 dark:text-slate-300 flex items-center gap-1.5 hover:text-primary transition-colors w-fit truncate outline-none"
                        >
                            {project.domain} <span className="material-symbols-outlined text-[14px]">open_in_new</span>
                        </button>
                    </div>
                </div>

                {project.host_synced === false && (
                    <div className="flex flex-col gap-3 border-t border-slate-200/70 dark:border-white/[0.07] pt-3 mt-1">
                        <InfoBox tone="danger" icon="admin_panel_settings" title={t('apache.domain_not_routed')} className="animate-in fade-in">
                            <span className="leading-relaxed">{t('apache.domain_not_routed_desc')}</span>
                            <Button
                                variant="danger"
                                size="sm"
                                icon="sync"
                                onClick={() => onSyncHost(project.id)}
                                className="mt-1 self-start"
                            >
                                {t('apache.retry_sync')}
                            </Button>
                        </InfoBox>
                    </div>
                )}
            </div>
        </Card>
    );
}
