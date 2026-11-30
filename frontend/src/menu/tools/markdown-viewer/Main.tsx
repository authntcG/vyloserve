import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { useToast } from '../../../context/ToastContext';
import { useOptionalAiAssistant } from '../../../context/AiContext';
import PageHeader from '../../../components/PageHeader';
import Button from '../../../components/Button';
import SkeletonDocument from '../../../components/skeleton/SkeletonDocument';
import MarkdownRenderer from './MarkdownRenderer';
import { type TreeNode, type WorkspaceFolder } from './FolderTreeView';
import PrivacyConsentModal from './PrivacyConsentModal';
import DocAiDrawer from './DocAiDrawer';
import DocTopBar from './DocTopBar';
import DocTocPanel from './DocTocPanel';
import { parseMarkdownHeadings } from './markdownOutline';
import { DocEmptyWorkspace, DocDockedTreePane, DocPeekOverlay } from './DocTreePanels';
import { copyToClipboard } from '../../../utils/clipboard';
import { useDocumentTheme } from '../../../hooks/useDocumentTheme';

const RECENT_FOLDERS_KEY = 'vylo_recent_docs_folders';
const CONSENTED_PATHS_KEY = 'vylo_docs_ai_consented_paths';
const SIDEBAR_COLLAPSED_KEY = 'vylo_docs_sidebar_collapsed';

const getActiveFolderRoot = (
    filePath: string | null,
    folders: WorkspaceFolder[],
    fallbackRoot: string | null
): string | null => {
    if (!filePath) return fallbackRoot;
    const normalizedFile = filePath.replaceAll('\\', '/');
    const match = folders.find((f) => normalizedFile.startsWith(f.rootPath.replaceAll('\\', '/')));
    if (match) return match.rootPath;
    return fallbackRoot;
};

const calculateSidebarEdge = (): number => {
    if (typeof window === 'undefined') return 260;
    if (window.innerWidth < 768) return 0;
    const nav = document.querySelector('nav');
    if (!nav) return 260;
    const right = nav.getBoundingClientRect().right;
    return right > 0 ? right : 260;
};

const getCenterPaneColSpan = (collapsed: boolean, aiOpen: boolean): string => {
    if (collapsed) {
        return aiOpen ? 'lg:col-span-8' : 'lg:col-span-12';
    }
    return aiOpen ? 'lg:col-span-5' : 'lg:col-span-9';
};

const findDefaultFile = (nodes: TreeNode[]): string | null => {
    for (const node of nodes) {
        if (node.type === 'file' && (node.name.toLowerCase() === 'index.md' || node.name.toLowerCase() === 'readme.md')) {
            return node.path;
        }
    }
    for (const node of nodes) {
        if (node.type === 'dir' && node.children) {
            const found = findDefaultFile(node.children);
            if (found) return found;
        }
    }
    return null;
};

