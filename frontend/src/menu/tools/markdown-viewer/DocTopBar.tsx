import { useTranslation } from 'react-i18next';

const getToggleBtnClass = (isActive: boolean, dark: boolean): string => {
    if (isActive) return 'bg-primary text-white border-primary';
    if (dark) return 'bg-slate-900 border-slate-800 text-slate-300 hover:text-white hover:bg-slate-800';
    return 'bg-white border-slate-300 text-slate-700 hover:text-slate-900 hover:bg-slate-100 shadow-2xs';
};

export interface DocTopBarProps {
    readonly isReaderDark: boolean;
    readonly isSidebarCollapsed: boolean;
    readonly selectedFile: string;
    readonly wordCount: number;
    readonly readingTimeMin: number;
    readonly isCopiedDoc: boolean;
    readonly showToc: boolean;
    readonly headingsCount: number;
    readonly readerTheme: 'light' | 'dark';
    readonly isFullscreen: boolean;
    readonly isAiDrawerOpen: boolean;
    readonly isCurrentFolderAiEnabled: boolean;
    readonly onPinSidebar: () => void;
    readonly onPeekMouseEnter: () => void;
    readonly onPeekMouseLeave: () => void;
    readonly onCopyDoc: () => void;
    readonly onToggleToc: () => void;
    readonly onToggleTheme: () => void;
    readonly onToggleFullscreen: () => void;
    readonly onToggleAiDrawer: () => void;
}

interface DocMetaInfoProps {
    readonly isReaderDark: boolean;
    readonly isSidebarCollapsed: boolean;
    readonly selectedFile: string;
    readonly wordCount: number;
    readonly readingTimeMin: number;
    readonly onPinSidebar: () => void;
    readonly onPeekMouseEnter: () => void;
    readonly onPeekMouseLeave: () => void;
}

function DocMetaInfo({
    isReaderDark,
    isSidebarCollapsed,
    selectedFile,
    wordCount,
    readingTimeMin,
    onPinSidebar,
    onPeekMouseEnter,
    onPeekMouseLeave,
}: DocMetaInfoProps) {
    const { t } = useTranslation();
    const fileName = selectedFile.split(/[/\\]/).pop() || '';

    return (
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 min-w-0 w-full min-[1233px]:w-auto">
            {isSidebarCollapsed && (
                <button
                    type="button"
                    onClick={onPinSidebar}
                    onMouseEnter={onPeekMouseEnter}
                    onMouseLeave={onPeekMouseLeave}
                    title={t('tools.docs_reader.pin_sidebar')}
                    aria-label={t('tools.docs_reader.pin_sidebar')}
                    className={`p-1.5 rounded-lg border text-xs font-medium flex items-center justify-center transition-colors cursor-pointer mr-0.5 ${
                        isReaderDark
                            ? 'bg-slate-900 border-slate-800 text-slate-300 hover:text-white hover:bg-slate-800'
                            : 'bg-white border-slate-300 text-slate-700 hover:text-slate-900 hover:bg-slate-100 shadow-2xs'
                    }`}
                >
                    <span className="material-symbols-outlined text-[16px] text-primary">
                        dock_to_left
                    </span>
                </button>
            )}
            <span className="material-symbols-outlined text-[16px] text-primary">description</span>
            <span className={`font-medium truncate max-w-[200px] md:max-w-[320px] ${isReaderDark ? 'text-slate-200' : 'text-slate-700'}`}>
                {fileName}
            </span>
            <span className={`px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-mono border ${isReaderDark ? 'bg-slate-900 text-slate-300 border-slate-800' : 'bg-slate-200/60 text-slate-600 border-slate-200'}`}>
                {t('tools.docs_reader.words_count', { count: wordCount })} · {t('tools.docs_reader.reading_time', { min: readingTimeMin })}
            </span>
        </div>
    );
}

interface DocActionBarProps {
    readonly isReaderDark: boolean;
    readonly isCopiedDoc: boolean;
    readonly showToc: boolean;
    readonly headingsCount: number;
    readonly readerTheme: 'light' | 'dark';
    readonly isFullscreen: boolean;
    readonly isAiDrawerOpen: boolean;
    readonly isCurrentFolderAiEnabled: boolean;
    readonly onCopyDoc: () => void;
    readonly onToggleToc: () => void;
    readonly onToggleTheme: () => void;
    readonly onToggleFullscreen: () => void;
    readonly onToggleAiDrawer: () => void;
}

