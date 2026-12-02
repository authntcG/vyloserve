import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useOptionalAiAssistant } from '../../../../context/AiContext';
import Button from '../../../../components/Button';

export interface VyloActionPayload {
    service: 'apache' | 'php' | 'database' | 'gitlab';
    action: 'start' | 'stop' | 'restart' | 'switch_version' | 'start_all' | 'stop_all' | 'comment_issue' | 'comment_mr' | 'create_issue';
    target?: string;
    params?: {
        repo?: string;
        comment?: string;
        title?: string;
        description?: string;
    };
    label?: string;
}

interface AiActionCardProps {
    readonly action: VyloActionPayload;
    readonly actionKey?: string;
    readonly onExecuted?: () => void;
}

async function dispatchApacheAction(api: any, action: VyloActionPayload) {
    if (action.action === 'start' || action.action === 'start_all') {
        return await api.start_apache_server();
    }
    if (action.action === 'stop' || action.action === 'stop_all') {
        return await api.stop_apache_server();
    }
    if (action.action === 'restart') {
        return await api.restart_apache_server();
    }
    if (action.action === 'switch_version' && action.target) {
        return await api.set_apache_active_version(action.target);
    }
    return null;
}

async function dispatchPhpAction(api: any, action: VyloActionPayload) {
    const hasTarget = Boolean(action.target && action.target !== 'all');
    if (action.action === 'start' || action.action === 'start_all') {
        return hasTarget ? await api.start_php(action.target) : await api.start_service('php');
    }
    if (action.action === 'stop' || action.action === 'stop_all') {
        return hasTarget ? await api.stop_php(action.target) : await api.stop_service('php');
    }
    return null;
}

async function dispatchDatabaseAction(api: any, action: VyloActionPayload) {
    const hasTarget = Boolean(action.target && action.target !== 'all');
    if (action.action === 'start' || action.action === 'start_all') {
        return hasTarget ? await api.start_database(action.target) : await api.start_service('database');
    }
    if (action.action === 'stop' || action.action === 'stop_all') {
        return hasTarget ? await api.stop_database(action.target) : await api.stop_service('database');
    }
    return null;
}

async function executeActionPayload(api: any, action: VyloActionPayload) {
    if (action.service === 'apache') {
        return await dispatchApacheAction(api, action);
    }
    if (action.service === 'php') {
        return await dispatchPhpAction(api, action);
    }
    if (action.service === 'database') {
        return await dispatchDatabaseAction(api, action);
    }
    return null;
}

