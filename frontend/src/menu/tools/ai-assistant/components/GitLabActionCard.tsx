import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useOptionalAiAssistant } from '../../../../context/AiContext';
import Button from '../../../../components/Button';
import type { VyloActionPayload } from './AiActionCard';

export interface GitLabActionCardProps {
    readonly action: VyloActionPayload;
    readonly actionKey?: string;
    readonly onExecuted?: () => void;
}

export default function GitLabActionCard({ action, actionKey, onExecuted }: GitLabActionCardProps) {
    const { t } = useTranslation();
    const ai = useOptionalAiAssistant();

    const persistentState = actionKey && ai?.actionStates ? ai.actionStates[actionKey] : undefined;
    const [localStatus, setLocalStatus] = useState<'proposed' | 'executing' | 'success' | 'failed' | 'cancelled'>('proposed');
    const [localFeedback, setLocalFeedback] = useState<string>('');
    const [webUrl, setWebUrl] = useState<string>('');
    const [isEditing, setIsEditing] = useState<boolean>(false);
    const [draftComment, setDraftComment] = useState<string>(action.params?.comment || '');

    const status = persistentState?.status || localStatus;
    const feedbackMessage = persistentState?.message ?? localFeedback;

    const updateStatus = (
        newStatus: 'proposed' | 'executing' | 'success' | 'failed' | 'cancelled',
        msg: string = '',
        url: string = ''
    ) => {
        setLocalStatus(newStatus);
        setLocalFeedback(msg);
        if (url) setWebUrl(url);
        if (actionKey && ai?.setActionState) {
            ai.setActionState(actionKey, { status: newStatus, message: msg });
        }
    };

    const repo = action.params?.repo || '';
    const targetId = action.target || '';
    const isMR = action.action === 'comment_mr';

    const handleExecute = async () => {
        updateStatus('executing');
        try {
            const api = (window as any).pywebview?.api;
            if (!api?.execute_gitlab_action) {
                updateStatus('failed', t('tools.gitlab.cli_not_ready', 'GitLab API is not ready.'));
                return;
            }

            const res = await api.execute_gitlab_action(
                action.action,
                repo,
                targetId,
                { comment: draftComment }
            );

            if (res?.status === 'success') {
                updateStatus('success', t('tools.gitlab.comment_sent', 'Posted to GitLab'), res.web_url || '');
                onExecuted?.();
            } else {
                const errMsg = res?.args?.e || res?.message || t('backend.gitlab.comment_failed', 'Failed to post comment.');
                updateStatus('failed', errMsg);
            }
        } catch (err: any) {
            updateStatus('failed', err?.message || String(err));
        }
    };

    const handleDiscard = () => {
        updateStatus('cancelled', t('tools.gitlab.discarded', 'Action discarded.'));
    };

    const handleOpenWeb = () => {
        if (!webUrl) return;
        const api = (window as any).pywebview?.api;
        if (api?.open_external_url) {
            api.open_external_url(webUrl);
        } else {
            window.open(webUrl, '_blank', 'noopener,noreferrer');
        }
    };

    return (
        <div
            data-testid="gitlab-action-card"
            className="my-2.5 glass-card rounded-lg border-orange-500/30 overflow-hidden shadow-xs transition-all"
        >
            {/* Header */}
            <div className="flex items-center justify-between px-3.5 py-2.5 bg-orange-500/10 dark:bg-orange-500/15 border-b border-orange-500/20">
                <div className="flex items-center gap-2 min-w-0">
                    <span className="flex items-center justify-center w-6 h-6 rounded-md bg-orange-500 text-white font-bold text-xs shrink-0">
                        <svg className="w-3.5 h-3.5 fill-current" viewBox="0 0 24 24">
                            <path d="M22.65 14.39L20 6.21a.73.73 0 0 0-.27-.37.76.76 0 0 0-.46-.14.78.78 0 0 0-.44.13.73.73 0 0 0-.27.38l-1.9 5.86H7.34l-1.9-5.86a.73.73 0 0 0-.27-.38.78.78 0 0 0-.44-.13.76.76 0 0 0-.46.14.73.73 0 0 0-.27.37l-2.65 8.18a.69.69 0 0 0 .25.77l10.15 7.38a.74.74 0 0 0 .88 0l10.15-7.38a.69.69 0 0 0 .27-.77z" />
                        </svg>
                    </span>
                    <div className="flex items-center gap-1.5 truncate">
                        <span className="text-xs font-semibold text-slate-800 dark:text-slate-200">
                            {isMR ? `MR !${targetId}` : `Issue #${targetId}`}
                        </span>
                        {repo && (
                            <span className="text-xs text-slate-500 dark:text-slate-400 truncate max-w-[180px]">
                                ({repo})
                            </span>
                        )}
                    </div>
                </div>

                {/* Status Badge */}
                <div>
                    {status === 'proposed' && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-medium bg-amber-500/10 text-amber-600 dark:bg-amber-500/20 dark:text-amber-400 border border-amber-500/20">
                            {t('tools.gitlab.review_required', 'Action Proposal')}
                        </span>
                    )}
                    {status === 'executing' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-medium bg-primary/10 text-primary dark:bg-primary/20 border border-primary/20">
                            <span className="material-symbols-outlined text-[12px] animate-spin">progress_activity</span>
                            {t('tools.gitlab.sending', 'Sending...')}
                        </span>
                    )}
                    {status === 'success' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-medium bg-emerald-500/10 text-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-400 border border-emerald-500/20 dark:border-emerald-500/30">
                            <span className="material-symbols-outlined text-[12px]">check</span>
                            {t('tools.gitlab.comment_sent', 'Posted to GitLab')}
                        </span>
                    )}
                    {status === 'failed' && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-medium bg-rose-500/10 text-rose-600 dark:bg-rose-500/20 dark:text-rose-400 border border-rose-500/20">
                            <span className="material-symbols-outlined text-[12px]">error</span>
                            {t('backend.common.failed', 'Failed')}
                        </span>
                    )}
                    {status === 'cancelled' && (
                        <span className="inline-flex items-center px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-medium bg-slate-500/10 text-slate-600 dark:text-slate-400 border border-slate-500/20">
                            {t('tools.gitlab.discarded', 'Discarded')}
                        </span>
                    )}
                </div>
            </div>

            {/* Content Body */}
            <div className="p-3">
                {status === 'proposed' && (
                    <div>
                        <div className="flex items-center justify-between mb-1.5">
                            <span className="text-xs font-medium text-slate-500 dark:text-slate-400">
                                {t('tools.gitlab.comment_preview', 'Comment Preview')}
                            </span>
                            <Button
                                variant="ghost"
                                size="sm"
                                icon={isEditing ? 'visibility' : 'edit'}
                                onClick={() => setIsEditing(!isEditing)}
                                className="px-2 py-0.5 text-xs text-primary hover:underline"
                            >
                                {isEditing ? t('tools.gitlab.preview', 'Preview') : t('tools.gitlab.edit_comment', 'Edit')}
                            </Button>
                        </div>

                        {isEditing ? (
                            <textarea
                                value={draftComment}
                                onChange={(e) => setDraftComment(e.target.value)}
                                rows={4}
                                aria-label={t('tools.gitlab.comment_preview', 'Comment Preview')}
                                className="w-full text-xs font-mono p-2.5 rounded-md border border-slate-200/80 dark:border-white/[0.09] bg-white/70 dark:bg-white/[0.04] text-slate-800 dark:text-slate-200 focus:outline-hidden focus:ring-1 focus:ring-primary"
                            />
                        ) : (
                            <div className="p-2.5 rounded-md bg-slate-100/70 dark:bg-white/[0.03] border border-slate-200/70 dark:border-white/[0.07] text-xs font-mono whitespace-pre-wrap text-slate-700 dark:text-slate-300 max-h-36 overflow-y-auto">
                                {draftComment || <span className="italic text-slate-400">{t('tools.gitlab.empty_comment', 'No comment draft')}</span>}
                            </div>
                        )}

                        {/* Buttons (Human-in-the-Loop) */}
                        <div className="mt-3 flex items-center justify-end gap-2">
                            <Button
                                variant="ghost"
                                size="sm"
                                onClick={handleDiscard}
                            >
                                {t('tools.gitlab.discard', 'Discard')}
                            </Button>
                            <Button
                                variant="primary"
                                size="sm"
                                icon="send"
                                onClick={handleExecute}
                                disabled={!draftComment.trim()}
                            >
                                {t('tools.gitlab.send_comment', 'Send to GitLab')}
                            </Button>
                        </div>
                    </div>
                )}

                {status === 'executing' && (
                    <div className="py-2 text-center text-xs text-slate-500 dark:text-slate-400">
                        {t('tools.gitlab.sending', 'Sending...')}
                    </div>
                )}

                {status === 'success' && (
                    <div className="space-y-2">
                        <p className="text-xs text-emerald-600 dark:text-emerald-400 font-medium">
                            {feedbackMessage || t('tools.gitlab.comment_sent', 'Posted to GitLab')}
                        </p>
                        {webUrl && (
                            <Button
                                variant="ghost"
                                size="sm"
                                icon="open_in_new"
                                onClick={handleOpenWeb}
                                className="px-0 text-primary hover:bg-transparent hover:underline"
                            >
                                {t('tools.gitlab.open_web', 'Open in GitLab')}
                            </Button>
                        )}
                    </div>
                )}

                {status === 'failed' && (
                    <div className="space-y-2">
                        <p className="text-xs text-rose-600 dark:text-rose-400 font-medium">
                            {feedbackMessage}
                        </p>
                        <Button
                            variant="ghost"
                            size="sm"
                            icon="refresh"
                            onClick={() => updateStatus('proposed')}
                            className="px-0 text-primary hover:bg-transparent hover:underline"
                        >
                            {t('tools.terminal.reconnect', 'Restart Session')}
                        </Button>
                    </div>
                )}

                {status === 'cancelled' && (
                    <p className="text-xs text-slate-400 dark:text-slate-500 italic">
                        {feedbackMessage || t('tools.gitlab.discarded', 'Discarded')}
                    </p>
                )}
            </div>
        </div>
    );
}
