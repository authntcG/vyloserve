export interface ApachePortsApi {
    readonly get_apache_ports_status?: () => Promise<{
        readonly status?: string;
        readonly data?: {
            readonly https?: { readonly status?: string };
            readonly http?: { readonly status?: string };
        };
    }>;
}

/**
 * Resolves the active Apache protocol ('http' or 'https') by querying port status.
 * Defaults to 'https' if status cannot be determined or HTTPS is listening.
 */
export async function resolveApacheProtocol(api?: ApachePortsApi | null): Promise<'http' | 'https'> {
    if (!api?.get_apache_ports_status) return 'https';
    try {
        const portsRes = await api.get_apache_ports_status();
        if (portsRes?.status === 'success' && portsRes.data?.https?.status === 'listening') {
            return 'https';
        }
        if (portsRes?.status === 'success' && portsRes.data?.http?.status === 'listening') {
            return 'http';
        }
        return 'https';
    } catch {
        return 'https';
    }
}
