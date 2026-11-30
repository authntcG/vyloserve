import { useState, forwardRef } from 'react';
import { useTranslation } from 'react-i18next';
import RuntimeInstallerForm, { type RuntimeInstallerRef } from './RuntimeInstallerForm';

export type InstallNodeRef = RuntimeInstallerRef;
interface InstallNodeProps { readonly targetVersion?: string | null; }

const InstallNode = forwardRef<InstallNodeRef, InstallNodeProps>(({ targetVersion }, ref) => {
    const { t } = useTranslation();
    const [enableCorepack, setEnableCorepack] = useState(true);

    return (
        <RuntimeInstallerForm
            ref={ref}
            engine="node"
            engineDisplayName="Node.js"
            checkboxId="set-as-active-node-checkbox"
            versionLabelKey="runtimes.node_version"
            successToastKey="runtimes.node_install_success"
            errorToastKey="runtimes.node_install_error"
            targetVersion={targetVersion}
            fetchVersionsApi={() => window.pywebview?.api?.get_available_node_versions()}
            installApi={(version, setAsActive) => (
                setAsActive === false
                    ? window.pywebview?.api?.install_node(version, enableCorepack, false)
                    : window.pywebview?.api?.install_node(version, enableCorepack)
            )}
            advancedContent={
                <label
                    htmlFor="enable-corepack-checkbox"
                    className="flex items-start gap-3 cursor-pointer p-3 border border-slate-200 dark:border-slate-700 rounded-lg bg-slate-50 dark:bg-slate-900/50 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                    <input
                        id="enable-corepack-checkbox"
                        type="checkbox"
                        checked={enableCorepack}
                        onChange={(e) => setEnableCorepack(e.target.checked)}
                        aria-label={t('runtimes.enable_corepack')}
                        className="mt-1 w-4 h-4 text-primary bg-slate-100 border-slate-300 rounded focus:ring-primary dark:ring-offset-slate-800 dark:bg-slate-700 dark:border-slate-600"
                    />
                    <div className="flex flex-col">
                        <span className="text-sm font-medium text-slate-900 dark:text-slate-100">{t('runtimes.enable_corepack')}</span>
                        <span className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{t('runtimes.corepack_desc')}</span>
                    </div>
                </label>
            }
        />
    );
});

export default InstallNode;
