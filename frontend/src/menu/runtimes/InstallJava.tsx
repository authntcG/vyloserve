import { forwardRef } from 'react';
import { useTranslation } from 'react-i18next';
import RuntimeInstallerForm, { type RuntimeInstallerRef } from './RuntimeInstallerForm';

export type InstallJavaRef = RuntimeInstallerRef;
interface InstallJavaProps { readonly targetVersion?: string | null; }

const InstallJava = forwardRef<InstallJavaRef, InstallJavaProps>(({ targetVersion }, ref) => {
    const { t } = useTranslation();

    return (
        <RuntimeInstallerForm
            ref={ref}
            engine="java"
            engineDisplayName="Java"
            checkboxId="set-as-active-java-checkbox"
            versionLabelKey="runtimes.java_version"
            successToastKey="runtimes.java_install_success"
            errorToastKey="runtimes.java_install_error"
            targetVersion={targetVersion}
            fetchVersionsApi={() => window.pywebview?.api?.get_available_java_versions()}
            installApi={(version, setAsActive) => (
                setAsActive === false
                    ? window.pywebview?.api?.install_java(version, false)
                    : window.pywebview?.api?.install_java(version)
            )}
            versionHint={
                <span className="text-xs text-slate-500">
                    {t('runtimes.java_api_desc')}
                </span>
            }
            advancedMaxHeightClass="max-h-[100px]"
            advancedContent={
                <p className="text-xs text-slate-500 dark:text-slate-400">
                    {t('runtimes.java_home_auto_1')}
                    <code className="bg-slate-100 dark:bg-slate-800 px-1 rounded">JAVA_HOME</code>
                    {t('runtimes.java_home_auto_2')}
                </p>
            }
        />
    );
});

export default InstallJava;
