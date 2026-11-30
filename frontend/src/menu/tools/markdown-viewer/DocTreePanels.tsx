import { useTranslation } from 'react-i18next';
import Card from '../../../components/Card';
import EmptyState from '../../../components/EmptyState';
import Button from '../../../components/Button';
import FolderTreeView, { type TreeNode, type WorkspaceFolder } from './FolderTreeView';

const getPeekHandleThemeClass = (peeking: boolean, dark: boolean): string => {
    if (peeking) return 'border-primary bg-primary/10 text-primary ring-2 ring-primary/30';
    if (dark) return 'bg-slate-800 hover:bg-slate-750 border-slate-700 text-slate-300 hover:text-primary hover:border-primary/60 hover:shadow-primary/10';
    return 'bg-white hover:bg-slate-50 border-slate-300 text-slate-700 hover:text-primary hover:border-primary/60 hover:shadow-slate-300';
};

export interface DocEmptyWorkspaceProps {
    readonly recentFolders: string[];
    readonly onSelectFolder: () => void;
    readonly onOpenRecentFolder: (folderPath: string) => void;
    readonly onClearRecent: () => void;
}

export function DocEmptyWorkspace({
    recentFolders,
    onSelectFolder,
    onOpenRecentFolder,
    onClearRecent,
}: DocEmptyWorkspaceProps) {
    const { t } = useTranslation();

    return (
        <div className="flex-1 min-h-0 overflow-y-auto flex flex-col gap-6 custom-scrollbar pb-4 pr-1">
            <Card title={t('tools.docs_reader.title')} gridCols="grid-cols-1">
                <EmptyState
                    icon="menu_book"
                    title={t('tools.docs_reader.no_folder')}
                    description={t('tools.docs_reader.no_folder_desc')}
                    actionText={t('tools.docs_reader.btn_select')}
                    onAction={onSelectFolder}
                />
            </Card>

            {recentFolders.length > 0 && (
                <Card title={t('tools.docs_reader.recent_folders')} gridCols="grid-cols-1">
                    <div className="flex flex-col gap-3">
                        <div className="flex items-center justify-between">
                            <span className="text-xs text-slate-500 font-medium">
                                {t('tools.docs_reader.recent_folders')}
                            </span>
                            <button
                                type="button"
                                onClick={onClearRecent}
                                className="text-xs text-rose-500 hover:underline"
                            >
                                {t('tools.docs_reader.clear_recent')}
                            </button>
                        </div>
                        <div className="flex flex-col gap-1.5">
                            {recentFolders.map((path) => (
                                <div
                                    key={path}
                                    className="flex items-center justify-between p-2.5 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950/50 hover:border-primary/50 transition-colors"
                                >
                                    <div className="flex items-center gap-2 min-w-0">
                                        <span className="material-symbols-outlined text-[18px] text-slate-400 shrink-0">
                                            folder
                                        </span>
                                        <span className="text-xs font-mono text-slate-700 dark:text-slate-300 truncate">
                                            {path}
                                        </span>
                                    </div>
                                    <Button
                                        variant="secondary"
                                        size="sm"
                                        icon="arrow_forward"
                                        onClick={() => onOpenRecentFolder(path)}
                                    >
                                        {t('tools.docs_reader.open_folder')}
                                    </Button>
                                </div>
                            ))}
                        </div>
                    </div>
                </Card>
            )}
        </div>
    );
}

export interface DocDockedTreePaneProps {
    readonly treeData: TreeNode[];
    readonly workspaceFolders: WorkspaceFolder[];
    readonly activePath: string | null;
    readonly isRefreshingTree: boolean;
    readonly onAddFolder: () => void;
    readonly onRefreshTree: () => void;
    readonly onHideSidebar: () => void;
    readonly onSelectFile: (path: string) => void;
    readonly onRemoveFolder: (path: string) => void;
    readonly onRefreshFolder: (path: string) => void;
}

