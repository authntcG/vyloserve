import { useTranslation } from 'react-i18next';
import type { HeadingItem } from './markdownOutline';

export interface DocTocPanelProps {
    readonly isReaderDark: boolean;
    readonly totalHeadings: number;
    readonly filteredHeadings: HeadingItem[];
    readonly tocFilter: string;
    readonly onCloseToc: () => void;
    readonly onFilterChange: (val: string) => void;
    readonly onClearFilter: () => void;
    readonly onJumpToHeading: (id: string) => void;
}

export default function DocTocPanel({
    isReaderDark,
    totalHeadings,
    filteredHeadings,
    tocFilter,
    onCloseToc,
    onFilterChange,
    onClearFilter,
    onJumpToHeading,
}: DocTocPanelProps) {
    const { t } = useTranslation();

    return (
        <div className={`shrink-0 mx-4 mt-3 p-4 rounded-lg border transition-colors ${isReaderDark ? 'border-primary/30 bg-slate-900/90' : 'border-primary/20 bg-primary/5'}`}>
            <div className="flex items-center justify-between mb-3">
                <span className="text-xs font-semibold text-primary uppercase tracking-wider flex items-center gap-1.5">
                    <span className="material-symbols-outlined text-[15px]">toc</span>
                    {t('tools.docs_reader.table_of_contents')}
                    <span className="px-1.5 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-mono bg-primary/15 text-primary">
                        {filteredHeadings.length === totalHeadings ? totalHeadings : `${filteredHeadings.length}/${totalHeadings}`}
                    </span>
                </span>
                <button
                    type="button"
                    onClick={onCloseToc}
                    className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 p-0.5 rounded cursor-pointer"
                    aria-label={t('tools.docs_reader.close_outline', 'Close outline')}
                >
                    <span className="material-symbols-outlined text-[14px]">close</span>
                </button>
            </div>

            {totalHeadings > 8 && (
                <div className="relative mb-2.5">
                    <span className="material-symbols-outlined absolute left-2.5 top-1/2 -translate-y-1/2 text-[14px] text-slate-400 pointer-events-none">
                        search
                    </span>
                    <input
                        type="text"
                        value={tocFilter}
                        onChange={(e) => onFilterChange(e.target.value)}
                        placeholder={t('tools.docs_reader.filter_outline')}
                        aria-label={t('tools.docs_reader.filter_outline')}
                        className={`w-full border rounded-lg pl-8 pr-7 py-1 text-xs outline-none focus:border-primary ${
                            isReaderDark ? 'bg-slate-900 border-slate-800 text-slate-200' : 'bg-white border-slate-200 text-slate-800'
                        }`}
                    />
                    {tocFilter && (
                        <button
                            type="button"
                            onClick={onClearFilter}
                            aria-label={t('tools.docs_reader.clear_filter', 'Clear filter')}
                            className="absolute right-1.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 flex items-center justify-center p-0.5"
                        >
                            <span className="material-symbols-outlined text-[13px]">close</span>
                        </button>
                    )}
                </div>
            )}

            {filteredHeadings.length === 0 ? (
                <div className="py-4 text-center text-xs text-slate-400 italic">
                    {t('tools.docs_reader.no_headings_matching')}
                </div>
            ) : (
                <div className="flex flex-col gap-1 max-h-72 sm:max-h-84 overflow-y-auto pr-1">
                    {filteredHeadings.map((h, i) => (
                        <button
                            key={`${h.id}-${i}`}
                            type="button"
                            onClick={() => onJumpToHeading(h.id)}
                            className={`w-full shrink-0 flex items-center justify-between text-left text-xs rounded-md py-1.5 px-2 transition-colors cursor-pointer group ${
                                isReaderDark
                                    ? 'text-slate-300 hover:text-primary hover:bg-slate-800/60'
                                    : 'text-slate-700 hover:text-primary hover:bg-primary/10'
                            }`}
                            style={{ paddingLeft: `${(h.level - 1) * 14 + 8}px` }}
                        >
                            <span className="truncate">{h.text}</span>
                            <span className={`text-xs leading-tight whitespace-nowrap font-mono px-1.5 py-0.5 rounded group-hover:text-primary shrink-0 ml-2 ${
                                isReaderDark ? 'bg-slate-800 text-slate-400' : 'bg-slate-200/50 text-slate-400'
                            }`}>
                                H{h.level}
                            </span>
                        </button>
                    ))}
                </div>
            )}
        </div>
    );
}
