import { useTranslation } from 'react-i18next';
import { useDashboard } from '../../../context/DashboardContext';
import Skeleton from '../../../components/skeleton/Skeleton';

interface ChartSeries {
    readonly id: string;
    readonly data: number[];
    readonly color: string;
}

interface RealtimeLineChartProps {
    readonly series: ChartSeries[];
    readonly maxValue?: number;
}

const CHART_MAX_POINTS = 20;
const CHART_WIDTH = 100;
const CHART_HEIGHT = 28;

function buildSmoothPaths(data: number[], maxValue: number): { linePath: string; fillPath: string; lastPoint: { x: number; y: number } } | null {
    if (data.length === 0) return null;
    const safeMax = maxValue > 0 ? maxValue : 1;
    const denominator = Math.max(1, Math.min(CHART_MAX_POINTS, data.length) - 1);
    const xStep = CHART_WIDTH / denominator;

    const points = data.slice(-CHART_MAX_POINTS).map((val, idx) => {
        const clamped = Math.min(safeMax, Math.max(0, Number.isFinite(val) ? val : 0));
        return {
            x: data.length === 1 ? CHART_WIDTH : idx * xStep,
            y: CHART_HEIGHT - (clamped / safeMax) * CHART_HEIGHT,
        };
    });

    let linePath = `M ${points[0].x},${points[0].y}`;
    for (let i = 0; i < points.length - 1; i++) {
        const p1 = points[i];
        const p2 = points[i + 1];
        const midX = (p1.x + p2.x) / 2;
        linePath += ` C ${midX},${p1.y} ${midX},${p2.y} ${p2.x},${p2.y}`;
    }

    const firstX = points[0].x;
    const lastPoint = points[points.length - 1];
    const fillPath = `${linePath} L ${lastPoint.x},${CHART_HEIGHT} L ${firstX},${CHART_HEIGHT} Z`;
    return { linePath, fillPath, lastPoint };
}

function RealtimeLineChart({ series, maxValue = 100 }: RealtimeLineChartProps) {
    const renderedSeries = series
        .map((item) => ({
            ...item,
            paths: buildSmoothPaths(item.data, maxValue),
        }))
        .filter((item): item is ChartSeries & { paths: NonNullable<ReturnType<typeof buildSmoothPaths>> } => item.paths !== null);

    return (
        <div className="w-full flex-1 min-h-[28px] relative rounded overflow-hidden text-slate-400 dark:text-slate-500">
            <svg viewBox={`0 -2 ${CHART_WIDTH} ${CHART_HEIGHT + 5}`} className="w-full h-full overflow-visible" preserveAspectRatio="none">
                <defs>
                    {renderedSeries.map((item) => (
                        <linearGradient
                            key={item.id}
                            id={`grad-flat-${item.id}`}
                            gradientUnits="userSpaceOnUse"
                            x1="0"
                            y1="0"
                            x2="0"
                            y2={CHART_HEIGHT}
                        >
                            <stop offset="0%" stopColor={item.color} stopOpacity="0.22" />
                            <stop offset="100%" stopColor={item.color} stopOpacity="0.0" />
                        </linearGradient>
                    ))}
                </defs>

                <line
                    x1="0"
                    y1={CHART_HEIGHT * 0.5}
                    x2={CHART_WIDTH}
                    y2={CHART_HEIGHT * 0.5}
                    stroke="currentColor"
                    strokeOpacity="0.12"
                    strokeWidth="0.6"
                    strokeDasharray="2 3"
                    vectorEffect="non-scaling-stroke"
                />
                <line
                    x1="0"
                    y1={CHART_HEIGHT}
                    x2={CHART_WIDTH}
                    y2={CHART_HEIGHT}
                    stroke="currentColor"
                    strokeOpacity="0.16"
                    strokeWidth="0.6"
                    vectorEffect="non-scaling-stroke"
                />

                {renderedSeries.map((item) => (
                    <g key={item.id}>
                        <path d={item.paths.fillPath} fill={`url(#grad-flat-${item.id})`} stroke="none" />
                        <path
                            d={item.paths.linePath}
                            stroke={item.color}
                            strokeWidth="1.5"
                            fill="none"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            vectorEffect="non-scaling-stroke"
                        />
                        <circle
                            cx={item.paths.lastPoint.x}
                            cy={item.paths.lastPoint.y}
                            r="1.8"
                            fill={item.color}
                        />
                    </g>
                ))}
            </svg>
        </div>
    );
}