export function DocDockedTreePane({
    treeData,
    workspaceFolders,
    activePath,
    isRefreshingTree,
    onAddFolder,
    onRefreshTree,
    onHideSidebar,
    onSelectFile,
    onRemoveFolder,
    onRefreshFolder,
}: DocDockedTreePaneProps) {
    const { t } = useTranslation();

    return (
        <div className="w-full lg:col-span-3 h-full min-h-0 flex flex-col bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-3 shadow-xs">
            <div className="flex items-center justify-between mb-2 px-1 shrink-0 gap-1 min-w-0">
                <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate min-w-0 flex-1">
                    {workspaceFolders.length > 1 ? t('tools.docs_reader.workspace_title') : t('tools.docs_reader.tree_title')}
                </span>
                <div className="flex items-center gap-0.5 shrink-0">
                    <button
                        type="button"
                        onClick={onAddFolder}
                        title={t('tools.docs_reader.add_folder')}
                        aria-label={t('tools.docs_reader.add_folder')}
                        className="p-1 rounded-md text-slate-400 hover:text-primary hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors flex items-center justify-center cursor-pointer"
                    >
                        <span className="material-symbols-outlined text-[15px]">create_new_folder</span>
                    </button>
                    <button
                        type="button"
                        onClick={onRefreshTree}
                        disabled={isRefreshingTree}
                        title={t('tools.docs_reader.refresh_tree')}
                        aria-label={t('tools.docs_reader.refresh_tree')}
                        className="p-1 rounded-md text-slate-400 hover:text-primary hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors flex items-center justify-center disabled:opacity-50 cursor-pointer"
                    >
                        <span className={`material-symbols-outlined text-[15px] ${isRefreshingTree ? 'animate-spin' : ''}`}>
                            refresh
                        </span>
                    </button>
                    <button
                        type="button"
                        onClick={onHideSidebar}
                        title={t('tools.docs_reader.hide_sidebar')}
                        aria-label={t('tools.docs_reader.hide_sidebar')}
                        className="p-1 rounded-md text-slate-400 hover:text-primary hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors flex items-center justify-center cursor-pointer"
                    >
                        <span className="material-symbols-outlined text-[15px]">dock_to_left</span>
                    </button>
                </div>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto custom-scrollbar pr-1">
                <FolderTreeView
                    data={treeData}
                    workspaceFolders={workspaceFolders}
                    onSelectFile={onSelectFile}
                    activePath={activePath}
                    onRemoveFolder={onRemoveFolder}
                    onRefreshFolder={onRefreshFolder}
                />
            </div>
        </div>
    );
}

export interface DocPeekOverlayProps {
    readonly isPeeking: boolean;
    readonly isPeekMounted?: boolean;
    readonly isReaderDark: boolean;
    readonly sidebarRightEdge: number;
    readonly treeData: TreeNode[];
    readonly workspaceFolders: WorkspaceFolder[];
    readonly activePath: string | null;
    readonly onPinSidebar: (e?: React.MouseEvent) => void;
    readonly onPeekMouseEnter: () => void;
    readonly onPeekMouseLeave: () => void;
    readonly onClosePeek: () => void;
    readonly onSelectFile: (path: string) => void;
    readonly onRemoveFolder: (path: string) => void;
    readonly onRefreshFolder: (path: string) => void;
}