export default function AiActionCard({ action, actionKey, onExecuted }: AiActionCardProps) {
    const { t } = useTranslation();
    const ai = useOptionalAiAssistant();

    const persistentState = actionKey && ai?.actionStates ? ai.actionStates[actionKey] : undefined;
    const [localStatus, setLocalStatus] = useState<'proposed' | 'executing' | 'success' | 'failed' | 'cancelled'>('proposed');
    const [localFeedback, setLocalFeedback] = useState<string>('');

    const status = persistentState?.status || localStatus;
    const feedbackMessage = persistentState?.message ?? localFeedback;

    const updateStatus = (newStatus: 'proposed' | 'executing' | 'success' | 'failed' | 'cancelled', msg: string = '') => {
        setLocalStatus(newStatus);
        setLocalFeedback(msg);
        if (actionKey && ai?.setActionState) {
            ai.setActionState(actionKey, { status: newStatus, message: msg });
        }
    };

    // Service meta
    const serviceMetaMap: Record<string, { name: string; icon: string; color: string }> = {
        apache: {
            name: t('ai.action_service_apache', 'Apache HTTP Server'),
            icon: 'dns',
            color: 'text-sky-500 bg-sky-500/10 dark:bg-sky-500/20 border-sky-500/20 dark:border-sky-500/30',
        },
        php: {
            name: t('ai.action_service_php', 'PHP Engine'),
            icon: 'code',
            color: 'text-primary bg-primary/10 dark:bg-primary/20 border-primary/20 dark:border-primary/30',
        },
        database: {
            name: t('ai.action_service_database', 'Database Engine'),
            icon: 'database',
            color: 'text-amber-600 dark:text-amber-500 bg-amber-500/10 dark:bg-amber-500/20 border-amber-500/20 dark:border-amber-500/30',
        },
        gitlab: {
            name: t('tools.gitlab.title', 'GitLab Integration'),
            icon: 'integration_instructions',
            color: 'text-orange-500 bg-orange-500/10 dark:bg-orange-500/20 border-orange-500/20 dark:border-orange-500/30',
        },
    };
    const serviceMeta = serviceMetaMap[action.service] || {
        name: action.service,
        icon: 'settings',
        color: 'text-slate-500 bg-slate-500/10 border-slate-500/20',
    };

    // Action label
    const actionLabelMap: Record<string, string> = {
        start: t('ai.action_type_start', 'Start Service'),
        stop: t('ai.action_type_stop', 'Stop Service'),
        restart: t('ai.action_type_restart', 'Restart Service'),
        switch_version: t('ai.action_type_switch_version', 'Switch Version'),
        start_all: t('ai.action_type_start_all', 'Start All Services'),
        stop_all: t('ai.action_type_stop_all', 'Stop All Services'),
        comment_issue: t('tools.gitlab.send_comment', 'Send to GitLab'),
        comment_mr: t('tools.gitlab.send_comment', 'Send to GitLab'),
        create_issue: t('tools.gitlab.create_issue', 'Create Issue'),
    };
    const actionLabel = actionLabelMap[action.action] || action.action;

    const handleExecute = async () => {
        updateStatus('executing');

        try {
            const api = (window as any).pywebview?.api;
            if (!api) {
                updateStatus('failed', 'Desktop API bridge is not connected.');
                return;
            }

            const res = await executeActionPayload(api, action);

            if (res?.status === 'success') {
                const msg = res.message ? t(res.message, res.args || {}) : t('ai.action_success', 'Action executed successfully.');
                const finalMsg = typeof msg === 'string' ? msg : t('ai.action_success', 'Action executed successfully.');
                updateStatus('success', finalMsg);

                // Broadcast ke listener modul spesifik (apache, php, database) dan dashboard/sidebar
                const isStarting = action.action === 'start' || action.action === 'start_all';
                window.dispatchEvent(new CustomEvent('service_status_changed', {
                    detail: { service: action.service, running: isStarting }
                }));
                window.dispatchEvent(new CustomEvent('service_status_changed', {
                    detail: { service: 'all' }
                }));
                window.dispatchEvent(new CustomEvent('vylo_service_change'));
                if (onExecuted) onExecuted();
            } else {
                const errMsg = res?.message ? t(res.message, res.args || {}) : t('ai.action_failed', 'Action execution failed.');
                const finalErr = typeof errMsg === 'string' ? errMsg : t('ai.action_failed', 'Action execution failed.');
                updateStatus('failed', finalErr);
            }
        } catch (err: any) {
            updateStatus('failed', err?.message || t('ai.action_failed', 'Action execution failed.'));
        }
    };

    const handleCancel = () => {
        updateStatus('cancelled');
    };

    return (
        <div className="my-2.5 glass-card rounded-lg p-3 shadow-xs text-xs select-none box-border w-full transition-colors">
            {/* Header */}
            <div className="flex items-center justify-between gap-2 mb-2 pb-2 border-b border-slate-200/80 dark:border-slate-700/60">
                <div className="flex items-center gap-2 min-w-0">
                    <div className={`w-6 h-6 rounded-md flex items-center justify-center shrink-0 border ${serviceMeta.color}`}>
                        <span className="material-symbols-outlined text-[15px]">{serviceMeta.icon}</span>
                    </div>
                    <div className="min-w-0">
                        <span className="font-semibold text-slate-800 dark:text-slate-100 truncate block">
                            {action.label || serviceMeta.name}
                        </span>
                    </div>
                </div>
                <div className="shrink-0 flex items-center gap-1.5">
                    <span className="px-2 py-0.5 rounded-full text-xs leading-tight whitespace-nowrap font-medium uppercase tracking-wider bg-slate-200/80 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border border-slate-300/60 dark:border-slate-700">
                        {actionLabel}
                    </span>
                    {action.target && action.target !== 'all' && (
                        <span className="px-1.5 py-0.5 rounded-md font-mono text-xs leading-tight whitespace-nowrap bg-primary/10 dark:bg-primary/20 text-primary border border-primary/20">
                            {action.target}
                        </span>
                    )}
                </div>
            </div>

            {/* Action State Feedback */}
            {status === 'success' && (
                <div className="flex items-center gap-2 p-2 rounded-lg bg-emerald-500/10 dark:bg-emerald-500/20 border border-emerald-500/20 dark:border-emerald-500/30 text-emerald-600 dark:text-emerald-400 text-xs font-medium">
                    <span className="material-symbols-outlined text-[16px]">check_circle</span>
                    <span>{feedbackMessage || t('ai.action_success', 'Action executed successfully.')}</span>
                </div>
            )}

            {status === 'failed' && (
                <div className="flex flex-col gap-1.5 p-2 rounded-lg bg-rose-500/10 dark:bg-rose-500/20 border border-rose-500/20 dark:border-rose-500/30 text-rose-700 dark:text-rose-300 text-xs">
                    <div className="flex items-start gap-1.5">
                        <span className="material-symbols-outlined text-[16px] text-rose-600 dark:text-rose-400 shrink-0 mt-0.5">error</span>
                        <span className="font-medium break-all">{feedbackMessage || t('ai.action_failed', 'Action execution failed.')}</span>
                    </div>
                    <div className="flex justify-end mt-1">
                        <Button
                            variant="danger"
                            size="sm"
                            onClick={handleExecute}
                            className="px-2 py-1 text-xs"
                        >
                            {t('settings.refresh', 'Coba Lagi')}
                        </Button>
                    </div>
                </div>
            )}

            {status === 'cancelled' && (
                <div className="flex items-center gap-1.5 p-1.5 rounded-lg bg-slate-100/80 dark:bg-white/[0.04] text-slate-500 dark:text-slate-400 text-xs">
                    <span className="material-symbols-outlined text-[15px]">block</span>
                    <span>{t('ai.action_cancelled', 'Action cancelled.')}</span>
                </div>
            )}

            {/* Confirmation Buttons (Proposed / Executing) */}
            {(status === 'proposed' || status === 'executing') && (
                <div className="flex items-center justify-between gap-2 pt-0.5">
                    <span className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-1">
                        <span className="material-symbols-outlined text-[13px] text-primary">touch_app</span>
                        <span>{t('ai.action_proposed_title', 'Proposed System Action')}</span>
                    </span>
                    <div className="flex items-center gap-1.5">
                        <Button
                            variant="ghost"
                            size="sm"
                            onClick={handleCancel}
                            disabled={status === 'executing'}
                            className="px-2.5 py-1 text-xs"
                        >
                            {t('ai.action_cancel', 'Cancel')}
                        </Button>
                        <Button
                            variant="primary"
                            size="sm"
                            icon="play_arrow"
                            loading={status === 'executing'}
                            disabled={status === 'executing'}
                            onClick={handleExecute}
                            className="px-3 py-1 text-xs"
                        >
                            {status === 'executing'
                                ? t('ai.action_executing', 'Executing...')
                                : t('ai.action_confirm', 'Confirm & Execute')}
                        </Button>
                    </div>
                </div>
            )}
        </div>
    );
}
