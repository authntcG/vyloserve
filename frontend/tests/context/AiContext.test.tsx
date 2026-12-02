import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, act, waitFor } from '@testing-library/react';
import React from 'react';
import { AiProvider, useAiAssistant, useAiConfig, useOptionalAiConfig, type AiMessage } from '../../src/context/AiContext';
import { useAiStream, useOptionalAiStream } from '../../src/context/AiStreamContext';
import AiChatMessage, { areAiChatMessagePropsEqual } from '../../src/menu/tools/ai-assistant/components/AiChatMessage';
import { ToastProvider } from '../../src/context/ToastContext';
import { AlertProvider } from '../../src/context/AlertContext';
import { mockPywebviewApi, resetPywebviewApi, dispatchAppEvent } from '../test-utils';

function ConsumerComponent() {
    const {
        messages,
        isGenerating,
        streamingText,
        enableAi,
        activeProvider,
        activeModel,
        docModel,
        effectiveDocModel,
        setDocModel,
        availableModels,
        isLoadingModels,
        accountTier,
        isCheckingTier,
        detectAccountTier,
        fetchAvailableModels,
        sendMessage,
        stopGenerating,
        setActiveModel,
        clearChat,
        actionStates,
        setActionState,
    } = useAiAssistant();

    return (
        <div>
            <span data-testid="enable-ai">{String(enableAi)}</span>
            <span data-testid="active-provider">{activeProvider}</span>
            <span data-testid="active-model">{activeModel}</span>
            <span data-testid="doc-model">{docModel}</span>
            <span data-testid="effective-doc-model">{effectiveDocModel}</span>
            <span data-testid="is-generating">{String(isGenerating)}</span>
            <span data-testid="streaming-text">{streamingText}</span>
            <span data-testid="message-count">{messages.length}</span>
            <span data-testid="models-count">{availableModels.length}</span>
            <span data-testid="is-loading-models">{String(isLoadingModels)}</span>
            <span data-testid="account-tier">{accountTier}</span>
            <span data-testid="is-checking-tier">{String(isCheckingTier)}</span>
            <span data-testid="action-state-m1">{actionStates['m1:0']?.status || 'none'}</span>
            {messages.map((m) => (
                <div key={m.id} data-testid="msg-item">
                    {m.role}: {m.content}
                </div>
            ))}
            <button type="button" onClick={() => sendMessage('Hello AI', 'dashboard')}>
                send-btn
            </button>
            <button type="button" onClick={stopGenerating}>
                stop-btn
            </button>
            <button type="button" onClick={() => setActiveModel('custom-model-x')}>
                switch-model-btn
            </button>
            <button type="button" onClick={() => setDocModel('gemini-3.5-pro')}>
                switch-doc-model-btn
            </button>
            <button type="button" onClick={clearChat}>
                clear-btn
            </button>
            <button type="button" onClick={() => fetchAvailableModels('gemini', 'valid-key', '', false)}>
                fetch-models-btn
            </button>
            <button type="button" onClick={() => detectAccountTier('gemini', 'valid-key')}>
                detect-tier-btn
            </button>
            <button type="button" onClick={() => setActionState('m1:0', { status: 'success' })}>
                set-action-btn
            </button>
        </div>
    );
}

function renderWithProviders(ui: React.ReactElement) {
    return render(
        <ToastProvider>
            <AlertProvider>
                <AiProvider>{ui}</AiProvider>
            </AlertProvider>
        </ToastProvider>
    );
}