function DocActionBar({
    isReaderDark,
    isCopiedDoc,
    showToc,
    headingsCount,
    readerTheme,
    isFullscreen,
    isAiDrawerOpen,
    isCurrentFolderAiEnabled,
    onCopyDoc,
    onToggleToc,
    onToggleTheme,
    onToggleFullscreen,
    onToggleAiDrawer,
}: DocActionBarProps) {
    const { t } = useTranslation();

    return (
        <div className="flex items-center gap-1.5 flex-wrap w-full min-[1233px]:w-auto min-[1233px]:shrink-0">
            <button
                type="button"
                onClick={onCopyDoc}
                title={t('tools.docs_reader.copy_markdown')}
                aria-label={t('tools.docs_reader.copy_markdown')}
                className={`h-8 px-2.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 whitespace-nowrap transition-colors cursor-pointer ${
                    isReaderDark
                        ? 'bg-slate-900 border-slate-800 text-slate-300 hover:text-white hover:bg-slate-800'
                        : 'bg-white border-slate-300 text-slate-700 hover:text-slate-900 hover:bg-slate-100 shadow-2xs'
                }`}
            >
                <span className="material-symbols-outlined text-[16px]">
                    {isCopiedDoc ? 'check' : 'content_copy'}
                </span>
                <span className="hidden sm:inline">
                    {isCopiedDoc ? t('tools.docs_reader.copied') : t('tools.docs_reader.copy_markdown')}
                </span>
            </button>
            {headingsCount > 0 && (
                <button
                    type="button"
                    onClick={onToggleToc}
                    title={t('tools.docs_reader.table_of_contents')}
                    aria-label={`${t('tools.docs_reader.table_of_contents')} (${headingsCount})`}
                    className={`h-8 px-2.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 whitespace-nowrap transition-colors cursor-pointer ${getToggleBtnClass(showToc, isReaderDark)}`}
                >
                    <span className="material-symbols-outlined text-[16px]">format_list_bulleted</span>
                    <span>
                        {t('tools.docs_reader.table_of_contents')} ({headingsCount})
                    </span>
                </button>
            )}
            <button
                type="button"
                onClick={onToggleTheme}
                className={`h-8 w-8 rounded-lg border transition-colors flex items-center justify-center shrink-0 cursor-pointer ${
                    isReaderDark
                        ? 'bg-slate-900 border-slate-800 text-slate-400 hover:text-primary'
                        : 'bg-white border-slate-300 text-slate-600 hover:text-primary shadow-2xs'
                }`}
                title={readerTheme === 'light' ? t('tools.docs_reader.switch_dark') : t('tools.docs_reader.switch_light')}
                aria-label={readerTheme === 'light' ? t('tools.docs_reader.switch_dark') : t('tools.docs_reader.switch_light')}
            >
                <span className="material-symbols-outlined text-[16px]">
                    {readerTheme === 'light' ? 'dark_mode' : 'light_mode'}
                </span>
            </button>
            <button
                type="button"
                onClick={onToggleFullscreen}
                className={`h-8 w-8 rounded-lg border transition-colors flex items-center justify-center shrink-0 cursor-pointer ${
                    isReaderDark
                        ? 'bg-slate-900 border-slate-800 text-slate-400 hover:text-primary'
                        : 'bg-white border-slate-300 text-slate-600 hover:text-primary shadow-2xs'
                }`}
                title={isFullscreen ? t('tools.docs_reader.exit_fullscreen') : t('tools.docs_reader.fullscreen')}
                aria-label={isFullscreen ? t('tools.docs_reader.exit_fullscreen') : t('tools.docs_reader.fullscreen')}
            >
                <span className="material-symbols-outlined text-[16px]">
                    {isFullscreen ? 'fullscreen_exit' : 'fullscreen'}
                </span>
            </button>

            <button
                type="button"
                onClick={onToggleAiDrawer}
                title={isCurrentFolderAiEnabled ? t('tools.docs_reader.ai_copilot') : t('tools.docs_reader.privacy_status_off')}
                aria-label={isCurrentFolderAiEnabled ? t('tools.docs_reader.ai_copilot') : t('tools.docs_reader.privacy_status_off')}
                className={`h-8 px-2.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 whitespace-nowrap transition-colors cursor-pointer ${getToggleBtnClass(isAiDrawerOpen, isReaderDark)}`}
            >
                <span className="material-symbols-outlined text-[16px]">
                    {isCurrentFolderAiEnabled ? 'psychology' : 'lock'}
                </span>
                <span className="hidden sm:inline">
                    {isCurrentFolderAiEnabled ? t('tools.docs_reader.ai_copilot') : t('tools.docs_reader.privacy_status_off')}
                </span>
            </button>
        </div>
    );
}

export default function DocTopBar({
    isReaderDark,
    isSidebarCollapsed,
    selectedFile,
    wordCount,
    readingTimeMin,
    isCopiedDoc,
    showToc,
    headingsCount,
    readerTheme,
    isFullscreen,
    isAiDrawerOpen,
    isCurrentFolderAiEnabled,
    onPinSidebar,
    onPeekMouseEnter,
    onPeekMouseLeave,
    onCopyDoc,
    onToggleToc,
    onToggleTheme,
    onToggleFullscreen,
    onToggleAiDrawer,
}: DocTopBarProps) {
    return (
        <div className={`flex flex-col min-[1233px]:flex-row min-[1233px]:items-center justify-between gap-2.5 min-[1233px]:gap-3 p-4 border-b shrink-0 ${isReaderDark ? 'border-slate-800' : 'border-slate-200'}`}>
            <DocMetaInfo
                isReaderDark={isReaderDark}
                isSidebarCollapsed={isSidebarCollapsed}
                selectedFile={selectedFile}
                wordCount={wordCount}
                readingTimeMin={readingTimeMin}
                onPinSidebar={onPinSidebar}
                onPeekMouseEnter={onPeekMouseEnter}
                onPeekMouseLeave={onPeekMouseLeave}
            />
            <DocActionBar
                isReaderDark={isReaderDark}
                isCopiedDoc={isCopiedDoc}
                showToc={showToc}
                headingsCount={headingsCount}
                readerTheme={readerTheme}
                isFullscreen={isFullscreen}
                isAiDrawerOpen={isAiDrawerOpen}
                isCurrentFolderAiEnabled={isCurrentFolderAiEnabled}
                onCopyDoc={onCopyDoc}
                onToggleToc={onToggleToc}
                onToggleTheme={onToggleTheme}
                onToggleFullscreen={onToggleFullscreen}
                onToggleAiDrawer={onToggleAiDrawer}
            />
        </div>
    );
}
