import { useTranslation } from 'react-i18next';

interface HeaderMobileProps {
    readonly onMenuClick: () => void;
}

export default function HeaderMobile({ onMenuClick }: HeaderMobileProps) {
    const { t } = useTranslation();
    return (
        <header className="flex items-center justify-between px-4 py-2 glass-panel !border-x-0 !border-t-0 w-full sticky top-0 z-40 md:hidden">
            <div className="flex items-center gap-2">
                <button type="button"
                    onClick={onMenuClick}
                    className="p-1 text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-full transition-colors"
                >
                    <span className="material-symbols-outlined" style={{ fontVariationSettings: "'FILL' 0" }}>menu</span>
                </button>
                <h1 className="font-headline-md text-headline-md font-semibold text-slate-900 dark:text-slate-100">{t('sidebar.menu_dashboard')}</h1>
            </div>
            <button type="button" className="p-1 text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-full transition-colors">
                <span className="material-symbols-outlined" style={{ fontVariationSettings: "'FILL' 0" }}>search</span>
            </button>
        </header>
    );
}