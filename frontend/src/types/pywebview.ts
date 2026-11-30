export interface ApiResponse<T = unknown> {
    status: string;
    message?: string;
    args?: Record<string, unknown>;
    data?: T;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    [key: string]: any;
}

export interface PywebviewApi {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    [method: string]: (...args: any[]) => Promise<any>;
}

declare global {
    interface Window {
        pywebview?: {
            api?: PywebviewApi;
        };
    }
}

export function getPywebviewApi(): PywebviewApi | undefined {
    if (typeof window === 'undefined') return undefined;
    return window.pywebview?.api;
}
