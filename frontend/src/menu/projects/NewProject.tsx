import { useState, useEffect, useImperativeHandle, forwardRef, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { useToast } from '../../context/ToastContext';
import { useNetworkStatus } from '../../context/NetworkContext';
import ProgressBar from '../../components/ProgressBar';
import type { SelectOption } from '../../components/Select';
import { clampPercent } from '../../utils/progress';
import {
    type RuntimeEngineType,
    type RuntimesInfoMap,
    PROJECT_INPUT_CLASSES,
    DEFAULT_RUNTIMES_INFO,
    DEFAULT_FRAMEWORK_BY_ENGINE,
    DEFAULT_PORT_BY_FRAMEWORK,
    ENGINE_BY_DETECTED_FRAMEWORK,
    RAW_FRAMEWORKS,
    detectFrameworkForPath,
} from './newProjectConfig';
import { FreshInstallFields, ExistingProjectFields } from './NewProjectFrameworkFields';
import {
    SetupModeSelector,
    PrimaryProjectFields,
    AutoCreateDbSection,
    AdvancedSettingsSection,
} from './NewProjectSections';

export interface NewProjectRef {
    submit: () => Promise<boolean>;
}

export type { RuntimeEngineType };

const NewApacheProject = forwardRef<NewProjectRef, any>((props, ref) => {
    const { t } = useTranslation();
    const { showToast } = useToast();
    const { isOnline } = useNetworkStatus();

    const [projectName, setProjectName] = useState('');
    const [isExistingLocal, setIsExistingLocal] = useState(false);
    const [projectType, setProjectType] = useState<RuntimeEngineType>('php');
    const [frameworkToInstall, setFrameworkToInstall] = useState('laravel');
    const [proxyPort, setProxyPort] = useState<number>(3000);
    const [documentRoot, setDocumentRoot] = useState('');

    const [isAdvancedOpen, setIsAdvancedOpen] = useState(false);
    const [domainName, setDomainName] = useState('');
    const [domainExtension, setDomainExtension] = useState('.test');
    const [specificVersion, setSpecificVersion] = useState('');
    const [installLocation, setInstallLocation] = useState('');
    const [useVenv, setUseVenv] = useState(true);

    const [installedDbs, setInstalledDbs] = useState<any[]>([]);
    const [autoCreateDb, setAutoCreateDb] = useState(false);
    const [selectedDbId, setSelectedDbId] = useState('');
    const [targetDbName, setTargetDbName] = useState('');

    const [phpVersions, setPhpVersions] = useState<any[]>([]);
    const [selectedVersion, setSelectedVersion] = useState('');
    const [isLoadingVersions, setIsLoadingVersions] = useState(true);
    const [runtimesInfo, setRuntimesInfo] = useState<RuntimesInfoMap>(DEFAULT_RUNTIMES_INFO);
    const [frameworkVersions, setFrameworkVersions] = useState<SelectOption<string>[]>([]);
    const [isLoadingFrameworkVersions, setIsLoadingFrameworkVersions] = useState(false);

    const [detectedFramework, setDetectedFramework] = useState<string | null>(null);
    const [isDetecting, setIsDetecting] = useState(false);

    const [internalIsCreating, setInternalIsCreating] = useState(false);
    const isCreating = props.isCreatingExternal !== undefined ? props.isCreatingExternal : internalIsCreating;
    const [progress, setProgress] = useState({ percent: 0, text: '' });

    const bottomRef = useRef<HTMLDivElement>(null);
    const isMountedRef = useRef(true);

    useEffect(() => {
        const handleProgress = (e: Event) => {
            const customEvent = e as CustomEvent;
            if (customEvent.detail?.source && customEvent.detail.source !== 'ProjectManager') return;
            if (customEvent.detail) {
                const rawText = customEvent.detail.text;
                const translatedText = rawText ? (t(rawText, customEvent.detail.args || {}) as string) : t('apache.processing');
                setProgress({ percent: clampPercent(customEvent.detail.percent || 0), text: translatedText });
            }
        };
        window.addEventListener('vylo_progress', handleProgress);
        return () => window.removeEventListener('vylo_progress', handleProgress);
    }, [t]);

    useEffect(() => {
        isMountedRef.current = true;
        return () => {
            isMountedRef.current = false;
        };
    }, []);

    useEffect(() => {
        if (isCreating && bottomRef.current) {
            const timer = setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }), 100);
            return () => clearTimeout(timer);
        }
        if (!isCreating) {
            setProgress({ percent: 0, text: '' });
        }
    }, [isCreating]);

    useEffect(() => {
        let cancelled = false;
        const api = window.pywebview?.api;
        if (api && typeof api.get_app_settings === 'function') {
            api.get_app_settings().then((res: any) => {
                if (!cancelled && res?.status === 'success' && res.data?.default_apache_install_location) {
                    setInstallLocation(res.data.default_apache_install_location);
                }
            }).catch((e: any) => console.error(e));
        }
        return () => { cancelled = true; };
    }, []);

    useEffect(() => {
        let ignore = false;
        const fetchDbs = async () => {
            try {
                const api = window.pywebview?.api;
                if (api && typeof api.get_installed_databases === 'function') {
                    const res = await api.get_installed_databases();
                    if (ignore) return;
                    if (res?.status === 'success' && Array.isArray(res.data)) {
                        const usable = res.data.filter((db: any) => db.engine === 'mysql' || db.engine === 'postgres');
                        setInstalledDbs(usable);
                        if (usable.length > 0) {
                            setSelectedDbId(usable[0].id);
                        }
                    }
                }
            } catch {
                // ignore
            }
        };
        fetchDbs();
        return () => { ignore = true; };
    }, []);

    useEffect(() => {
        setTargetDbName(domainName.replace(/\W/g, '_'));
    }, [domainName]);

    useEffect(() => {
        let cancelled = false;
        const fetchRuntimes = async () => {
            setIsLoadingVersions(true);
            try {
                const api = window.pywebview?.api as any;
                if (api && typeof api.get_installed_php === 'function') {
                    const versions = await api.get_installed_php();
                    if (cancelled) return;
                    const list = Array.isArray(versions) ? versions : (versions?.data || []);
                    setPhpVersions(list);
                    if (list.length > 0) setSelectedVersion(list[list.length - 1].version);
                }
                if (api && typeof api.get_project_runtimes_info === 'function') {
                    const rtRes = await api.get_project_runtimes_info();
                    if (cancelled) return;
                    if (rtRes?.status === 'success' && rtRes.data) {
                        setRuntimesInfo({ ...DEFAULT_RUNTIMES_INFO, ...rtRes.data });
                    }
                }
            } catch (error) {
                console.error(error);
            } finally {
                if (!cancelled) setIsLoadingVersions(false);
            }
        };
        fetchRuntimes();
        return () => { cancelled = true; };
    }, []);

    const activeRuntimeVersion = projectType === 'php' ? selectedVersion : (runtimesInfo[projectType]?.version || '');

    useEffect(() => {
        const api = window.pywebview?.api as any;
        if (isExistingLocal || RAW_FRAMEWORKS.has(frameworkToInstall) || typeof api?.get_framework_versions !== 'function') {
            setFrameworkVersions([]);
            return;
        }
        let cancelled = false;
        setIsLoadingFrameworkVersions(true);
        api.get_framework_versions(projectType, frameworkToInstall, activeRuntimeVersion)
            .then((res: any) => {
                if (!cancelled && res?.status === 'success' && Array.isArray(res.data)) {
                    setFrameworkVersions(res.data);
                }
            })
            .catch((e: any) => console.error(e))
            .finally(() => {
                if (!cancelled) setIsLoadingFrameworkVersions(false);
            });
        return () => { cancelled = true; };
    }, [isExistingLocal, projectType, frameworkToInstall, activeRuntimeVersion]);

    const handleProjectNameChange = (e: React.ChangeEvent<HTMLInputElement>) => {
        const val = e.target.value;
        setProjectName(val);
        setDomainName(val.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)+/g, ''));
    };

    const handleEngineChange = (newEngine: string) => {
        const engine = newEngine as RuntimeEngineType;
        if (engine === projectType) return;
        setProjectType(engine);
        const defaultFw = DEFAULT_FRAMEWORK_BY_ENGINE[engine];
        setFrameworkToInstall(defaultFw);
        setSpecificVersion('');
        if (DEFAULT_PORT_BY_FRAMEWORK[defaultFw]) {
            setProxyPort(DEFAULT_PORT_BY_FRAMEWORK[defaultFw]);
        }
    };

    const handleFrameworkChange = (newFramework: string) => {
        if (newFramework === frameworkToInstall) return;
        setFrameworkToInstall(newFramework);
        setSpecificVersion('');
        if (DEFAULT_PORT_BY_FRAMEWORK[newFramework]) {
            setProxyPort(DEFAULT_PORT_BY_FRAMEWORK[newFramework]);
        }
    };

    const handleInstallLocChange = (val: string) => {
        setInstallLocation(val);
        Promise.resolve(window.pywebview?.api?.save_app_settings?.({ default_apache_install_location: val })).catch((e) => console.error(e));
    };

    const handleBrowseFolder = async () => {
        try {
            const api = window.pywebview?.api;
            if (api && typeof api.browse_directory === 'function') {
                const path = await api.browse_directory();
                if (!isMountedRef.current) return;
                if (path) handleInstallLocChange(path);
            }
        } catch (err) {
            console.error(err);
        }
    };

    const handleBrowseExistingProject = async () => {
        const api = window.pywebview?.api;
        if (!api || typeof api.browse_directory !== 'function') return;

        try {
            const selectedPath = await api.browse_directory();
            if (!isMountedRef.current || !selectedPath) return;

            setDocumentRoot(selectedPath);
            setIsDetecting(true);

            const detected = await detectFrameworkForPath(api, selectedPath);
            if (!isMountedRef.current) return;
            if (detected) {
                setDocumentRoot(detected.finalPath);
                setDetectedFramework(detected.framework);
                if (detected.framework && ENGINE_BY_DETECTED_FRAMEWORK[detected.framework]) {
                    const detEngine = ENGINE_BY_DETECTED_FRAMEWORK[detected.framework];
                    setProjectType(detEngine);
                    setFrameworkToInstall(detected.framework);
                    if (DEFAULT_PORT_BY_FRAMEWORK[detected.framework]) {
                        setProxyPort(DEFAULT_PORT_BY_FRAMEWORK[detected.framework]);
                    }
                }
            }
        } catch (err) {
            console.error(err);
        } finally {
            if (isMountedRef.current) {
                setIsDetecting(false);
            }
        }
    };

    const validateSubmission = (): boolean => {
        const isPhp = projectType === 'php';
        if (!projectName || !domainName || (isPhp && !selectedVersion)) {
            showToast(t('apache.new_project_req_error'), 'warning');
            return false;
        }
        if (!isPhp && (!proxyPort || proxyPort < 1024 || proxyPort > 65535)) {
            showToast(t('apache.invalid_proxy_port_error'), 'warning');
            return false;
        }
        if (isExistingLocal && !documentRoot) {
            showToast(t('apache.new_project_docroot_error'), 'warning');
            return false;
        }
        if (!isExistingLocal && !installLocation) {
            showToast(t('apache.new_project_workspace_error'), 'warning');
            return false;
        }
        if (!isOnline && !isExistingLocal && !RAW_FRAMEWORKS.has(frameworkToInstall)) {
            showToast(t('backend.error.no_internet'), 'error');
            return false;
        }
        return true;
    };

    useImperativeHandle(ref, () => ({
        submit: async () => {
            if (!validateSubmission()) {
                return false;
            }

            const isPhp = projectType === 'php';
            const selectedPhpData = phpVersions.find((p) => p.version === selectedVersion);
            const actualPhpPort = selectedPhpData?.port || selectedPhpData?.fastcgi_port || 9000;

            const payload: any = {
                name: projectName,
                domain: domainName,
                domain_extension: domainExtension,
                project_type: projectType,
                proxy_port: isPhp ? null : Number(proxyPort),
                php_version: selectedVersion,
                php_port: actualPhpPort,
                is_existing: isExistingLocal,
                document_root: documentRoot,
                framework: isExistingLocal ? (detectedFramework || frameworkToInstall) : frameworkToInstall,
                install_location: installLocation,
                specific_version: specificVersion,
                use_venv: projectType === 'python' ? useVenv : false,
                auto_create_db: autoCreateDb,
                db_instance_id: autoCreateDb ? selectedDbId : undefined,
                target_db_name: autoCreateDb ? (targetDbName.trim() || domainName.replace(/\W/g, '_')) : undefined,
            };

            setInternalIsCreating(true);
            setProgress({ percent: 10, text: t('apache.preparing_project_config') });

            try {
                const api = window.pywebview?.api;
                const response = await api?.create_project(payload);
                if (response?.status === 'success') {
                    showToast(t(response.message, response.args || {}) as string, 'success');
                    window.dispatchEvent(new CustomEvent('project_list_updated'));
                    if (payload.auto_create_db) {
                        window.dispatchEvent(new CustomEvent('service_status_changed', { detail: { service: 'database', running: true } }));
                    }
                    return true;
                }
                showToast(response?.message ? (t(response.message, response.args || {}) as string) : t('common.error'), 'error');
                return false;
            } catch (error) {
                console.error(error);
                showToast(t('apache.new_project_backend_error'), 'error');
                return false;
            } finally {
                setInternalIsCreating(false);
            }
        },
    }));

    return (
        <div className="flex flex-col gap-4 relative">
            <SetupModeSelector
                isExistingLocal={isExistingLocal}
                isCreating={isCreating}
                onChange={setIsExistingLocal}
                t={t}
            />

            <PrimaryProjectFields
                projectName={projectName}
                onProjectNameChange={handleProjectNameChange}
                projectType={projectType}
                onEngineChange={handleEngineChange}
                runtimesInfo={runtimesInfo}
                phpVersions={phpVersions}
                selectedVersion={selectedVersion}
                onSelectedVersionChange={setSelectedVersion}
                isLoadingVersions={isLoadingVersions}
                proxyPort={proxyPort}
                onProxyPortChange={setProxyPort}
                isCreating={isCreating}
                inputClasses={PROJECT_INPUT_CLASSES}
                t={t}
            />

            {!isExistingLocal ? (
                <FreshInstallFields
                    projectType={projectType}
                    frameworkToInstall={frameworkToInstall}
                    onFrameworkChange={handleFrameworkChange}
                    specificVersion={specificVersion}
                    onSpecificVersionChange={setSpecificVersion}
                    frameworkVersions={frameworkVersions}
                    isLoadingFrameworkVersions={isLoadingFrameworkVersions}
                    isCreating={isCreating}
                    installLocation={installLocation}
                    onInstallLocationChange={handleInstallLocChange}
                    onBrowseFolder={handleBrowseFolder}
                    onOpenAdvanced={() => setIsAdvancedOpen(true)}
                    useVenv={useVenv}
                    onUseVenvChange={setUseVenv}
                    t={t}
                />
            ) : (
                <ExistingProjectFields
                    documentRoot={documentRoot}
                    onDocumentRootChange={(v) => { setDocumentRoot(v); setDetectedFramework(null); }}
                    isCreating={isCreating}
                    isDetecting={isDetecting}
                    detectedFramework={detectedFramework}
                    onBrowseExisting={handleBrowseExistingProject}
                    inputClasses={PROJECT_INPUT_CLASSES}
                    t={t}
                />
            )}

            <AutoCreateDbSection
                installedDbs={installedDbs}
                autoCreateDb={autoCreateDb}
                onAutoCreateDbChange={setAutoCreateDb}
                selectedDbId={selectedDbId}
                onSelectedDbIdChange={setSelectedDbId}
                targetDbName={targetDbName}
                onTargetDbNameChange={setTargetDbName}
                isCreating={isCreating}
                inputClasses={PROJECT_INPUT_CLASSES}
                t={t}
            />

            <AdvancedSettingsSection
                isOpen={isAdvancedOpen}
                onToggle={() => setIsAdvancedOpen(!isAdvancedOpen)}
                domainName={domainName}
                onDomainNameChange={setDomainName}
                domainExtension={domainExtension}
                onDomainExtensionChange={setDomainExtension}
                isCreating={isCreating}
                isExistingLocal={isExistingLocal}
                installLocation={installLocation}
                onInstallLocationChange={handleInstallLocChange}
                onBrowseFolder={handleBrowseFolder}
                specificVersion={specificVersion}
                onSpecificVersionChange={setSpecificVersion}
                inputClasses={PROJECT_INPUT_CLASSES}
                t={t}
            />

            <div ref={bottomRef} className="pt-1">
                {isCreating && (
                    <div className="p-4 bg-slate-50 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 rounded-lg flex flex-col gap-2 animate-in fade-in duration-300 shadow-sm">
                        <div className="flex justify-between items-center">
                            <span className="text-xs font-medium text-slate-700 dark:text-slate-300">{progress.text || t('apache.processing')}</span>
                            <span className="text-xs font-bold text-primary">{progress.percent}%</span>
                        </div>
                        <ProgressBar percent={progress.percent} />
                    </div>
                )}
            </div>
        </div>
    );
});

export default NewApacheProject;
