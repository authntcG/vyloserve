import { useMemo, memo } from 'react';
import { useTranslation } from 'react-i18next';
import Select from '../../../components/Select';
import Button from '../../../components/Button';
import type { ModelOption } from '../../../context/AiContext';

export interface DocAiModelSelectorProps {
    readonly value: string;
    readonly options: ReadonlyArray<ModelOption>;
    readonly isLoading: boolean;
    readonly isBusy: boolean;
    readonly onChange: (model: string) => void;
    readonly onRefresh: () => void;
}

const DocAiModelSelector = memo(function DocAiModelSelector({
    value,
    options,
    isLoading,
    isBusy,
    onChange,
    onRefresh,
}: DocAiModelSelectorProps) {
    const { t } = useTranslation();

    const normalizedOptions = useMemo<ModelOption[]>(() => {
        if (!value) return [...options];
        const exists = options.some((opt) => opt.value === value);
        return exists ? [...options] : [{ value, label: value }, ...options];
    }, [options, value]);

    return (
        <div
            className="flex items-center gap-1.5 px-3 py-1.5 border-b border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/50 shrink-0"
            title={isBusy ? t('tools.docs_reader.ai_model_locked_streaming') : undefined}
        >
            <span
                aria-hidden="true"
                className="material-symbols-outlined text-[15px] text-slate-400 shrink-0"
            >
                model_training
            </span>
            <label htmlFor="doc-ai-model-select" className="sr-only">
                {t('tools.docs_reader.ai_model_label')}
            </label>
            <div className="flex-1 min-w-0">
                <Select
                    id="doc-ai-model-select"
                    size="sm"
                    value={value}
                    onChange={onChange}
                    options={normalizedOptions}
                    searchable={normalizedOptions.length > 6}
                    disabled={isBusy}
                    loading={isLoading}
                    loadingText={t('ai.fetching_models', 'Fetching models...')}
                    placeholder={t('ai.model', 'Model')}
                />
            </div>
            <Button
                variant="ghost"
                size="icon"
                icon="sync"
                loading={isLoading}
                disabled={isLoading || isBusy}
                onClick={onRefresh}
                title={t('ai.refresh_models', 'Refresh model list')}
                aria-label={t('ai.refresh_models', 'Refresh model list')}
                className="h-8 w-8 p-0 flex items-center justify-center rounded-lg shrink-0"
            />
        </div>
    );
});

export default DocAiModelSelector;
