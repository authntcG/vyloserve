import { describe, it, expect, vi } from 'vitest';
import { resolveApacheProtocol } from '../../src/utils/protocol';

describe('resolveApacheProtocol', () => {
    it('returns https when api or get_apache_ports_status is missing', async () => {
        expect(await resolveApacheProtocol(undefined)).toBe('https');
        expect(await resolveApacheProtocol({})).toBe('https');
    });

    it('returns https when https port is listening', async () => {
        const api = {
            get_apache_ports_status: vi.fn().mockResolvedValue({
                status: 'success',
                data: { https: { status: 'listening' }, http: { status: 'listening' } },
            }),
        };
        expect(await resolveApacheProtocol(api)).toBe('https');
    });

    it('returns http when only http port is listening', async () => {
        const api = {
            get_apache_ports_status: vi.fn().mockResolvedValue({
                status: 'success',
                data: { https: { status: 'closed' }, http: { status: 'listening' } },
            }),
        };
        expect(await resolveApacheProtocol(api)).toBe('http');
    });

    it('falls back to https when api rejects or returns unexpected status', async () => {
        const errorApi = {
            get_apache_ports_status: vi.fn().mockRejectedValue(new Error('ipc down')),
        };
        const failedApi = {
            get_apache_ports_status: vi.fn().mockResolvedValue({ status: 'error' }),
        };
        expect(await resolveApacheProtocol(errorApi)).toBe('https');
        expect(await resolveApacheProtocol(failedApi)).toBe('https');
    });
});
