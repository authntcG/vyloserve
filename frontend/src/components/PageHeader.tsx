import type { ReactNode } from 'react';

interface PageHeaderProps {
    readonly icon: string;
    readonly title: string;
    readonly subtitle?: ReactNode;
    readonly actions?: ReactNode;
}

export default function PageHeader({ icon, title, subtitle, actions }: PageHeaderProps) {
    return (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-6">
            <div className="flex flex-col gap-1 min-w-0">
                <div className="flex items-center gap-3">
                    <span
                        className="material-symbols-outlined text-primary text-[28px]"
                        style={{ fontVariationSettings: "'FILL' 0" }}
                    >
                        {icon}
                    </span>
                    <h2 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-100 truncate">
                        {title}
                    </h2>
                </div>
                {subtitle && (
                    <div className="flex items-center gap-1.5 text-sm text-slate-500 dark:text-slate-400">
                        {subtitle}
                    </div>
                )}
            </div>
            {actions && (
                <div className="flex items-center gap-2 shrink-0">
                    {actions}
                </div>
            )}
        </div>
    );
}