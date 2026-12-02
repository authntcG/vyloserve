import { useTranslation } from 'react-i18next';
import StatusBadge from '../../../components/StatusBadge';
import SkeletonCard from '../../../components/skeleton/SkeletonCard';
import { useDashboard } from '../../../context/DashboardContext';
import {
    ICON_ACCENT_BY_VARIANT,
    resolveCardConfigs,
    type TranslateFn,
} from '../utils/summaryStrip';

export interface EnvironmentSummaryStripProps {
    readonly className?: string;
}

export default function EnvironmentSummaryStrip({
    className = '',
}: Readonly<EnvironmentSummaryStripProps>) {
    const { t } = useTranslation();
    const {
        status,
        summary,
        isGlobalLoading,
        isLoadingSummary,
        apacheVersions,
        phpInstances,
        dbInstances,
        projects,
    } = useDashboard();

    if (isGlobalLoading || isLoadingSummary) {
        return (
            <SkeletonCard
                count={4}
                gridCols="grid-cols-1 sm:grid-cols-2 xl:grid-cols-4"
                hasActions={false}
                className={className}
            />
        );
    }

    const cards = resolveCardConfigs({
        status,
        summary,
        apacheVersions,
        phpInstances,
        dbInstances,
        projects,
        t: t as TranslateFn,
    });

    return (
        <div className={`grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 vylo-fade-in ${className}`}>
            {cards.map((card) => (
                <button
                    key={card.id}
                    type="button"
                    onClick={card.onClick}
                    aria-label={card.ariaLabel}
                    className="glass-panel rounded-lg p-4 text-left w-full flex flex-col justify-between gap-3 transition-[border-color,box-shadow,transform] hover:!border-primary/50 hover:shadow-md cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/50"
                >
                    <div className="flex items-center justify-between gap-2 w-full">
                        <div className="flex items-center gap-2.5 min-w-0">
                            <span
                                aria-hidden="true"
                                className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${ICON_ACCENT_BY_VARIANT[card.badgeVariant]}`}
                            >
                                <span className="material-symbols-outlined text-[18px]">{card.icon}</span>
                            </span>
                            <span className="text-sm font-semibold text-slate-900 dark:text-white truncate">
                                {card.title}
                            </span>
                        </div>
                        <StatusBadge status={card.badgeText} variant={card.badgeVariant} />
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400 truncate w-full">
                        {card.subtitle}
                    </p>
                </button>
            ))}
        </div>
    );
}
