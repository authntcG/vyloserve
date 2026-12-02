import { useTranslation } from 'react-i18next';
import type { RunningServerInfo } from '../../context/ProjectContext';

export interface NonPhpServerStatusBadgeProps {
    readonly serverInfo?: RunningServerInfo;
    readonly size?: 'sm' | 'md';
}

/**
 * Shared dev-server status badge for non-PHP projects (used in ProjectCard & ProjectTable).
 */
export default function NonPhpServerStatusBadge({ serverInfo, size = 'md' }: NonPhpServerStatusBadgeProps) {
    const { t } = useTranslation();
    const isCompact = size === 'sm';
    const wrapperSizeClass = `${isCompact ? 'gap-1' : 'gap-1.5'} text-xs leading-tight whitespace-nowrap`;
    const dotSizeClass = isCompact ? 'w-1.5 h-1.5' : 'w-2 h-2';

    if (serverInfo?.starting) {
        return (
            <span className={`inline-flex items-center font-medium text-amber-600 dark:text-amber-400 ${wrapperSizeClass}`}>
                <span className={`rounded-full bg-amber-500 animate-ping ${dotSizeClass}`} />
                <span>{t('projects.server_starting')}</span>
            </span>
        );
    }

    if (serverInfo?.running) {
        return (
            <span className={`inline-flex items-center font-medium text-emerald-600 dark:text-emerald-400 ${wrapperSizeClass}`}>
                <span className={`rounded-full bg-emerald-500 animate-pulse ${dotSizeClass}`} />
                <span>{t('projects.server_running')}</span>
                <span className="text-slate-400 font-mono text-xs leading-tight">
                    {isCompact ? `(${serverInfo.pid})` : `(PID: ${serverInfo.pid})`}
                </span>
            </span>
        );
    }

    return (
        <span className={`inline-flex items-center font-medium text-slate-400 dark:text-slate-500 ${wrapperSizeClass}`}>
            <span className={`rounded-full bg-slate-400 dark:bg-slate-600 ${dotSizeClass}`} />
            <span>{t('projects.server_stopped')}</span>
        </span>
    );
}
