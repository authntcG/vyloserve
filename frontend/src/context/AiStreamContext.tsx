import React, { createContext, useContext, useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useToast } from './ToastContext';
import { useAlert } from './AlertContext';

export interface AiSource {
    type: 'doc' | 'system' | 'log';
    label: string;
    id?: string;
}

export interface AiMessage {
    id: string;
    role: 'user' | 'assistant';
    content: string;
    model?: string;
    provider?: string;
    timestamp: number;
    context?: string;
    error?: string;
    sources?: AiSource[];
    usage?: {
        prompt_tokens: number;
        completion_tokens: number;
        total_tokens: number;
    };
}

export interface AttachedContextState {
    includeScreen: boolean;
    includeLogs: boolean;
}

export interface ActionExecutionState {
    status: 'proposed' | 'executing' | 'success' | 'failed' | 'cancelled';
    message?: string;
}

export interface AiStreamContextValue {
    messages: AiMessage[];
    isGenerating: boolean;
    streamingText: string;
    streamingTimestamp: number;
    attachedContext: AttachedContextState;
    sendMessage: (prompt: string, activeScreen?: string) => Promise<void>;
    stopGenerating: () => void;
    clearChat: () => Promise<void>;
    setAttachedContext: React.Dispatch<React.SetStateAction<AttachedContextState>>;
    actionStates: Record<string, ActionExecutionState>;
    setActionState: (key: string, state: ActionExecutionState) => void;
}

interface AiStreamProviderProps {
    readonly activeProvider: string;
    readonly activeModel: string;
    readonly refreshUsageStats: () => Promise<void>;
    readonly children: React.ReactNode;
}

interface AiChunkDetail {
    readonly chunk?: string;
    readonly is_done?: boolean;
    readonly error?: string;
    readonly message_id?: string;
    readonly sources?: AiSource[];
    readonly usage?: AiMessage['usage'];
}

interface PywebviewAiStreamApi {
    ai_get_chat_history?: () => Promise<{ status?: string; data?: AiMessage[] }>;
    ai_get_action_states?: () => Promise<{ status?: string; data?: Record<string, ActionExecutionState> }>;
    ai_save_action_states?: (states: Record<string, ActionExecutionState>) => Promise<unknown>;
    ai_abort_generation?: () => Promise<unknown>;
    ai_clear_chat_history?: () => Promise<{ status?: string }>;
    ai_get_server_context?: (screen: string, includeLogs: boolean) => Promise<{ status?: string; data?: string }>;
    ai_send_message?: (
        prompt: string,
        context: string,
        model: string,
        provider: string
    ) => Promise<{ status?: string; message_id?: string; message?: string; args?: Record<string, unknown> }>;
}

function getPywebviewStreamApi(): PywebviewAiStreamApi | undefined {
    return (window as { pywebview?: { api?: PywebviewAiStreamApi } }).pywebview?.api;
}

const ACTION_STATES_STORAGE_KEY = 'vylo_ai_action_states';

const AiStreamContext = createContext<AiStreamContextValue | undefined>(undefined);

function loadPersistedActionStates(): Record<string, ActionExecutionState> {
    try {
        const saved = localStorage.getItem(ACTION_STATES_STORAGE_KEY);
        if (saved) return JSON.parse(saved);
    } catch {
        // Ignore localStorage errors and fallback to empty state
    }
    return {};
}

function persistActionStates(states: Record<string, ActionExecutionState>) {
    try {
        if (Object.keys(states).length > 0) {
            localStorage.setItem(ACTION_STATES_STORAGE_KEY, JSON.stringify(states));
        } else {
            localStorage.removeItem(ACTION_STATES_STORAGE_KEY);
        }
    } catch {
        // Best-effort persistence; ignore storage quota or access errors
    }
}

