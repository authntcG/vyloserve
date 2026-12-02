import React, { createContext, useContext, useState, useEffect, useCallback, useRef, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useToast } from './ToastContext';
import { useAlert } from './AlertContext';
import {
    AiStreamProvider,
    useOptionalAiStream,
    useAiStream,
    type AiSource,
    type AiMessage,
    type AttachedContextState,
    type ActionExecutionState,
    type AiStreamContextValue,
} from './AiStreamContext';
import {
    type FloatingRatio,
    MIN_VIEWPORT,
    parseStoredFloatingRatioWithMigration,
} from '../utils/floatingPosition';

export type {
    AiSource,
    AiMessage,
    AttachedContextState,
    ActionExecutionState,
    AiStreamContextValue,
};
export { useAiStream, useOptionalAiStream };

export interface AiTokenUsageData {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    requests: number;
}

export interface AiUsageStats {
    today: AiTokenUsageData;
    week: AiTokenUsageData;
    all_time?: {
        total_tokens: number;
        requests: number;
    };
    rate_limits?: Record<string, any>;
    active_provider?: string;
}

export interface ModelOption {
    value: string;
    label: string;
}

export const PROVIDER_MODELS: Record<string, ModelOption[]> = {
    gemini: [
        { value: 'gemini-3.5-flash-lite', label: 'Gemini 3.5 Flash Lite (Fast & Recommended)' },
        { value: 'gemini-3.8-flash', label: 'Gemini 3.8 Flash (Latest Flagship)' },
        { value: 'gemini-3.1-flash-lite', label: 'Gemini 3.1 Flash Lite' },
        { value: 'gemini-flash-latest', label: 'Gemini Flash Latest' },
    ],
    groq: [
        { value: 'llama-3.3-70b-versatile', label: 'Llama 3.3 70B (Recommended)' },
        { value: 'llama-3.1-8b-instant', label: 'Llama 3.1 8B (Fast)' },
        { value: 'deepseek-r1-distill-llama-70b', label: 'DeepSeek R1 Distill 70B' },
    ],
    openrouter: [
        { value: 'meta-llama/llama-3.3-70b-instruct:free', label: 'Llama 3.3 70B Free' },
        { value: 'google/gemini-2.0-flash-exp:free', label: 'Gemini 2.0 Flash Free' },
        { value: 'deepseek/deepseek-r1:free', label: 'DeepSeek R1 Free' },
        { value: 'mistralai/mistral-7b-instruct:free', label: 'Mistral 7B Free' },
    ],
    ollama: [
        { value: 'llama3.2', label: 'Llama 3.2' },
        { value: 'qwen2.5-coder', label: 'Qwen 2.5 Coder' },
        { value: 'deepseek-r1', label: 'DeepSeek R1' },
        { value: 'phi4', label: 'Phi 4' },
    ],
};

export interface AiConfigContextValue {
    isFloatingOpen: boolean;
    floatingRatio: FloatingRatio;
    isAiSettingsOpen: boolean;
    openAiSettings: () => void;
    closeAiSettings: () => void;
    enableAi: boolean;
    enableFloating: boolean;
    activeProvider: string;
    activeModel: string;
    docModel: string;
    effectiveDocModel: string;
    hasApiKey: boolean;
    availableModels: ModelOption[];
    isLoadingModels: boolean;
    accountTier: string;
    isCheckingTier: boolean;
    detectAccountTier: (prov?: string, key?: string, url?: string) => Promise<any>;
    fetchAvailableModels: (prov?: string, key?: string, url?: string, silent?: boolean, tier?: string) => Promise<ModelOption[]>;
    toggleFloatingOpen: () => void;
    setFloatingOpen: (open: boolean) => void;
    setFloatingRatio: (ratio: FloatingRatio) => void;
    setActiveModel: (model: string) => Promise<void>;
    setDocModel: (model: string) => Promise<void>;
    usageStats: AiUsageStats | null;
    refreshUsageStats: () => Promise<void>;
    resetUsageStats: () => Promise<void>;
}

export type AiContextValue = AiConfigContextValue & AiStreamContextValue;

const AiConfigContext = createContext<AiConfigContextValue | undefined>(undefined);

function getInitialFloatingRatioState(): { ratio: FloatingRatio; migrated: boolean } {
    const hasWindow = typeof window !== 'undefined';
    const vw = hasWindow && window.innerWidth >= MIN_VIEWPORT ? window.innerWidth : undefined;
    const vh = hasWindow && window.innerHeight >= MIN_VIEWPORT ? window.innerHeight : undefined;
    try {
        return parseStoredFloatingRatioWithMigration(localStorage.getItem('vylo_ai_floating_pos'), vw, vh);
    } catch {
        return { ratio: { rx: 1, ry: 1 }, migrated: false };
    }
}