export default function SystemResourcesCard() {
    const { t } = useTranslation();
    const { isGlobalLoading, status, cpuHistory, ramHistory, diskReadHistory, diskWriteHistory } = useDashboard();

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

    const effectiveCpuHistory = cpuHistory.length > 0 ? cpuHistory : [status.cpu_load ?? 0];
    const effectiveRamHistory = ramHistory.length > 0 ? ramHistory : [status.ram_usage ?? 0];
    const effectiveDiskReadHistory = diskReadHistory.length > 0 ? diskReadHistory : [diskReadMbps];
    const effectiveDiskWriteHistory = diskWriteHistory.length > 0 ? diskWriteHistory : [diskWriteMbps];
    const diskMaxScale = Math.max(1, ...effectiveDiskReadHistory, ...effectiveDiskWriteHistory) * 1.2;

    return (
        <div className="glass-panel rounded-lg p-5 flex flex-col gap-3 h-full shrink-0">
            <div className="flex flex-col gap-1">
                <h3 className="text-lg font-semibold text-slate-900 dark:text-white flex items-center gap-2">
                    <span aria-hidden="true" className="material-symbols-outlined text-primary">memory</span>
                    {t('dashboard.system_resources')}
                </h3>
                <span className="text-xs text-slate-500">{t('dashboard.system_resources_desc')}</span>
            </div>

            {isGlobalLoading ? (
                <div role="status" aria-busy="true" aria-live="polite" className="flex flex-col gap-2.5 flex-1">
                    <span className="sr-only">{t('common.loading')}</span>
                    {[1, 2, 3].map((item) => (
                        <div key={item} className="glass-card rounded-lg p-3 flex flex-col gap-1.5 flex-1 justify-between">
                            <div className="flex justify-between items-center">
                                <Skeleton className="h-3 w-24 rounded" />
                                <Skeleton className="h-3 w-12 rounded" />
                            </div>
                            <Skeleton className="w-full flex-1 min-h-[28px] rounded" />
                        </div>
                    ))}
                </div>
            ) : (
                <div className="flex flex-col gap-2.5 flex-1 vylo-fade-in">
                    <div className="glass-card rounded-lg p-3 flex flex-col gap-1.5 flex-1 justify-between">
                        <div className="flex flex-wrap justify-between items-center gap-x-2 gap-y-0.5 text-xs font-medium">
                            <span className="text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                                <span aria-hidden="true" className="material-symbols-outlined text-[15px] text-primary">speed</span>
                                {t('dashboard.cpu_load')}
                            </span>
                            <span className="text-slate-900 dark:text-white font-mono text-sm font-semibold">{status.cpu_load ?? 0}%</span>
                        </div>
                        <RealtimeLineChart
                            series={[{ id: 'cpu', data: effectiveCpuHistory, color: 'var(--theme-primary, #6366f1)' }]}
                            maxValue={100}
                        />
                    </div>

                    <div className="glass-card rounded-lg p-3 flex flex-col gap-1.5 flex-1 justify-between">
                        <div className="flex flex-wrap justify-between items-center gap-x-2 gap-y-0.5 text-xs font-medium">
                            <span className="text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                                <span aria-hidden="true" className="material-symbols-outlined text-[15px] text-amber-500">memory_alt</span>
                                {t('dashboard.memory_usage')}
                            </span>
                            <div className="flex items-baseline gap-2 font-mono">
                                {ramUsedGb !== null && ramTotalGb !== null && (
                                    <span className="text-[11px] text-slate-500 dark:text-slate-400">
                                        {ramUsedGb.toFixed(1)} / {ramTotalGb.toFixed(1)} GB
                                    </span>
                                )}
                                <span className="text-slate-900 dark:text-white text-sm font-semibold">{status.ram_usage ?? 0}%</span>
                            </div>
                        </div>
                        <RealtimeLineChart
                            series={[{ id: 'ram', data: effectiveRamHistory, color: 'var(--theme-amber-500, #f59e0b)' }]}
                            maxValue={100}
                        />
                    </div>

                    <div className="glass-card rounded-lg p-3 flex flex-col gap-1.5 flex-1 justify-between">
                        <div className="flex flex-wrap justify-between items-center gap-x-2 gap-y-1 text-xs font-medium">
                            <span className="text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                                <span aria-hidden="true" className="material-symbols-outlined text-[15px] text-emerald-500">hard_drive</span>
                                {t('dashboard.disk_io')}
                            </span>
                            <div className="flex flex-wrap items-center gap-2.5 font-mono text-[11px]">
                                <span className="inline-flex items-center gap-1 text-slate-700 dark:text-slate-200">
                                    <span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                                    <span className="text-slate-500 dark:text-slate-400">{t('dashboard.disk_read')}:</span>
                                    <span>{diskReadMbps.toFixed(2)} MB/s</span>
                                </span>
                                <span className="inline-flex items-center gap-1 text-slate-700 dark:text-slate-200">
                                    <span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                                    <span className="text-slate-500 dark:text-slate-400">{t('dashboard.disk_write')}:</span>
                                    <span>{diskWriteMbps.toFixed(2)} MB/s</span>
                                </span>
                            </div>
                        </div>
                        <RealtimeLineChart
                            series={[
                                { id: 'disk-read', data: effectiveDiskReadHistory, color: 'var(--theme-emerald-500, #10b981)' },
                                { id: 'disk-write', data: effectiveDiskWriteHistory, color: 'var(--theme-amber-500, #f59e0b)' },
                            ]}
                            maxValue={diskMaxScale}
                        />
                    </div>
                </div>
            )}
        </div>
    );
}
