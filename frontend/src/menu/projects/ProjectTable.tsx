import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Button from '../../components/Button';
import DataTable, { type ColumnDef, type TableSearchConfig } from '../../components/DataTable';
import TableActionMenu, {
    tableActionItemClass,
    tableActionItemDangerClass,
    tableActionDividerClass,
} from '../../components/TableActionMenu';
import NonPhpServerStatusBadge from './NonPhpServerStatusBadge';
import type { ProjectData, RunningServerInfo } from '../../context/ProjectContext';

const tableActionItemWarningClass =
    'w-full text-left px-3.5 py-2 text-xs flex items-center gap-2.5 text-amber-600 dark:text-amber-400 hover:bg-amber-500/10 dark:hover:bg-amber-500/20 disabled:opacity-40 disabled:cursor-not-allowed transition-colors cursor-pointer';

export interface ProjectTableProps {
    readonly projects: ProjectData[];
    readonly serverInfoMap?: Record<string, RunningServerInfo>;
    readonly filters?: ReactNode;
    readonly search?: TableSearchConfig;
    readonly emptyState?: ReactNode;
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

interface ProjectTableActionMenuProps {
    readonly project: ProjectData;
    readonly isNonPhp: boolean;
    readonly onOpenDocumentRoot: (path: string) => void;
    readonly onOpenSettings: (id: string) => void;
    readonly onOpenEnv?: (id: string) => void;
    readonly onViewAppLogs?: (project: ProjectData) => void;
    readonly onViewLogs?: (id: string) => void;
    readonly onSyncHost: (id: string) => void;
    readonly onDeleteClick: (id: string) => void;
    readonly t: any;
}

function ProjectTableActionMenu({
    project,
    isNonPhp,
    onOpenDocumentRoot,
    onOpenSettings,
    onOpenEnv,
    onViewAppLogs,
    onViewLogs,
    onSyncHost,
    onDeleteClick,
    t,
}: ProjectTableActionMenuProps) {
    const baseHeight = isNonPhp ? 290 : 255;
    const estimatedHeight = baseHeight + (project.host_synced === false ? 35 : 0);

    return (
        <TableActionMenu estimatedHeight={estimatedHeight}>
            <button
                type="button"
                role="menuitem"
                onClick={() => onOpenDocumentRoot(project.path)}
                className={tableActionItemClass}
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">folder_open</span>
                <span className="truncate">{t('apache.open_document_root')}</span>
            </button>
            <button
                type="button"
                role="menuitem"
                onClick={() => {
                    window.dispatchEvent(new CustomEvent('vylo_open_terminal_project', {
                        detail: { cwd: project.path, title: project.domain || project.name }
                    }));
                }}
                className={tableActionItemClass}
            >
                <span className="material-symbols-outlined text-[16px] text-primary shrink-0">terminal</span>
                <span className="truncate">{t('apache.open_in_terminal')}</span>
            </button>
            <button
                type="button"
                role="menuitem"
                onClick={() => onOpenEnv?.(project.id)}
                className={tableActionItemClass}
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">tune</span>
                <span className="truncate">{t('projects.btn_manage_env', 'Manage .env')}</span>
            </button>
            <button
                type="button"
                role="menuitem"
                onClick={() => onViewAppLogs?.(project)}
                className={tableActionItemClass}
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">receipt_long</span>
                <span className="truncate">{t('projects.btn_view_app_logs', 'Application Logs')}</span>
            </button>
            <button
                type="button"
                role="menuitem"
                onClick={() => onOpenSettings(project.id)}
                className={tableActionItemClass}
            >
                <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">tune</span>
                <span className="truncate">{t('apache.vhost_settings')}</span>
            </button>
            {isNonPhp && (
                <button
                    type="button"
                    role="menuitem"
                    onClick={() => onViewLogs?.(project.id)}
                    className={tableActionItemClass}
                >
                    <span className="material-symbols-outlined text-[16px] text-slate-400 shrink-0">receipt_long</span>
                    <span className="truncate">{t('projects.view_server_logs')}</span>
                </button>
            )}
            {project.host_synced === false && (
                <button
                    type="button"
                    role="menuitem"
                    onClick={() => onSyncHost(project.id)}
                    className={tableActionItemWarningClass}
                >
                    <span className="material-symbols-outlined text-[16px] text-amber-500 shrink-0">sync</span>
                    <span className="truncate">{t('apache.retry_host_sync')}</span>
                </button>
            )}
            <div className={tableActionDividerClass} />
            <button
                type="button"
                role="menuitem"
                onClick={() => onDeleteClick(project.id)}
                className={tableActionItemDangerClass}
            >
                <span className="material-symbols-outlined text-[16px] text-red-500 shrink-0">delete</span>
                <span className="truncate">{t('apache.delete_project')}</span>
            </button>
        </TableActionMenu>
    );
}

export default function ProjectTable({
    projects,
    serverInfoMap = {},
    filters,
    search,
    emptyState,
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
}: ProjectTableProps) {
    const { t } = useTranslation();

    const columns: ColumnDef<ProjectData>[] = [
        {
            id: 'domain',
            header: t('projects.th_domain', t('apache.local_domain', 'Domain & Project')),
            render: (project) => (
                <div className="flex flex-col">
                    <span className="font-semibold text-slate-900 dark:text-white truncate max-w-[200px]" title={project.name}>
                        {project.name || t('apache.untitled_project')}
                    </span>
                    <button
                        type="button"
                        onClick={() => onOpenBrowser(project.domain)}
                        className="font-mono text-xs text-primary hover:underline flex items-center gap-1 w-fit mt-0.5"
                    >
                        <span>{project.domain}</span>
                        <span className="material-symbols-outlined text-[13px]">open_in_new</span>
                    </button>
                </div>
            ),
        },
        {
            id: 'runtime',
            header: t('projects.th_runtime', t('apache.routing_target', 'Type / Target')),
            render: (project) => {
                const isNonPhp = project.project_type && project.project_type !== 'php';
                const serverInfo = serverInfoMap[project.id];

                return (
                    <div className="flex flex-col gap-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                            {project.framework && (
                                <span className="text-xs leading-tight whitespace-nowrap font-bold uppercase tracking-wider text-primary bg-primary/10 dark:bg-primary/20 px-2 py-0.5 rounded w-fit">
                                    {project.framework}
                                </span>
                            )}
                            {isNonPhp && (
                                <span className="text-xs leading-tight whitespace-nowrap font-bold uppercase tracking-wider font-mono px-2 py-0.5 rounded-md bg-slate-100/80 dark:bg-white/[0.06] text-slate-700 dark:text-slate-300 border border-slate-200/70 dark:border-white/[0.08]">
                                    {project.project_type}
                                </span>
                            )}
                        </div>

                        <span className="font-mono text-xs text-slate-600 dark:text-slate-300">
                            {isNonPhp ? (
                                <span className="text-slate-500 text-xs">
                                    127.0.0.1:{project.proxy_port || 3000}
                                </span>
                            ) : (
                                <>
                                    <span>PHP {project.php_version || t('common.unknown')}</span>{' '}
                                    <span className="text-slate-400 text-xs">(Port {project.php_port || t('common.not_available')})</span>
                                </>
                            )}
                        </span>

                        {isNonPhp && (
                            <div className="mt-0.5 flex items-center gap-1.5">
                                <NonPhpServerStatusBadge serverInfo={serverInfo} size="sm" />
                            </div>
                        )}
                    </div>
                );
            },
        },
        {
            id: 'docRoot',
            header: t('projects.th_doc_root', t('apache.document_root', 'Document Root')),
            render: (project) => (
                <div className="flex items-center gap-1.5 max-w-[260px]">
                    <span className="font-mono text-xs text-slate-500 dark:text-slate-400 truncate" title={project.path}>
                        {project.path}
                    </span>
                    <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => onOpenDocumentRoot(project.path)}
                        title={t('apache.open_document_root')}
                        aria-label={t('apache.open_document_root')}
                        className="!p-1 shrink-0"
                    >
                        <span className="material-symbols-outlined text-[16px]">folder</span>
                    </Button>
                </div>
            ),
        },
        {
            id: 'hostStatus',
            header: t('projects.th_host_status', t('apache.host_status', 'Host Status')),
            render: (project) => (
                project.host_synced === false ? (
                    <div className="flex flex-col gap-1.5">
                        <div className="flex items-center gap-2">
                            <span className="px-2 py-0.5 text-xs leading-tight whitespace-nowrap font-medium rounded-full bg-red-500/10 text-red-600 dark:text-red-400 border border-red-500/20">
                                {t('apache.hosts_not_synced')}
                            </span>
                            <Button
                                variant="danger"
                                size="sm"
                                icon="sync"
                                onClick={() => onSyncHost(project.id)}
                                className="!py-0.5 !px-2"
                            >
                                <span>{t('apache.retry_sync')}</span>
                            </Button>
                        </div>
                        <span className="text-xs text-red-500 dark:text-red-400 leading-tight">
                            {t('apache.domain_not_routed')}
                        </span>
                    </div>
                ) : (
                    <span className="px-2 py-0.5 text-xs leading-tight whitespace-nowrap font-medium rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                        {t('apache.hosts_synced')}
                    </span>
                )
            ),
        },
        {
            id: 'actions',
            header: t('projects.th_actions', t('common.actions', 'Actions')),
            align: 'right',
            render: (project) => {
                const isNonPhp = project.project_type && project.project_type !== 'php';
                const serverInfo = serverInfoMap[project.id];

                return (
                    <div className="flex items-center justify-end gap-1.5">
                        {isNonPhp && (
                            serverInfo?.running ? (
                                <button
                                    type="button"
                                    onClick={() => onStopServer?.(project.id)}
                                    title={t('projects.stop_server')}
                                    aria-label={t('projects.stop_server')}
                                    className="p-2 bg-rose-500/10 hover:bg-rose-500/20 border border-rose-500/20 text-rose-600 dark:text-rose-400 rounded-md transition-colors flex items-center justify-center"
                                >
                                    <span className="material-symbols-outlined text-[18px]">stop_circle</span>
                                </button>
                            ) : (
                                <button
                                    type="button"
                                    disabled={serverInfo?.starting}
                                    onClick={() => onStartServer?.(project.id)}
                                    title={serverInfo?.starting ? t('projects.server_starting') : t('projects.start_server')}
                                    aria-label={serverInfo?.starting ? t('projects.server_starting') : t('projects.start_server')}
                                    className="p-2 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/20 text-emerald-600 dark:text-emerald-400 rounded-md transition-colors flex items-center justify-center disabled:opacity-60"
                                >
                                    <span className={`material-symbols-outlined text-[18px] ${serverInfo?.starting ? 'animate-spin' : ''}`}>
                                        {serverInfo?.starting ? 'progress_activity' : 'play_circle'}
                                    </span>
                                </button>
                            )
                        )}

                        <Button
                            variant="secondary"
                            size="icon"
                            onClick={() => onOpenBrowser(project.domain)}
                            title={t('apache.open_in_browser')}
                            aria-label={t('apache.open_in_browser')}
                        >
                            <span className="material-symbols-outlined text-[18px]">open_in_browser</span>
                        </Button>

                        <Button
                            variant="secondary"
                            size="icon"
                            onClick={() => onOpenSettings(project.id)}
                            title={t('apache.setup')}
                            aria-label={t('apache.setup')}
                        >
                            <span className="material-symbols-outlined text-[18px]">settings</span>
                        </Button>

                        {/* Action Dropdown Menu */}
                        <ProjectTableActionMenu
                            project={project}
                            isNonPhp={Boolean(isNonPhp)}
                            onOpenDocumentRoot={onOpenDocumentRoot}
                            onOpenSettings={onOpenSettings}
                            onOpenEnv={onOpenEnv}
                            onViewAppLogs={onViewAppLogs}
                            onViewLogs={onViewLogs}
                            onSyncHost={onSyncHost}
                            onDeleteClick={onDeleteClick}
                            t={t}
                        />
                    </div>
                );
            },
        },
    ];

    return (
        <DataTable
            data={projects}
            columns={columns}
            keyExtractor={(project) => project.id}
            filters={filters}
            search={search}
            emptyState={emptyState}
        />
    );
}