export function AiProvider({ children }: { readonly children: React.ReactNode }) {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const { confirm } = useAlert();

    const [isFloatingOpen, setIsFloatingOpen] = useState(false);
    const [isAiSettingsOpen, setIsAiSettingsOpen] = useState(false);
    const openAiSettings = useCallback(() => setIsAiSettingsOpen(true), []);
    const closeAiSettings = useCallback(() => setIsAiSettingsOpen(false), []);
    const initialFloatingRef = useRef<{ ratio: FloatingRatio; migrated: boolean } | null>(null);
    initialFloatingRef.current ??= getInitialFloatingRatioState();
    const [floatingRatio, setFloatingRatio] = useState<FloatingRatio>(initialFloatingRef.current.ratio);

    useEffect(() => {
        if (initialFloatingRef.current?.migrated) {
            initialFloatingRef.current.migrated = false;
            try {
                localStorage.setItem('vylo_ai_floating_pos', JSON.stringify(initialFloatingRef.current.ratio));
            } catch {
                // Ignore localStorage errors
            }
        }
    }, []);

    const [enableAi, setEnableAi] = useState(true);
    const [enableFloating, setEnableFloating] = useState(true);
    const [activeProvider, setActiveProvider] = useState('gemini');
    const [currentModel, setCurrentModel] = useState('gemini-3.5-flash-lite');
    const [docModel, setDocModelState] = useState('');
    const [hasApiKey, setHasApiKey] = useState(false);
    const [availableModels, setAvailableModels] = useState<ModelOption[]>(() => PROVIDER_MODELS['gemini'] || []);
    const [isLoadingModels, setIsLoadingModels] = useState(false);
    const [accountTier, setAccountTier] = useState<string>('unknown');
    const [isCheckingTier, setIsCheckingTier] = useState(false);
    const [usageStats, setUsageStats] = useState<AiUsageStats | null>(null);

    const apiKeyRef = useRef('');
    const baseUrlRef = useRef('http://localhost:11434/v1');
    const modelsCacheRef = useRef<Record<string, ModelOption[]>>({});
    const activeProviderRef = useRef('gemini');
    const activeModelRef = useRef('gemini-3.5-flash-lite');

    const refreshUsageStats = useCallback(async () => {
        const api = window.pywebview?.api;
        if (!api?.ai_get_usage_stats) return;
        try {
            const res = await api.ai_get_usage_stats(activeProviderRef.current);
            if (res?.status === 'success' && res.data) {
                setUsageStats(res.data);
            }
        } catch {
            // Best-effort stats refresh; ignore network/IPC failure
        }
    }, []);

    const resetUsageStats = useCallback(async () => {
        const ok = await confirm({
            title: t('ai.reset_usage', 'Reset Usage'),
            message: t('ai.reset_usage_confirm', 'Are you sure you want to reset token usage statistics?'),
            type: 'warning',
            confirmText: t('common.confirm', 'Confirm'),
            cancelText: t('common.cancel', 'Cancel'),
        });
        if (!ok) return;

        const api = window.pywebview?.api;
        if (!api?.ai_reset_usage_stats) return;
        try {
            const res = await api.ai_reset_usage_stats();
            if (res?.status === 'success') {
                showToast(t(res.message || 'backend.ai.usage_reset_success'), 'success');
                await refreshUsageStats();
            }
        } catch (err: any) {
            showToast(String(err), 'error');
        }
    }, [confirm, refreshUsageStats, showToast, t]);

    const detectAccountTier = useCallback(async (
        prov?: string,
        key?: string,
        url?: string
    ) => {
        const targetProv = prov || activeProviderRef.current;
        const targetKey = key ?? apiKeyRef.current;
        const targetUrl = url ?? baseUrlRef.current;

        const api = window.pywebview?.api;
        if (!api?.ai_detect_account_tier) {
            return { status: 'error', tier: 'unknown', is_pro: false };
        }

        if (targetProv !== 'ollama' && !targetKey?.trim()) {
            setAccountTier('unknown');
            return { status: 'error', tier: 'invalid', is_pro: false, message: 'backend.ai.key_missing' };
        }

        setIsCheckingTier(true);
        try {
            const res = await api.ai_detect_account_tier(targetProv, targetKey, targetUrl);
            if (res?.status === 'success') {
                const tier = res.tier || (res.is_pro ? 'pro' : 'free');
                setAccountTier(tier);
                return res;
            }
            const tier = res?.tier || 'invalid';
            setAccountTier(tier);
            return res;
        } catch (err: any) {
            setAccountTier('invalid');
            return { status: 'error', tier: 'invalid', is_pro: false, message: String(err) };
        } finally {
            setIsCheckingTier(false);
        }
    }, []);

    const handleFetchModelsFailure = useCallback((
        targetProv: string,
        fallback: ModelOption[],
        res?: any,
        err?: any,
        silent: boolean = false
    ) => {
        if (res?.tier) {
            setAccountTier(res.tier);
        }
        if (!silent) {
            const msg = err ? String(err) : (t(res?.message || 'backend.ai.fetch_models_failed', res?.args || {}) as string);
            showToast(msg, 'error');
        }
        const cached = modelsCacheRef.current[targetProv] || fallback;
        setAvailableModels(cached);
        return cached;
    }, [showToast, t]);

    const fetchAvailableModels = useCallback(async (
        prov?: string,
        key?: string,
        url?: string,
        silent: boolean = false,
        tier?: string
    ): Promise<ModelOption[]> => {
        const targetProv = prov || activeProviderRef.current;
        const targetKey = key ?? apiKeyRef.current;
        const targetUrl = url ?? baseUrlRef.current;

        const fallback = PROVIDER_MODELS[targetProv] || [{ value: activeModelRef.current, label: activeModelRef.current }];

        const api = window.pywebview?.api;
        if (!api?.ai_get_available_models) {
            setAvailableModels(fallback);
            return fallback;
        }

        if (targetProv !== 'ollama' && targetProv !== 'openrouter' && !targetKey?.trim()) {
            setAvailableModels(fallback);
            setAccountTier('unknown');
            return fallback;
        }

        setIsLoadingModels(true);
        try {
            const res = await api.ai_get_available_models(targetProv, targetKey, targetUrl, tier || '');
            if (res?.status === 'success' && Array.isArray(res.data) && res.data.length > 0) {
                modelsCacheRef.current[targetProv] = res.data;
                setAvailableModels(res.data);
                if (res.tier) {
                    setAccountTier(res.tier);
                }
                if (!silent) {
                    showToast(t('ai.models_refreshed', 'Model list updated successfully.'), 'success');
                }
                return res.data;
            }
            return handleFetchModelsFailure(targetProv, fallback, res, undefined, silent);
        } catch (err: any) {
            return handleFetchModelsFailure(targetProv, fallback, undefined, err, silent);
        } finally {
            setIsLoadingModels(false);
        }
    }, [handleFetchModelsFailure, showToast, t]);

    const applySettingsData = useCallback((d: any) => {
        if (!d) return;
        if (typeof d.enable_ai_assistant === 'boolean') setEnableAi(d.enable_ai_assistant);
        if (typeof d.enable_floating_ai === 'boolean') setEnableFloating(d.enable_floating_ai);
        const prevProv = activeProviderRef.current;
        const prov = d.ai_provider || prevProv || 'gemini';
        if (d.ai_provider) {
            setActiveProvider(prov);
            activeProviderRef.current = prov;
        }
        const deprecatedGemini = new Set(['gemini-2.0-flash', 'gemini-1.5-flash', 'gemini-1.5-pro', 'gemini-2.5-flash']);
        if (d.ai_model !== undefined || d.ai_provider !== undefined) {
            let m = d.ai_model || activeModelRef.current || 'gemini-3.5-flash-lite';
            if (prov === 'gemini' && deprecatedGemini.has(m)) {
                m = 'gemini-3.5-flash-lite';
            }
            setCurrentModel(m);
            activeModelRef.current = m;
        }
        if (typeof d.ai_doc_model === 'string') {
            let dm = d.ai_doc_model.trim();
            if (prov === 'gemini' && deprecatedGemini.has(dm)) {
                dm = 'gemini-3.5-flash-lite';
            }
            setDocModelState(dm);
        } else if (d.ai_provider && d.ai_provider !== prevProv) {
            setDocModelState('');
        }
        if (d.ai_api_key !== undefined) {
            apiKeyRef.current = d.ai_api_key || '';
            setHasApiKey(prov === 'ollama' || Boolean(d.ai_api_key?.trim()));
        }
        if (d.ai_base_url !== undefined) {
            baseUrlRef.current = d.ai_base_url || 'http://localhost:11434/v1';
        }
    }, []);

    useEffect(() => {
        const cached = modelsCacheRef.current[activeProvider];
        if (cached && cached.length > 0) {
            setAvailableModels(cached);
        } else {
            setAvailableModels(PROVIDER_MODELS[activeProvider] || [{ value: currentModel, label: currentModel }]);
            if (hasApiKey || activeProvider === 'ollama' || activeProvider === 'openrouter') {
                fetchAvailableModels(activeProvider, undefined, undefined, true);
            }
        }
        refreshUsageStats();
    }, [activeProvider, hasApiKey, fetchAvailableModels, currentModel, refreshUsageStats]);

    useEffect(() => {
        refreshUsageStats();

        const handleAiSettings = (e: Event) => {
            applySettingsData((e as CustomEvent).detail);
        };
        const handleOpenAiSettings = () => {
            setIsAiSettingsOpen(true);
        };

        window.addEventListener('vylo_ai_settings_changed', handleAiSettings);
        window.addEventListener('vylo_open_ai_settings', handleOpenAiSettings);

        return () => {
            window.removeEventListener('vylo_ai_settings_changed', handleAiSettings);
            window.removeEventListener('vylo_open_ai_settings', handleOpenAiSettings);
        };
    }, [applySettingsData, refreshUsageStats]);

    const updateFloatingRatio = useCallback((ratio: FloatingRatio) => {
        if (!ratio || !Number.isFinite(ratio.rx) || !Number.isFinite(ratio.ry)) return;
        const clamped: FloatingRatio = {
            rx: Math.max(0, Math.min(1, ratio.rx)),
            ry: Math.max(0, Math.min(1, ratio.ry)),
        };
        setFloatingRatio(clamped);
        try {
            localStorage.setItem('vylo_ai_floating_pos', JSON.stringify(clamped));
        } catch {
            // Ignore localStorage errors
        }
    }, []);

    const setActiveModel = useCallback(async (newModel: string) => {
        setCurrentModel(newModel);
        activeModelRef.current = newModel;
        const api = window.pywebview?.api;
        if (api?.save_app_settings) {
            await api.save_app_settings({ ai_model: newModel });
        }
    }, []);

    const setDocModel = useCallback(async (newModel: string) => {
        setDocModelState(newModel);
        const api = window.pywebview?.api;
        if (api?.save_app_settings) {
            await api.save_app_settings({ ai_doc_model: newModel });
            window.dispatchEvent(new CustomEvent('vylo_ai_settings_changed', { detail: { ai_doc_model: newModel } }));
        }
    }, []);

    const toggleFloatingOpen = useCallback(() => {
        setIsFloatingOpen((prev) => !prev);
    }, []);

    const effectiveDocModel = docModel || currentModel;

    const configValue: AiConfigContextValue = useMemo(() => ({
        isFloatingOpen,
        floatingRatio,
        isAiSettingsOpen,
        openAiSettings,
        closeAiSettings,
        enableAi,
        enableFloating,
        activeProvider,
        activeModel: currentModel,
        docModel,
        effectiveDocModel,
        hasApiKey,
        availableModels,
        isLoadingModels,
        accountTier,
        isCheckingTier,
        detectAccountTier,
        fetchAvailableModels,
        toggleFloatingOpen,
        setFloatingOpen: setIsFloatingOpen,
        setFloatingRatio: updateFloatingRatio,
        setActiveModel,
        setDocModel,
        usageStats,
        refreshUsageStats,
        resetUsageStats,
    }), [
        isFloatingOpen,
        floatingRatio,
        isAiSettingsOpen,
        openAiSettings,
        closeAiSettings,
        enableAi,
        enableFloating,
        activeProvider,
        currentModel,
        docModel,
        effectiveDocModel,
        hasApiKey,
        availableModels,
        isLoadingModels,
        accountTier,
        isCheckingTier,
        detectAccountTier,
        fetchAvailableModels,
        toggleFloatingOpen,
        updateFloatingRatio,
        setActiveModel,
        setDocModel,
        usageStats,
        refreshUsageStats,
        resetUsageStats,
    ]);

    return (
        <AiConfigContext.Provider value={configValue}>
            <AiStreamProvider
                activeProvider={activeProvider}
                activeModel={currentModel}
                refreshUsageStats={refreshUsageStats}
            >
                {children}
            </AiStreamProvider>
        </AiConfigContext.Provider>
    );
}

export function useAiConfig(): AiConfigContextValue {
    const ctx = useContext(AiConfigContext);
    if (!ctx) {
        throw new Error('useAiConfig must be used within an AiProvider');
    }
    return ctx;
}

export function useOptionalAiConfig(): AiConfigContextValue | null {
    return useContext(AiConfigContext) || null;
}

export function useAiAssistant(): AiContextValue {
    const config = useContext(AiConfigContext);
    const stream = useOptionalAiStream();
    const combined = useMemo(() => (config && stream ? { ...config, ...stream } : null), [config, stream]);
    if (!combined) {
        throw new Error('useAiAssistant must be used within an AiProvider');
    }
    return combined;
}

export function useOptionalAiAssistant(): AiContextValue | null {
    const config = useContext(AiConfigContext);
    const stream = useOptionalAiStream();
    return useMemo(() => (config && stream ? { ...config, ...stream } : null), [config, stream]);
}
