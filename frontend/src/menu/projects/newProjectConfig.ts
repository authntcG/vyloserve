import type { TFunction } from 'i18next';
import type { SelectOption } from '../../components/Select';

export type RuntimeEngineType = 'php' | 'node' | 'python' | 'go' | 'java';

export interface RuntimeStatusItem {
    installed: boolean;
    in_path?: boolean;
    version: string;
}

export type RuntimesInfoMap = Record<RuntimeEngineType, RuntimeStatusItem>;

export interface PhpVersionOption {
    readonly name: string;
    readonly version: string;
    readonly port?: number;
    readonly fastcgi_port?: number;
}

export interface DatabaseInstanceOption {
    readonly id: string;
    readonly name?: string;
    readonly engine: string;
    readonly port: number;
}

export interface FrameworkDetectApi {
    readonly detect_framework?: (path: string) => Promise<string | null>;
}

export const PROJECT_INPUT_CLASSES =
    'w-full bg-white/70 dark:bg-white/[0.04] border border-slate-200/80 dark:border-white/[0.09] text-slate-900 dark:text-slate-100 text-sm rounded-md focus:ring-1 focus:ring-primary focus:border-primary block p-2.5 outline-none transition-colors disabled:opacity-50 disabled:bg-slate-100/60 dark:disabled:bg-white/[0.02]';

export const DEFAULT_RUNTIMES_INFO: RuntimesInfoMap = {
    php: { installed: true, in_path: true, version: '' },
    node: { installed: false, in_path: false, version: '' },
    python: { installed: false, in_path: false, version: '' },
    go: { installed: false, in_path: false, version: '' },
    java: { installed: false, in_path: false, version: '' },
};

export const DEFAULT_FRAMEWORK_BY_ENGINE: Record<RuntimeEngineType, string> = {
    php: 'laravel',
    node: 'react-vite',
    python: 'fastapi',
    go: 'gin',
    java: 'spring-boot',
};

export const DEFAULT_PORT_BY_FRAMEWORK: Record<string, number> = {
    'react-vite': 5173,
    'react-native': 8081,
    'nextjs': 3000,
    'express': 3000,
    'node-raw': 3000,
    'fastapi': 8000,
    'django': 8000,
    'flask': 5000,
    'python-raw': 8000,
    'gin': 8080,
    'fiber': 8080,
    'go-raw': 8080,
    'spring-boot': 8080,
    'java-raw': 8080,
};

export const ENGINE_BY_DETECTED_FRAMEWORK: Record<string, RuntimeEngineType> = {
    'laravel': 'php',
    'codeigniter': 'php',
    'wordpress': 'php',
    'raw': 'php',
    'react-vite': 'node',
    'react-native': 'node',
    'nextjs': 'node',
    'express': 'node',
    'node-raw': 'node',
    'fastapi': 'python',
    'django': 'python',
    'flask': 'python',
    'python-raw': 'python',
    'gin': 'go',
    'fiber': 'go',
    'go-raw': 'go',
    'spring-boot': 'java',
    'java-raw': 'java',
};

export const RAW_FRAMEWORKS = new Set(['raw', 'node-raw', 'python-raw', 'go-raw', 'java-raw']);

export const RAW_FRAMEWORK_BY_ENGINE: Record<RuntimeEngineType, string> = {
    php: 'raw',
    node: 'node-raw',
    python: 'python-raw',
    go: 'go-raw',
    java: 'java-raw',
};

export function getFrameworkOptionsForEngine(engine: RuntimeEngineType, t: TFunction): SelectOption<string>[] {
    switch (engine) {
        case 'node':
            return [
                { value: 'react-vite', label: t('apache.framework_react_vite') },
                { value: 'react-native', label: t('apache.framework_react_native') },
                { value: 'nextjs', label: t('apache.framework_nextjs') },
                { value: 'express', label: t('apache.framework_express') },
                { value: 'node-raw', label: t('apache.framework_node_raw') },
            ];
        case 'python':
            return [
                { value: 'fastapi', label: t('apache.framework_fastapi') },
                { value: 'django', label: t('apache.framework_django') },
                { value: 'flask', label: t('apache.framework_flask') },
                { value: 'python-raw', label: t('apache.framework_python_raw') },
            ];
        case 'go':
            return [
                { value: 'gin', label: t('apache.framework_gin') },
                { value: 'fiber', label: t('apache.framework_fiber') },
                { value: 'go-raw', label: t('apache.framework_go_raw') },
            ];
        case 'java':
            return [
                { value: 'spring-boot', label: t('apache.framework_spring_boot') },
                { value: 'java-raw', label: t('apache.framework_java_raw') },
            ];
        default:
            return [
                { value: 'laravel', label: t('apache.framework_laravel') },
                { value: 'codeigniter', label: t('apache.framework_codeigniter') },
                { value: 'wordpress', label: t('apache.framework_wordpress') },
                { value: 'raw', label: t('apache.framework_raw') },
            ];
    }
}

export function buildRuntimeOptions(runtimesInfo: RuntimesInfoMap, t: TFunction): SelectOption<string>[] {
    const formatNonPhpOption = (engine: RuntimeEngineType, labelKey: string): SelectOption<string> => {
        const info = runtimesInfo[engine];
        const isInstalled = Boolean(info?.installed);
        const isInPath = Boolean(info?.in_path);
        let sublabel = '';
        if (!isInstalled) {
            sublabel = t('apache.runtime_not_installed_badge');
        } else if (!isInPath) {
            sublabel = info.version
                ? `v${info.version} (${t('apache.runtime_not_in_path_badge')})`
                : t('apache.runtime_not_in_path_badge');
        } else if (info.version) {
            sublabel = `v${info.version}`;
        }
        return {
            value: engine,
            label: t(labelKey),
            sublabel,
            disabled: !isInstalled,
        };
    };

    return [
        { value: 'php', label: t('apache.php_engine') },
        formatNonPhpOption('node', 'apache.runtime_node'),
        formatNonPhpOption('python', 'apache.runtime_python'),
        formatNonPhpOption('go', 'apache.runtime_go'),
        formatNonPhpOption('java', 'apache.runtime_java'),
    ];
}

export async function detectFrameworkForPath(
    api: FrameworkDetectApi | null | undefined,
    path: string
): Promise<{ finalPath: string; framework: string | null } | null> {
    if (typeof api?.detect_framework !== 'function') return null;
    const framework = await api.detect_framework(path);
    let finalPath = path.replaceAll('\\', '/');
    const usesPublicDir = framework === 'laravel' || framework === 'codeigniter';
    if (usesPublicDir && !finalPath.endsWith('/public')) {
        finalPath = `${finalPath}/public`;
    }
    return { finalPath, framework };
}
