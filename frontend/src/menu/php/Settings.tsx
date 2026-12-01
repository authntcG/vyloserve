// src/menu/php/Settings.tsx
import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import FieldLabel from '../../components/FieldLabel';
import Input from '../../components/Input';
import ToggleSwitch from '../../components/ToggleSwitch';
import SkeletonForm from '../../components/skeleton/SkeletonForm';

interface Extension {
    name: string;
    active: boolean;
}

interface ConfigData {
    port: number;
    memory_limit: string;
    max_execution_time: string;
    upload_max_filesize: string;
    post_max_size: string;
}

interface Props {
    readonly config: ConfigData;
    readonly setConfig: React.Dispatch<React.SetStateAction<ConfigData>>;
    readonly extensions: Extension[];
    readonly setExtensions: React.Dispatch<React.SetStateAction<Extension[]>>;
    readonly isLoading: boolean;
    readonly usedPorts: number[]; // PROPERTI BARU: Daftar port yang terpakai
}

export default function PhpSettings({ config, setConfig, extensions, setExtensions, isLoading, usedPorts }: Props) {
    const { t } = useTranslation();
    // STATE BARU: Untuk fitur pencarian
    const [searchQuery, setSearchQuery] = useState('');

    if (isLoading) {
        return <SkeletonForm fieldsCount={5} hasTabs={true} loadingText={t('php.reading_php_ini')} />;
    }

    const toggleExtension = (extName: string) => {
        setExtensions(prev => prev.map(ext =>
            ext.name === extName ? { ...ext, active: !ext.active } : ext
        ));
    };

    const handleConfigChange = (e: React.ChangeEvent<HTMLInputElement>, key: keyof ConfigData) => {
        setConfig(prev => ({ ...prev, [key]: e.target.value }));
    };

    // CEK KONFLIK PORT
    const isPortConflict = usedPorts.includes(Number(config.port));

    // FILTER EKSTENSI BERDASARKAN PENCARIAN
    const filteredExtensions = extensions.filter(ext =>
        ext.name.toLowerCase().includes(searchQuery.toLowerCase())
    );

    return (
        <div className="flex flex-col gap-6">

            {/* --- PENGATURAN UMUM --- */}
            <div className="flex flex-col gap-3">
                <h4 className="text-sm font-semibold text-slate-900 dark:text-white uppercase tracking-wider flex items-center gap-2">
                    <span className="material-symbols-outlined text-[18px] text-primary">tune</span>
                    {t('php.basic_configuration')}
                </h4>

                <div className="grid grid-cols-2 gap-4">
                    <div className="flex flex-col gap-2">
                        <FieldLabel htmlFor="php_fastcgi_port" size="sm">{t('php.fastcgi_port')}</FieldLabel>
                        <Input
                            id="php_fastcgi_port"
                            type="number"
                            mono
                            error={isPortConflict}
                            value={config.port}
                            onChange={(e) => handleConfigChange(e, 'port')}
                        />
                        {/* WARNING KONFLIK PORT */}
                        {isPortConflict && (
                            <span className="text-[11px] text-red-500 font-medium flex items-center gap-1 animate-in fade-in">
                                <span className="material-symbols-outlined text-[12px]">error</span>
                                {t('php.port_already_in_use')}
                            </span>
                        )}
                    </div>
                    <div className="flex flex-col gap-2">
                        <FieldLabel htmlFor="php_memory_limit" size="sm">memory_limit</FieldLabel>
                        <Input
                            id="php_memory_limit"
                            type="text"
                            value={config.memory_limit}
                            onChange={(e) => handleConfigChange(e, 'memory_limit')}
                        />
                    </div>
                    <div className="flex flex-col gap-2">
                        <FieldLabel htmlFor="php_max_execution_time" size="sm">max_execution_time (sec)</FieldLabel>
                        <Input
                            id="php_max_execution_time"
                            type="text"
                            value={config.max_execution_time}
                            onChange={(e) => handleConfigChange(e, 'max_execution_time')}
                        />
                    </div>
                    <div className="flex flex-col gap-2">
                        <FieldLabel htmlFor="php_upload_max_filesize" size="sm">upload_max_filesize</FieldLabel>
                        <Input
                            id="php_upload_max_filesize"
                            type="text"
                            value={config.upload_max_filesize}
                            onChange={(e) => handleConfigChange(e, 'upload_max_filesize')}
                        />
                    </div>
                </div>
            </div>

            <hr className="border-slate-200/80 dark:border-white/[0.08]" />

            {/* --- EXTENSIONS TOGGLE DENGAN SEARCH BAR --- */}
            <div className="flex flex-col gap-3">
                <div className="flex items-center justify-between">
                    <h4 className="text-sm font-semibold text-slate-900 dark:text-white uppercase tracking-wider flex items-center gap-2">
                        <span className="material-symbols-outlined text-[18px] text-emerald-500">extension</span>
                        {t('php.php_extensions')}
                    </h4>
                    <span className="text-xs font-medium glass-card text-slate-600 dark:text-slate-300 py-1 px-2 rounded-md">
                        {extensions.filter(e => e.active).length}{t('php.active')}
                    </span>
                </div>

                {/* SEARCH BAR (ENHANCEMENT UX) */}
                <div className="mb-1">
                    <Input
                        type="text"
                        leftIcon="search"
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        onClear={searchQuery ? () => setSearchQuery('') : undefined}
                        placeholder={t('php.search_extension')}
                    />
                </div>

                {/* Scrollable Container untuk Extension */}
                <div className="grid grid-cols-2 md:grid-cols-3 gap-3 max-h-[200px] overflow-y-auto pr-2 custom-scrollbar">
                    {filteredExtensions.length > 0 ? (
                        filteredExtensions.map(ext => (
                            <button
                                type="button"
                                key={ext.name}
                                onClick={() => toggleExtension(ext.name)}
                                className={`flex items-center justify-between p-2 rounded-md border cursor-pointer select-none transition-colors ${ext.active
                                    ? 'border-primary/50 bg-primary/10 dark:bg-primary/15 dark:border-primary/40'
                                    : 'glass-card hover:bg-slate-100/70 dark:hover:bg-white/[0.06]'
                                    }`}
                            >
                                <span className={`text-xs font-medium truncate pr-2 ${ext.active ? 'text-primary' : 'text-slate-600 dark:text-slate-400'}`}>
                                    {ext.name}
                                </span>

                                <ToggleSwitch checked={ext.active} onChange={() => {}} label={ext.name} size="sm" interactive={false} />
                            </button>
                        ))
                    ) : (
                        <div className="col-span-2 md:col-span-3 text-center py-6 text-sm text-slate-500">
                            {extensions.length === 0 ? t('php.no_extensions_found') : t('php.no_extensions_match')}
                        </div>
                    )}
                </div>
            </div>

        </div>
    );
}