export default function MarkdownViewer() {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const aiCtx = useOptionalAiAssistant();

    const [workspaceFolders, setWorkspaceFolders] = useState<WorkspaceFolder[]>([]);
    const [rootPath, setRootPath] = useState<string | null>(null);
    const [treeData, setTreeData] = useState<TreeNode[]>([]);

    const [selectedFile, setSelectedFile] = useState<string | null>(null);
    const [mdContent, setMdContent] = useState<string>('');
    const [isFileLoading, setIsFileLoading] = useState<boolean>(false);
    const [docRefreshKey, setDocRefreshKey] = useState<number>(0);
    const [isRefreshingTree, setIsRefreshingTree] = useState<boolean>(false);
    const [showToc, setShowToc] = useState<boolean>(false);
    const [tocFilter, setTocFilter] = useState<string>('');
    const [isCopiedDoc, setIsCopiedDoc] = useState<boolean>(false);
    const [isFullscreen, setIsFullscreen] = useState<boolean>(false);
    const isMountedRef = useRef(true);
    const fileRequestIdRef = useRef(0);
    const copiedDocTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape' && isFullscreen) {
                setIsFullscreen(false);
            }
        };
        if (isFullscreen) {
            window.addEventListener('keydown', handleKeyDown);
        }
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [isFullscreen]);

    const [consentedPaths, setConsentedPaths] = useState<string[]>(() => {
        try {
            const saved = localStorage.getItem(CONSENTED_PATHS_KEY);
            return saved ? JSON.parse(saved) : [];
        } catch {
            return [];
        }
    });
    const [isPrivacyModalOpen, setIsPrivacyModalOpen] = useState<boolean>(false);
    const [isAiDrawerOpen, setIsAiDrawerOpen] = useState<boolean>(false);
    const [providerInfo, setProviderInfo] = useState<any>(null);

    const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(() => {
        try {
            return localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === 'true';
        } catch {
            return false;
        }
    });

    useEffect(() => {
        try {
            localStorage.setItem(SIDEBAR_COLLAPSED_KEY, String(isSidebarCollapsed));
        } catch {
            // ignore
        }
    }, [isSidebarCollapsed]);

    const [isPeeking, setIsPeeking] = useState<boolean>(false);
    const [isPeekMounted, setIsPeekMounted] = useState<boolean>(false);
    const peekEnterTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const peekLeaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const peekUnmountTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    useEffect(() => {
        isMountedRef.current = true;
        return () => {
            isMountedRef.current = false;
            fileRequestIdRef.current += 1;
            if (peekEnterTimerRef.current) clearTimeout(peekEnterTimerRef.current);
            if (peekLeaveTimerRef.current) clearTimeout(peekLeaveTimerRef.current);
            if (peekUnmountTimerRef.current) clearTimeout(peekUnmountTimerRef.current);
            if (copiedDocTimerRef.current) clearTimeout(copiedDocTimerRef.current);
        };
    }, []);

    const [sidebarRightEdge, setSidebarRightEdge] = useState<number>(calculateSidebarEdge);

    useEffect(() => {
        if (typeof window === 'undefined') return;
        const updatePos = () => {
            setSidebarRightEdge(calculateSidebarEdge());
        };

        updatePos();
        window.addEventListener('resize', updatePos);

        const nav = document.querySelector('nav');
        let observer: ResizeObserver | null = null;
        if (nav && typeof ResizeObserver !== 'undefined') {
            observer = new ResizeObserver(updatePos);
            observer.observe(nav);
        }

        return () => {
            window.removeEventListener('resize', updatePos);
            if (observer) observer.disconnect();
        };
    }, []);

    const handlePeekMouseEnter = useCallback(() => {
        if (peekLeaveTimerRef.current) {
            clearTimeout(peekLeaveTimerRef.current);
            peekLeaveTimerRef.current = null;
        }
        if (peekUnmountTimerRef.current) {
            clearTimeout(peekUnmountTimerRef.current);
            peekUnmountTimerRef.current = null;
        }
        setIsPeekMounted(true);
        if (!isPeeking) {
            peekEnterTimerRef.current = setTimeout(() => {
                setIsPeeking(true);
            }, 100);
        }
    }, [isPeeking]);

    const handlePeekMouseLeave = useCallback(() => {
        if (peekEnterTimerRef.current) {
            clearTimeout(peekEnterTimerRef.current);
            peekEnterTimerRef.current = null;
        }
        peekLeaveTimerRef.current = setTimeout(() => {
            setIsPeeking(false);
            peekUnmountTimerRef.current = setTimeout(() => {
                setIsPeekMounted(false);
            }, 300);
        }, 250);
    }, []);

    const handlePinSidebar = useCallback((e?: React.MouseEvent) => {
        if (e) {
            e.preventDefault();
            e.stopPropagation();
        }
        if (peekEnterTimerRef.current) {
            clearTimeout(peekEnterTimerRef.current);
            peekEnterTimerRef.current = null;
        }
        if (peekLeaveTimerRef.current) {
            clearTimeout(peekLeaveTimerRef.current);
            peekLeaveTimerRef.current = null;
        }
        if (peekUnmountTimerRef.current) {
            clearTimeout(peekUnmountTimerRef.current);
            peekUnmountTimerRef.current = null;
        }
        setIsPeeking(false);
        setIsPeekMounted(false);
        setIsSidebarCollapsed(false);
    }, []);

    const activeFolderRoot = useMemo(
        () => getActiveFolderRoot(selectedFile, workspaceFolders, rootPath),
        [selectedFile, workspaceFolders, rootPath]
    );

    const isCurrentFolderAiEnabled = Boolean(activeFolderRoot && consentedPaths.includes(activeFolderRoot));

    useEffect(() => {
        if (isAiDrawerOpen && !isCurrentFolderAiEnabled) {
            setIsAiDrawerOpen(false);
        }
    }, [isCurrentFolderAiEnabled, isAiDrawerOpen]);

    useEffect(() => {
        let cancelled = false;
        const fetchProvider = async () => {
            try {
                const api = (window as any).pywebview?.api;
                if (api?.ai_get_doc_provider_info) {
                    const res = await api.ai_get_doc_provider_info();
                    if (!cancelled && res?.status === 'success') {
                        setProviderInfo(res.data);
                    }
                }
            } catch {
                // ignore
            }
        };
        fetchProvider();
        window.addEventListener('vylo_ai_settings_changed', fetchProvider);
        return () => {
            cancelled = true;
            window.removeEventListener('vylo_ai_settings_changed', fetchProvider);
        };
    }, []);

    const effectiveProviderInfo = useMemo(() => {
        if (!aiCtx) return providerInfo;
        return {
            ...(providerInfo || {}),
            provider: aiCtx.activeProvider,
            model: aiCtx.effectiveDocModel,
            is_local: aiCtx.activeProvider === 'ollama',
            is_configured: aiCtx.hasApiKey || aiCtx.activeProvider === 'ollama',
        };
    }, [aiCtx, providerInfo]);

    const [recentFolders, setRecentFolders] = useState<string[]>(() => {
        try {
            const saved = localStorage.getItem(RECENT_FOLDERS_KEY);
            return saved ? JSON.parse(saved) : [];
        } catch {
            return [];
        }
    });

    useEffect(() => {
        const syncRecentFromSettings = async () => {
            try {
                const api = (window as any).pywebview?.api;
                if (!api?.get_app_settings) return;
                const res = await api.get_app_settings();
                if (res?.status === 'success' && Array.isArray(res?.data?.md_viewer_recent_folders)) {
                    const backendFolders: string[] = res.data.md_viewer_recent_folders;
                    setRecentFolders((prev) => {
                        const merged = Array.from(new Set([...prev, ...backendFolders])).slice(0, 5);
                        try {
                            localStorage.setItem(RECENT_FOLDERS_KEY, JSON.stringify(merged));
                        } catch {
                            // ignore
                        }
                        return merged;
                    });
                }
            } catch {
                // ignore
            }
        };
        syncRecentFromSettings();
    }, []);

    const systemTheme = useDocumentTheme();
    const [readerTheme, setReaderTheme] = useState<'light' | 'dark'>(systemTheme);
    const isReaderDark = readerTheme === 'dark';

    useEffect(() => {
        setReaderTheme(systemTheme);
    }, [systemTheme]);

    const saveRecentFolder = useCallback((folderPath: string) => {
        try {
            const updated = [folderPath, ...recentFolders.filter((f) => f !== folderPath)].slice(0, 5);
            localStorage.setItem(RECENT_FOLDERS_KEY, JSON.stringify(updated));
            setRecentFolders(updated);

            const api = (window as any).pywebview?.api;
            if (api?.save_app_settings) {
                api.save_app_settings({ md_viewer_recent_folders: updated }).catch(() => {});
            }
        } catch {
            // ignore
        }
    }, [recentFolders]);

    const handleClearRecent = () => {
        try {
            localStorage.removeItem(RECENT_FOLDERS_KEY);
            setRecentFolders([]);

            const api = (window as any).pywebview?.api;
            if (api?.save_app_settings) {
                api.save_app_settings({ md_viewer_recent_folders: [] }).catch(() => {});
            }
        } catch {
            // ignore
        }
    };

    const handleFileClick = useCallback(async (filePath: string) => {
        if (filePath === selectedFile) return;

        const requestId = ++fileRequestIdRef.current;
        setIsFileLoading(true);
        setSelectedFile(filePath);
        setTocFilter('');
        setIsCopiedDoc(false);

        try {
            const api = (window as any).pywebview?.api;
            if (!api) return;
            const res = await api.md_read_file(filePath);
            if (!isMountedRef.current || fileRequestIdRef.current !== requestId) return;

            if (res?.status === 'success') {
                setMdContent(res.data);
            } else {
                setMdContent(`**${t('tools.docs_reader.file_load_error')}**\n\n${res?.message || ''}`);
            }
        } catch (err) {
            if (!isMountedRef.current || fileRequestIdRef.current !== requestId) return;
            console.error('Failed to read file', err);
            setMdContent(`**${t('tools.docs_reader.file_load_error')}**`);
        } finally {
            if (isMountedRef.current && fileRequestIdRef.current === requestId) {
                setIsFileLoading(false);
            }
        }
    }, [selectedFile, t]);

    const openSingleOrAddWorkspaceFolder = useCallback(
        async (folderPath: string, isAppend: boolean) => {
            const api = (window as any).pywebview?.api;
            if (!api) return;

            if (isAppend && workspaceFolders.some((f) => f.rootPath === folderPath)) {
                showToast(t('tools.docs_reader.folder_already_added'), 'info');
                return;
            }

            const treeRes = await api.md_get_tree(folderPath);
            if (treeRes?.status === 'success') {
                const newChildren: TreeNode[] = treeRes.data || [];
                const folderName = folderPath.split(/[/\\]/).pop() || folderPath;
                const newFolder: WorkspaceFolder = {
                    rootPath: folderPath,
                    name: folderName,
                    children: newChildren,
                };

                const updatedFolders = isAppend ? [...workspaceFolders, newFolder] : [newFolder];
                setWorkspaceFolders(updatedFolders);
                setRootPath(updatedFolders[0].rootPath);
                setTreeData(updatedFolders[0].children as TreeNode[]);
                saveRecentFolder(folderPath);

                if (api.md_register_roots) {
                    api.md_register_roots(updatedFolders.map((f) => f.rootPath));
                }

                if (!selectedFile || !isAppend) {
                    const defaultFile = findDefaultFile(newChildren);
                    if (defaultFile) {
                        handleFileClick(defaultFile);
                    } else if (!isAppend) {
                        setSelectedFile(null);
                        setMdContent('');
                    }
                }
            }
        },
        [workspaceFolders, selectedFile, showToast, t, saveRecentFolder, handleFileClick]
    );

    const handleSelectFolder = async () => {
        try {
            const api = (window as any).pywebview?.api;
            if (!api) return;
            const res = await api.md_select_directory();
            if (res?.status === 'success' && res.data) {
                await openSingleOrAddWorkspaceFolder(res.data, false);
            }
        } catch (err) {
            console.error('Failed to select folder', err);
        }
    };

    const handleAddFolder = async () => {
        try {
            const api = (window as any).pywebview?.api;
            if (!api) return;
            const res = await api.md_select_directory();
            if (res?.status === 'success' && res.data) {
                await openSingleOrAddWorkspaceFolder(res.data, true);
            }
        } catch (err) {
            console.error('Failed to add folder to workspace', err);
        }
    };

    const handleRemoveFolder = useCallback(
        (targetPath: string) => {
            const filtered = workspaceFolders.filter((f) => f.rootPath !== targetPath);
            setWorkspaceFolders(filtered);

            if (filtered.length === 0) {
                setRootPath(null);
                setTreeData([]);
                setSelectedFile(null);
                setMdContent('');
                return;
            }

            setRootPath(filtered[0].rootPath);
            setTreeData(filtered[0].children as TreeNode[]);
            const api = (window as any).pywebview?.api;
            if (api?.md_register_roots) {
                api.md_register_roots(filtered.map((f) => f.rootPath));
            }

            if (selectedFile?.startsWith(targetPath)) {
                setSelectedFile(null);
                setMdContent('');
            }
        },
        [workspaceFolders, selectedFile]
    );

    const refreshActiveDocument = useCallback(async (targetFile: string) => {
        const api = (window as any).pywebview?.api;
        if (!api?.md_read_file) return;

        try {
            const res = await api.md_read_file(targetFile);
            if (res?.status === 'success') {
                setMdContent(res.data);
                setDocRefreshKey((prev) => prev + 1);
                setIsCopiedDoc(false);
            } else {
                const errMsg = t(res?.message || 'tools.docs_reader.file_load_error', res?.args || {}) as string;
                showToast(errMsg, 'error');
            }
        } catch (err) {
            console.error('Failed to refresh file', err);
            showToast(t('tools.docs_reader.file_load_error'), 'error');
        }
    }, [showToast, t]);

    const handleRefreshFolder = useCallback(async (targetPath: string) => {
        try {
            const api = (window as any).pywebview?.api;
            if (!api) return;
            const treeRes = await api.md_get_tree(targetPath);
            if (treeRes?.status === 'success') {
                const refreshedChildren: TreeNode[] = treeRes.data || [];
                setWorkspaceFolders((prev) =>
                    prev.map((f) => (f.rootPath === targetPath ? { ...f, children: refreshedChildren } : f))
                );
                if (selectedFile && selectedFile.replaceAll('\\', '/').startsWith(targetPath.replaceAll('\\', '/'))) {
                    await refreshActiveDocument(selectedFile);
                }
            }
        } catch (err) {
            console.error('Failed to refresh folder', err);
        }
    }, [selectedFile, refreshActiveDocument]);

    const handleRefreshTree = async () => {
        if (!rootPath || isRefreshingTree) return;
        setIsRefreshingTree(true);
        try {
            const api = (window as any).pywebview?.api;
            if (!api) return;
            if (workspaceFolders.length > 0) {
                const updated: WorkspaceFolder[] = [];
                for (const folder of workspaceFolders) {
                    const treeRes = await api.md_get_tree(folder.rootPath);
                    updated.push({
                        ...folder,
                        children: treeRes?.status === 'success' ? treeRes.data : folder.children,
                    });
                }
                setWorkspaceFolders(updated);
                setTreeData(updated[0].children as TreeNode[]);
            } else {
                const treeRes = await api.md_get_tree(rootPath);
                if (treeRes?.status === 'success' && Array.isArray(treeRes.data)) {
                    setTreeData(treeRes.data);
                }
            }
            if (selectedFile) {
                await refreshActiveDocument(selectedFile);
            }
        } catch (err) {
            console.error('Failed to refresh folder tree', err);
        } finally {
            setIsRefreshingTree(false);
        }
    };

    const handleOpenRecentFolder = async (folderPath: string) => {
        await openSingleOrAddWorkspaceFolder(folderPath, false);
    };

    const handleCloseFolder = useCallback(() => {
        fileRequestIdRef.current += 1;
        setRootPath(null);
        setWorkspaceFolders([]);
        setTreeData([]);
        setSelectedFile(null);
        setMdContent('');
        setShowToc(false);
        setTocFilter('');
        setIsCopiedDoc(false);
        setIsAiDrawerOpen(false);
    }, []);

    const handleEnableAi = useCallback(() => {
        if (activeFolderRoot) {
            setConsentedPaths((prev) => {
                const updated = prev.includes(activeFolderRoot) ? prev : [...prev, activeFolderRoot];
                try {
                    localStorage.setItem(CONSENTED_PATHS_KEY, JSON.stringify(updated));
                } catch {
                    // ignore
                }
                return updated;
            });
        }
        setIsPrivacyModalOpen(false);
        setIsAiDrawerOpen(true);
        setIsSidebarCollapsed(true);
        showToast(t('tools.docs_reader.privacy_status_on'), 'success');
    }, [activeFolderRoot, showToast, t]);

    const handleDisableAi = useCallback(() => {
        if (activeFolderRoot) {
            setConsentedPaths((prev) => {
                const updated = prev.filter((p) => p !== activeFolderRoot);
                try {
                    localStorage.setItem(CONSENTED_PATHS_KEY, JSON.stringify(updated));
                } catch {
                    // ignore
                }
                return updated;
            });
        }
        setIsPrivacyModalOpen(false);
        setIsAiDrawerOpen(false);
        showToast(t('tools.docs_reader.privacy_status_off'), 'info');
    }, [activeFolderRoot, showToast, t]);

    const handleToggleAiDrawer = useCallback(() => {
        if (!isCurrentFolderAiEnabled) {
            setIsPrivacyModalOpen(true);
            return;
        }
        const next = !isAiDrawerOpen;
        setIsAiDrawerOpen(next);
        if (next) {
            setIsSidebarCollapsed(true);
        }
    }, [isCurrentFolderAiEnabled, isAiDrawerOpen]);

    const handleLinkClick = useCallback((href: string) => {
        if (!selectedFile) return;

        const cleanHref = href.split('#')[0];
        if (!cleanHref) return;

        let baseDir = selectedFile.replaceAll('\\', '/');
        baseDir = baseDir.substring(0, baseDir.lastIndexOf('/'));

        const relParts = cleanHref.replaceAll('\\', '/').split('/');
        const baseParts = baseDir.split('/');

        for (const part of relParts) {
            if (part === '.') continue;
            if (part === '..') {
                baseParts.pop();
            } else {
                baseParts.push(part);
            }
        }

        handleFileClick(baseParts.join('/'));
    }, [selectedFile, handleFileClick]);

    const handleCopyDoc = useCallback(async () => {
        if (!mdContent) return;
        const copied = await copyToClipboard(mdContent);
        if (!copied || !isMountedRef.current) return;
        setIsCopiedDoc(true);
        showToast(t('tools.docs_reader.copy_success'), 'success');
        if (copiedDocTimerRef.current) {
            clearTimeout(copiedDocTimerRef.current);
        }
        copiedDocTimerRef.current = setTimeout(() => {
            copiedDocTimerRef.current = null;
            if (isMountedRef.current) {
                setIsCopiedDoc(false);
            }
        }, 2000);
    }, [mdContent, showToast, t]);

    const headings = useMemo(() => parseMarkdownHeadings(mdContent), [mdContent]);

    const filteredHeadings = useMemo(() => {
        if (!tocFilter.trim()) return headings;
        const q = tocFilter.toLowerCase();
        return headings.filter((h) => h.text.toLowerCase().includes(q));
    }, [headings, tocFilter]);

    const wordCount = useMemo(() => {
        if (!mdContent) return 0;
        return mdContent.trim().split(/\s+/).filter(Boolean).length;
    }, [mdContent]);

    const readingTimeMin = useMemo(() => Math.max(1, Math.ceil(wordCount / 200)), [wordCount]);

    const handleJumpToHeading = useCallback((id: string) => {
        const el = document.getElementById(id);
        if (el) {
            el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    }, []);

    const renderContent = () => {
        if (!selectedFile) {
            return (
                <div className="flex items-center justify-center h-[400px] text-slate-400">
                    <p>{t('tools.docs_reader.no_folder_desc')}</p>
                </div>
            );
        }

        if (isFileLoading) {
            return <SkeletonDocument />;
        }

        return (
            <div className="flex flex-col h-full min-h-0 select-text">
                <DocTopBar
                    isReaderDark={isReaderDark}
                    isSidebarCollapsed={isSidebarCollapsed}
                    selectedFile={selectedFile}
                    wordCount={wordCount}
                    readingTimeMin={readingTimeMin}
                    isCopiedDoc={isCopiedDoc}
                    showToc={showToc}
                    headingsCount={headings.length}
                    readerTheme={readerTheme}
                    isFullscreen={isFullscreen}
                    isAiDrawerOpen={isAiDrawerOpen}
                    isCurrentFolderAiEnabled={isCurrentFolderAiEnabled}
                    onPinSidebar={handlePinSidebar}
                    onPeekMouseEnter={handlePeekMouseEnter}
                    onPeekMouseLeave={handlePeekMouseLeave}
                    onCopyDoc={handleCopyDoc}
                    onToggleToc={() => setShowToc(!showToc)}
                    onToggleTheme={() => setReaderTheme((prev) => (prev === 'light' ? 'dark' : 'light'))}
                    onToggleFullscreen={() => setIsFullscreen((prev) => !prev)}
                    onToggleAiDrawer={handleToggleAiDrawer}
                />

                {showToc && headings.length > 0 && (
                    <DocTocPanel
                        isReaderDark={isReaderDark}
                        totalHeadings={headings.length}
                        filteredHeadings={filteredHeadings}
                        tocFilter={tocFilter}
                        onCloseToc={() => setShowToc(false)}
                        onFilterChange={setTocFilter}
                        onClearFilter={() => setTocFilter('')}
                        onJumpToHeading={handleJumpToHeading}
                    />
                )}

                <div className="flex-1 min-h-0 overflow-y-auto p-4 md:p-6 custom-scrollbar">
                    <MarkdownRenderer
                        content={mdContent}
                        rootPath={rootPath || ''}
                        readerTheme={readerTheme}
                        onLinkClick={handleLinkClick}
                        refreshKey={docRefreshKey}
                    />
                </div>
            </div>
        );
    };

    return (
        <div className="flex flex-col flex-1 min-h-0 w-full h-full gap-4">
            <div className="shrink-0">
                <PageHeader
                    icon="menu_book"
                    title={t('tools.docs_reader.title')}
                    subtitle={t('tools.docs_reader.desc')}
                    actions={
                        rootPath ? (
                            <div className="flex items-center gap-2">
                                <Button variant="secondary" onClick={handleSelectFolder} className="text-sm" icon="folder_open">
                                    {t('tools.docs_reader.open_folder')}
                                </Button>
                                <Button variant="secondary" onClick={handleCloseFolder} className="text-sm" icon="close">
                                    {t('tools.docs_reader.close_workspace')}
                                </Button>
                            </div>
                        ) : undefined
                    }
                />
            </div>

            {!rootPath ? (
                <DocEmptyWorkspace
                    recentFolders={recentFolders}
                    onSelectFolder={handleSelectFolder}
                    onOpenRecentFolder={handleOpenRecentFolder}
                    onClearRecent={handleClearRecent}
                />
            ) : (
                <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12 gap-4 md:gap-6 items-stretch">
                    {!isSidebarCollapsed && (
                        <DocDockedTreePane
                            treeData={treeData}
                            workspaceFolders={workspaceFolders}
                            activePath={selectedFile}
                            isRefreshingTree={isRefreshingTree}
                            onAddFolder={handleAddFolder}
                            onRefreshTree={handleRefreshTree}
                            onHideSidebar={() => setIsSidebarCollapsed(true)}
                            onSelectFile={handleFileClick}
                            onRemoveFolder={handleRemoveFolder}
                            onRefreshFolder={handleRefreshFolder}
                        />
                    )}

                    {!isFullscreen && (
                        <div className={`w-full ${getCenterPaneColSpan(isSidebarCollapsed, isAiDrawerOpen)} h-full min-h-0 relative min-w-0 flex flex-col`}>
                            <div className={`w-full h-full min-h-0 border rounded-xl shadow-xs transition-colors flex flex-col overflow-hidden ${
                                isReaderDark
                                    ? 'bg-[#0b0f19] text-slate-100 border-slate-800'
                                    : 'bg-[#fafbfc] text-slate-800 border-slate-200'
                            }`}>
                                {renderContent()}
                            </div>
                        </div>
                    )}

                    {isAiDrawerOpen && (
                        <div className="w-full lg:col-span-4 min-w-0 h-full min-h-0 flex flex-col rounded-xl overflow-hidden shadow-xs border border-slate-200 dark:border-slate-800">
                            <DocAiDrawer
                                isOpen={isAiDrawerOpen}
                                onClose={() => setIsAiDrawerOpen(false)}
                                docContent={mdContent}
                                docPath={selectedFile}
                                folderPath={activeFolderRoot}
                                isAiEnabled={isCurrentFolderAiEnabled}
                                onOpenPrivacyModal={() => setIsPrivacyModalOpen(true)}
                                providerInfo={effectiveProviderInfo}
                                onOpenFile={handleFileClick}
                            />
                        </div>
                    )}
                </div>
            )}

            {isSidebarCollapsed && rootPath && !isFullscreen && (
                <DocPeekOverlay
                    isPeeking={isPeeking}
                    isPeekMounted={isPeekMounted}
                    isReaderDark={isReaderDark}
                    sidebarRightEdge={sidebarRightEdge}
                    treeData={treeData}
                    workspaceFolders={workspaceFolders}
                    activePath={selectedFile}
                    onPinSidebar={handlePinSidebar}
                    onPeekMouseEnter={handlePeekMouseEnter}
                    onPeekMouseLeave={handlePeekMouseLeave}
                    onClosePeek={() => {
                        setIsPeeking(false);
                        setIsPeekMounted(false);
                    }}
                    onSelectFile={handleFileClick}
                    onRemoveFolder={handleRemoveFolder}
                    onRefreshFolder={handleRefreshFolder}
                />
            )}

            {isFullscreen && selectedFile && (
                <div
                    className={`fixed inset-0 z-50 p-6 md:p-10 overflow-y-auto flex flex-col ${
                        isReaderDark ? 'bg-[#0b0f19] text-slate-100' : 'bg-[#fafbfc] text-slate-800'
                    }`}
                >
                    <div className="max-w-5xl mx-auto w-full flex-1 flex flex-col">
                        {renderContent()}
                    </div>
                </div>
            )}

            <PrivacyConsentModal
                isOpen={isPrivacyModalOpen}
                onClose={() => setIsPrivacyModalOpen(false)}
                onConfirm={handleEnableAi}
                onDisable={handleDisableAi}
                isAiEnabled={isCurrentFolderAiEnabled}
                folderPath={activeFolderRoot}
                providerInfo={effectiveProviderInfo}
            />
        </div>
    );
}
