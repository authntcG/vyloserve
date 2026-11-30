import { useState, forwardRef } from 'react';
import { useTranslation } from 'react-i18next';
import RuntimeInstallerForm, { type RuntimeInstallerRef } from './RuntimeInstallerForm';

export type InstallPythonRef = RuntimeInstallerRef;
interface InstallPythonProps { readonly targetVersion?: string | null; }

const InstallPython = forwardRef<InstallPythonRef, InstallPythonProps>(({ targetVersion }, ref) => {
    const { t } = useTranslation();
    const [installPip, setInstallPip] = useState(true);

    return (
        <RuntimeInstallerForm
            ref={ref}
            engine="python"
            engineDisplayName="Python"
            checkboxId="set-as-active-python-checkbox"
            versionLabelKey="runtimes.python_version"
            successToastKey="runtimes.python_install_success"
            errorToastKey="runtimes.python_install_error"
            targetVersion={targetVersion}
            requireVersionsList
            fetchVersionsApi={() => window.pywebview?.api?.get_available_python_versions()}
            installApi={(version, setAsActive) => (
                setAsActive === false
                    ? window.pywebview?.api?.install_python(version, installPip, false)
                    : window.pywebview?.api?.install_python(version, installPip)
            )}
            advancedContent={
                <label
                    htmlFor="install-pip-checkbox"
                    className="flex items-start gap-3 cursor-pointer p-3 border border-slate-200 dark:border-slate-700 rounded-lg bg-slate-50 dark:bg-slate-900/50 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                    <input
                        id="install-pip-checkbox"
                        type="checkbox"
                        checked={installPip}
                        onChange={(e) => setInstallPip(e.target.checked)}
                        aria-label={t('runtimes.install_pip')}
                        className="mt-1 w-4 h-4 text-primary bg-slate-100 border-slate-300 rounded focus:ring-primary dark:ring-offset-slate-800 dark:bg-slate-700 dark:border-slate-600"
                    />
                    <div className="flex flex-col">
                        <span className="text-sm font-medium text-slate-900 dark:text-slate-100">{t('runtimes.install_pip')}</span>
                        <span className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{t('runtimes.pip_desc')}</span>
                    </div>
                </label>
            }
        />
    );
});

export default InstallPython;