describe('AiContext', () => {
    beforeEach(() => {
        mockPywebviewApi({
            ai_get_chat_history: vi.fn().mockResolvedValue({
                status: 'success',
                data: [{ id: 'm1', role: 'user', content: 'previous hi', timestamp: 1000 }],
            }),
            ai_send_message: vi.fn().mockResolvedValue({ status: 'success', message_id: 'msg_test_1' }),
            ai_abort_generation: vi.fn().mockResolvedValue({ status: 'success' }),
            ai_clear_chat_history: vi.fn().mockResolvedValue({ status: 'success' }),
            ai_get_server_context: vi.fn().mockResolvedValue({ status: 'success', data: 'Server status context' }),
            save_app_settings: vi.fn().mockResolvedValue({ status: 'success' }),
            ai_get_available_models: vi.fn().mockResolvedValue({
                status: 'success',
                data: [
                    { value: 'gemini-3.5-flash-lite', label: 'Gemini 3.5 Flash Lite' },
                    { value: 'gemini-3.8-flash', label: 'Gemini 3.8 Flash' },
                ],
            }),
            ai_detect_account_tier: vi.fn().mockResolvedValue({
                status: 'success',
                tier: 'free',
                is_pro: false,
                label: 'ai.tier_free',
            }),
            ai_get_action_states: vi.fn().mockResolvedValue({
                status: 'success',
                data: {},
            }),
            ai_save_action_states: vi.fn().mockResolvedValue({
                status: 'success',
            }),
        });
    });

    afterEach(() => {
        resetPywebviewApi();
    });

    it('throws error when useAiAssistant is used outside AiProvider', () => {
        const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
        expect(() => render(<ConsumerComponent />)).toThrow(
            'useAiAssistant must be used within an AiProvider'
        );
        consoleError.mockRestore();
    });

    it('throws error when useAiConfig or useAiStream is used outside AiProvider and optional hooks return null', () => {
        const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
        function ConfigBad() {
            useAiConfig();
            return null;
        }
        function StreamBad() {
            useAiStream();
            return null;
        }
        function OptionalGood() {
            const cfg = useOptionalAiConfig();
            const stream = useOptionalAiStream();
            return <span data-testid="opt-null">{`${cfg === null}-${stream === null}`}</span>;
        }

        expect(() => render(<ConfigBad />)).toThrow('useAiConfig must be used within an AiProvider');
        expect(() => render(<StreamBad />)).toThrow('useAiStream must be used within an AiProvider');
        render(<OptionalGood />);
        expect(screen.getByTestId('opt-null')).toHaveTextContent('true-true');
        consoleError.mockRestore();
    });

    it('loads chat history on mount', async () => {
        renderWithProviders(<ConsumerComponent />);

        await waitFor(() => {
            expect(screen.getByTestId('message-count')).toHaveTextContent('1');
        });
        expect(screen.getByText('user: previous hi')).toBeInTheDocument();
    });

    it('updates state in response to vylo_ai_settings_changed event', async () => {
        renderWithProviders(<ConsumerComponent />);

        act(() => {
            dispatchAppEvent('vylo_ai_settings_changed', {
                enable_ai_assistant: false,
                ai_provider: 'groq',
                ai_model: 'llama-3.3-70b-versatile',
                ai_api_key: 'gsk-key',
            });
        });

        expect(screen.getByTestId('enable-ai')).toHaveTextContent('false');
        expect(screen.getByTestId('active-provider')).toHaveTextContent('groq');
        expect(screen.getByTestId('active-model')).toHaveTextContent('llama-3.3-70b-versatile');
    });

    it('sends message, updates user message in state immediately (optimistic UI), and sets isGenerating', async () => {
        renderWithProviders(<ConsumerComponent />);

        fireEvent.click(screen.getByText('send-btn'));

        // Optimistic UI: user message is rendered in the DOM immediately (0ms latency)
        expect(screen.getByText('user: Hello AI')).toBeInTheDocument();

        await waitFor(() => {
            expect(screen.getByTestId('is-generating')).toHaveTextContent('true');
        });
        expect(window.pywebview!.api!.ai_send_message).toHaveBeenCalledWith(
            'Hello AI',
            'Server status context',
            expect.any(String),
            expect.any(String)
        );
    });

    it('handles streaming chunks and finalizes assistant message on is_done', async () => {
        renderWithProviders(<ConsumerComponent />);

        fireEvent.click(screen.getByText('send-btn'));

        await waitFor(() => {
            expect(screen.getByTestId('is-generating')).toHaveTextContent('true');
        });

        // Emit first chunk
        act(() => {
            dispatchAppEvent('vylo_ai_chunk', {
                chunk: 'First ',
                is_done: false,
                message_id: 'msg_test_1',
            });
        });
        expect(screen.getByTestId('streaming-text')).toHaveTextContent('First');

        // Emit second chunk
        act(() => {
            dispatchAppEvent('vylo_ai_chunk', {
                chunk: 'chunk!',
                is_done: false,
                message_id: 'msg_test_1',
            });
        });
        expect(screen.getByTestId('streaming-text')).toHaveTextContent('First chunk!');

        // Emit completion
        act(() => {
            dispatchAppEvent('vylo_ai_chunk', {
                chunk: '',
                is_done: true,
                message_id: 'msg_test_1',
            });
        });

        expect(screen.getByTestId('is-generating')).toHaveTextContent('false');
        expect(screen.getByTestId('streaming-text')).toHaveTextContent('');
        expect(screen.getByText('assistant: First chunk!')).toBeInTheDocument();
    });

    it('stops generation via stopGenerating', async () => {
        renderWithProviders(<ConsumerComponent />);

        fireEvent.click(screen.getByText('stop-btn'));

        await waitFor(() => {
            expect(window.pywebview!.api!.ai_abort_generation).toHaveBeenCalledTimes(1);
        });
    });

    it('switches model and saves it to app settings', async () => {
        renderWithProviders(<ConsumerComponent />);

        fireEvent.click(screen.getByText('switch-model-btn'));

        await waitFor(() => {
            expect(screen.getByTestId('active-model')).toHaveTextContent('custom-model-x');
        });
        expect(window.pywebview!.api!.save_app_settings).toHaveBeenCalledWith({
            ai_model: 'custom-model-x',
        });
    });

    it('fetches dynamic models and updates availableModels', async () => {
        renderWithProviders(<ConsumerComponent />);

        fireEvent.click(screen.getByText('fetch-models-btn'));

        await waitFor(() => {
            expect(screen.getByTestId('models-count')).toHaveTextContent('2');
        });
        expect(window.pywebview!.api!.ai_get_available_models).toHaveBeenCalledWith(
            'gemini',
            'valid-key',
            '',
            ''
        );
    });

    it('detects account tier and updates accountTier state', async () => {
        renderWithProviders(<ConsumerComponent />);

        fireEvent.click(screen.getByText('detect-tier-btn'));

        await waitFor(() => {
            expect(screen.getByTestId('account-tier')).toHaveTextContent('free');
        });
        expect(window.pywebview!.api!.ai_detect_account_tier).toHaveBeenCalledWith(
            'gemini',
            'valid-key',
            'http://localhost:11434/v1'
        );
    });

    it('falls back to cached or default models if fetch fails', async () => {
        (window.pywebview!.api!.ai_get_available_models as any).mockResolvedValueOnce({
            status: 'error',
            message: 'backend.ai.fetch_models_failed',
            args: { e: 'Network error' },
        });

        renderWithProviders(<ConsumerComponent />);

        fireEvent.click(screen.getByText('fetch-models-btn'));

        await waitFor(() => {
            expect(Number(screen.getByTestId('models-count').textContent)).toBeGreaterThan(0);
        });
    });

    it('manages action states and syncs with backend and localStorage', async () => {
        renderWithProviders(<ConsumerComponent />);

        expect(screen.getByTestId('action-state-m1')).toHaveTextContent('none');

        fireEvent.click(screen.getByText('set-action-btn'));

        await waitFor(() => {
            expect(screen.getByTestId('action-state-m1')).toHaveTextContent('success');
        });
        expect(window.pywebview!.api!.ai_save_action_states).toHaveBeenCalledWith({
            'm1:0': { status: 'success' },
        });
        expect(localStorage.getItem('vylo_ai_action_states')).toBe(JSON.stringify({ 'm1:0': { status: 'success' } }));

        // Clear chat also clears action states
        fireEvent.click(screen.getByText('clear-btn'));
        const deleteBtn = await screen.findByRole('button', { name: /delete/i });
        fireEvent.click(deleteBtn);

        await waitFor(() => {
            expect(screen.getByTestId('action-state-m1')).toHaveTextContent('none');
            expect(localStorage.getItem('vylo_ai_action_states')).toBeNull();
        });
    });

    it('manages docModel, effectiveDocModel, and resets docModel on provider change event', async () => {
        renderWithProviders(<ConsumerComponent />);

        await waitFor(() => {
            expect(screen.getByTestId('active-model')).not.toHaveTextContent('');
        });

        // Initially docModel is empty, so effectiveDocModel falls back to activeModel
        expect(screen.getByTestId('doc-model')).toHaveTextContent('');
        expect(screen.getByTestId('effective-doc-model')).toHaveTextContent(
            screen.getByTestId('active-model').textContent || ''
        );

        // Switching doc model updates docModel & saves ai_doc_model
        fireEvent.click(screen.getByText('switch-doc-model-btn'));
        await waitFor(() => {
            expect(screen.getByTestId('doc-model')).toHaveTextContent('gemini-3.5-pro');
            expect(screen.getByTestId('effective-doc-model')).toHaveTextContent('gemini-3.5-pro');
        });
        expect(window.pywebview!.api!.save_app_settings).toHaveBeenCalledWith({
            ai_doc_model: 'gemini-3.5-pro',
        });

        // Provider change event without ai_doc_model resets docModel to empty
        act(() => {
            dispatchAppEvent('vylo_ai_settings_changed', {
                ai_provider: 'ollama',
                ai_model: 'llama3:latest',
            });
        });

        await waitFor(() => {
            expect(screen.getByTestId('active-provider')).toHaveTextContent('ollama');
            expect(screen.getByTestId('doc-model')).toHaveTextContent('');
            expect(screen.getByTestId('effective-doc-model')).toHaveTextContent('llama3:latest');
        });
    });

    it('does not re-render useAiConfig consumers when streamingText updates on token chunks', async () => {
        const onConfigCommit = vi.fn();
        function ConfigOnlyConsumer() {
            const { enableAi } = useAiConfig();
            React.useEffect(() => {
                onConfigCommit();
            });
            return <span data-testid="config-enable-ai">{String(enableAi)}</span>;
        }

        function StreamOnlyConsumer() {
            const { streamingText, sendMessage } = useAiStream();
            return (
                <div>
                    <span data-testid="stream-only-text">{streamingText}</span>
                    <button type="button" onClick={() => sendMessage('Hello', 'dashboard')}>
                        stream-send-btn
                    </button>
                </div>
            );
        }

        renderWithProviders(
            <>
                <ConfigOnlyConsumer />
                <StreamOnlyConsumer />
            </>
        );

        await waitFor(() => {
            expect(window.pywebview!.api!.ai_get_chat_history).toHaveBeenCalled();
        });

        const rendersBeforeStream = onConfigCommit.mock.calls.length;

        fireEvent.click(screen.getByText('stream-send-btn'));
        await waitFor(() => {
            expect(window.pywebview!.api!.ai_send_message).toHaveBeenCalled();
        });

        act(() => {
            dispatchAppEvent('vylo_ai_chunk', { chunk: 'Token 1 ', is_done: false, message_id: 'msg_test_1' });
        });
        act(() => {
            dispatchAppEvent('vylo_ai_chunk', { chunk: 'Token 2 ', is_done: false, message_id: 'msg_test_1' });
        });
        act(() => {
            dispatchAppEvent('vylo_ai_chunk', { chunk: 'Token 3', is_done: false, message_id: 'msg_test_1' });
        });

        expect(screen.getByTestId('stream-only-text')).toHaveTextContent('Token 1 Token 2 Token 3');
        expect(onConfigCommit).toHaveBeenCalledTimes(rendersBeforeStream);
    });

    it('stabilizes streamingTimestamp once when stream starts instead of updating Date.now() per chunk', async () => {
        let fakeClock = 10000;
        const nowSpy = vi.spyOn(Date, 'now').mockImplementation(() => {
            fakeClock += 100;
            return fakeClock;
        });

        try {
            function StreamTimestampConsumer() {
                const { streamingText, streamingTimestamp, isGenerating, sendMessage } = useAiStream();
                return (
                    <div>
                        <span data-testid="ts-value">{streamingTimestamp}</span>
                        <span data-testid="ts-generating">{String(isGenerating)}</span>
                        <span data-testid="ts-text">{streamingText}</span>
                        <button type="button" onClick={() => sendMessage('Check timestamp', 'dashboard')}>
                            ts-send-btn
                        </button>
                    </div>
                );
            }

            renderWithProviders(<StreamTimestampConsumer />);

            fireEvent.click(screen.getByText('ts-send-btn'));
            await waitFor(() => {
                expect(screen.getByTestId('ts-generating')).toHaveTextContent('true');
            });

            const initialStreamTs = screen.getByTestId('ts-value').textContent;
            expect(Number(initialStreamTs)).toBeGreaterThan(0);

            act(() => {
                dispatchAppEvent('vylo_ai_chunk', { chunk: 'Part A ', is_done: false, message_id: 'msg_test_1' });
            });
            expect(screen.getByTestId('ts-value')).toHaveTextContent(initialStreamTs!);

            act(() => {
                dispatchAppEvent('vylo_ai_chunk', { chunk: 'Part B', is_done: false, message_id: 'msg_test_1' });
            });
            expect(screen.getByTestId('ts-value')).toHaveTextContent(initialStreamTs!);

            act(() => {
                dispatchAppEvent('vylo_ai_chunk', { chunk: '', is_done: true, message_id: 'msg_test_1' });
            });
            expect(screen.getByTestId('ts-value')).toHaveTextContent('0');
        } finally {
            nowSpy.mockRestore();
        }
    });

    it('re-renders AiChatMessage when sources or usage changes in areAiChatMessagePropsEqual', () => {
        const baseMessage: AiMessage = {
            id: 'msg_memo_1',
            role: 'assistant',
            content: 'Apache is running.',
            model: 'gemini-3.5-flash-lite',
            provider: 'gemini',
            timestamp: 123456,
        };

        // Unchanged message references should skip re-render
        expect(areAiChatMessagePropsEqual({ message: baseMessage }, { message: { ...baseMessage } })).toBe(true);

        // Changing sources must invalidate memoization
        const withSources: AiMessage = {
            ...baseMessage,
            sources: [{ type: 'doc', label: 'Apache Guide' }],
        };
        expect(areAiChatMessagePropsEqual({ message: baseMessage }, { message: withSources })).toBe(false);

        // Changing usage must invalidate memoization
        const withUsage: AiMessage = {
            ...baseMessage,
            usage: { prompt_tokens: 10, completion_tokens: 20, total_tokens: 30 },
        };
        expect(areAiChatMessagePropsEqual({ message: baseMessage }, { message: withUsage })).toBe(false);

        // DOM check: rerendering with new sources displays citation badge
        const { rerender } = render(
            <ToastProvider>
                <AlertProvider>
                    <AiChatMessage message={baseMessage} />
                </AlertProvider>
            </ToastProvider>
        );
        expect(screen.queryByText('Apache Guide')).not.toBeInTheDocument();

        rerender(
            <ToastProvider>
                <AlertProvider>
                    <AiChatMessage message={withSources} />
                </AlertProvider>
            </ToastProvider>
        );
        expect(screen.getByText('Apache Guide')).toBeInTheDocument();
    });

    describe('floatingRatio persistence and legacy migration', () => {
        const originalInnerWidth = window.innerWidth;
        const originalInnerHeight = window.innerHeight;

        beforeEach(() => {
            localStorage.removeItem('vylo_ai_floating_pos');
        });

        afterEach(() => {
            localStorage.removeItem('vylo_ai_floating_pos');
            Object.defineProperty(window, 'innerWidth', { value: originalInnerWidth, configurable: true, writable: true });
            Object.defineProperty(window, 'innerHeight', { value: originalInnerHeight, configurable: true, writable: true });
        });

        function RatioConsumer() {
            const { floatingRatio, setFloatingRatio } = useAiConfig();
            return (
                <div>
                    <span data-testid="floating-ratio">{JSON.stringify(floatingRatio)}</span>
                    <button type="button" onClick={() => setFloatingRatio({ rx: 0.25, ry: 0.5 })}>
                        set-ratio-valid
                    </button>
                    <button type="button" onClick={() => setFloatingRatio({ rx: 1.5, ry: -0.2 })}>
                        set-ratio-clamped
                    </button>
                </div>
            );
        }

        it('defaults floatingRatio to { rx: 1, ry: 1 } when localStorage is empty or corrupt', () => {
            const { unmount } = renderWithProviders(<RatioConsumer />);
            expect(JSON.parse(screen.getByTestId('floating-ratio').textContent || '{}')).toEqual({ rx: 1, ry: 1 });
            unmount();

            localStorage.setItem('vylo_ai_floating_pos', '{bad-json');
            renderWithProviders(<RatioConsumer />);
            expect(JSON.parse(screen.getByTestId('floating-ratio').textContent || '{}')).toEqual({ rx: 1, ry: 1 });
        });

        it('migrates legacy { x, y } pixel format in localStorage to normalized floatingRatio and persists it once', async () => {
            Object.defineProperty(window, 'innerWidth', { value: 1000, configurable: true, writable: true });
            Object.defineProperty(window, 'innerHeight', { value: 700, configurable: true, writable: true });
            localStorage.setItem('vylo_ai_floating_pos', JSON.stringify({ x: 936, y: 636 }));

            renderWithProviders(<RatioConsumer />);
            expect(JSON.parse(screen.getByTestId('floating-ratio').textContent || '{}')).toEqual({ rx: 1, ry: 1 });
            await waitFor(() => {
                expect(JSON.parse(localStorage.getItem('vylo_ai_floating_pos') || '{}')).toEqual({ rx: 1, ry: 1 });
            });
        });

        it('falls back to default 1280x800 viewport when migrating legacy { x, y } during transient < 300px bootstrap', () => {
            Object.defineProperty(window, 'innerWidth', { value: 200, configurable: true, writable: true });
            Object.defineProperty(window, 'innerHeight', { value: 200, configurable: true, writable: true });
            // Exact center of 1280x800: x = 16 + (1280 - 48 - 32) / 2 = 616, y = 16 + (800 - 48 - 32) / 2 = 376
            localStorage.setItem('vylo_ai_floating_pos', JSON.stringify({ x: 616, y: 376 }));

            renderWithProviders(<RatioConsumer />);
            expect(JSON.parse(screen.getByTestId('floating-ratio').textContent || '{}')).toEqual({ rx: 0.5, ry: 0.5 });
        });

        it('clamps and persists floatingRatio via setFloatingRatio', () => {
            renderWithProviders(<RatioConsumer />);

            fireEvent.click(screen.getByText('set-ratio-valid'));
            expect(JSON.parse(screen.getByTestId('floating-ratio').textContent || '{}')).toEqual({ rx: 0.25, ry: 0.5 });
            expect(JSON.parse(localStorage.getItem('vylo_ai_floating_pos') || '{}')).toEqual({ rx: 0.25, ry: 0.5 });

            fireEvent.click(screen.getByText('set-ratio-clamped'));
            expect(JSON.parse(screen.getByTestId('floating-ratio').textContent || '{}')).toEqual({ rx: 1, ry: 0 });
            expect(JSON.parse(localStorage.getItem('vylo_ai_floating_pos') || '{}')).toEqual({ rx: 1, ry: 0 });
        });
    });
});
