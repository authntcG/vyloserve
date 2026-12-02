import { useTranslation } from 'react-i18next';
import { useDashboard } from '../../../context/DashboardContext';
import Skeleton from '../../../components/skeleton/Skeleton';

function renderSparkline(data: number[], id: string) {
    const maxPoints = 20;
    const width = 100;
    const height = 35;
    const xStep = width / (maxPoints - 1);

    const points = data.map((val, idx) => ({
        x: idx * xStep,
        y: height - (val / 100) * height
    }));

    if (points.length === 0) return null;

    let linePath = `M ${points[0].x},${points[0].y}`;
    for (let i = 0; i < points.length - 1; i++) {
        const p1 = points[i];
        const p2 = points[i + 1];
        const midX = (p1.x + p2.x) / 2;
        linePath += ` C ${midX},${p1.y} ${midX},${p2.y} ${p2.x},${p2.y}`;
    }

    const fillPath = `${linePath} L ${width},${height} L 0,${height} Z`;

    return (
        <div className="w-full h-10 mt-1.5 relative rounded overflow-hidden">
            <svg viewBox={`0 -2 ${width} ${height + 4}`} className="w-full h-full overflow-visible" preserveAspectRatio="none">
                <defs>
                    {/* amber/emerald pakai var(--theme-*) supaya ikut tema aktif; red TETAP hex statis
                        (sengaja, lihat docs/ui_consistency_guide.md §1) -- lihat docs/known_bugs.md #42. */}
                    <linearGradient id={`grad-fill-${id}`} x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor="#ef4444" stopOpacity="0.4" />
                        <stop offset="50%" stopColor="var(--theme-amber-500, #f59e0b)" stopOpacity="0.2" />
                        <stop offset="100%" stopColor="var(--theme-emerald-500, #10b981)" stopOpacity="0.0" />
                    </linearGradient>
                    <linearGradient id={`grad-stroke-${id}`} x1="0" x2="0" y1="0" y2="1">
                        <stop offset="0%" stopColor="#ef4444" />
                        <stop offset="50%" stopColor="var(--theme-amber-500, #f59e0b)" />
                        <stop offset="100%" stopColor="var(--theme-emerald-500, #10b981)" />
                    </linearGradient>
                </defs>
                <path d={fillPath} fill={`url(#grad-fill-${id})`} stroke="none" />
                <path d={linePath} stroke={`url(#grad-stroke-${id})`} strokeWidth="1.5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
        </div>
    );
}

export default function SystemResourcesCard() {
    const { t } = useTranslation();
    const { isGlobalLoading, status, cpuHistory, ramHistory } = useDashboard();

    const ramUsedGb =
        typeof status.ram_used_gb === 'number' && Number.isFinite(status.ram_used_gb)
            ? status.ram_used_gb
            : null;
    const ramTotalGb =
        typeof status.ram_total_gb === 'number' && Number.isFinite(status.ram_total_gb)
            ? status.ram_total_gb
            : null;
    const diskReadMbps =
        typeof status.disk_read_mbps === 'number' && Number.isFinite(status.disk_read_mbps)
            ? Math.max(0, status.disk_read_mbps)
            : 0;
    const diskWriteMbps =
        typeof status.disk_write_mbps === 'number' && Number.isFinite(status.disk_write_mbps)
            ? Math.max(0, status.disk_write_mbps)
            : 0;

    return (
        <div className="glass-panel rounded-lg p-6 flex flex-col gap-4 h-full shrink-0">
            <div className="flex flex-col gap-1">
                <h3 className="text-lg font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                    <span aria-hidden="true" className="material-symbols-outlined text-primary">memory</span>
                    {t('dashboard.system_resources')}
                </h3>
                <span className="text-xs text-slate-500">{t('dashboard.system_resources_desc')}</span>
            </div>

            {isGlobalLoading ? (
                <div role="status" aria-busy="true" aria-live="polite" className="flex flex-col gap-3.5 mt-1">
                    <span className="sr-only">{t('common.loading')}</span>
                    {[1, 2].map((item) => (
                        <div key={item} className="flex flex-col gap-1.5">
                            <div className="flex justify-between items-center">
                                <Skeleton className="h-3 w-24 rounded" />
                                <Skeleton className="h-3 w-8 rounded" />
                            </div>
                            <Skeleton className="w-full h-10 rounded-lg mt-0.5" />
                        </div>
                    ))}
                    <div className="flex flex-col gap-2">
                        <div className="flex justify-between items-center">
                            <Skeleton className="h-3 w-24 rounded" />
                            <Skeleton className="h-3 w-28 rounded" />
                        </div>
                    </div>
                </div>
            ) : (
                <div className="flex flex-col gap-3.5 mt-1 vylo-fade-in">
                    <div className="flex flex-col gap-1">
                        <div className="flex justify-between items-center text-sm font-medium">
                            <span className="text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                                <span aria-hidden="true" className="material-symbols-outlined text-[16px] text-slate-400">speed</span> {t('dashboard.cpu_load')}
                            </span>
                            <span className="text-slate-900 dark:text-white font-mono">{status.cpu_load}%</span>
                        </div>
                        {renderSparkline(cpuHistory, 'cpu')}
                    </div>

                    <div className="flex flex-col gap-1">
                        <div className="flex flex-wrap justify-between items-center gap-x-2 gap-y-0.5 text-sm font-medium">
                            <span className="text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                                <span aria-hidden="true" className="material-symbols-outlined text-[16px] text-slate-400">memory_alt</span> {t('dashboard.memory_usage')}
                            </span>
                            <div className="flex items-baseline gap-2 font-mono">
                                {ramUsedGb !== null && ramTotalGb !== null && (
                                    <span className="text-xs text-slate-500 dark:text-slate-400">
                                        {ramUsedGb.toFixed(1)} / {ramTotalGb.toFixed(1)} GB
                                    </span>
                                )}
                                <span className="text-slate-900 dark:text-white">{status.ram_usage ?? 0}%</span>
                            </div>
                        </div>
                        {renderSparkline(ramHistory, 'ram')}
                    </div>

                    <div className="flex flex-col gap-2 pt-2 border-t border-slate-200/70 dark:border-white/[0.06]">
                        <div className="flex flex-wrap justify-between items-center gap-x-2 gap-y-1 text-sm font-medium">
                            <span className="text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                                <span aria-hidden="true" className="material-symbols-outlined text-[16px] text-slate-400">hard_drive</span> {t('dashboard.disk_io')}
                            </span>
                            <div className="flex flex-wrap items-center gap-3 font-mono text-xs">
                                <span className="inline-flex items-center gap-1 text-slate-700 dark:text-slate-200">
                                    <span aria-hidden="true" className="material-symbols-outlined text-[14px] text-emerald-500">arrow_downward</span>
                                    <span className="text-slate-500 dark:text-slate-400">{t('dashboard.disk_read')}:</span>
                                    <span>{diskReadMbps.toFixed(2)} MB/s</span>
                                </span>
                                <span className="inline-flex items-center gap-1 text-slate-700 dark:text-slate-200">
                                    <span aria-hidden="true" className="material-symbols-outlined text-[14px] text-amber-500">arrow_upward</span>
                                    <span className="text-slate-500 dark:text-slate-400">{t('dashboard.disk_write')}:</span>
                                    <span>{diskWriteMbps.toFixed(2)} MB/s</span>
                                </span>
                            </div>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
}
