import { useTranslation } from 'react-i18next';
import { useDashboard, type ProjectData } from '../../../context/DashboardContext';
import Button from '../../../components/Button';
import SkeletonCard from '../../../components/skeleton/SkeletonCard';
import EmptyState from '../../../components/EmptyState';
import { navigateToMenu, type TranslateFn } from '../utils/summaryStrip';

export interface RecentProjectsSectionProps {
    readonly isLoading?: boolean;
    readonly projects?: ProjectData[];
    readonly onOpenBrowser?: (domain: string) => void;
    readonly onOpenDir?: (path: string) => void;
    readonly t?: TranslateFn;
}

export default function RecentProjectsSection(props: RecentProjectsSectionProps) {
    const { t: hookT } = useTranslation();
    const dashboard = useDashboard();

    const t = props.t || (hookT as TranslateFn);
    const isLoading = props.isLoading ?? dashboard.isLoadingProjects;
    const projects = props.projects ?? dashboard.projects;
    const onOpenBrowser = props.onOpenBrowser || dashboard.handleOpenBrowser;
    const onOpenDir = props.onOpenDir || dashboard.handleOpenDir;

    if (isLoading) {
        return (
            <SkeletonCard
                count={4}
                gridCols="grid-cols-1 md:grid-cols-2 xl:grid-cols-4"
                hasActions={true}
            />
        );
    }

    if (projects.length === 0) {
        return (
            <EmptyState
                icon="folder_open"
                title={t('dashboard.no_projects_found')}
            />
        );
    }

    return (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 vylo-fade-in">
            {projects.map(proj => (
                <div
                    key={proj.id}
                    className="glass-panel rounded-lg p-4 flex flex-col gap-4 hover:!border-primary/50 transition-colors group"
                >
                    <div className="flex items-start justify-between">
                        <div className="flex flex-col overflow-hidden">
                            <h4 className="text-base font-semibold text-slate-900 dark:text-white truncate">{proj.name}</h4>
                            <span className="text-xs text-slate-500 dark:text-slate-400 font-mono truncate">{proj.domain}</span>
                        </div>
                        {proj.framework && (
                            <span className="text-xs leading-tight font-bold uppercase tracking-wider text-primary bg-primary/10 dark:bg-primary/20 px-2 py-0.5 rounded ml-2 shrink-0">
                                {proj.framework}
                            </span>
                        )}
                    </div>

                    <div className="flex gap-2 mt-auto pt-2 border-t border-slate-200/70 dark:border-white/[0.07]">
                        <Button
                            variant="secondary"
                            size="sm"
                            icon="public"
                            onClick={() => onOpenBrowser(proj.domain)}
                            title={t('dashboard.open')}
                            aria-label={t('dashboard.open')}
                            className="flex-1 min-w-0"
                        >
                            <span className="truncate">{t('dashboard.open')}</span>
                        </Button>
                        <Button
                            variant="secondary"
                            size="sm"
                            icon="folder"
                            onClick={() => onOpenDir(proj.path)}
                            title={t('dashboard.folder')}
                            aria-label={t('dashboard.folder')}
                            className="flex-1 min-w-0"
                        >
                            <span className="truncate">{t('dashboard.folder')}</span>
                        </Button>
                    </div>
                </div>
            ))}
            {projects.length > 0 && projects.length % 4 !== 0 && (
                <button
                    type="button"
                    onClick={() => navigateToMenu('projects')}
                    aria-label={t('dashboard.new_project')}
                    className="rounded-lg p-4 border border-dashed border-primary/40 bg-primary/[0.03] hover:bg-primary/[0.08] hover:border-primary/70 transition-colors flex flex-col items-center justify-center gap-2 text-center min-h-[124px] cursor-pointer group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50"
                >
                    <span
                        aria-hidden="true"
                        className="material-symbols-outlined text-[28px] text-primary transition-transform group-hover:scale-110"
                    >
                        add_circle
                    </span>
                    <span className="text-sm font-semibold text-primary">
                        {t('dashboard.new_project')}
                    </span>
                    <span className="text-xs text-slate-500 dark:text-slate-400">
                        {t('dashboard.new_project_desc')}
                    </span>
                </button>
            )}
        </div>
    );
}
