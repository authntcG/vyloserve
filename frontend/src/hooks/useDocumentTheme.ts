import { useState, useEffect } from 'react';

export type DocumentThemeMode = 'light' | 'dark';

export function getDocumentTheme(): DocumentThemeMode {
    if (typeof document === 'undefined') return 'light';
    return document.documentElement.classList.contains('dark') ? 'dark' : 'light';
}

/**
 * Observes `document.documentElement` (`class` / `data-theme`) and returns the live
 * light/dark mode so mounted views stay synchronized when the user switches theme.
 */
export function useDocumentTheme(): DocumentThemeMode {
    const [theme, setTheme] = useState<DocumentThemeMode>(getDocumentTheme);

    useEffect(() => {
        const updateTheme = () => setTheme(getDocumentTheme());
        updateTheme();
        const observer = new MutationObserver(updateTheme);
        observer.observe(document.documentElement, {
            attributes: true,
            attributeFilter: ['class', 'data-theme'],
        });
        return () => observer.disconnect();
    }, []);

    return theme;
}