export function DocPeekOverlay({
    isPeeking,
    isPeekMounted = false,
    isReaderDark,
    sidebarRightEdge,
    treeData,
    workspaceFolders,
    activePath,
    onPinSidebar,
    onPeekMouseEnter,
    onPeekMouseLeave,
    onClosePeek,
    onSelectFile,
    onRemoveFolder,
    onRefreshFolder,
}: DocPeekOverlayProps) {
    const { t } = useTranslation();

    return (
        <>
            {/* Edge arrow handle (hover to peek, click to pin) */}
            <div
                style={{
                    position: 'fixed',
                    left: `${sidebarRightEdge}px`,
                    top: 'calc(var(--header-mobile-height, 0px) + (100vh - var(--header-mobile-height, 0px) - var(--system-logs-height, 196px)) / 2)',
                    transform: 'translateY(-50%)',
                    zIndex: 45,
                }}
                className="flex items-center"
                onMouseEnter={onPeekMouseEnter}
                onMouseLeave={onPeekMouseLeave}
            >
                <button
                    type="button"
                    onClick={onPinSidebar}
                    title={t('tools.docs_reader.peek_handle')}
                    aria-label={t('tools.docs_reader.peek_handle')}
                    className={`w-8 sm:w-9 h-20 sm:h-24 rounded-r-xl border-y border-r shadow-xl flex items-center justify-center cursor-pointer transition-all duration-200 group select-none active:scale-95 ${getPeekHandleThemeClass(isPeeking, isReaderDark)}`}
                >
                    <span className="material-symbols-outlined text-[20px] font-bold text-primary transition-transform duration-200 group-hover:scale-125 group-hover:translate-x-0.5 pointer-events-none">
                        chevron_right
                    </span>
                </button>
            </div>

            {(isPeeking || isPeekMounted) && (
                <>
                    <button
                        type="button"
                        aria-label={t('tools.docs_reader.close_peek_drawer', 'Close peek drawer')}
                        className={`fixed inset-0 bg-black/25 backdrop-blur-[1px] z-40 transition-opacity duration-300 cursor-default border-0 p-0 ${
                            isPeeking ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
                        }`}
                        onClick={onClosePeek}
                        onKeyDown={(e) => {
                            if (e.key === 'Escape') onClosePeek();
                        }}
                    />
                    <div
                        style={{
                            position: 'fixed',
                            left: `${sidebarRightEdge + 38}px`,
                            top: 'calc(var(--header-mobile-height, 0px) + 24px)',
                            bottom: 'calc(var(--system-logs-height, 196px) + 16px)',
                            width: '20rem',
                            zIndex: 50,
                        }}
                        className={`fixed bg-white/95 dark:bg-slate-900/95 backdrop-blur-md shadow-2xl border border-slate-200/80 dark:border-slate-800/80 rounded-xl flex flex-col p-3 transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                            isPeeking
                                ? 'opacity-100 translate-x-0 scale-100 pointer-events-auto'
                                : 'opacity-0 -translate-x-4 scale-[0.98] pointer-events-none'
                        }`}
                        onMouseEnter={onPeekMouseEnter}
                        onMouseLeave={onPeekMouseLeave}
                    >
                        <div className="flex items-center justify-between mb-2 px-1 shrink-0 gap-1 min-w-0 border-b border-slate-100 dark:border-slate-800 pb-2">
                            <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider truncate min-w-0 flex-1">
                                {workspaceFolders.length > 1 ? t('tools.docs_reader.workspace_title') : t('tools.docs_reader.tree_title')}
                            </span>
                            <div className="flex items-center gap-0.5 shrink-0">
                                <button
                                    type="button"
                                    onClick={onPinSidebar}
                                    title={t('tools.docs_reader.pin_sidebar')}
                                    aria-label={t('tools.docs_reader.pin_sidebar')}
                                    className="p-1 rounded-md text-slate-400 hover:text-primary hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors flex items-center justify-center cursor-pointer"
                                >
                                    <span className="material-symbols-outlined text-[16px]">push_pin</span>
                                </button>
                                <button
                                    type="button"
                                    onClick={onClosePeek}
                                    title={t('common.close')}
                                    aria-label={t('common.close')}
                                    className="p-1 rounded-md text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors flex items-center justify-center cursor-pointer"
                                >
                                    <span className="material-symbols-outlined text-[16px]">close</span>
                                </button>
                            </div>
                        </div>
                        <div className="flex-1 min-h-0 overflow-y-auto custom-scrollbar pr-1">
                            <FolderTreeView
                                data={treeData}
                                workspaceFolders={workspaceFolders}
                                onSelectFile={(path) => {
                                    onSelectFile(path);
                                    onClosePeek();
                                }}
                                activePath={activePath}
                                onRemoveFolder={onRemoveFolder}
                                onRefreshFolder={onRefreshFolder}
                            />
                        </div>
                    </div>
                </>
            )}
        </>
    );
}
