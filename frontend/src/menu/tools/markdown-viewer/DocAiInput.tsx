import { useState, useCallback, memo, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';
import Button from '../../../components/Button';

interface DocAiInputProps {
    readonly onSend: (text: string) => void;
    readonly isGenerating: boolean;
    readonly disabled?: boolean;
}

const DocAiInput = memo(function DocAiInput({ onSend, isGenerating, disabled = false }: DocAiInputProps) {
    const { t } = useTranslation();
    const [input, setInput] = useState('');

    const handleSend = useCallback(() => {
        const trimmed = input.trim();
        if (!trimmed || isGenerating || disabled) return;
        onSend(trimmed);
        setInput('');
    }, [input, isGenerating, disabled, onSend]);

    const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSend();
        }
    };

    return (
        <div className="flex flex-col gap-1.5 p-2.5 border-t border-slate-200/80 dark:border-white/[0.08] bg-slate-50/50 dark:bg-white/[0.02] shrink-0">
            <div className="relative flex items-center">
                <textarea
                    rows={2}
                    value={input}
                    disabled={disabled || isGenerating}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={handleKeyDown}
                    placeholder={t('tools.docs_reader.qa_placeholder')}
                    aria-label={t('tools.docs_reader.qa_placeholder')}
                    className="w-full bg-white/70 dark:bg-white/[0.04] border border-slate-200/80 dark:border-white/[0.09] rounded-lg px-3 py-2 pr-12 text-xs outline-none focus:border-primary focus:ring-1 focus:ring-primary text-slate-800 dark:text-slate-200 resize-none custom-scrollbar disabled:opacity-50"
                />
                <Button
                    variant="primary"
                    size="icon"
                    icon="send"
                    onClick={handleSend}
                    disabled={!input.trim() || isGenerating || disabled}
                    title={t('tools.docs_reader.qa_send')}
                    aria-label={t('tools.docs_reader.qa_send')}
                    className="absolute right-2 bottom-2 p-1.5"
                />
            </div>
        </div>
    );
});

export default DocAiInput;
