import { forwardRef } from 'react';
import { useTranslation } from 'react-i18next';
import RuntimeInstallerForm, { type RuntimeInstallerRef } from './RuntimeInstallerForm';

export type InstallGoRef = RuntimeInstallerRef;
interface InstallGoProps { readonly targetVersion?: string | null; }

const InstallGo = forwardRef<InstallGoRef, InstallGoProps>(({ targetVersion }, ref) => {
    const { t } = useTranslation();

    return (
        <RuntimeInstallerForm
            ref={ref}
            engine="go"
            engineDisplayName="Go"
            checkboxId="set-as-active-go-checkbox"
            versionLabelKey="runtimes.go_version"
            successToastKey="runtimes.go_install_success"
            errorToastKey="runtimes.go_install_error"
            targetVersion={targetVersion}
            defaultVersion="latest"
            fetchVersionsApi={() => window.pywebview?.api?.get_available_go_versions()}
            installApi={(version, setAsActive) => (
                setAsActive === false
                    ? window.pywebview?.api?.install_go(version, false)
                    : window.pywebview?.api?.install_go(version)
            )}
            versionHint={
                <span className="text-xs text-slate-500">
                    {t('runtimes.go_arch_desc_1')}
                    <strong>windows/amd64</strong>
                    {t('runtimes.go_arch_desc_2')}
                </span>
            }
        />
    );
});

export default InstallGo;