export function AiStreamProvider({
    activeProvider,
    activeModel,
    refreshUsageStats,
    children,
}: AiStreamProviderProps) {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const { confirm } = useAlert();

    const [messages, setMessages] = useState<AiMessage[]>([]);
    const [isGenerating, setIsGenerating] = useState(false);
    const [streamingText, setStreamingText] = useState('');
    const [streamingTimestamp, setStreamingTimestamp] = useState(0);

    const isGeneratingRef = useRef(false);
    const streamingTextRef = useRef('');
    const streamingTimestampRef = useRef(0);
    const activeMsgIdRef = useRef<string | null>(null);
    const activeProviderRef = useRef(activeProvider);
    const activeModelRef = useRef(activeModel);

    const [attachedContext, setAttachedContext] = useState<AttachedContextState>({
        includeScreen: true,
        includeLogs: false,
    });
    const attachedContextRef = useRef(attachedContext);

    const [actionStates, setActionStates] = useState<Record<string, ActionExecutionState>>(loadPersistedActionStates);
    const actionStatesRef = useRef<Record<string, ActionExecutionState>>(actionStates);

    useEffect(() => {
        activeProviderRef.current = activeProvider;
    }, [activeProvider]);

    useEffect(() => {
        activeModelRef.current = activeModel;
    }, [activeModel]);

    useEffect(() => {
        attachedContextRef.current = attachedContext;
    }, [attachedContext]);

    useEffect(() => {
        actionStatesRef.current = actionStates;
    }, [actionStates]);

    const resetStreamingState = useCallback(() => {
        streamingTextRef.current = '';
        streamingTimestampRef.current = 0;
        activeMsgIdRef.current = null;
        setStreamingText('');
        setStreamingTimestamp(0);
    }, []);

    const clearActionStates = useCallback(() => {
        actionStatesRef.current = {};
        setActionStates({});
        persistActionStates({});
    }, []);

    const setActionState = useCallback((key: string, state: ActionExecutionState) => {
        const updated = { ...actionStatesRef.current, [key]: state };
        actionStatesRef.current = updated;
        setActionStates(updated);
        persistActionStates(updated);
        const api = getPywebviewStreamApi();
        if (api?.ai_save_action_states) {
            api.ai_save_action_states(updated).catch(() => {});
        }
    }, []);

    const loadHistory = useCallback(() => {
        const api = getPywebviewStreamApi();
        if (!api) return;

        if (api.ai_get_chat_history) {
            api.ai_get_chat_history().then((res) => {
                if (res?.status === 'success' && Array.isArray(res.data)) {
                    setMessages(res.data);
                }
            }).catch(() => {});
        }

        if (api.ai_get_action_states) {
            api.ai_get_action_states().then((res) => {
                if (res?.status === 'success' && res.data && typeof res.data === 'object') {
                    const merged = { ...res.data, ...actionStatesRef.current };
                    actionStatesRef.current = merged;
                    setActionStates(merged);
                    persistActionStates(merged);
                }
            }).catch(() => {});
        }
    }, []);

    const finalizeStreamChunk = useCallback((detail: AiChunkDetail) => {
        const { error, message_id, sources, usage } = detail;
        isGeneratingRef.current = false;
        setIsGenerating(false);

        const finalContent = streamingTextRef.current;
        const finalTimestamp = streamingTimestampRef.current || Date.now();
        const targetId = message_id || activeMsgIdRef.current || `ai_${Date.now()}`;
        const chunkSources: AiSource[] = Array.isArray(sources) ? sources : [];

        if (finalContent || error) {
            setMessages((prev) => {
                const exists = prev.some((m) => m.id === targetId);
                if (exists) {
                    return prev.map((m) =>
                        m.id === targetId
                            ? {
                                  ...m,
                                  content: finalContent,
                                  error,
                                  sources: chunkSources.length > 0 ? chunkSources : m.sources,
                                  usage: usage || m.usage,
                              }
                            : m
                    );
                }
                return [
                    ...prev,
                    {
                        id: targetId,
                        role: 'assistant',
                        content: finalContent,
                        timestamp: finalTimestamp,
                        error,
                        sources: chunkSources,
                        usage,
                    },
                ];
            });
        }

        resetStreamingState();
        refreshUsageStats();

        if (error && error !== 'backend.ai.aborted') {
            showToast(t(error) || error, 'error');
        }
    }, [refreshUsageStats, resetStreamingState, showToast, t]);

    useEffect(() => {
        loadHistory();

        const handleHistoryCleared = () => {
            isGeneratingRef.current = false;
            setIsGenerating(false);
            setMessages([]);
            resetStreamingState();
            clearActionStates();
        };

        const handleChunk = (e: Event) => {
            const detail = ((e as CustomEvent).detail || {}) as AiChunkDetail;

            if (detail.chunk) {
                // Capture stream start timestamp once so per-token renders keep stable props
                if (streamingTimestampRef.current === 0) {
                    const startedAt = Date.now();
                    streamingTimestampRef.current = startedAt;
                    setStreamingTimestamp(startedAt);
                }
                streamingTextRef.current += detail.chunk;
                setStreamingText(streamingTextRef.current);
            }

            if (detail.is_done) {
                finalizeStreamChunk(detail);
            }
        };

        window.addEventListener('vylo_ai_history_cleared', handleHistoryCleared);
        window.addEventListener('vylo_ai_chunk', handleChunk);

        return () => {
            window.removeEventListener('vylo_ai_history_cleared', handleHistoryCleared);
            window.removeEventListener('vylo_ai_chunk', handleChunk);
        };
    }, [clearActionStates, finalizeStreamChunk, loadHistory, resetStreamingState]);

    const stopGenerating = useCallback(() => {
        const api = getPywebviewStreamApi();
        if (api?.ai_abort_generation) {
            api.ai_abort_generation();
        }
        isGeneratingRef.current = false;
        setIsGenerating(false);
    }, []);

    const clearChat = useCallback(async () => {
        const ok = await confirm({
            title: t('ai.clear_confirm_title', 'Clear Chat History?'),
            message: t('ai.clear_confirm_msg', 'All messages in this session will be permanently deleted.'),
            type: 'warning',
            confirmText: t('common.delete', 'Delete'),
            cancelText: t('common.cancel', 'Cancel'),
        });
        if (!ok) return;

        const api = getPywebviewStreamApi();
        if (api?.ai_clear_chat_history) {
            const res = await api.ai_clear_chat_history();
            if (res?.status === 'success') {
                isGeneratingRef.current = false;
                setIsGenerating(false);
                setMessages([]);
                resetStreamingState();
                clearActionStates();
                showToast(t('backend.ai.history_cleared', 'Chat history cleared successfully.'), 'success');
            }
        }
    }, [clearActionStates, confirm, resetStreamingState, showToast, t]);

    const appendStreamError = useCallback((errMsg: string) => {
        isGeneratingRef.current = false;
        setIsGenerating(false);
        resetStreamingState();
        showToast(errMsg, 'error');
        setMessages((prev) => [
            ...prev,
            {
                id: `err_${Date.now()}`,
                role: 'assistant',
                content: '',
                timestamp: Date.now(),
                error: errMsg,
            },
        ]);
    }, [resetStreamingState, showToast]);

    const sendMessage = useCallback(async (prompt: string, activeScreen: string = 'dashboard') => {
        const cleanPrompt = prompt.trim();
        if (!cleanPrompt || isGeneratingRef.current) return;

        const api = getPywebviewStreamApi();
        if (!api?.ai_send_message) return;

        // 1. Optimistic Immediate Dispatch (0ms latency) and capture stream start timestamp once
        const startedAt = Date.now();
        const userMsgId = `usr_${startedAt}`;
        const userMsg: AiMessage = {
            id: userMsgId,
            role: 'user',
            content: cleanPrompt,
            timestamp: startedAt,
            context: '',
        };

        setMessages((prev) => [...prev, userMsg]);

        // 2. Activate generating status and lock initial streaming timestamp
        streamingTextRef.current = '';
        streamingTimestampRef.current = startedAt;
        isGeneratingRef.current = true;
        setStreamingText('');
        setStreamingTimestamp(startedAt);
        setIsGenerating(true);

        // 3. Optionally fetch server context in background
        let contextText = '';
        const ctxSettings = attachedContextRef.current;
        if (ctxSettings.includeScreen && api.ai_get_server_context) {
            try {
                const ctxRes = await api.ai_get_server_context(activeScreen, ctxSettings.includeLogs);
                if (ctxRes?.status === 'success' && ctxRes.data) {
                    contextText = ctxRes.data;
                    setMessages((prev) =>
                        prev.map((m) => (m.id === userMsgId ? { ...m, context: contextText } : m))
                    );
                }
            } catch {
                // Server context retrieval is optional; fallback to empty context on failure
            }
        }

        try {
            const res = await api.ai_send_message(
                cleanPrompt,
                contextText,
                activeModelRef.current,
                activeProviderRef.current
            );
            if (res?.status === 'success') {
                activeMsgIdRef.current = res.message_id ?? null;
            } else {
                const errMsg = t(res?.message || 'backend.ai.connection_failed', res?.args || {}) as string;
                appendStreamError(errMsg);
            }
        } catch (err: unknown) {
            appendStreamError(String(err));
        }
    }, [appendStreamError, t]);

    const value: AiStreamContextValue = useMemo(() => ({
        messages,
        isGenerating,
        streamingText,
        streamingTimestamp,
        attachedContext,
        sendMessage,
        stopGenerating,
        clearChat,
        setAttachedContext,
        actionStates,
        setActionState,
    }), [
        messages,
        isGenerating,
        streamingText,
        streamingTimestamp,
        attachedContext,
        sendMessage,
        stopGenerating,
        clearChat,
        actionStates,
        setActionState,
    ]);

    return <AiStreamContext.Provider value={value}>{children}</AiStreamContext.Provider>;
}

export function useAiStream(): AiStreamContextValue {
    const ctx = useContext(AiStreamContext);
    if (!ctx) {
        throw new Error('useAiStream must be used within an AiProvider');
    }
    return ctx;
}

export function useOptionalAiStream(): AiStreamContextValue | null {
    return useContext(AiStreamContext) || null;
}
