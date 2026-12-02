# Frontend & Antarmuka (React UI) — Dokumentasi Mendalam

> **Metodologi dokumen ini:** Ditulis berdasarkan audit langsung terhadap seluruh isi `frontend/src/` (bukan asumsi dari dokumentasi sebelumnya). Struktur folder di bawah ini adalah **struktur nyata saat ini** — dokumentasi versi lama menyebutkan folder `contexts/` dan `components/ui/` yang **tidak ada** di kode, serta menyiratkan routing berbasis React Router yang **juga tidak digunakan**. Semua perbedaan ini dicatat di [§12](#12-known-issues--ketidaksesuaian-dengan-dokumentasi-lama).
>
> Setiap alur kerja (bootstrap aplikasi, install service, toggle start/stop, event bus global) disertai diagram Mermaid yang menggambarkan urutan nyata di kode.

---

## Daftar Isi

1. [Struktur Direktori Aktual](#1-struktur-direktori-aktual)
2. [Sistem Desain & Palet Warna (Design System)](#2-sistem-desain--palet-warna-design-system)
3. [Struktur Komponen Berbasis Atomic Design](#3-struktur-komponen-berbasis-atomic-design)
4. [Routing & Layout Global (`App.tsx`)](#4-routing--layout-global-apptsx)
5. [Global Event Bus — Mekanisme Komunikasi Antar Komponen](#5-global-event-bus--mekanisme-komunikasi-antar-komponen)
6. [Provider & Komponen Cross-Cutting](#6-provider--komponen-cross-cutting)
7. [Anatomi Halaman "Golden Standard"](#7-anatomi-halaman-golden-standard)
8. [Sequence Diagram: Alur Install Service](#8-sequence-diagram-alur-install-service)
9. [Sequence Diagram: Alur Toggle Start/Stop](#9-sequence-diagram-alur-toggle-startstop)
10. [Modul: Projects Hub (`menu/projects/`)](#10-modul-projects-hub-menuprojects)
11. [Modul: Apache Web Server (`menu/apache/`)](#11-modul-apache-web-server-menuapache)
12. [Modul: PHP](#12-modul-php)
13. [Modul: Database](#13-modul-database)
14. [Modul: Dashboard](#14-modul-dashboard)
15. [Modul: Runtimes & Developer Tools](#15-modul-runtimes--developer-tools)
16. [Developer Utilities Hub (`src/menu/utilities/`)](#16-developer-utilities-hub-srcmenuutilities)
17. [Sistem i18n (Terjemahan)](#17-sistem-i18n-terjemahan)
18. [Known Issues — Ketidaksesuaian dengan Dokumentasi Lama](#18-known-issues--ketidaksesuaian-dengan-dokumentasi-lama)
19. [Styling: Tailwind CSS v4, Cascade Layers & Ikon Material Symbols](#19-styling-tailwind-css-v4-cascade-layers--ikon-material-symbols)

---
## 1. Struktur Direktori Aktual

```text
frontend/src/
├── App.tsx                      # Root komponen — routing MANUAL via useState, BUKAN react-router
├── main.tsx                     # Entry point (createRoot)
├── i18n.ts                      # Konfigurasi react-i18next (bukan "TranslationContext")
├── index.css
├── components/                  # Reusable UI components (100% generik)
│   ├── skeleton/                # Sistem primitif Skeleton Loading standar (Skeleton, SkeletonCard, SkeletonForm, SkeletonDocument, SkeletonChatMessage, AppSkeletonLayout)
│   ├── AlertContext.tsx         # Re-export jembatan ke context/AlertContext.tsx
│   ├── AppInterceptor.tsx       # export default GlobalAppInterceptor
│   ├── BackgroundProgressWidget.tsx
│   ├── Button.tsx               # Komponen bersama — lihat docs/ui_consistency_guide.md §2
│   ├── Card.tsx
│   ├── CompactFileDropzone.tsx   # Zona drag-and-drop unggah berkas ringkas terintegrasi
│   ├── EmptyState.tsx
│   ├── FieldLabel.tsx           # Komponen bersama — lihat docs/ui_consistency_guide.md §2
│   ├── HeaderMobile.tsx
│   ├── InfoBox.tsx              # Komponen bersama — lihat docs/ui_consistency_guide.md §2
│   ├── Input.tsx                # Komponen input dasar theme-aware dengan id/htmlFor binding — lihat docs/ui_consistency_guide.md §2
│   ├── InstalledBadge.tsx       # Badge indikator status terinstal serbaguna
│   ├── LogFileViewerModal.tsx   # Lihat §6.3.1
│   ├── LogsPanel.tsx
│   ├── Modal.tsx
│   ├── NotificationBell.tsx     # Bell histori toast + notifikasi native — lihat §4.4, docs/ui_consistency_guide.md §2
│   ├── OfflineBanner.tsx        # Spanduk peringatan offline kontekstual dengan tombol Retry
│   ├── OsCompatibilityCard.tsx  # Komponen bersama — lihat docs/ui_consistency_guide.md §2
│   ├── PageHeader.tsx
│   ├── ProgressBar.tsx          # Komponen bar progres visual serbaguna
│   ├── ProgressStatusBlock.tsx  # Molekul penggabung ProgressBar & teks status
│   ├── Select.tsx               # Dropdown generik — lihat docs/ui_consistency_guide.md §2
│   ├── ServiceToggleButton.tsx  # Komponen bersama — lihat docs/ui_consistency_guide.md §2
│   ├── DataTable.tsx            # Komponen tabel generik berdensitas tinggi (compact/normal/relaxed)
│   ├── FilterChips.tsx          # Komponen filter kategori/pill serbaguna
│   ├── TableActionMenu.tsx      # Komponen menu aksi dropdown serbaguna untuk baris tabel
│   ├── ViewModeToggle.tsx       # Tombol pengalih mode tampilan Card vs Table
│   ├── Sidebar.tsx
│   ├── SkeletonCard.tsx         # Re-export kompatibilitas mundur dari components/skeleton/SkeletonCard.tsx
│   ├── StatusBadge.tsx          # Lencana status auto-theming bersama
│   ├── Tabs.tsx                 # Komponen bersama — lihat docs/ui_consistency_guide.md §2
│   ├── ToastContext.tsx         # Re-export jembatan ke context/ToastContext.tsx
│   └── ToggleSwitch.tsx         # Komponen bersama — lihat docs/ui_consistency_guide.md §2
├── context/                     # Context providers lintas-aplikasi & domain modul
│   ├── AiContext.tsx            # AiProvider & useAi hook — SSE stream, history, usage stats, & action states — lihat §6.8
│   ├── AlertContext.tsx         # Provider dialog alert/confirm — lihat §6.7
│   ├── ApacheContext.tsx        # State & aksi modul Apache + Virtual Host CRUD
│   ├── DashboardContext.tsx     # State & aksi Global Control Panel Dashboard
│   ├── DatabaseContext.tsx      # State & aksi modul Database (MariaDB, PostgreSQL, & Redis)
│   ├── GitContext.tsx           # State & aksi modul PortableGit, in-card alert & PATH
│   ├── NetworkContext.tsx       # NetworkProvider & useNetworkStatus hook — verifikasi online/offline reaktif
│   ├── PhpContext.tsx           # State & aksi modul PHP multi-versi
│   ├── RuntimesContext.tsx      # State & aksi modul Runtimes (Node, Python, Java, Go) & RuntimePathHub
│   ├── ToastContext.tsx         # Provider toast non-blocking + histori — lihat §6.7, §5.5
│   ├── TunnelsContext.tsx       # State & aksi modul Tunnels (zrok & Cloudflare)
│   └── ProjectContext.tsx       # State terpusat Projects Hub: Dev Server multi-runtime, log, & mutasi proyek
├── hooks/                       # Custom hooks lintas-komponen
│   ├── useWindowPresence.ts     # Deteksi fokus/minimize/hidden window — lihat §5.1, docs/known_bugs.md #45
│   └── usePersistedViewMode.ts  # Persistensi mode tampilan Card vs Table ke localStorage per modul
├── menu/
│   ├── dashboard/  Main.tsx, components/ (DashboardControlPanel.tsx, RecentProjectsSection.tsx, SystemResourcesCard.tsx, OptimizationSuggestions.tsx)
│   ├── projects/   Main.tsx, ProjectTable.tsx, ProjectCard.tsx, NewProject.tsx, ProjectSettings.tsx, ProjectAppLogsModal.tsx, ProjectEnvModal.tsx, ProjectSslHostsModal.tsx, ProjectCliInstallModal.tsx, ProjectServerLogsModal.tsx, ProjectNewModal.tsx, ProjectDeleteModal.tsx, ProjectSettingsModal.tsx # Projects Hub — lihat §10
│   ├── apache/     Main.tsx, Settings.tsx, InstallWizard.tsx, ApacheInstallModal.tsx # Apache Web Server Management — lihat §11
│   ├── php/        Main.tsx, PhpTable.tsx, NewInstance.tsx, Settings.tsx, PhpNewInstanceModal.tsx, PhpSettingsModal.tsx
│   ├── database/   Main.tsx, DatabaseTable.tsx, NewInstance.tsx, Settings.tsx, ChangePassword.tsx, DatabaseSchemaModal.tsx, DatabaseNewInstanceModal.tsx, DatabasePasswordModal.tsx, DatabaseSettingsModal.tsx, RedisStatsWidget.tsx
│   ├── runtimes/   Main.tsx, RuntimeEnginePanel.tsx, RuntimePathHub.tsx, RuntimeTable.tsx, InstallNode.tsx, InstallPython.tsx, InstallJava.tsx, InstallGo.tsx, RuntimeVersionSelect.tsx, RuntimeInstallModal.tsx
│   ├── utilities/  # Developer Utilities Hub (100% Client-Side)
│   │   ├── crypto-generator/Main.tsx
│   │   ├── data-converter/Main.tsx
│   │   ├── json-studio/Main.tsx
│   │   ├── jwt-debugger/Main.tsx
│   │   └── regex-epoch/Main.tsx
│   └── tools/
│       ├── terminal/Main.tsx, types.ts, components/ (TerminalInstance.tsx, TerminalTabBar.tsx, TerminalToolbar.tsx, TerminalEnvModal.tsx, TerminalSettingsModal.tsx, TerminalPresetsMenu.tsx, TerminalSavePresetModal.tsx, TerminalConfigModal.tsx) # Developer Terminal — lihat §14
│       ├── ai-assistant/Main.tsx, components/ (AiActionCard.tsx, AiChatInput.tsx, AiChatMessage.tsx, AiFloatingWidget.tsx, AiSuggestionChips.tsx, AiUsageBadge.tsx, AiSettingsModal.tsx)
│       ├── git/Main.tsx, GitComponents.tsx, GitLabIntegrationTab.tsx, GitLabAccountModal.tsx, InstallGitLabModal.tsx, InstallGitModal.tsx, GitUninstallModal.tsx
│       ├── tunnels/Main.tsx, InstallTunnel.tsx, TunnelsComponents.tsx, TunnelsInstallModal.tsx, TunnelsUninstallModal.tsx
│       ├── mail-sandbox/Main.tsx, types.ts # Server Pengujian Catch-All SMTP — lihat §14
│       ├── webhook-inspector/Main.tsx, types.ts # Pemeriksa Webhook & Logger HTTP — lihat §14
│       ├── port-manager/Main.tsx # Pemeriksa Port & Safe Process Killer — lihat §14
│       ├── markdown-viewer/Main.tsx, FolderTreeView.tsx, MarkdownRenderer.tsx # Penampil Markdown lokal — lihat §14
│       ├── base64-encode-decode/Main.tsx
│       ├── url-encode-decode/Main.tsx
│       └── settings/SettingsModals.tsx # Modal settings terpusat — lihat §14
├── utils/                        # Helper murni (BUKAN komponen React), tidak punya state/hook sendiri
│   ├── a11y.ts                  # onEnterOrSpace(handler) — keyboard support (Enter/Space) utk elemen non-native
│   ├── progress.ts              # clampPercent(value) — clamp hasil event `vylo_progress` ke [0, 100]
│   ├── theme.ts                 # applyTheme(theme) — set data-theme + toggle class dark + sync DWM titlebar
│   └── version.ts               # compareVersions(v1, v2) — perbandingan semver numerik per-segmen
└── locales/{en,id}/translation.json
```

> 💡 **Arsitektur Pemisahan Projects Hub & Apache Web Server:** Sejak arsitektur multi-runtime VyloServe diperkenalkan, manajemen proyek (CRUD aplikasi, kontrol Dev Server Play/Stop, live logs, dan Pretty URL) sepenuhnya dipusatkan di **Projects Hub** (`menu/projects/`). Modul Apache (`menu/apache/`) berfokus murni pada daemon web server dan ringkasan perutean Virtual Hosts & Reverse Proxy (dengan dukungan toggle Table View & Card View). Re-export komponen `NewProject` & `ProjectSettings` di `menu/apache/` menjamin *Single Source of Truth* tanpa duplikasi kode.

---

## 2. Sistem Desain & Palet Warna (Design System)

> ⚠️ **Koreksi:** Versi dokumen ini sebelumnya mengklaim VyloServe "Dark Mode murni (tanpa light mode)". Ini **sudah tidak akurat** sejak fitur *Unified Settings System with Theme Support* — aplikasi sekarang punya **15 tema** yang bisa dipilih user (termasuk beberapa varian *light*, tema klasik Windows XP Luna/Zune, serta Catppuccin/Tokyo Night/Gruvbox), lihat §2.1.

VyloServe menerapkan antarmuka modern yang memanfaatkan integrasi warna *slate* (abu-abu kebiruan) sebagai basis tema default untuk memberikan kesan profesional seperti alat-alat *developer/server management* pada umumnya.

### 2.1 Sistem Tema (Theme System)

Tema dipilih di tab "General" pada modal Settings (`SettingsModals.tsx`, lihat §14) lewat `<select>`, disimpan ke `data/settings.json` key `theme` (default `'vyloserve-dark'`) via `save_app_settings({theme})`, dan diterapkan lewat helper bersama `applyTheme(theme: string)` di `src/utils/theme.ts`, yang melakukan 3 hal sekaligus:
1. `document.documentElement.dataset.theme = theme` — set atribut `data-theme="..."` di elemen `<html>`, dipakai selector CSS `[data-theme="..."] { --var: ... }` di `src/index.css` untuk menimpa CSS custom property (warna) tema.
2. Toggle class `dark` di `<html>` berdasarkan **konvensi penamaan**: tema dengan akhiran `-light` pada key-nya (mis. `vyloserve-light`, `solarized-light`, `high-contrast-light`) menghapus class `dark`; tema lain menambahkannya — ini yang mengendalikan utility Tailwind `dark:*` di seluruh aplikasi.
3. Sinkronisasi warna native titlebar Windows via DWM API (`window.pywebview?.api?.apply_titlebar_theme(theme)`), memastikan warna caption bar dan teks titlebar native Windows berubah secara real-time mengikuti tema yang dipilih.

15 tema yang tersedia (lihat array opsi `<Select>` searchable ber-swatch di `SettingsModals.tsx`, dan blok `[data-theme="..."]` di `index.css`): `vyloserve-dark` (default), `vyloserve-light`, `darcula-dark`, `solarized-dark`, `solarized-light`, `high-contrast-dark`, `high-contrast-light`, `monokai-dark`, `dracula-dark`, `nord-dark`, `xp-luna-light`, `xp-zune-dark`, `catppuccin-dark`, `tokyo-night-dark`, `gruvbox-dark`.

Dipanggil dari 2 titik: bootstrap awal di `App.tsx` (baca `get_app_settings()` sekali saat `isApiReady`) dan `handleThemeChange()` di `SettingsModals.tsx` (saat user mengganti tema lewat dropdown). Sebelumnya kedua titik ini menduplikasi logika "set `dataset.theme` + toggle class `dark`" secara terpisah — sekarang keduanya memanggil `applyTheme()` yang sama, jadi otomatis tetap sinkron.

### Palet Warna Utama (Tailwind CSS)

> ⚠️ **Koreksi:** Tabel ini sebelumnya salah mengklaim warna tombol primer ("Install"/"Save") adalah `bg-emerald-600`/`500` — audit konsistensi UI (lihat `docs/ui_consistency_guide.md`) mengonfirmasi mayoritas tombol primer di kode nyata memakai token `bg-primary` (biru secara default, ikut berubah per tema). Emerald dipakai KHUSUS untuk state "Running"/"Start" pada toggle service, bukan tombol primer generik. Tabel di bawah sudah dikoreksi; **`docs/ui_consistency_guide.md` adalah rujukan utama & lebih detail** untuk aturan warna/komponen UI -- bagian ini hanya ringkasan.

| Peran Warna | Kode Tailwind | Theme-aware? | Penggunaan Utama |
|---|---|---|---|
| **Background Aplikasi** | `bg-slate-900` | Ya (`--theme-slate-900`) | Warna dasar kanvas jendela aplikasi utama (sesuai *background_color* `main.py`). |
| **Surface & Card** | `bg-slate-800` | Ya | Elemen melayang seperti Sidebar, Header, Modal, dan Container Card. |
| **Elevated Surface** | `bg-slate-700` | Ya | Elemen interaktif saat di-hover, *border*, atau pemisah (*divider*). |
| **Primary Accent (Aksi/Aktif)**| `bg-primary` | Ya (`--theme-primary`) | Tombol primer ("Install", "Save") — lihat komponen `Button` di `docs/ui_consistency_guide.md`. |
| **Success / Running** | `bg-emerald-500` / `600` | Ya | Toggle switch aktif, state "Start"/"Running" pada `ServiceToggleButton`. |
| **Warning / Stop** | `bg-amber-500` / `600` | Ya | State "Stop" pada `ServiceToggleButton` (pasangan emerald di atas). |
| **Danger / Error** | `bg-red-600` | **Tidak (sengaja statis)** | Tombol destruktif ("Delete", "Stop paksa"), indikator status "Error/Offline" — merah sengaja sama di semua tema untuk sinyal bahaya universal. |
| **Info / System** | `text-blue-500` | Tidak (statis) | Teks informasional dan lencana penanda komponen sistem bawaan OS (*Native/System*). |
| **Teks Utama (Primary)** | `text-slate-100` | Ya | Judul halaman, teks tombol utama, nilai konfigurasi. |
| **Teks Sekunder (Muted)** | `text-slate-400` | Ya | Deskripsi tambahan, teks pembantu (*help text*), placeholder *input*. |

### Tata Letak (Layout) & Gaya (Style)
- **Spasial & Bentuk:** Menggunakan sudut melengkung moderat (`rounded-lg` / `rounded-xl`) dengan drop shadow halus (`shadow-md`, `shadow-lg`) untuk memberi kedalaman pada Modal dan *Card*.
- **Tipografi:** Menggunakan font *sans-serif* bawaan sistem OS (standar Tailwind) agar *render* UI terasa natif di Windows.
- **Ikonografi:** Sepenuhnya ditenagai oleh **Material Symbols Outlined** yang dikendalikan proporsinya via utility class `text-[Npx]`.

### 2.2 Standar Skala Tipografi Kanonik (Typography Scale)

Seluruh teks UI non-ikon di `frontend/src/` **WAJIB** mengikuti skala tipografi Tailwind kanonik berikut (`text-xs` = 12px hingga `text-2xl` = 24px) agar hierarki visual seragam lintas modul dan terbaca nyaman di desktop:

| Peran Tipografi | Kelas Tailwind Kanonik | Ukuran | Penggunaan Utama |
|---|---|---|---|
| **Page Title** | `text-2xl font-semibold` | 24px | Judul utama halaman di `PageHeader` (`h1` / `h2`). |
| **Hero / Empty State Heading** | `text-xl` / `text-2xl` | 20px / 24px | Judul hero, metrik besar dashboard, atau heading `EmptyState`. |
| **Modal Title & Settings `h3`** | `text-lg font-semibold` | 18px | Judul dialog `<Modal>` dan heading seksi `h3` di halaman Settings. |
| **Card Title / Sub-section `h4`** | `text-base font-semibold` atau `text-sm font-semibold` | 16px / 14px | Judul `<Card>` dan sub-seksi internal `h4`. |
| **Body / Input / Primary Button** | `text-sm` | 14px | Teks paragraf utama, input form standar, dan tombol ukuran `md` (`Button`). |
| **Label / Helper / Table Header / Badge / Compact Button** | `text-xs` | 12px | Label form (`FieldLabel`), helper text, header & sel tabel padat, badge/chip status, serta tombol `sm`. |

**Aturan Ketat & Guard Otomatis:**
- **Larangan Ukuran Arbitrer Non-Ikon:** Penggunaan kelas piksel arbitrer `text-[9px]`–`text-[17px]` (termasuk nilai desimal seperti `text-[10.5px]`) **DILARANG** pada elemen teks non-ikon (label, badge, metadata, sel tabel, tooltip, dsb.). Gunakan skala standar Tailwind (`text-xs`, `text-sm`, `text-base`, `text-lg`, `text-xl`, `text-2xl`).
- **Pengecualian Ikon Material Symbols:** Elemen ikon `<span className="material-symbols-outlined ...">` **dikecualikan** dan tetap memakai ukuran piksel presisi `text-[Npx]` (mis. `text-[14px]`, `text-[16px]`, `text-[20px]`) agar proporsi glif ikon sejajar presisi dengan baris teks atau hit target tombol.
- **Tanpa Konflik Kelas Ukuran Teks:** Satu atribut `className` statis tidak boleh mencampur dua kelas skala ukuran teks tanpa prefix varian (mis. `text-sm ... text-xs`).
- **Verifikasi Otomatis:** Kepatuhan aturan ini dijaga oleh guard test [`frontend/tests/typography.test.ts`](../frontend/tests/typography.test.ts) yang memindai seluruh file `.ts`/`.tsx` di `frontend/src/`.

---

## 3. Struktur Komponen Berbasis *Atomic Design*

Arsitektur *frontend* di proyek ini mematuhi paradigma **Atomic Design**, yang mengurai kompleksitas UI ke dalam 5 lapisan komposisional:

### 1. Atoms (Atom)
Elemen antarmuka terkecil dan paling dasar, yang tidak dapat dipecah lagi. Sejak audit konsistensi UI (lihat `docs/ui_consistency_guide.md` untuk spesifikasi lengkap & rasional), atom-atom paling sering diduplikasi manual kini punya komponen bersama di `src/components/`, bukan lagi ditulis ulang per halaman:
- **`<Button>`** (`components/Button.tsx`): variant `primary|secondary|ghost|danger|danger-ghost`, size `sm|md|icon`. Sumber kebenaran tunggal untuk warna/ukuran/radius tombol di seluruh aplikasi.
- **`<ServiceToggleButton>`** (`components/ServiceToggleButton.tsx`): khusus tombol Start/Stop service (warna+ikon+label berganti berdasar `isRunning`), sengaja terpisah dari `Button` karena sifatnya state-driven, bukan intent statis.
- **`<ToggleSwitch>`** (`components/ToggleSwitch.tsx`): sakelar on/off (`checked`, `onChange`, `tone: 'primary'|'status'`). Dipakai di `Sidebar.tsx` (toggle service, `tone="status"`), Dashboard (3 kartu service, `tone="primary"`), `tools/git/Main.tsx` & `runtimes/Main.tsx` (registrasi PATH). **Pengecualian yang SENGAJA tidak dimigrasikan**: toggle ekstensi di `php/Settings.tsx` (murni dekoratif, klik ditangani parent `<button>` lewat `pointer-events-none`, pola interaksi berbeda) dan toggle pre-release di tab Updates `SettingsModals.tsx` (`role="switch"` native, bukan checkbox) — keduanya kandidat Fase 2 kalau mau diselaraskan lebih lanjut.
- **`<Select>`** (`components/Select.tsx`): dropdown generik, `searchable` bisa dimatikan (`searchable={false}`). Menggantikan 3 combobox custom yang dulu diduplikasi (`database/NewInstance.tsx`, `tools/tunnels/Main.tsx`, `tools/tunnels/InstallZrok.tsx`). 17 `<select>` native lain (PHP/Apache version picker, theme picker, dsb) **belum** dimigrasikan — direncanakan Fase 2.
- **`<Input>`** (`components/Input.tsx`): Komponen input form dasar theme-aware yang menyatukan styling *focus ring*, radius, border, background, dan penanganan status disabled/error di satu pintu. Menjamin pemenuhan aturan a11y (`id` berpasangan dengan `<FieldLabel htmlFor="...">`) di seluruh form baru.
- **`<TableActionMenu>`** (`components/TableActionMenu.tsx`): Menu popover aksi dropdown serbaguna untuk baris tabel (`<DataTable>`), mengisolasi trigger menu elipsis (`...`), navigasi keyboard, dan daftar aksi (View, Edit, Logs, Delete).
- **`<StatusBadge>`** (`components/StatusBadge.tsx`): Lencana visual penanda status (`running`, `stopped`, `installed`, `not_installed`, `syncing`, `warning`, `error`, `neutral`), mengekstrak fungsi `getStatusTheme()` yang dipakai bersama oleh `Card.tsx` untuk menghapus duplikasi styling status.
- **Ikon**: `<span className="material-symbols-outlined">...</span>`.

### 2. Molecules (Molekul)
Kumpulan Atom yang disatukan menjadi komponen UI sederhana dengan 1 fungsi spesifik.
- **`PageHeader.tsx`**: Menyatukan judul teks (Atom) dan sub-deskripsi (Atom) atau tombol aksi di ujung kanan.
- **`SkeletonCard.tsx`**: Molekul *loading state* pengganti Card sebelum data tersedia.
- **`ProgressStatusBlock.tsx`**: Molekul reusable penggabung `<ProgressBar>` dan teks status proses latar belakang.
- **Form Fields (Pasangan Label + Input)**: Penggabungan `<label>` dengan *accessibility* `htmlFor` dan `<input>` ber-id sama (kewajiban standar *accessibility* VyloServe).

### 3. Organisms (Organisme)
Gabungan dari Molekul dan Atom yang membentuk satu bagian (blok) UI kompleks dan memiliki konteks bisnis mandiri.
- **`Card.tsx`**: Organisme standar pembungkus modul (menyatukan Molekul header Card, Atom tombol aksi, dan lencana status *auto-theming* warna berdasar status "running/error").
- **`Modal.tsx`**: Komponen kontainer dialog *popup* terpusat dengan *backdrop* gelap.
- **`LogsPanel.tsx` / `SettingsModals.tsx` (tab Updates, fungsi lokal `UpdatesTabContent`)**: Organisme super-kompleks dengan berbagai *state internal*, tab filter, dan mekanisme *event listener*.

### 4. Templates (Templat)
Pola tata letak layar ("Golden Standard") yang belum diisi data nyata, mengatur susunan letak Organisme di dalam halaman.
- **Golden Standard Module Template**: Pola `PageHeader + SkeletonCard + EmptyState + (Mapping n-Card)`. Dipakai secara seragam oleh seluruh modul (Apache, PHP, Database, Runtimes, Git). 

### 5. Pages (Halaman / Layar)
Implementasi dari Template dengan memuat data (Logika Bisnis/State) dari *Backend API* dan memberikan konteks utuh. Ini adalah file-file `Main.tsx` di dalam folder `src/menu/` yang kini berperan ramping sebagai orchestrator view.
- `Apache/Main.tsx`, `Php/Main.tsx`, `Database/Main.tsx`, `Dashboard/Main.tsx`, `Runtimes/Main.tsx`, `tools/git/Main.tsx`, `tools/tunnels/Main.tsx`.

### 6. Domain Contexts & State Decoupling (`src/context/`)
Untuk memisahkan logika bisnis dari komponen presentasi visual (Separation of Concerns & SRP), state dan handler aksi diekstrak ke dalam React Context terdedikasi per-domain modul:
- **`ApacheContext.tsx`** (`<ApacheProvider>`, `useApache()`): Mengelola status Apache, instalasi, dan operasi CRUD vhost.
- **`PhpContext.tsx`** (`<PhpProvider>`, `usePhp()`): Mengelola multi-instance PHP, port bindings, konfigurasi php.ini, dan switch ekstensi.
- **`DatabaseContext.tsx`** (`<DatabaseProvider>`, `useDatabase()`): Mengelola engine MySQL/PostgreSQL, password change, port, dan server logging.
- **`DashboardContext.tsx`** (`<DashboardProvider>`, `useDashboard()`): Mengelola agregasi global service toggle, monitoring CPU/RAM, suggestions, dan recent projects.
- **`RuntimesContext.tsx`** (`<RuntimesProvider>`, `useRuntimes()`): Mengelola status engine (Node.js, Python, Java, Go), registrasi Windows User PATH, dan install modal lifecycle.
- **`TunnelsContext.tsx`** (`<TunnelsProvider>`, `useTunnels()`): Mengelola tunneling zrok dan Cloudflare, auto-detect target project port, token, dan share sessions.
- **`GitContext.tsx`** (`<GitProvider>`, `useGit()`): Mengelola PortableGit detection, PATH management, dan status instalasi.
- **`AiContext.tsx`** (`<AiProvider>`, `useAi()`): Mengelola SSE token streaming, model selection, chat history, dan action card execution state.
- **`ToastContext.tsx` & `AlertContext.tsx`**: Notifikasi pop-up sekilas, panel riwayat notifikasi, dan konfirmasi modal berbasis Promise (`confirm()`).

Dialog modal inline dan blok kontrol kompleks yang awalnya menumpuk di file `Main.tsx` (yang menyebabkan Cognitive Complexity tinggi) diekstrak ke komponen terpisah (misalnya `ApacheInstallModal.tsx`, `PhpSettingsModal.tsx`, `DatabaseSettingsModal.tsx`, `RuntimeEnginePanel.tsx`, `TunnelsComponents.tsx`).

---

## 4. Routing & Layout Global (`App.tsx`)

### 4.1 Routing Manual (Bukan React Router)

`activeMenu` adalah `useState<string>` (default `'dashboard'`) yang menentukan halaman aktif. Nilai valid (22 modul terdaftar):
- **Core Server & Runtimes (6)**: `dashboard`, `projects`, `apache`, `php`, `database`, `runtimes`
- **Developer Workspace & Collaboration (4)**: `ai-assistant`, `terminal`, `git`, `tunnels`
- **Network & System Diagnostics (3)**: `mail-sandbox`, `webhook-inspector`, `port-manager`
- **Developer Utilities Hub (5)**: `json-studio`, `jwt-debugger`, `crypto-generator`, `regex-epoch`, `data-converter`
- **Dokumentasi & Konversi Ringan (4)**: `docs-reader`, `qr`, `base64`, `url-encode-decode`

**Implikasi penting:** Navigasi `Sidebar.tsx` hanyalah `onSelectMenu(id) → setActiveMenu(id)` — tidak ada URL/history, tidak bisa back/forward browser (memang sengaja diblokir juga oleh `AppInterceptor`, lihat §4.2).

### 4.2 Siklus Mount Halaman: Lazy-Mount on First Visit + Keep-Alive After Visited (`visitedMenus`)

```mermaid
flowchart TD
    App[App.tsx: activeMenu + visitedMenus state] --> Dash["DashboardMain (Initial)<br/>Mount on startup, class: activeMenu==='dashboard' ? block : hidden"]
    App -.->|visitedMenus.includes('projects')| Proj["ProjectsMain<br/>Mount on first visit, Keep-Alive"]
    App -.->|visitedMenus.includes('apache')| Apache["ApacheMain<br/>Mount on first visit, Keep-Alive"]
    App -.->|visitedMenus.includes('php')| Php["PhpMain<br/>Mount on first visit, Keep-Alive"]
    App -.->|visitedMenus.includes('database')| Db["DatabaseMain<br/>Mount on first visit, Keep-Alive"]
    App -.->|visitedMenus.includes('ai-assistant')| Ai["AiAssistantMain<br/>Mount on first visit, Keep-Alive"]
    App -.->|visitedMenus.includes('terminal')| Term["TerminalMain<br/>Mount on first visit, Keep-Alive"]
    App -.->|visitedMenus.includes('runtimes')| Rt["RuntimesMain<br/>Mount on first visit, Keep-Alive"]
    App -.->|visitedMenus.includes(toolId)| Tools["... modul tools & utilitas lain<br/>Mount on first visit, Keep-Alive"]

    style Dash fill:#264,color:#fff
    style Proj fill:#264,color:#fff
    style Apache fill:#264,color:#fff
    style Php fill:#264,color:#fff
    style Db fill:#264,color:#fff
    style Ai fill:#264,color:#fff
    style Term fill:#264,color:#fff
    style Rt fill:#264,color:#fff
    style Tools fill:#264,color:#fff
```

Untuk mengeliminasi fenomena *Thundering Herd* (di mana dulunya ke-22 modul halaman di-*mount* serentak di satu frame saat startup dan membanjiri komunikasi IPC Python–JS), VyloServe menerapkan pola **Lazy-Mount on First Visit + Keep-Alive After Visited**:
- Saat aplikasi baru dibuka, `visitedMenus` hanya berisi `['dashboard']`. Hanya `DashboardMain` yang di-*mount* ke DOM dan mengeksekusi `useEffect` inisialisasinya.
- Ketika pengguna pertama kali berpindah ke menu lain (misal Apache, Projects, atau Terminal), modul tersebut didaftarkan ke `visitedMenus` dan di-*mount* untuk pertama kalinya.
- **Keep-Alive (State Persisten):** Setelah pernah dikunjungi, komponen halaman **TIDAK PERNAH di-unmount** saat pengguna berpindah ke tab lain, melainkan disembunyikan menggunakan class `hidden`. State form, terminal shell aktif, tab terpilih, dan konfigurasi tampilan tetap terjaga seutuhnya.

### 4.3 Sequence Diagram: Bootstrap Aplikasi & Geometry-Matched App Shell

```mermaid
sequenceDiagram
    participant Main as main.tsx
    participant App as App.tsx (AppContent)
    participant PyWV as window.pywebview.api
    participant I18n as i18n.ts
    participant Settings as SettingsManager (backend)
    participant Dash as DashboardContext

    Main->>App: render <App/>
    App->>App: useState isApiReady = false
    Note over App: Selama belum ready:<br/>render AppSkeletonLayout (Geometri 1:1 identik:<br/>Sidebar 260px + Dashboard Wireframe + LogsPanel 128px)
    loop polling setiap 100ms (atau event 'pywebviewready')
        App->>PyWV: cek window.pywebview?.api?.test_connection tersedia?
    end
    PyWV-->>App: API siap
    App->>App: setIsApiReady(true)
    App->>Settings: api.get_app_settings()
    Settings-->>App: {language: "id", ...}
    App->>I18n: lazy import + i18n.changeLanguage(language)
    App->>App: render Shell Asli (Sidebar + DashboardMain + LogsPanel)
    Note over Dash: Atomic Initial Bootstrap via Promise.allSettled:<br/>loadDashboardConfig + fetchRecentProjects + fetchServicesStatus
    Dash->>Dash: isGlobalLoading & isLoadingProjects selesai bersamaan
    Note over App: Zero CLS: Konten asli masuk dengan efek halus .vylo-fade-in
```

### 4.4 `Sidebar.tsx`

- **4 grup menu hardcoded, masing-masing flat list** (bukan nested/dropdown — lihat poin "Riwayat" di bawah), dengan kriteria kategorisasi eksplisit yang WAJIB diikuti saat menambah item menu baru:
  - `MAIN_MENU` (dashboard) — halaman overview/landing, selalu di urutan paling atas.
  - `SERVICES` (apache, php, database) — item yang punya status running/stopped NYATA + toggle switch yang benar-benar berfungsi (endpoint `start_service`/`stop_service` ada di backend).
  - `TOOLS` (tunnels, runtimes, git) — aksi yang terikat ke project/environment aktif, TANPA status running persisten (karenanya tidak pernah punya toggle switch). Urutan di dalam grup ini: Tunnels → Runtimes → Git, mengikuti perkiraan frekuensi pemakaian (Tunnels relatif sering dipakai untuk share project; Git di VyloServe cuma "handler" status/konfigurasi — tidak bisa menjalankan perintah git dari aplikasi — jadi relatif paling jarang disentuh di antara ketiganya).
  - `UTILITIES` (qr, base64, url-encode-decode) — konverter data berdiri sendiri, nol keterkaitan ke project/backend (bisa dipakai walau tidak ada project VyloServe apa pun yang sedang berjalan).
  - **Catatan penting:** "frekuensi pemakaian" di atas adalah heuristik/observasi, BUKAN data telemetri nyata — aplikasi ini sengaja tidak punya analytics/usage-tracking apa pun. Kalau observasi pemakaian nyata berubah di kemudian hari, urutan ini boleh direvisi, tapi tetap lewat kriteria kategorisasi di atas (status running vs aksi project vs konverter berdiri sendiri), jangan cuma menyusun ulang tanpa prinsip.
  - **Riwayat:** Runtimes awalnya salah ditaruh di `SERVICES` walau tidak pernah punya toggle yang berfungsi (tidak ada endpoint `start_service`/`stop_service('runtimes')` di backend) — gejalanya ditambal dengan flag `hasToggle: false` alih-alih memperbaiki kategorinya. Grup `TOOLS` sendiri sebelumnya juga pernah berupa dropdown collapsible (dengan komponen `ToolsNavItem` + indikator ikon `chevron_right`) sebelum diratakan jadi flat list (lihat `docs/known_bugs.md` #33), lalu kemudian dipecah lagi jadi `TOOLS`+`UTILITIES` terpisah karena isinya ternyata campuran dua sifat berbeda (lihat `docs/known_bugs.md` entri terkait usability menu). Keduanya sekarang sudah benar: Runtimes pindah ke `TOOLS` (sesamanya sama-sama tanpa toggle), dan `hasToggle: false` tidak lagi diperlukan di mana pun karena setiap item di `SERVICES` sekarang memang benar-benar punya toggle yang berfungsi.
- **Dipecah jadi sub-komponen** (pola sama dengan `ApacheStatusSection`/`ApacheProjectCard` di `apache/Main.tsx`, lihat §5.1): `SidebarHeader`, `ServiceNavItem` (dipakai utk `SERVICES`, merender toggle switch kalau `hasToggle: true`), `PlainNavItem` (dipakai bersama utk `TOOLS` **dan** `UTILITIES` — keduanya butuh tombol identik tanpa toggle, jadi sengaja satu komponen dipakai ulang untuk mencegah duplikasi JSX), `SidebarFooter` — masing-masing fungsi terpisah di file yang sama, menerima data lewat props, dirender dari `Sidebar()`. Awalnya seluruh JSX ditulis inline di satu fungsi `Sidebar()` dan Cognitive Complexity-nya menembus 19 (batas SonarQube 15) karena akumulasi percabangan `isDesktopCollapsed` di banyak blok berbeda; ekstraksi ini menurunkannya tanpa mengubah perilaku (setiap sub-komponen dipindah verbatim, cuma dibungkus fungsi + props). Kalau menambah percabangan baru ke salah satu blok ini, pertimbangkan dulu apakah blok itu masih pantas tetap di `Sidebar()` langsung atau perlu diekstrak lagi.
- **Toggle switch di tiap Service card** memanggil endpoint generik `api.start_service(id)`/`api.stop_service(id)` (bukan `start_apache_server()` spesifik) → sukses → `dispatchEvent('service_status_changed', {detail: {service, running}})` agar Dashboard & halaman modul lain ikut sinkron tanpa saling mengimpor state.
- Polling mandiri tiap 2 detik: `api.get_all_services_status()` → isi badge status tiap service + CPU% di footer sidebar.
- Search bar filter live berdasarkan nama menu ter-translate; label section (`sidebar.services`/`sidebar.tools`/`sidebar.utilities`) otomatis ikut hilang kalau filter menyisakan 0 item di grup tersebut (`{filteredX.length > 0 && (...)}`).
- **Transisi Normal <-> Collapsed Zero-Bleed & Easing Spring Sinkron:**
  Kontainer root `<nav>` dikunci dengan `overflow-hidden` dan kurva spring responsif `ease-[cubic-bezier(0.22,1,0.36,1)] duration-300`, yang diselaraskan secara frame-by-frame dengan `transition-[margin]` area konten utama di `App.tsx`. Seluruh elemen anak (Search Bar, baris nav, ToggleSwitch, footer) berada di dalam clipping mask sehingga tidak pernah ada bagian UI yang meluber atau mendahului lebar sidebar saat interpolasi. Khusus Search Bar, input dibungkus kontainer dalam `w-[260px]` di dalam wrapper `overflow-hidden`, mencegah distorsi horizontal (*horizontal squishing*) saat sidebar menyempit.
- **Mode collapsed (`isDesktopCollapsed`, ikon-rail 80px)** — konvensi yang harus diikuti kalau menambah item nav baru:
  - Elemen yang cuma perlu "disembunyikan visual saat collapsed" (label teks, dsb) boleh pakai class Tailwind (`max-w-0 opacity-0`/`hidden`) karena animasinya butuh transisi width/opacity. Namun, untuk screen reader dan tes a11y, label tetap dirender via `<span className="sr-only">{label}</span>` di dalam squircle button.
  - **Presisi Sumbu Simetri & Ergonomi Squircle (Centering):** Di dalam rail 80px, tombol navigasi tidak menggunakan `w-full text-left gap-3 px-3` (yang memicu off-center ~8px ke kiri), melainkan tombol squircle terpusat `w-11 h-11 shrink-0 mx-auto flex items-center justify-center rounded-xl transition-colors` dengan target sentuh 44x44px (Fitts's Law). Ikon berukuran statis `text-[24px] shrink-0` seragam di seluruh mode sehingga tidak pernah mengecil atau terdistorsi saat jendela dikompresi.
  - **Mikro-Interaksi Hover ala macOS Dock (Expanding Rightward Pill):** Menghilangkan ketergantungan pada tooltip native `title` OS yang lambat (~800ms) dengan menghadirkan `CollapsedHoverPill` instan (<16ms, mematuhi Doherty Threshold). Karena kontainer navigasi memiliki `overflow-y-auto overflow-x-hidden` (yang secara spesifikasi W3C CSS Overflow akan selalu memotong elemen `absolute` di batas 80px), label melayang ini dirender melalui **React Portal (`createPortal(..., document.body)`)** di layer `z-[60]` berbasis koordinat `getBoundingClientRect()`. Kapsul beranimasi melebar ke kanan (`origin-left`, `.animate-vylo-pill-expand`), berlatar frosted glass, menampilkan nama menu dan status layanan (`Running` / `Stopped`), sementara ikon di dalam squircle membesar halus (`group-hover:scale-110`).
  - **Ambient Status Dot pada Layanan Aktif:** Untuk item `SERVICES` (`ServiceNavItem`), status running ditandai oleh ambient green dot `absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-emerald-500 ring-2 ring-white dark:ring-slate-900` dengan `aria-label` informatif (`Apache (Running)` / `Apache (Stopped)`).
  - **Pemisah Antar-Seksi (Dividers):** Header seksi teks disubstitusi dengan divider halus horizontal `w-8 h-px bg-slate-200 dark:bg-slate-800 mx-auto my-1.5 shrink-0` dengan `role="separator"`.
  - **Scrollability & Footer Pinning pada Resolusi Kecil:** Container navigasi tengah menggunakan `flex-1 min-h-0 overflow-y-auto overflow-x-hidden custom-scrollbar`. Scrollbar distilisasi seragam dengan Scrollbar Global Mulus aplikasi (track transparan, rounded pill thumb dengan hover dan border clip padding). `SidebarFooter` dikunci dengan `shrink-0 mt-auto bg-surface dark:bg-slate-900 z-10`, menjamin ikon System Load dan Notification Bell selalu terlihat di bagian bawah layar tanpa pernah terpotong atau terdorong ke luar viewport pada jendela berukuran vertikal kecil (lihat `docs/known_bugs.md` #99).
  - Elemen indikator interaktif **WAJIB** di-conditional-render (`{!isDesktopCollapsed && (...)}`), **BUKAN** cuma diberi class `hidden` — pernah ada bug nyata di mana class `hidden` tampak benar di kode tapi elemennya masih terlihat karena tertimpa bug CSS lain (lihat `docs/known_bugs.md` #20) sehingga sulit dibedakan mana yang benar-benar bug dan mana efek samping; conditional-render menghapus elemen dari DOM sepenuhnya, jadi tidak ambigu.
  - Item `TOOLS`/`UTILITIES` (`PlainNavItem`) saat collapsed **tidak punya indikator visual tambahan apa pun** (tidak ada flyout submenu, tidak ada ikon kedua) — cukup ikon tunggal + native `title` tooltip, identik dengan perlakuan item `SERVICES` tanpa toggle-nya. Ini bukan keterbatasan, melainkan sengaja: tidak ada lagi nested/dropdown menu di `Sidebar.tsx` sejak Tools diratakan jadi flat list.
  - Header collapsed **hanya menampilkan tombol toggle** (`menu_open`, di-mirror `scale-x-[-1]` supaya panahnya mengarah ke kanan/"expand"), logo aplikasi **disembunyikan total** saat collapsed (bukan diganti versi icon-only). Keputusan desain (lihat diskusi UI/UX terkait): logo tidak clickable/tidak fungsional saat collapsed, sementara tombol toggle adalah satu-satunya kontrol untuk kembali ke expanded — di ruang rail 80px yang sempit, prioritaskan elemen fungsional (Fitts's Law) daripada elemen dekoratif; efek sampingnya, dengan cuma 1 elemen tersisa, ikon toggle otomatis center tanpa perlu extra layout trick.
- **Popover gear-icon di `SidebarFooter` sekarang hanya punya 2 item** (bukan 4 seperti versi dokumentasi lama): **"Settings"** (`onOpenModal('settings')` — membuka SATU modal tab terpusat, lihat §14) dan **"Quit"** (`onOpenModal('quit')`). Bahasa, System Logs, Updates, dan About **bukan lagi menu terpisah** — semuanya jadi tab di dalam modal "Settings" yang sama (general/logs/updates/about).
- Modal Settings bisa terbuka **otomatis** (langsung ke tab tertentu) lewat dua listener `window` di `Sidebar.tsx`: `vylo_open_settings_modal` (dipicu `App.tsx` saat auto-check update di startup menemukan versi baru, payload `{modal: 'updates'}` → di-translate jadi `setActiveSettingsTab('updates'); setActiveSettingsModal('settings')` — lihat §5.1) dan `vylo_update_ready` (dipicu backend `UpdaterManager` lewat `evaluate_js` setelah download selesai, agar user diarahkan langsung ke tab Updates walau modalnya sempat tertutup saat download berjalan). Lihat `docs/backend_services.md` §12 untuk sisi backend fitur Auto-Updater ini.
- **`SidebarFooter` merender `<NotificationBell />`** (lihat `docs/ui_consistency_guide.md`), **SELALU tampil termasuk saat `isDesktopCollapsed`** — beda sengaja dari tombol gear-icon Settings yang hilang total saat collapsed (`{!isDesktopCollapsed && (...)}`). Penempatan: **mode expanded** bell bersampingan dengan tombol gear-icon Settings (satu grup `div.ml-auto` di ujung kanan baris footer, sejajar dengan baris system-load); **mode collapsed** bell satu kolom vertikal DI ATAS ikon system-load (desain direvisi dari "baris terpisah di atas" setelah user feedback — lihat `docs/known_bugs.md` #47). `settingsRef` (dipakai deteksi klik-di-luar popover Settings) membungkus SELURUH `SidebarFooter` (termasuk bell) — klik di `NotificationBell` tidak dianggap "klik di luar" popover Settings, tapi ini tidak masalah karena `NotificationBell` sendiri sudah punya outside-click detection independen untuk panelnya sendiri.

### 4.5 `HeaderMobile.tsx`
Header untuk layar mobile (`md:hidden`) — tombol hamburger memicu `onMenuClick` dari `App.tsx` untuk membuka overlay sidebar.

### 4.6 Sistem Layout Dinamis & Koordinasi Tinggi System Logs (CSS Variable: `--system-logs-height`)

`LogsPanel.tsx` berada di bagian bawah jendela dan bersifat fleksibel:
- **Expanded:** Default ~196px (dan dapat di-resize interaktif oleh pengguna via drag handle dari 100px hingga 70% viewport).
- **Collapsed:** Hanya merender header bar dengan tinggi ~52px.

Komponen yang berada di dalam area halaman (`<AppPagesView>`) dan menggunakan `position: sticky` atau `position: fixed` (seperti Treeview, AI Doc Copilot, Peek Drawer, dan Edge Arrow pada module Markdown Viewer) **DILARANG** mengasumsikan tinggi panel bawah konstan (misalnya `calc(100vh - 240px)`).

#### Mekanisme Sinkronisasi Real-Time:
1. `LogsPanel.tsx` memasang `ResizeObserver` pada kontainer root-nya.
2. Setiap kali terjadi perubahan ukuran (mount, toggle expand/collapse, drag resize, atau resize jendela OS), `LogsPanel` otomatis memperbarui CSS Custom Property global:
   ```css
   document.documentElement.style.setProperty('--system-logs-height', `${height}px`);
   ```
   serta membroadcast event:
   ```javascript
   window.dispatchEvent(new CustomEvent('vylo_system_logs_resize', { detail: { height } }));
   ```
3. Fallback didefinisikan secara statis di `frontend/src/index.css`:
   ```css
   :root {
     --system-logs-height: 196px;
     --header-mobile-height: 0px;
   }
   @media (max-width: 767px) {
     :root {
       --header-mobile-height: 64px;
     }
   }
   ```
4. **Pola Layout Workspace Penuh (Fill-Screen Workspace) vs Sticky Formula:**
   - Untuk modul multi-panel workspace (seperti Terminal, AI Assistant, dan Markdown Viewer / Docs Reader), modul **WAJIB** dipromosikan ke mode `isFillScreen = true` di `App.tsx` (`flex-1 min-h-0 flex flex-col h-full overflow-hidden`).
   - Setiap panel di dalam workspace (Treeview, Document Reader, dan AI Copilot) menggunakan `h-full min-h-0 flex flex-col` dengan area scroll internal masing-masing (`flex-1 min-h-0 overflow-y-auto`). Ini menghilangkan sindrom scrollbar ganda (*double scrollbar*), mencegah clipping kontrol bawah (seperti composer chat AI), dan membuat tinggi panel menyesuaikan secara instan saat System Logs di-resize tanpa perlu kalkulasi tinggi viewport manual.
   - **Fixed Bounds Overlays (Peek Drawer & Edge Arrow Handle):**
     Variabel `--system-logs-height` tetap menjadi standar utama untuk elemen yang melayang di atas kanvas (`position: fixed`):
     - **Peek Drawer Overlay:** `top: calc(var(--header-mobile-height, 0px) + 24px); bottom: calc(var(--system-logs-height, 196px) + 16px);`
     - **Edge Arrow Centering:** `top: calc(var(--header-mobile-height, 0px) + (100vh - var(--header-mobile-height, 0px) - var(--system-logs-height, 196px)) / 2);`
   - **Dynamic Vertical Centering (Edge Arrow Handle):**
     `top: calc(var(--header-mobile-height, 0px) + (100vh - var(--header-mobile-height, 0px) - var(--system-logs-height, 196px)) / 2)`

---

## 5. Global Event Bus — Mekanisme Komunikasi Antar Komponen

VyloServe **tidak memakai Redux/Zustand/Context global untuk state lintas-komponen** — sebagai gantinya, komunikasi antar komponen yang tidak punya hubungan parent-child memakai **native browser `CustomEvent` di level `window`**. Ini adalah mekanisme paling penting untuk dipahami sebelum menambah fitur baru.

### 5.1 Peta Lengkap Event

```mermaid
flowchart LR
    subgraph Backend["Backend (Python)"]
        EL["emit_log()"] -->|window event| VLOG(("vylo_log"))
        EP["emit_progress()"] -->|window event| VPROG(("vylo_progress"))
        PWV["pywebview runtime"] -->|native| PWR(("pywebviewready"))
    end

    subgraph Frontend["Frontend (dispatchEvent manual antar komponen)"]
        SidebarToggle["Sidebar toggle switch<br/>start_service/stop_service"] -->|dispatch| SSC(("service_status_changed"))
        ModuleToggles["apache/php/database Main.tsx<br/>toggle start/stop sendiri"] -->|dispatch| SSC
        DashToggle["dashboard/Main.tsx<br/>'Start/Stop Selected'"] -->|dispatch service:'all'| SSC
        ApacheCRUD["Apache NewProject/ProjectSettings<br/>create/update/delete_project"] -->|dispatch| PLU(("project_list_updated"))
        ApacheSettings["Apache Settings.tsx<br/>set_apache_active_version"] -->|dispatch| AVC(("apache_version_changed"))
        LogSettingsModal["SettingsModals.tsx<br/>tab 'logs' — tiap toggle/Select-All<br/>(auto-save instan, bukan tombol Apply)"] -->|dispatch| VLSC(("vylo_log_settings_changed"))
        AppStartupCheck["App.tsx bootstrap<br/>check_for_updates() otomatis"] -->|dispatch| VOSM(("vylo_open_settings_modal"))
    end

    subgraph BackendUpdater["Backend (UpdaterManager, via evaluate_js)"]
        DLThread["_download_thread() sukses"] -->|native window event| VUR(("vylo_update_ready"))
    end

    subgraph BackendWindowState["Backend (main.py + Api.emit_window_state, via evaluate_js)"]
        MinRestore["window.events.minimized/restored<br/>+ AppLifecycle.on_closing() hide-to-tray<br/>+ tray 'Show VyloServe'"] -->|native window event| VWS(("vylo_window_state"))
    end

    subgraph BackendAI["Backend (AIAssistantManager via Api.emit_ai_chunk)"]
        AIStream["_stream_worker() streaming SSE"] -->|native window event| VAC(("vylo_ai_chunk"))
    end

    AppBoot2["App.tsx bootstrap<br/>get_app_settings() sukses"] -->|dispatch initial value| VDNC(("vylo_desktop_notifications_changed"))
    SettingsToggle["SettingsModals.tsx tab 'general'<br/>toggle 'Desktop Notifications'"] -->|dispatch on change| VDNC

    VLOG --> LogsPanel[LogsPanel.tsx — filter level/source dari settings.json]
    VPROG --> AllPages["SEMUA halaman modul yang sedang mounted<br/>(Apache/PHP/Database/Runtimes/Git Main.tsx)"]
    PWR --> App[App.tsx bootstrap]
    SSC --> Sidebar2[Sidebar.tsx] & Dashboard2[DashboardMain] & ModulePages["apache/php/database Main.tsx<br/>(cocokkan service ATAU 'all')"]
    PLU --> ApacheMain2[ApacheMain — refresh daftar project] & Dashboard3[DashboardMain — refresh recent projects]
    AVC --> ApacheMain3[ApacheMain — refresh status versi]
    VLSC --> LogsPanel
    VOSM --> Sidebar3["Sidebar.tsx — set tab & buka modal Settings"]
    VUR --> Sidebar3 & UpdatesModal2["UpdatesTabContent (SettingsModals.tsx) — set isReadyToInstall"]
    VWS --> ToastProvider2["ToastContext.tsx (useWindowPresence) — isMinimized/isHidden"]
    VDNC --> ToastProvider2
    VAC --> AiCtx["AiContext.tsx (AiProvider) — streaming tokens, sources, & action proposal state"]
```

| Event | Emitter | Listener | Payload |
|---|---|---|---|
| `vylo_log` | Backend `emit_log()` — dipanggil langsung di titik-titik kode tertentu (install, error, dsb., `source` auto-detect nama class) **dan** otomatis secara berkala oleh `Api`'s log watcher thread (`ApacheManager`/`DatabaseManager.tail_new_logs()`, tiap 2 detik, lihat `docs/backend_services.md` §11.2) yang menyalurkan baris baru di `error_log`/`access_log`/`db_startup.log`/`*.err` dengan `source` di-*override* eksplisit jadi `'ApacheFileLog'`/`'DatabaseFileLog'` — **kategori terpisah** dari pesan sistem `'ApacheManager'`/`'DatabaseManager'` biasa, supaya bisa difilter independen (lihat `docs/known_bugs.md` #26) | `LogsPanel.tsx` — **memfilter** berdasarkan `level`/`source` sesuai preferensi tersimpan di `data/settings.json` (`system_log_levels`/`system_log_sources`, diatur lewat modal "System Logs" — gear icon di Sidebar). `null`/tidak ada = belum dikustomisasi, tampilkan semua; array APAPUN (termasuk array kosong) = daftar eksplisit tersimpan, dipakai apa adanya — **bukan** array kosong berarti "tampilkan semua" (itu bug lama, lihat `docs/known_bugs.md` #26). Buffer dibatasi 500 entri terakhir (`MAX_LOG_ENTRIES`) agar tidak tumbuh tanpa batas di sesi panjang. | `{message, level, args, source}` |
| `vylo_progress` | Backend `emit_progress()` | Halaman modul yang sedang *mounted* — kini **memfilter berdasarkan `source`** (lihat §3.3) | `{percent, text, args, source}` |
| `pywebviewready` | Runtime pywebview (native) | `App.tsx` (bootstrap) | — |
| `service_status_changed` | `Sidebar.tsx` toggle switch, toggle start/stop di `apache/php/database Main.tsx` masing-masing, `dashboard/Main.tsx` "Start/Stop Selected" (`service: 'all'`) | `Sidebar.tsx` (self-refresh), `DashboardMain`, dan `apache/php/database Main.tsx` (masing-masing mencocokkan `e.detail.service` terhadap namanya sendiri ATAU `'all'`) | `{service, running?}` — **wajib** selalu sertakan `detail.service`; dispatch tanpa `detail` pernah jadi bug nyata, lihat `docs/known_bugs.md` #22 |
| `project_list_updated` | `NewProject.tsx`, `ProjectSettings.tsx` (Apache) | `ApacheMain.tsx`, `DashboardMain` (refresh recent projects — lihat `docs/known_bugs.md` #23) | — |
| `apache_version_changed` | `Settings.tsx` (Apache) | `ApacheMain.tsx` | — |
| `vylo_log_settings_changed` | Tab "logs" di modal Settings (`SettingsModals.tsx`) — dispatch **setiap kali** satu toggle level/kategori diklik atau tombol "Select All"/"Unselect All" ditekan (tiap perubahan langsung `save_app_settings()` lalu dispatch, **bukan** tombol "Apply"/"Save" terpisah seperti versi lama) | `LogsPanel.tsx` (re-fetch preferensi filter tanpa perlu remount) | — |
| `vylo_open_settings_modal` | `App.tsx` bootstrap — setelah `get_app_settings()` sukses, memanggil `check_for_updates()` di latar belakang; jika `is_update_available: true`, dispatch event ini | `Sidebar.tsx` — kalau `detail.modal` adalah `'updates'`/`'about'`/`'logs'`/`'general'`, set `activeSettingsTab` ke nilai itu lalu `activeSettingsModal = 'settings'` (buka modal Settings langsung ke tab terkait); nilai lain diperlakukan sebagai nama modal langsung | `{modal: 'updates'}` |
| `vylo_update_ready` | Backend `UpdaterManager._download_thread()` lewat `window.evaluate_js()` langsung (bukan lewat `emit_progress`/`emit_log`, karena ini bukan pesan log melainkan sinyal state selesai) setelah file installer selesai diunduh | `Sidebar.tsx` (set tab `'updates'` + buka modal Settings kalau belum terbuka) **dan** `UpdatesTabContent` (komponen lokal di `SettingsModals.tsx`) sendiri kalau tab Updates sudah terbuka (refresh `get_update_status()`, set `isReadyToInstall=true`) | — |
| `vylo_window_state` | Backend `Api.emit_window_state()` lewat `evaluate_js()` — dipanggil dari `main.py`'s `window.events.minimized`/`restored` (hook langsung, bukan polling — lihat `docs/backend_services.md` §13), `AppLifecycle.on_closing()` saat hide-to-tray, dan tray menu "Show VyloServe" saat window dimunculkan kembali | `useWindowPresence.ts` (hook dipakai `ToastContext.tsx`) — hanya field yang DIKIRIM (bukan `None` di backend) yang diproses, supaya "tidak berubah" bisa dibedakan dari "eksplisit jadi false" | `{minimized?, hidden?}` (boolean, field opsional) |
| `vylo_desktop_notifications_changed` | `App.tsx` bootstrap (broadcast nilai awal `enable_desktop_notifications` setelah `get_app_settings()` sukses) **dan** `SettingsModals.tsx` tab "general" (toggle "Desktop Notifications", setiap kali disimpan) | `ToastContext.tsx` — **SENGAJA tidak memanggil `get_app_settings()` sendiri** untuk nilai awal (hindari fetch duplikat + reset referential-identity `showToast` yang bisa memicu re-run `useEffect` lain yang menaruh `showToast` di dependency array-nya, lihat `docs/known_bugs.md` #45) | `{enabled: boolean}` |
| `vylo_ai_chunk` | Backend `Api.emit_ai_chunk()` lewat `evaluate_js()` dari thread `AIAssistantManager._stream_worker()` | `context/AiContext.tsx` (`AiProvider`) — menyusun token chunk streaming secara real-time, mendeteksi token selesai (`is_done: true`), menangani pesan error HTTP 401/429/Ollama offline, dan menyematkan metadata sources kutipan User Guide ke pesan aktif | `{chunk, is_done, error, message_id, sources?}` |

### 5.2 Kontrak Toast: `showToast` Menerima String yang Sudah Diterjemahkan

Konvensi ketat di seluruh codebase: pemanggil **wajib** memanggil `t(res.message, res.args)` dulu sebelum melempar ke `showToast(...)`. `ToastContext` sendiri tidak tahu apa-apa soal i18n.

```typescript
// Pola yang SELALU dipakai di semua handler:
const res = await api.some_action();
showToast(t(res.message, res.args || {}), res.status === 'success' ? 'success' : 'error');
```

### 5.3 ✅ Bug Ditemukan & Diperbaiki: Event `vylo_progress` "Bocor" Lintas Modul

Karena **semua halaman modul selalu ter-mount** (§2.2) dan **setiap halaman memasang listener `vylo_progress` sendiri**, progress bar dari instalasi Apache sebelumnya bisa ikut ter-*update* di komponen PHP jika modal PHP kebetulan sedang terbuka pada saat yang sama — payload event tidak punya field untuk membedakan progress milik modul mana.

```mermaid
sequenceDiagram
    participant Backend
    participant ApacheMain
    participant PhpMain

    Note over ApacheMain,PhpMain: Keduanya mounted bersamaan (App.tsx tidak unmount halaman)
    Backend->>Backend: install_apache() sedang berjalan (dipanggil dari ApacheManager)
    Backend-->>ApacheMain: window event 'vylo_progress' {percent: 45, text: "extracting", source: "ApacheManager"}
    Backend-->>PhpMain: window event 'vylo_progress' {percent: 45, text: "extracting", source: "ApacheManager"}
    Note right of PhpMain: PhpMain memfilter: source !== 'PhpManager' → diabaikan.<br/>Progress bar PHP TIDAK ikut bergerak.
```

**Solusi yang sudah diterapkan:**
- **Backend** (`core/api.py`): `emit_log()`/`emit_progress()` memakai `inspect.currentframe()` untuk otomatis mendeteksi nama class Manager pemanggil (`self.__class__.__name__`) dan menyertakannya sebagai field `source` di payload — **tanpa perlu mengubah satu-per-satu titik panggilan** `emit_progress(...)` yang tersebar di seluruh `core/services/*.py`.
- **Frontend**: setiap listener `vylo_progress` (`ApacheMain`, `NewProject` Apache, `PhpMain`, `PhpNewInstance`, `DatabaseMain`, `RuntimesMain`, Git `Main`) memfilter `e.detail.source` terhadap nama Manager yang relevan sebelum meng-update state progress. `ApacheMain` menerima dua sumber (`ApacheManager` dan `ProjectManager`) karena satu halaman itu menampilkan progress untuk instalasi Apache maupun pembuatan project baru.
- Sebagai bagian dari perbaikan ini, 4 titik di `core/services/project.py` yang sebelumnya memanggil `window.evaluate_js()` secara manual (bypass `emit_progress`, dengan escaping string manual yang rawan) diubah memakai `self._progress()` sehingga otomatis ikut mendapat `source` yang benar sekaligus escaping JSON yang aman (`json.dumps`).

### 5.4 ⚠️ Kontrak Implisit: `percent >= 100` / `percent <= 0` = "Proses Selesai"

Field `percent` di payload `vylo_progress` **selalu berupa angka absolut 0-100** (bukan fraksi 0.0-1.0 — lihat `docs/backend_services.md` §"Kontrak `progress_cb`"). Di sisi frontend, nilai ini punya **makna tersembunyi tambahan** yang tidak eksplisit di payload event itu sendiri: listener di `apache/Main.tsx`, `php/Main.tsx`, dan `database/Main.tsx` memperlakukan **`percent >= 100` atau `percent <= 0` sebagai sinyal "proses benar-benar selesai"**, lalu menjadwalkan `setTimeout(..., 3000)` untuk auto-reset `progress` ke 0 (menyembunyikan `BackgroundProgressWidget`, lihat §4.4).

Kontrak ini rawan dilanggar dari sisi backend: sebuah service **tidak boleh** memanggil `_progress(100, ...)`/`emit_progress(100, ...)` untuk *checkpoint* di tengah alur multi-tahap (mis. "konfigurasi selesai, lanjut ke tahap berikutnya") — 100% harus benar-benar berarti "tidak ada lagi yang akan terjadi". Pelanggaran kontrak ini pernah terjadi di `PhpManager.install_version()` (tahap "configuring" sempat melapor 100% sebelum instalasi Composer dimulai) dan menyebabkan `BackgroundProgressWidget` menghilang mid-instalasi — lihat `docs/known_bugs.md` #18 untuk kronologi lengkap dan perbaikannya.

Sebagai pengaman tambahan di sisi frontend (karena kontrak di atas bergantung pada disiplin setiap service backend dan bisa dilanggar lagi di masa depan), ketiga listener tersebut sekarang membatalkan (`clearTimeout`) timer auto-hide yang masih pending setiap kali ada event `vylo_progress` baru, sebelum menjadwalkan timer baru. Ini mencegah timer basi dari event 100%/0% yang ternyata bukan akhir proses menyembunyikan widget saat proses backend masih berjalan.

### 5.5 ⚠️ Kontrak Wajib: `showToast` dari `useToast()` HARUS Stabil Secara Referensial

`ToastContext.tsx`'s `showToast` dipakai di **120+ titik** di seluruh codebase, dan BANYAK di antaranya menaruh `showToast` di dependency array `useEffect`-nya sendiri (pola umum "fetch sekali saat mount + tampilkan toast error", mis. `apache/Settings.tsx`). Ini berarti **identity (referensi) `showToast` HARUS tetap sama persis selama provider tidak unmount** — kalau sampai berubah identity, SEMUA efek yang menaruhnya di dependency array ikut **re-run tak terduga**, memicu refetch/reset state yang tidak diinginkan di komponen manapun yang memanggil `useToast()`.

`showToast` dibungkus `useCallback` dengan dependency array **SELALU `[]` (kosong)**. Kalau implementasinya butuh membaca state lain yang bisa berubah (mis. `isBackgrounded`/`desktopNotificationsEnabled` untuk fitur notifikasi native — lihat `docs/known_bugs.md` #45), state tsb **WAJIB** dibaca lewat `useRef` yang di-sync tiap render (`someRef.current = someState`), **BUKAN** ditambahkan ke dependency array `useCallback`. Pola yang sama berlaku untuk `clearHistory`/`markHistoryRead`.

```tsx
// BENAR -- showToast tetap stabil, state terbaru dibaca lewat ref
const isBackgroundedRef = useRef(isBackgrounded);
isBackgroundedRef.current = isBackgrounded;

const showToast = useCallback((message, type) => {
    // ...
    if (isBackgroundedRef.current) { /* ... */ }
}, []); // <- WAJIB tetap kosong

// SALAH -- showToast berubah identity tiap isBackgrounded berganti,
// memicu re-run SEMUA useEffect lain yang menaruh showToast di deps-nya
const showToast = useCallback((message, type) => {
    if (isBackgrounded) { /* ... */ }
}, [isBackgrounded]);
```

---

## 6. Provider & Komponen Cross-Cutting

### 6.1 `ToastContext.tsx`
Context + Provider standar. `useToast()` → `showToast(message, type)`. 4 tipe (`success|error|warning|info`), auto-hilang 4000ms, container `fixed bottom-6 right-6`. **Menerima string yang sudah diterjemahkan** (lihat §3.2) — tidak terhubung langsung ke sistem i18n.

### 6.2 `AppInterceptor.tsx` (`export default GlobalAppInterceptor`)

```mermaid
flowchart TD
    CM["contextmenu event (global)"] --> Prevent[e.preventDefault selalu]
    Prevent --> InLog{target di dalam<br/>.vylo-log-area?}
    InLog -- ya --> CustomMenu["Tampilkan menu custom 'Copy'<br/>di posisi kursor (clamped ke viewport)"]
    InLog -- tidak --> NoMenu[Tidak ada menu sama sekali]

    KD["keydown event (capture phase)"] --> Block["Blokir: F12, F5, Ctrl+R,<br/>Ctrl+P, Ctrl+S, Ctrl+U, Ctrl+F, Ctrl+G,<br/>Ctrl+Shift+I/C/J, Alt+←/→"]
```

Klik di mana saja menutup context menu custom. Copy handler pakai `navigator.clipboard.writeText` dengan fallback try/catch + toast.

### 6.3 `LogsPanel.tsx`
Panel log **fixed di bawah layout**, collapsible & resizable (drag strip 1.5px, clamp 100px–80% tinggi viewport). Listener: `window.addEventListener('vylo_log', handler)` → `t(detail.message, detail.args)` (i18next fallback aman ke string asli jika key tidak ditemukan). Auto-scroll ke bawah kecuali user sudah scroll manual (`onWheel` mematikan `isAutoScroll`). Tombol: copy semua log (fallback `document.execCommand('copy')` untuk non-secure-context), toggle auto-scroll, clear, expand/collapse. Memfilter tampilan berdasarkan `level`/`source` sesuai `data/settings.json` (lihat §3.1) dan membatasi buffer ke 500 entri terakhir.

> Catatan: `LogsPanel` adalah **timeline log runtime** (event `vylo_log`), bukan progress bar, dan juga beda dari `LogFileViewerModal` di bawah (yang membaca isi FILE log tersimpan di disk, bukan event runtime).

### 6.3.1 `LogFileViewerModal.tsx`
Modal generik untuk menampilkan isi (tail) sebuah **file log persisten** langsung di dalam aplikasi — dipakai `apache/Settings.tsx` (`error_log`/`access_log`) dan `database/Main.tsx` (`db_startup.log`/native `.err` MySQL). Props: `{isOpen, onClose, title, fetchContent}` — `fetchContent` adalah fungsi yang dipanggil parent (biasanya `useCallback` yang membungkus `window.pywebview.api.get_apache_log_content(...)`/`get_database_log_content(...)`), sehingga komponen ini sendiri tidak tahu API spesifik apa yang dipanggil. Menampilkan state loading/error/empty/konten, plus tombol Refresh untuk fetch ulang manual. Lihat `docs/known_bugs.md` #25 untuk bug double-fetch yang sempat terjadi di komponen ini (fix: `t` dari `useTranslation()` tidak boleh masuk ke deps `useCallback` yang memicu efek samping otomatis).

### 6.4 `BackgroundProgressWidget.tsx`
Widget mengambang generik (pojok kanan-bawah) untuk kondisi "modal instalasi diminimize/ditutup tapi proses backend masih jalan". **Murni presentational** — props `{isOpen, progress, progressText, title?, onRestore}`, tidak mendengarkan event sendiri (parent yang dengar `vylo_progress` lalu meneruskan sebagai props). Auto-hide jika `progress <= 0 || progress >= 100` (guard internal komponen ini). Klik → `onRestore()` membuka kembali modal.

> ⚠️ Karena guard di atas hanya melihat nilai `progress` SAAT INI tanpa tahu apakah proses backend benar-benar sudah selesai, parent wajib disiplin soal kapan `progress` boleh benar-benar menyentuh 0/100 — lihat §3.4 dan `docs/known_bugs.md` #18.

### 6.5 `Modal.tsx`
Komponen generik dipakai **semua** modal di aplikasi. Props kunci: `isOpen, onClose, title, icon, children, onApply, applyText, isDanger, isDestructive, isLoading, keepMounted, customHeader, customFooter`.
- **`keepMounted`**: form instalasi tetap ada di DOM walau modal "ditutup" secara visual — dikombinasikan dengan `BackgroundProgressWidget` untuk pola "minimize" tanpa kehilangan state form/progress.
- ESC & klik-overlay menutup modal, kecuali `isDestructive || isLoading`.

### 6.6 `Card.tsx`, `PageHeader.tsx`, `EmptyState.tsx`, `SkeletonCard.tsx`
Komponen presentational murni. `Card` auto-tema warna badge berdasarkan substring teks status (`running/active/install`→hijau, `error/fail/offline`→merah, `native/os/system`→primary, default abu-abu). Kata kunci `install` ditambahkan Oktober 2026 (lihat `docs/known_bugs.md` #41) — sebelumnya status "Installed" jatuh ke tema abu-abu default karena tidak ada kata kunci yang cocok. Cabang `native/os/system` sendiri dulu hardcoded biru (`bg-blue-100` dkk), kini token `primary`; cabang hijau dulu cuma sebagian theme-aware (background stok Tailwind, teks ikut tema), sekarang full theme-aware via opacity-of-emerald-500 (lihat `docs/known_bugs.md` #42 dan `docs/ui_consistency_guide.md` §1).

---


### 6.7 AlertContext.tsx & Standarisasi Animasi (Mica UI)
Sistem UI VyloServe memiliki standarisasi ketat terkait notifikasi dan dialog untuk memastikan konsistensi UX dan animasi lintas-modul. Berikut adalah panduan penggunaannya:

#### 1. Toast (ToastContext.tsx)
Digunakan untuk **notifikasi non-blocking** (seperti status sukses, error jaringan ringan).
- **Desain (Mica UI):** Toast menggunakan efek *frosted glass* (`backdrop-blur-xl` dengan `bg-white/70` di light mode, `bg-slate-900/70` di dark mode). Background semi-transparan ini membuat teks lebih kontras dan elegan karena elemen di belakangnya di-blur.
- **Animasi:** Menggunakan @keyframes kustom di index.css (toast-in untuk masuk dari bawah, toast-out meluncur ke kanan).
- **Aturan Testing:** Karena toast memiliki *exit delay* (300ms) untuk menyelesaikan animasi `toast-out` sebelum di-unmount, **selalu gunakan waitFor** saat menguji penghapusan toast di unit test. E.g.: await waitFor(() => expect(screen.queryByText(...)).not.toBeInTheDocument());

#### 2. Alert / Confirm (AlertContext.tsx)
Digunakan untuk **konfirmasi destruktif sederhana** (misal: "Yakin ingin menghapus database?", "Yakin uninstall engine?").
- **Karakteristik:** Menghapus kebutuhan membuat state lokal (isConfirmOpen) di setiap halaman. Cukup panggil const { confirm } = useAlert(); dan di-await.
- **Elemen Interaktif:** Jika Anda membutuhkan opsi tambahan sederhana (seperti checkbox "Hapus juga raw data"), JANGAN kembali menggunakan <Modal> manual. Masukkan *uncontrolled input* (checkbox dengan ID) ke dalam properti message (ReactNode), lalu ambil nilainya lewat document.getElementById(...).checked saat onConfirm dipanggil.
- **Animasi:** Mewarisi animasi Modal.tsx secara native (scale-95 translate-y-4 menjadi scale-100).
- **Contoh non-destruktif, dua aksi berbeda hasil (bukan sekadar Yes/No):** notifikasi "Update Available" di `App.tsx` (`handleUpdateAvailable()`) memakai `confirm()` bukan untuk konfirmasi destruktif, melainkan untuk dua pilihan aksi yang berbeda — properti `message` diisi JSX box changelog mentah dari rilis GitHub (`whitespace-pre-wrap font-mono`, gaya yang sama persis dengan box changelog di tab Settings → Updates, lihat `UpdatesTabContent` di `SettingsModals.tsx`), `confirmText`/`cancelText` di-override ke `t('ui.update.alert_update_button')`/`t('common.close')`. Promise `confirm()` yang resolve `true` memicu dua hal sekaligus: dispatch event `vylo_open_settings_modal` (membuka tab Settings → Updates yang sudah ada) **dan** memanggil `start_download_update()` langsung supaya download otomatis berjalan di background — begitu tab Updates benar-benar terbuka, `get_update_status()` di `UpdatesTabContent` otomatis men-sinkronkan progress bar-nya tanpa perlu koordinasi state tambahan apa pun antar komponen.

#### 3. Modal Kustom (Modal.tsx)
Digunakan untuk **formulir kompleks atau multi-step wizard** (misal: "Form Pembuatan Instans PHP Baru", "Pengaturan Lanjutan Apache").
- **Karakteristik:** Membutuhkan state lokal (isOpen, form state). Selalu gunakan keepMounted jika proses berjalan di *background* untuk fitur *minimize* modal.
- **Lebar Standar:** Jangan melakukan override kelas lebar secara sembarangan (seperti sm:max-w-md), biarkan menggunakan default sm:w-[500px] agar proporsi di layar kecil tidak terlihat "terjepit".

### 6.8 `AiProvider` (`context/AiContext.tsx`) & Hook `useAi()`
`AiProvider` adalah context provider terpusat untuk seluruh siklus hidup komunikasi AI Assistant, manajemen streaming respons, riwayat pesan, statistik pemakaian token, dan status eksekusi kendali servis:
- **State Global AI:**
  - `messages`: Daftar percakapan `ChatMessage[]` yang memuat peran (`user`/`assistant`), konten markdown, timestamp, metadata sumber referensi (`sources`), dan blok aksi.
  - `isStreaming`: Boolean indikator streaming token aktif.
  - `actionStates`: Peta status kartu aksi (`Record<string, 'idle' | 'executing' | 'executed' | 'failed'>`) yang disinkronkan dua arah dengan disk (`data/ai_action_states.json`).
  - `usageStats`: Statistik pemakaian token & jumlah request harian (`daily`) dan mingguan (`weekly`) per provider beserta batas kuota Free Tier (`limits`), diambil via `api.ai_get_usage_stats()` dan dapat di-reset via `api.ai_reset_usage_stats()`.
  - `isFloatingOpen` & `isFloatingMinimized`: Pengontrol visibilitas widget AI mengambang.
  - `unreadCount`: Jumlah pesan masuk yang belum dilihat saat widget dalam keadaan tertutup/diminimize.
- **Konsumsi Event `vylo_ai_chunk`:**
  Mendengarkan event browser `vylo_ai_chunk` yang dipancarkan oleh `Api.emit_ai_chunk()` dari background thread backend. Token teks dirangkai secara reaktif tanpa re-render berlebih, pesan error diproses ramah pengguna, dan saat `is_done: true`, pesan final disimpan persisten ke disk melalui `api.ai_save_chat_history()` serta otomatis memperbarui `usageStats`.
- **Orkestrator Aksi Human-In-The-Loop (`executeAction`):**
  Menerima aksi terstruktur dari proposal AI (`start`, `stop`, `restart`, `switch_version`). Menjalankan fungsi backend yang tepat (`api.start_apache_server()`, `api.start_php()`, `api.start_database()`, dll), memperbarui status kartu aksi menjadi `executing` lalu `executed`, mendispatch event `service_status_changed` agar seluruh toggle dan dashboard sinkron, dan mengunci tombol dari penekanan ulang.

### 6.9 Sub-Komponen Asisten AI (`menu/tools/ai-assistant/components/`)
Seluruh sub-komponen spesifik AI ditempatkan di `menu/tools/ai-assistant/components/` (bukan di `components/` generik):
- **`AiFloatingWidget.tsx`:**
  Widget melayang yang di-mount di root `App.tsx` dan hadir di seluruh menu aplikasi. Pengguna dapat berkonsultasi mengenai konfigurasi server atau error log tanpa meninggalkan layar aktif. Mendukung mode ciut (*minimized pill*), mode penuh (*expanded window*), dan tombol tutup yang mempertahankan riwayat chat tetap utuh.
- **`AiChatInput.tsx`:**
  Komponen input teks terisolasi yang mengelola state pengetikan (`input`) secara lokal di dalam dirinya sendiri, bukan di `Main.tsx` atau `AiFloatingWidget.tsx`. Isolasi ini memastikan setiap ketukan keyboard memiliki latensi 0ms tanpa memicu *re-render* daftar balon pesan Markdown yang panjang (lihat `docs/known_bugs.md` #65).
- **`AiChatMessage.tsx`:**
  Komponen perender pesan yang dibungkus `React.memo` dengan fungsi komparator khusus. Memformat markdown pengguna dan asisten, mendeteksi dan mengekstrak blok JSON `vylo_action` (me-render `<AiActionCard>`), mengekstrak blok `vylo_suggestions` (agar tidak tampil sebagai kode mentah), serta menyajikan akordeon kutipan sumber dokumentasi (*Sources References*) jika jawaban diperkaya oleh `DocRetriever`.
- **`AiSuggestionChips.tsx` & `extractLatestSuggestions()`:**
  Mengekstrak rekomendasi pertanyaan lanjutan dari pesan asisten terakhir (blok ````vylo_suggestions ````) dan menampilkannya sebagai deretan tombol chip kontekstual tepat di atas kolom input pesan untuk percakapan satu-klik.
- **`AiUsageBadge.tsx`:**
  Lencana kompak di toolbar header AI yang menampilkan pemakaian token hari ini dan membuka popover detail kuota **Harian (Hari Ini)** serta **Mingguan (7 Hari Terakhir)** lengkap dengan progress bar persentase terhadap batas *Free Tier* provider dan tombol reset statistik.
- **`AiActionCard.tsx`:**
  Kartu proposal aksi interaktif. Menampilkan identitas service (Apache, PHP, Database), target versi atau port, dan tombol aksi "Confirm & Execute". Memiliki 4 status visual yang jelas (`idle`, `executing`, `executed`, `failed`).

## 7. Anatomi Halaman "Golden Standard"

> ⚠️ Koreksi dari dokumentasi lama: pola ini **bukan eksklusif milik Apache & PHP** — pola identik (`PageHeader + SkeletonCard + EmptyState + Card + Modal`) diterapkan konsisten di **Apache, PHP, Database, Runtimes, dan Git**.

```mermaid
flowchart TD
    A["1. Deklarasi HOOKS di baris paling atas:<br/>useTranslation, useToast, deretan useState<br/>(status install, status running, list data, state modal, progress)"] --> B["2. fetchXStatus() / fetchXInstances()<br/>set loading true → try api.get_x() → set state<br/>→ catch: showToast error → finally loading false"]
    B --> C["3. useEffect mount:<br/>fetch() awal + addEventListener('service_status_changed'/'x_changed', fetch)<br/>return cleanup (removeEventListener)"]
    C --> D["4. useEffect terpisah untuk 'vylo_progress':<br/>update progress/progressText state<br/>auto-reset ke 0 via setTimeout 3 detik setelah selesai"]
    D --> E["5. Handler aksi (Start/Stop/Install/Uninstall/Save):<br/>setIsX(true) → try { res = await api.xxx();<br/>showToast(t(res.message,res.args), res.status)<br/>if success: update state + fetch ulang + tutup modal }<br/>→ catch generic error → finally setIsX(false)"]
    E --> F["6. Render:<br/>PageHeader (icon+title+aksi utama)<br/>→ isFetching ? SkeletonCard : isInstalled ? Card : EmptyState<br/>→ BackgroundProgressWidget (floating saat modal minimized)<br/>→ Modal(s) untuk install/uninstall/settings,<br/>merender form anak via ref + useImperativeHandle(submit())"]
```

**Pola `ref` + `useImperativeHandle`:** Form di dalam Modal (mis. `ApacheInstallWizard`, `NewProject`) mengekspos method `submit(): Promise<boolean>` lewat `useImperativeHandle`, sehingga tombol "Apply" yang dikendalikan oleh `Modal.tsx` (parent) bisa memicu logic submit yang sebenarnya berada di komponen form anak — pola ini dipakai konsisten di semua form modal.

### 7.1 Konvensi Ekstraksi Sub-Komponen & Pure Function (Cognitive Complexity)

Beberapa halaman "Golden Standard" awalnya menaruh **seluruh JSX kondisional** (status card 3-state loading/installed/empty, grid daftar item, dropdown pencarian, dst.) langsung di dalam fungsi komponen `XxxMain()`, yang membuat *Cognitive Complexity*-nya melewati batas SonarQube (rule `S3776`, alasannya: banyak ternary/`&&` bersarang yang identik diulang untuk tiap engine/service). Perbaikannya **bukan** menyederhanakan logic, melainkan **mengekstrak** blok JSX yang sama ke komponen terpisah di *module scope* (di luar `XxxMain`, biasanya di atas `export default function XxxMain()` dalam file yang sama) — karena SonarQube menghitung kompleksitas **per fungsi**, blok yang diekstrak jadi fungsi sendiri tidak lagi menyumbang ke skor `XxxMain`.

Pola yang sama dipakai berulang kali, cari komponen berikut sebagai referensi sebelum menulis JSX serupa dari nol:

| File | Sub-komponen/pure-function hasil ekstraksi |
|---|---|
| `runtimes/Main.tsx` | `RuntimeEnginePanel`, `ExternalRuntimeCard`, `ExternalWarningBanner`, `RegisterPathToggle`, `EngineTabButton`, `RuntimesHeaderActions`, `RuntimesSubtitle` |
| `dashboard/Main.tsx` | `ApacheServiceCard`, `PhpServiceCard`, `DatabaseServiceCard`, `RecentProjectsSection`, plus pure function `computeCanStartStop()`, `refreshApacheStatus()`/`refreshPhpStatus()`/`refreshDatabaseStatus()`, `anyCanStart()`/`anyCanStop()` |
| `apache/Main.tsx` | `ApacheStatusSection` |
| `projects/NewProject.tsx` | `FreshInstallFields`, `ExistingProjectFields`, `AdvancedSettingsSection`, pure function `detectFrameworkForPath()` |
| `database/NewInstance.tsx` | `VersionDropdown` |
| `tools/base64-encode-decode/Main.tsx` | `EditorSection`, `PayloadInfoCard`, pure function `encodeTextToBase64()`/`decodeBase64Input()` |

Aturan praktis saat menambah fitur ke halaman-halaman ini: **jangan** tulis ulang JSX status-card/dropdown/tab-button secara inline — cek dulu apakah komponen di atas sudah menutupi kebutuhan, atau tambahkan varian baru dengan pola serupa (props eksplisit, tanpa closure ke state parent) supaya kompleksitas halaman induk tetap rendah.

### 7.2 Konvensi Aksesibilitas: Elemen Native, Bukan `div[role=...]`

Elemen yang bisa diklik/di-*focus* harus berupa elemen HTML native yang semantiknya sesuai (`<button>` untuk aksi klik, `<option>`/native listbox jika memungkinkan), **bukan** `<div onClick={...} role="button" tabIndex={0}>`. Elemen native otomatis dapat fokus keyboard, respons Enter/Space, dan styling default yang bisa di-override — pola `div[role]` butuh keyboard handler manual (`utils/a11y.ts::onEnterOrSpace`) dan tetap kena temuan SonarQube `S6819` ("use native element instead of ARIA role").

**Perhatikan elemen interaktif bersarang:** jangan bungkus konten yang SUDAH berisi elemen interaktif lain (mis. `<input type="checkbox">` di dalam toggle switch) ke dalam `<button>` — HTML tidak mengizinkan interactive content di dalam `<button>`. Solusinya (lihat `Sidebar.tsx` service item): pecah jadi `<button>` untuk bagian yang benar-benar cuma teks/ikon, dan biarkan kontrol interaktif lain sebagai sibling di luar `<button>` itu, bukan di dalamnya.

**2 pengecualian yang sengaja dipertahankan** (didokumentasikan dengan komentar `// NOSONAR typescript:S6819` **persis di baris yang dilaporkan SonarQube** — untuk tag JSX multi-baris itu berarti baris pembuka tag, bukan baris atribut manapun di dalamnya):
- `Modal.tsx` — `role="dialog"` dipertahankan; migrasi ke native `<dialog>` ditunda karena mengubah semantik focus-trap/backdrop-close/ESC yang berbeda dari implementasi `keepMounted` + animasi opacity saat ini.
- `database/NewInstance.tsx` (`VersionDropdown`) — `role="option"` dipertahankan; ini custom searchable combobox, native `<option>` tidak bisa merender ikon/checkmark per item.

### 7.3 Dukungan Tampilan Ganda (Card vs Table) pada Modul Multi-Instans

Modul yang mengelola banyak entri data atau instans (seperti **Projects Hub**, **PHP**, **Database**, dan **Runtimes**) mendukung tampilan ganda melalui kombinasi komponen bersama `<ViewModeToggle>` dan `<DataTable>`:
- **Tampilan Kartu (Cards View):** Optimal untuk representasi visual kaya konteks (kartu individual dengan badge status, indikator update, dan aksi kontekstual).
- **Tampilan Tabel (Table View):** Menggunakan `<DataTable>` dengan konfigurasi kerapatan terintegrasi (`density`: 'compact' | 'normal' | 'relaxed') yang tersimpan persisten di `localStorage`, kolom dinamis, kontainer horizontal murni (`overflow-x-auto overflow-y-hidden` tanpa double scrollbar vertikal), serta tombol aksi berformat ringkas *icon-only* via `<ServiceToggleButton iconOnly>` dan tombol aksi dengan hover tooltip `title` agar lebar kolom tetap proporsional.
- **Filtering Data Kapsul (`<FilterChips>`):** Menggantikan tab underline polos pada modul inventaris (Projects Hub dan Database) dengan pil filter interaktif lengkap dengan penghitung jumlah data numerik per kategori secara real-time.
- **Implementasi Modular:**
  - `menu/projects/ProjectTable.tsx` (digunakan di `menu/projects/Main.tsx` bersama `<FilterChips>`)
  - `menu/php/PhpTable.tsx` (digunakan di `menu/php/Main.tsx`)
  - `menu/database/DatabaseTable.tsx` (digunakan di `menu/database/Main.tsx` bersama `<FilterChips>`)
  - `menu/runtimes/RuntimeTable.tsx` (digunakan di `menu/runtimes/RuntimeEnginePanel.tsx`)
- **Modul Singleton vs Multi-Instans:** Modul dengan instans tunggal (seperti Apache saat ini) tetap mempertahankan tampilan kartu terfokus tanpa toggle, sedangkan modul multi-instans menyediakan toggle segmented button di PageHeader actions.

---

## 8. Sequence Diagram: Alur Install Service

Contoh konkret: **Install Apache** — pola yang sama berlaku untuk install PHP/Database/Node/Python/Java/Go/Git.

```mermaid
sequenceDiagram
    participant U as User
    participant Modal as Modal + InstallWizard
    participant FE as ApacheMain.tsx
    participant API as window.pywebview.api
    participant BE as Backend (ApacheManager)
    participant Widget as BackgroundProgressWidget
    participant Logs as LogsPanel

    U->>FE: klik "Install/Update" (PageHeader action)
    FE->>FE: setIsInstallServerOpen(true) + fetchAvailableVersions()
    FE->>Modal: render ApacheInstallWizard (pilih versi+port)
    U->>Modal: pilih opsi, klik "Apply"
    Modal->>FE: handleInstallApache()
    FE->>FE: setIsInstalling(true), setProgress(0)
    FE->>API: api.install_apache(version, url, port)
    par selama request berjalan (paralel, bukan dalam response yang sama)
        BE-->>Logs: emit 'vylo_log' berkali-kali (log detail proses)
        BE-->>FE: emit 'vylo_progress' berkali-kali (0→100%)
        FE->>Modal: teruskan progress/progressText sbg props
    end
    API-->>FE: response akhir {status, message, args}
    FE->>FE: showToast(t(message,args), status)
    alt success
        FE->>FE: setIsInstallServerOpen(false)
        FE->>API: fetchApacheStatus() (refresh Card)
    end
    FE->>FE: finally setIsInstalling(false)

    opt User tutup modal sebelum instalasi selesai
        FE->>Widget: isOpen = isInstalling && !isInstallServerOpen
        U->>Widget: klik widget
        Widget->>FE: onRestore() → setIsInstallServerOpen(true)
        Note over Modal: Form kembali terlihat (keepMounted = state tidak hilang)
    end
```

**Poin desain penting:** Request `api.install_apache(...)` adalah **request-response tunggal** (await sampai selesai) — progress bar **tidak** berasal dari response ini, melainkan dari event `vylo_progress` terpisah yang ditembakkan backend secara paralel selama proses berjalan. Ini pola async gabungan (request-response + event streaming) yang lebih kompleks dari sequence diagram sederhana di `docs/architecture_and_flow.md` — dokumen tersebut sudah benar soal konsep dasarnya tapi tidak menjelaskan kombinasi kedua pola ini.

---

## 9. Sequence Diagram: Alur Toggle Start/Stop

Identik untuk Apache/PHP/Database (via Card footer button) maupun via Sidebar toggle switch.

```mermaid
sequenceDiagram
    participant U as User
    participant Card as Card (footer button) / Sidebar (toggle)
    participant API as window.pywebview.api
    participant BE as Backend Manager
    participant Bus as window (CustomEvent)
    participant Other as Sidebar & DashboardMain

    U->>Card: klik Start/Stop
    Card->>Card: setIsToggling(true)
    Card->>API: isRunning ? api.stop_x() : api.start_x()
    API->>BE: proses start/stop
    BE-->>API: {status, message, args}
    API-->>Card: response
    Card->>Card: showToast(t(message,args), status)
    alt success
        Card->>Card: update state lokal
        Card->>Bus: dispatchEvent('service_status_changed', {service, running})
        Bus-->>Other: listener fetchServiceStatuses() ulang
    end
    Card->>Card: finally setIsToggling(false)
```

---

## 10. Modul: Projects Hub (`menu/projects/`)

Projects Hub adalah pusat manajemen terpadu seluruh aplikasi dan workspace lokal yang didukung VyloServe lintas-runtime (PHP, Node.js, Python, Go, Java). Modul ini mengelola siklus hidup aplikasi secara menyeluruh dan menyediakan mekanisme **toggle tampilan ganda** (*Table View* & *Card View*):

| File | Peran |
|---|---|
| `Main.tsx` | Tampilan utama Projects Hub — dilengkapi chip filter runtime horizontal (`All`, `PHP`, `Node.js`, `Python`, `Go`, `Java`), search bar real-time, toggle segmented view mode (*Table View* / *Card View*), header status jumlah proyek, dan empty state ramah. Mendukung auto-polling status dev server (`get_running_dev_servers()`). |
| `ProjectTable.tsx` | Tampilan tabel berdensitas tinggi (*High-Density Table View*, mode tampilan default) — menyajikan kolom Domain & Project Name, Target Runtime/Proxy, Document Root, Host Sync Status, serta Action Controls terpadu (Dev Server On/Off, Logs, Browse, Explorer, Terminal, Settings, Delete). |
| `ProjectCard.tsx` | Kartu proyek kaya fitur (*Card View*) — memuat informasi domain, document root, target port/runtime, dan **kontrol siklus hidup Dev Server** (`Play`/`Stop`/`Restart` dev server background process). Dilengkapi burger menu untuk buka di browser, buka direktori, buka di Terminal terdedikasi, setup vhost, dan dialog live logs server. |
| `NewProject.tsx` (forwardRef) | Form proyek komprehensif 2-mode: "Fresh Install" (scaffold Laravel, Next.js, Express, FastAPI, Gin, Spring Boot, dll.) vs "Link Existing" (deteksi otomatis framework & port dari struktur direktori). Berfungsi sebagai Single Source of Truth aplikasi. |
| `ProjectSettings.tsx` (forwardRef) | Form konfigurasi Virtual Host & Reverse Proxy — mengubah nama proyek, port proxy dev server, atau rebind versi PHP. |
| `ProjectAppLogsModal.tsx` | Dialog inspeksi log aplikasi multi-runtime (file log framework seperti `laravel.log`, console logs) dengan auto-tailing, filter level log (Info, Warning, Error), pencarian teks bebas, dan tombol ekspor. |
| `ProjectEnvModal.tsx` | Dialog editor berkas `.env` dengan fitur keamanan masking kunci/password sensitif, perbandingan visual baris per baris (*visual diffing*) sebelum menyimpan perubahan, dan auto-backup berkas `.env.bak`. |
| `ProjectSslHostsModal.tsx` | Dialog pengaturan domain sekunder dan Subject Alternative Names (SAN) untuk Virtual Host proyek, otomatis memperbarui sertifikat SSL dan file hosts Windows. |
| `ProjectServerLogsModal.tsx` | Dialog live stream log output server proses background (`get_dev_server_logs()`) dengan fitur auto-refresh dan salin log. |
| `ProjectCliInstallModal.tsx` | Modal terminal interaktif berbasis xterm.js untuk instalasi framework CLI yang membutuhkan input interaktif pengguna. |
| `ProjectNewModal.tsx`, `ProjectSettingsModal.tsx`, `ProjectDeleteModal.tsx` | Wrapper dialog modal khusus untuk pembuatan, pengaturan vhost, dan penghapusan virtual host/proyek. |

---

## 11. Modul: Apache Web Server (`menu/apache/`)

Fokus murni pada pengelolaan daemon web server Apache, konfigurasi server, direktori, serta port listener:

| File | Peran |
|---|---|
| `Main.tsx` | Status daemon Apache (running/stopped, port HTTP/HTTPS, path instalasi, toggle start/stop via `ServiceToggleButton`, update in-place). Menggunakan `<InstalledBadge>` saat terpasang. Menampilkan status server, badge status port (Port 80 HTTP & Port 443 HTTPS dengan indikator visual Listening/Ready/Conflict), pintasan berkas & direktori via `ApacheQuickLinks` (Web Root/`htdocs`, `conf`, `logs`, `httpd.conf`, `vhosts.conf`), tombol instalasi/update, dan tombol opsi konfigurasi. Seluruh pengelolaan virtual host/proyek telah didelegasikan sepenuhnya ke modul terpusat **Projects Hub** (`menu/projects/`). |
| `ApacheQuickLinks.tsx` | Kartu pintasan interaktif berisi tombol aksi cepat: buka `http://localhost` di browser, buka direktori `htdocs`, `conf`, dan `logs` di file manager OS, serta buka file konfigurasi utama `httpd.conf` dan `vhosts.conf` langsung di editor eksternal. Mendukung a11y keyboard dan hover elevation. |
| `Settings.tsx` | Modal "Global Apache Config" — pilih versi aktif (`set_apache_active_version`), shortcut buka `httpd.conf`/`vhosts.conf` di editor eksternal OS, dan tab viewer error/access log via `LogFileViewerModal`. |
| `InstallWizard.tsx` | Wizard instalasi Apache: pemilihan versi online, port HTTP (80) & HTTPS (443), deteksi OS, dan indikator progress download/ekstraksi. |
| `ApacheInstallModal.tsx` & `ApacheOptionsModal.tsx` | Wrapper modal untuk wizard instalasi versi dan konfigurasi global server Apache. |

---

## 12. Modul: PHP

| File | Peran |
|---|---|
| `Main.tsx` | Daftar instance PHP FastCGI multi-versi. Tiap instance start/stop independen (`start_php(version)`/`stop_php(version)`). Config dibuka on-demand (fetch saat modal dibuka, bukan preload). **Cek update versi engine**: `fetchAvailableVersions()` mengambil daftar versi online sekali di background, tiap instance dibandingkan via `compareVersions()` (`utils/version.ts`) terhadap versi *minor* yang sama (`majorMinor` match) — kalau ada versi lebih baru, badge amber "Update" muncul di judul `<Card>` + tombol "Update to {versi}" di `dropdownActions` (`handleUpdatePhp()` → `api.update_php()`, konfirmasi 1 langkah). Ini pola REFERENSI yang ditiru modul Database (lihat §13) — lihat `docs/ui_consistency_guide.md` §2 "Pola Badge Update Available" dan `docs/known_bugs.md` #51/#52. |
| `NewInstance.tsx` | Pilih versi, validasi port real-time terhadap `usedPorts` (dihitung dari instance existing), rekomendasi port otomatis `max(usedPorts)+1`. |
| `Settings.tsx` | Form config generik (port, memory_limit, dll) + toggle ekstensi (search filter client-side) — validasi konflik port real-time (exclude diri sendiri). |

---

## 13. Modul: Database

| File | Peran |
|---|---|
| `Main.tsx` | Triple-engine (MySQL/MariaDB, PostgreSQL, dan **Redis** portable), tab filter client-side. Listener progress unik: `percent < 0` = reset/cancel, `percent >= 100` = auto-close modal + refetch (timer auto-hide sekarang cancelable — lihat §3.4). Dropdown aksi per-instance juga punya shortcut lihat `db_startup.log`/native `.err` (MySQL saja) via `LogFileViewerModal` (`api.get_database_log_content`) — lihat §6.3.1. **Cek update versi engine**: `checkForUpdates()` memanggil `get_available_databases(engine)` sekali per engine UNIK yang terinstal (bukan per-instance), dibandingkan via `compareVersions()` (`utils/version.ts`, BUKAN `!==` string mentah — versi terpasang yang sudah lebih baru dari hasil cek tidak boleh keliru ditandai "ada update"). Badge+dropdown mengikuti pola PHP persis (§12) via `handleUpdateDatabase()`, DITAMBAH satu langkah konfirmasi backup opsional sebelum update dijalankan (`update_database(..., backup_data)`) — beda fungsional nyata dari PHP, karena `update_php()` backend tidak punya kemampuan backup. Lihat `docs/ui_consistency_guide.md` §2 dan `docs/known_bugs.md` #51/#52. |
| `DatabaseSchemaModal.tsx` | Dialog manajemen skema database visual terpadu untuk MySQL/MariaDB dan PostgreSQL: melihat daftar skema aktif, membuat skema baru, dan menghapus skema dengan validasi pencegahan penghapusan skema sistem (`information_schema`, `mysql`, `postgres`). |
| `RedisStatsWidget.tsx` | Widget pemantauan real-time khusus instance Redis: visualisasi penggunaan memori RAM (`used_memory_human` / `maxmemory`), jumlah koneksi klien aktif, rasio keyspace hit/miss, uptime, dan tombol *Ping Latency Test* interaktif. |
| `NewInstance.tsx` (forwardRef, expose `getFormData()` — **beda pola** dari modul lain yang expose `submit()`; parent yang panggil `api.install_database()` langsung) | Custom dropdown searchable untuk versi, deteksi OS, password wajib untuk PostgreSQL. Dropdown pencarian versi (bagian JSX paling kompleks) diekstrak ke `VersionDropdown` — lihat §5.1. `role="option"` pada item dropdown **sengaja dipertahankan** (bukan native `<option>`) karena butuh render checkmark/styling custom — lihat §5.2. |
| `Settings.tsx` | Form config berbeda total per engine: MySQL (`innodb_buffer_pool_size`, `character_set_server`), PostgreSQL (`shared_buffers`, `work_mem`), vs Redis (`maxmemory`, `maxmemory_policy`, `appendonly`). |
| `ChangePassword.tsx` (forwardRef, expose `submit()`) | Mengharuskan instance `status === 'running'`. Panggil `api.change_db_credentials(id, user, old, new)`. |

---

## 14. Modul: Dashboard

`Main.tsx` bukan sekadar tampilan read-only — berisi **mini Global Control Panel**:

```mermaid
flowchart TD
    Load["Mount: get_dashboard_config()<br/>isConfigLoaded.current = false selama loading"] --> Guard["useEffect auto-save<br/>DIJAGA oleh isConfigLoaded.current<br/>(cegah overwrite config sebelum load awal selesai)"]
    Guard --> UserToggle["User toggle includedServices/selectedPhp/selectedDb"]
    UserToggle --> AutoSave["save_dashboard_config() — overwrite total (lihat §11 backend)"]

    ToggleAll["handleToggleAll('start')"] --> Step1["1. set versi Apache aktif"]
    Step1 --> Step2["2. start semua PHP terpilih (skip yang sudah running)"]
    Step2 --> Step3["3. start semua DB terpilih"]
    Step3 --> Step4["4. start Apache<br/>(urutan: PHP dulu, baru Apache — hindari gateway crash)"]
```

Sparkline CPU/RAM: SVG custom (cubic-bezier path manual, bukan library chart), riwayat 20 titik data di-update tiap polling 3 detik.

Kartu ringkasan tiap service (Apache/PHP/Database) diekstrak ke `ApacheServiceCard`/`PhpServiceCard`/`DatabaseServiceCard`, dan grid "Recent Projects" ke `RecentProjectsSection` — lihat §5.1. Logic penentuan tombol Start/Stop mana yang aktif (`computeCanStartStop()`) dan refresh status per-service (`refreshApacheStatus()` dkk.) juga diekstrak jadi pure function terpisah agar `DashboardMain` sendiri tetap sederhana.

---

## 15. Modul: Runtimes & Developer Tools

### Runtimes (`menu/runtimes/`)
Tab-based (Node/Python/Java/Go), tiap engine punya komponen `InstallX.tsx` terpisah (dipanggil via `ref.current.submit()`). Jika `external.exists` terdeteksi (native install di OS), toggle "Add to PATH" **dikunci (disabled)** dengan pesan warning untuk mencegah konflik PATH. Menggunakan `<InstalledBadge>` untuk status terinstal.
- **Sub-tools & Ecosystem**: Kartu engine menampilkan versi sub-tool yang terpasang bersama runtime (seperti `npm` untuk Node.js, `pip` untuk Python, `javac` untuk Java JDK, dan arsitektur target kompilasi untuk Go).
- **Aksi Cepat Kartu (`footerActions`)**: Tiap runtime terpasang dilengkapi tombol aksi sekunder di kartu:
  - *Open Folder*: Membuka direktori instalasi terisolasi runtime di File Explorer OS (`api.open_runtime_dir(engine)`).
  - *Open in Terminal*: Menembakkan event `vylo_open_terminal_project` yang secara otomatis mengarahkan ke menu Developer Terminal (`tools/terminal/`) dan membuka sesi shell di folder runtime tersebut.

### Developer Terminal (`menu/tools/terminal/`)
Terminal pengembang lokal terintegrasi multi-tab berbasis `xterm.js` dengan websocket/IPC backend bridge:
- **Tab & Session Management**: Membuka banyak sesi shell sekaligus (PowerShell, CMD, Git Bash, WSL).
- **Runtime Environment Switcher**: Pilihan injeksi PATH runtime dinamis per-sesi (Default OS PATH vs Stack Terisolasi VyloServe).
- **Aksi Cepat & Konteks Proyek**: Mendukung navigasi otomatis ke direktori proyek (`vylo_open_terminal_project`), copy/paste keyboard shortcut, dan clear terminal.

### AI Assistant Workspace (`menu/tools/ai-assistant/Main.tsx`)
Halaman kerja penuh terdedikasi untuk berinteraksi dengan AI Server Copilot:
- **Layout & Navigasi**: Area percakapan luas dengan auto-scroll ke pesan terbaru, daftar prompt saran (*prompt chips*) di kondisi awal, indikator status model aktif di header, dan tombol "New Chat" untuk mereset sesi percakapan.
- **Side Drawer Konfigurasi Cepat**: Panel samping yang dapat dibuka/tutup untuk beralih provider (OpenRouter, Ollama, Gemini, Groq), memilih model aktif dari dropdown dinamis hasil probing, dan mengakses pengaturan API key tanpa harus berpindah ke modal Settings.
- **Konsumsi Hook `useAi()`**: Memanfaatkan context global yang sama dengan widget floating — percakapan yang dimulai di floating widget langsung terlihat di workspace ini, dan status kartu aksi tetap sinkron.

### Tunnels (`menu/tools/tunnels/Main.tsx`, `InstallTunnel.tsx`)
Integrasi DUA provider tunneling pihak ketiga untuk expose project lokal (domain `.local` Apache) ke internet publik sementara: **[zrok](https://zrok.io)** (butuh akun+token, lihat `ZrokEnableForm`/`ZrokAccountCard`) dan **Cloudflare Tunnel** (`cloudflared`, mode *quick tunnel*, tanpa akun/token — langsung share). Dipilih lewat tab internal `ActiveTab = 'all' | 'zrok' | 'cloudflare'` di dalam `Main.tsx` (bukan dua entri menu Sidebar terpisah). Mengikuti pola "Golden Standard" (`PageHeader + SkeletonCard + EmptyState + Card + Modal`, lihat §7) seperti modul lain. `ProjectDropdown` (combobox searchable, pola sama seperti `VersionDropdown` di `database/NewInstance.tsx`, lihat §7.1) untuk memilih project Apache yang akan di-tunnel. `InstallTunnel.tsx` adalah wizard instalasi environment yang **provider-agnostic** — menerima `fetchVersionsApi`/`installApi` sebagai props berupa fungsi yang sudah terikat ke provider tertentu (`Main.tsx` me-render dua instance terpisah, satu per provider; lihat `docs/known_bugs.md` #49 soal kenapa isolasi lewat callback ini dipilih, bukan argumen string `engine`). Didaftarkan di `Sidebar.tsx` grup `TOOLS` (`id: 'tunnels'`, ikon `router`) dan di-render `App.tsx` (`activeMenu === 'tunnels'`). `tunnels/Main.tsx` (1023 baris) adalah file frontend TERBESAR di repo ini.

JSX diekstrak ke beberapa sub-komponen module-scope (pola sama §7.1): `ZrokSections` (pembungkus status+daftar share aktif+tombol uninstall, khusus zrok), `ShareTargetField` (pemilih target: project Apache via `ProjectDropdown` ATAU custom URL manual, dipakai kedua provider), dan `ShareModeButton` (satu tombol pill individual di dalam segmented control pemilih mode). **Segmented Control Switch** dipakai untuk memilih mode "Project" vs "Custom URL" — alih-alih `<select>`/`<Tabs>` standar, karena cuma 2 opsi mutually-exclusive yang lebih natural sebagai pill penuh (lihat `docs/ui_consistency_guide.md` §2 "BUKAN domain `<Tabs>`"): flex container berlatar gelap (`bg-slate-900/50`), tiap opsi `flex-1` supaya terbagi rata, opsi aktif mendapat background menonjol (`bg-slate-700`).

### Git & GitLab CLI Integration (`menu/tools/git/`)
Struktur pengelolaan Git komprehensif yang memadukan kontrol lokal dan integrasi cloud:
- **Git Lokal**: Deteksi eksternal/native, toggle PATH terproteksi jika Git native terpasang, konfigurasi global (`user.name`/`user.email`), kloning remote, status working tree, staging, dan commit visual.
- **GitLab Integration Tab (`GitLabIntegrationTab.tsx`)**:
  - *Multi-Host Account Manager (`GitLabAccountModal.tsx`)*: Form penambahan akun GitLab.com dan server self-hosted privat dengan token PAT dan pemilihan protokol kloning default SSH/HTTPS.
  - *VPN Probing Guard*: Toggle `requires_vpn` yang menampilkan peringatan visual kuning bila host remote tidak terjangkau.
  - *Issues & MR Viewer*: Penjelajah daftar issue dan Merge Request aktif dengan filter status dan label.
  - *One-Click glab Installer (`InstallGitLabModal.tsx`)*: Wizard pengunduhan biner `glab.exe` portable ke folder `bin/glab/`.

### Mail Sandbox (`menu/tools/mail-sandbox/`)
Antarmuka server catch-all SMTP pengujian email lokal (`Main.tsx`, `types.ts`):
- **Layout Split View**: Sisi kiri menyajikan daftar email masuk real-time (waktu kedatangan, subjek, pengirim, penerima), sisi kanan menyajikan pratinjau pesan terpilih.
- **Multi-Tab Preview**: Tab *HTML Preview* (dirender aman di dalam iframe terisolasi), tab *Text* polos, tab *MIME Headers* untuk audit header SMTP lengkap, dan tab *Attachments* berkas lampiran dengan tombol unduh langsung.
- **Tombol Ekspor & Manajemen**: Ekspor email ke format standar `.eml` satu klik dan tombol pengosongan kotak masuk (*Clear Inbox*).

### Webhook Inspector (`menu/tools/webhook-inspector/`)
Antarmuka pengujian webhook dan logging request HTTP (`Main.tsx`, `types.ts`):
- **Riwayat Request Real-Time**: Menampilkan metode HTTP (`POST`, `GET`, dll.), path URL, dan status code respons yang dihasilkan.
- **Inspeksi Payload & Headers**: Penampil payload body JSON/form data dengan pewarnaan sintaks, tabel headers HTTP lengkap, dan parameter query URL.
- **Konfigurasi Respons Kustom**: Pengaturan status code balasan daemon lokal (`200 OK`, `400 Bad Request`, `500 Internal Server Error`).
- **Generator cURL Replay**: Tombol satu klik untuk menyalin perintah cURL terminal yang mereplikasi request yang sama secara identik.

### Port Manager (`menu/tools/port-manager/`)
Antarmuka pemindaian dan penertiban port sistem operasi Windows (`Main.tsx`):
- **High-Density Data Table**: Menggunakan komponen `<DataTable>` untuk menyajikan daftar seluruh socket TCP aktif: Nomor Port Lokal, Bind IP, Status Koneksi (`LISTENING`/`ESTABLISHED`), PID, Nama File Executable (`.exe`), dan Jalur Direktori Aplikasi.
- **Filter Pencarian Cepat**: Menyaring port instan berdasarkan angka port (misal `:80`) atau nama proses (misal `node`, `python`).
- **Safe Process Killer**: Tombol pematian proses yang menyandera port dengan konfirmasi dialog peringatan, dipagari proteksi terhadap proses sistem penting Windows dan proses inti VyloServe.

### Markdown Documentation Viewer (`menu/tools/markdown-viewer/`)
Penampil berkas dokumentasi Markdown interaktif (`Main.tsx`, `FolderTreeView.tsx`, `MarkdownRenderer.tsx`) yang terintegrasi dengan backend bridge (`md_select_directory`, `md_get_tree`, `md_read_file`, `md_get_media`).

### Base64 & URL Encode/Decode (`menu/tools/base64-encode-decode/`, `url-encode-decode/`)
**100% client-side** — tidak ada pemanggilan `window.pywebview.api` sama sekali kecuali clipboard/toast. Base64: `TextEncoder`/`TextDecoder` + `btoa`/`atob` (UTF-8 safe), mendukung mode file (drag-drop → `FileReader.readAsDataURL`, deteksi otomatis preview image dari data-URI). URL: decoding/encoding komponen atau URI penuh dengan editor tabel query parameters dua arah.

*(Catatan: Modul standalone `qr-generator/` telah dihapus dalam rangka audit keselarasan fitur; kapabilitas QR Code kini terintegrasi secara kontekstual di `menu/tools/tunnels/TunnelQrModal.tsx` untuk memindai URL tunnel aktif dari perangkat mobile.)*

---

## 16. Developer Utilities Hub (`src/menu/utilities/`)

Hub utilitas pengembang mandiri yang beroperasi 100% di sisi klien browser (*offline-first*) dengan performa instan tanpa jeda komunikasi IPC:
- **JSON Studio (`menu/utilities/json-studio/Main.tsx`)**:
  - *Split Editor & Tree View*: Menampilkan input JSON teks dan tampilan hierarki pohon interaktif yang dapat dilipat/dibuka berdampingan.
  - *Validasi Sintaks Real-Time*: Deteksi error sintaks dengan penunjuk baris dan kolom yang presisi.
  - *Formatter & Minifier*: Tombol format rapi (indentasi 2 atau 4 spasi) dan tombol pemadatan data (*minify*).
  - *Evaluasi Kueri JSONPath*: Menyaring data menggunakan sintaks kueri JSONPath interaktif (misal `$.data[*].id`).
- **JWT Debugger (`menu/utilities/jwt-debugger/Main.tsx`)**:
  - *Dekoder Segmen Tiga Warna*: Segmentasi visual kontras untuk Header (merah), Payload (ungu), dan Signature (biru).
  - *Kalkulator Kedaluwarsa Real-Time*: Membaca klaim waktu `exp`, `nbf`, dan `iat` dengan hitung mundur waktu relatif yang diperbarui tiap detik.
  - *Verifikasi Tanda Tangan Kunci Rahasia*: Memvalidasi keaslian tanda tangan token HMAC-SHA256 menggunakan secret key lokal secara offline.
- **Crypto Generator & Hasher (`menu/utilities/crypto-generator/Main.tsx`)**:
  - *Kalkulator Hashing Multi-Algoritma*: Menghasilkan hash MD5, SHA-1, SHA-256, dan SHA-512 secara instan dengan pilihan format huruf kapital/kecil.
  - *Komputasi Kriptografi HMAC*: Perhitungan HMAC-SHA256 dan HMAC-SHA512 dengan input kunci rahasia (*Secret Key*).
  - *Pembangkit Token & Password Berentropi Tinggi*: Pembangkit UUID v4 (tunggal maupun massal) dan generator password acak yang fleksibel (panjang, alfabet, angka, simbol).
- **Regex & Epoch Studio (`menu/utilities/regex-epoch/Main.tsx`)**:
  - *Interactive Regex Tester*: Editor ekspresi reguler interaktif dengan penyorotan kecocokan visual secara langsung saat mengetik, dukungan bendera regex (`g`, `i`, `m`, `s`, `u`), dan tabel grup tangkapan (*capture groups*).
  - *Unix Epoch Time Converter*: Konverter dua arah instan antara milidetik/detik Unix epoch dan tanggal lokal/UTC yang mudah dibaca manusia, dilengkapi tombol pintas *Current Time*.
- **Data Converter (`menu/utilities/data-converter/Main.tsx`)**:
  - Transformasi dua arah tanpa kehilangan data (*lossless conversion*) antara struktur format **JSON**, **YAML**, **XML**, dan **CSV** dengan penanganan indentasi dan validasi format.

### `SettingsModals.tsx`
**Direstrukturisasi total** (fitur *Unified Settings System with Theme Support*) dari beberapa modal terpisah menjadi **SATU modal tab** + 1 modal terpisah untuk konfirmasi keluar aplikasi. `SettingsModalType` sekarang hanya `'settings' | 'quit' | null` (versi dokumentasi lama menyebut 5 modal terpisah `language/about/quit/logs/updates` — ini **sudah tidak akurat**).

- **Popover gear-icon Sidebar** (lihat §4.4) cuma punya 2 item: "Settings" (`onOpenModal('settings')`, buka modal tab di tab `'general'` secara default lewat prop `defaultTab`) dan "Quit" (`onOpenModal('quit')`, modal terpisah berisi konfirmasi destruktif).
- Modal "settings" punya **sidebar tab vertikal** di sisi kiri (lebar `w-56`, bukan tab horizontal) dengan 5 tab: **General** (`tune`), **System Logs** (`filter_list`), **Updates** (`system_update`), **AI Assistant** (`smart_toy`), dan **About** (`info`). State `activeTab` dikontrol `SettingsModals` sendiri, tapi nilai awalnya (`defaultTab`) dan perubahannya (lewat event `vylo_open_settings_modal`/`vylo_update_ready`) dikendalikan `Sidebar.tsx` (`activeSettingsTab` state) — lihat §5.1.

**Tab "General"** — gabungan 2 pengaturan dalam satu tab (dipisah `<hr>`):
- **Bahasa**: radio English/Indonesian, sama seperti versi lama — `i18n.changeLanguage()` (runtime) **dan** `saveSettingsInstantly({language})` (persisted) dipanggil bersamaan tiap kali dipilih (tanpa tombol "Apply" terpisah — instan tersimpan saat diklik).
- **Tema** (`<select>`, lihat §2.1): 10 opsi tema, `handleThemeChange()` langsung set `document.documentElement.dataset.theme` + toggle class `dark` + persist ke `data/settings.json`.

**Tab "System Logs"** (`t('settings.log_level')`/`t('settings.log_source')`) — filter level/kategori untuk `LogsPanel.tsx`, dipecah 2 section:
- **Level Log**: 4 checkbox (bukan lagi `ToggleSwitch` pill seperti versi dokumentasi sebelumnya — sekarang checkbox native `<input type="checkbox">` dengan dot indikator warna di sampingnya, `dotClass` per level di array `LOG_LEVELS`, warna sama seperti `LogsPanel.getColorClass()`).
- **Kategori Modul** (`LOG_SOURCE_GROUPS`, array *grouped*): Apache & Database masing-masing cuma **1 checkbox** di UI yang meng-encode **2 source key sekaligus** (`systemKey`+`fileKey` di-push/splice bersamaan — lihat `docs/known_bugs.md` #26 untuk latar belakang kenapa 2 source key ini perlu dipisah di backend), beda dari versi dokumentasi sebelumnya yang sempat menyebut "dua toggle independen per baris" (desain itu sudah diganti; sekarang satu checkbox = Apache/Database log sistem+file sekaligus, tidak bisa dipisah granular lagi dari UI). Modul lain (PHP, Project, Runtimes, Git, SSL, Dashboard, App Settings, **Tunnels**) tetap cuma 1 source key (`fileKey` di-*omit*).
- Tombol **"Select All"/"Unselect All"** baru (`handleSelectAllSources`) — set `logSources` ke `ALL_LOG_SOURCE_KEYS` penuh atau array kosong sekaligus.
- **Tidak ada tombol "Save"/"Apply" lagi di tab ini** — setiap klik checkbox atau tombol Select All langsung memanggil `saveSettingsInstantly()` lalu dispatch `vylo_log_settings_changed` (auto-save instan, beda dari pola modal lain yang masih pakai tombol Apply eksplisit).
- ✅ **Bug ditemukan & diperbaiki saat audit ini:** `LOG_SOURCE_GROUPS` sempat memakai key `systemKey: 'SSLManager'` (huruf besar semua "SSL"), padahal class Python sebenarnya `core/services/ssl_manager.py: class SslManager` (`S` besar, `sl` kecil) — `_resolve_event_source()` backend selalu menghasilkan string persis nama class, jadi checkbox kategori "SSL" tidak pernah cocok dengan `source` manapun dan tidak berefek sama sekali. Sudah diperbaiki jadi `'SslManager'`. Detail: `docs/known_bugs.md` #32.
- ✅ **Bug serupa ditemukan & diperbaiki belakangan:** `LOG_SOURCE_GROUPS` **tidak pernah punya entri untuk `TunnelsManager` sama sekali** sejak modul Tunnels ditambahkan ke codebase — akibatnya log dari modul Tunnels tidak pernah bisa ditampilkan, dan begitu user pernah menyimpan filter kategori apa pun, log Tunnels jadi permanen tersembunyi (array tersimpan tidak mungkin memuat kategori yang tidak pernah ada checkbox-nya). Sudah ditambahkan entri `{ icon: 'router', systemKey: 'TunnelsManager' }`. Detail: `docs/known_bugs.md` #36. **🚨 Pengingat untuk ke depannya: setiap `core/services/*.py` baru yang memanggil `emit_log()` (langsung atau lewat wrapper `_log()`) WAJIB ditambahkan juga sebagai entri baru di `LOG_SOURCE_GROUPS` ini — daftar ini TIDAK otomatis mengikuti service baru.**

**Tab "Updates" (Auto-Updater)** — diekstrak jadi komponen lokal `UpdatesTabContent()` (fungsi terpisah di file yang sama, bukan modal sendiri lagi) karena kompleksitas state-nya jauh lebih besar (8 `useState`, 1 `useEffect` dengan 2 listener event). Alur lengkap:
1. **Saat tab dibuka/mount**: fetch `api.get_app_version()` (tampilkan versi terpasang saat ini — satu-satunya sumber kebenaran adalah `APP_VERSION` di `main.py`, lihat AGENTS.md aturan *Single Source of Truth*), `api.get_app_settings()` (state toggle "Terima Pembaruan Pre-release"), dan `api.get_update_status()` (resume state jika user sempat menutup modal saat download sedang berjalan — backend menyimpan progress di `UpdaterManager.state`, bukan cuma di memori komponen React yang hilang saat unmount).
2. **Cek manual** (`handleCheckUpdate`) → `api.check_for_updates()` → render salah satu dari 3 kondisi lewat `renderUpdateStatus()`: error jaringan/no-installer, "sudah versi terbaru", atau kartu hijau "update tersedia" berisi changelog + tombol download.
3. **Download** (`handleDownloadUpdate`) → `api.start_download_update(asset_url, asset_name)` — backend langsung `return` (thread berjalan di background), progress masuk lewat event `vylo_progress` biasa (difilter di `handleProgress` dengan mengecek `detail.text.includes('backend.updater')`, **bukan** filter `source` seperti halaman modul lain, karena `UpdaterManager` tidak melewati `_resolve_event_source()` — perhatikan ini kalau menambah filter event baru di tab ini).
4. **Selesai** (`vylo_update_ready`) → `isReadyToInstall=true`, tombol berubah jadi "Instal & Mulai Ulang" (`handleInstallUpdate` → `api.install_update()`, memicu installer Inno Setup mode silent dan proses VyloServe akan exit/restart di luar kendali React).
5. **Toggle Pre-release** (`handleTogglePrerelease`) langsung memanggil ulang `handleCheckUpdate()` setelah menyimpan setting, supaya user tidak perlu klik "Check" dua kali untuk melihat efek toggle-nya.

**Tab "AI Assistant" (`AiTabContent.tsx`)**:
Komponen konfigurasi AI terpusat yang mencakup:
- **Pilihan Provider LLM**: Radio/Dropdown untuk beralih antara OpenRouter, Ollama (Local), Google Gemini, dan Groq.
- **Empirical Tier Probing**: Tombol "Detect & Verify" yang menjalankan `api.detect_ai_account_tier()` dan `api.get_available_ai_models()`. Menampilkan badge tier akun (`Free`, `Pro`, `Local`) serta memvalidasi kesiapan model gratis vs berbayar.
- **API Key & Endpoint Base URL**: Field input terlindungi untuk API Key (dengan toggle show/hide password) dan Base URL yang dapat disesuaikan untuk daemon Ollama kustom (`http://localhost:11434/v1`).
- **Parameter Suhu (Temperature)**: Slider pengaturan kreativitas respons LLM (`0.0` s/d `1.0`, default `0.5`).
- **Penyimpanan Instan**: Pengaturan disimpan langsung ke `data/settings.json` via `api.save_app_settings()`.

**Tab "About"** — info versi aplikasi (`api.get_app_version()`), deskripsi singkat, tombol link GitHub & dokumentasi. Tidak ada state kompleks.

**Modal "quit"** — tetap modal terpisah (bukan tab), destruktif (`isDestructive`), konfirmasi sebelum `api.close_app()`.

⚠️ **Bug ditemukan & diperbaiki (sebelum fitur Auto-Updater sempat di-commit)** — lihat `docs/known_bugs.md` entri Auto-Updater untuk detail lengkap:
- `api.install_update()` sempat memanggil method backend yang **tidak ada** (`UpdaterManager` hanya punya `execute_update()`, bukan `install_update()`) — akan `AttributeError` tiap kali user menekan tombol install. Diperbaiki dengan menyamakan nama method di backend jadi `install_update()`.
- Beberapa teks di tab Updates (hint "boleh tutup modal saat download", "Download Complete. Ready to install!", "Install & Restart", "Checking...") sempat **hardcode Bahasa Inggris tanpa translation key**, sehingga tidak ikut berubah walau bahasa aplikasi di-set ke Indonesia. Diperbaiki dengan menambah key baru di bawah `ui.update.*` (kedua locale) dan membungkusnya dengan `t()`.

---

## 17. Sistem i18n (Terjemahan)

- Konfigurasi murni di `src/i18n.ts` via `react-i18next` + `i18next-browser-languagedetector` (fallback `en`).
- **Kontrak universal:** backend selalu return `{status, message: "translation.key", args?}` → frontend selalu `t(res.message, res.args || {})` sebelum `showToast(...)`.
- **Fallback aman:** jika key tidak ditemukan di JSON, `t()` mengembalikan string key aslinya apa adanya (tidak error) — kadang dipakai secara sengaja sebagai default value literal (`t(sidebar.menu_${id}, item.name)`, argumen kedua sebagai fallback teks bukan args interpolasi).
- Namespace key: `apache.*`, `php.*`, `database.*`, `runtimes.*`, `dashboard.*`, `tools.git.*`, `tools.base64.*`, `tools.url.*`, `components.*` (shared: interceptor/logs/progress), `sidebar.*`, `settings.*`, `common.*`.
- **Dual source-of-truth bahasa**: state runtime i18next vs `data/settings.json` persisted — disinkronkan setiap `App.tsx` bootstrap (§2.3).

---

## 18. Known Issues — Ketidaksesuaian dengan Dokumentasi Lama

| # | Klaim dokumentasi lama | Realita di kode | Dampak |
|---|---|---|---|
| 1 | Ada folder `contexts/` (ThemeContext, TranslationContext) | **Tidak ada folder `contexts/`** — i18n dikonfigurasi langsung di `src/i18n.ts`. Tema **tidak** dikelola lewat React Context — cukup `document.documentElement.dataset.theme` + class `dark` ditoggle langsung dari `SettingsModals.tsx`/`App.tsx`, dipersist ke `data/settings.json` (lihat §2.1). *(Update: klaim lama "dark mode murni tanpa light mode" sudah tidak berlaku sejak fitur Unified Settings System with Theme Support menambahkan 10 tema termasuk varian light.)* | 🟡 Struktur folder salah di dokumentasi |
| 2 | Ada folder `components/ui/` | **Tidak ada** — semua komponen flat di `components/` | 🟡 Struktur folder salah |
| 3 | Ada folder `menu/project/` terpisah | **Tidak ada** — CRUD project menyatu di `menu/apache/` | 🟡 Struktur folder salah |
| 4 | Routing tersirat pakai React Router | **State manual** (`activeMenu`) — semua halaman selalu mounted, disembunyikan via CSS | 🟡 Berdampak nyata ke perilaku (state persistence, event listener duplikasi — lihat #6) |
| 5 | "Golden Standard" hanya disebut untuk Apache & PHP | Pola identik juga diterapkan di Database, Runtimes, Git | 🟢 Penyempitan cakupan di dokumentasi lama |
| 6 | Tidak ada dokumentasi soal event `vylo_progress` yang bisa "bocor" ke modul lain | Bug nyata yang ditemukan saat audit — **sudah diperbaiki** dengan field `source` + filter di listener (§3.3) | ✅ Diperbaiki |
| 7 | Custom event bus (`service_status_changed`, `project_list_updated`, `apache_version_changed`) tidak disebut sama sekali | Ini mekanisme state-sync utama antar komponen di seluruh aplikasi | 🟡 Gap dokumentasi signifikan — sudah dilengkapi di §3 |
| 8 | Tidak disebutkan pemakaian `localStorage` | ~~Dulu dipakai 1 tempat: `NewProject.tsx` (`vylo_install_loc`)~~ — **SUDAH DIPERBAIKI**: `localStorage` tidak reliable di shell pywebview/EdgeChromium (profil WebView2 ephemeral), diganti `get_app_settings()`/`save_app_settings()`. `localStorage` sekarang tidak dipakai sama sekali di `frontend/src`. Lihat `docs/known_bugs.md` #24 | ✅ Diperbaiki |
| 9 | Tidak disebutkan dual source-of-truth bahasa (i18next runtime vs `settings.json`) | Dikonfirmasi ada, disinkronkan saat bootstrap | 🟢 Minor gap |
| 10 | File-file berikut tidak disebut sama sekali di dokumentasi lama | `NewProject.tsx`, `ProjectSettings.tsx`, `InstallWizard.tsx`, `NewInstance.tsx` (PHP/Database), `ChangePassword.tsx`, `InstallNode/Python/Java/Go.tsx`, `RuntimeVersionSelect.tsx`, `SettingsModals.tsx`, `qr-generator/Main.tsx` | 🟡 Cakupan dokumentasi lama terlalu sempit |

> Lihat juga `docs/project_structure.md` yang sudah dikoreksi agar konsisten dengan struktur folder nyata di atas.

---

## 19. Styling: Tailwind CSS v4, Cascade Layers & Ikon Material Symbols

### 19.1 🚨 WAJIB: Import CSS Pihak Ketiga Global Harus Pakai `layer()`

Proyek ini pakai Tailwind v4 (`@import "tailwindcss";` di `src/index.css`), yang membungkus seluruh utility class-nya (termasuk `text-[Npx]`, `bg-[...]`, dsb) di dalam **CSS Cascade Layer** (`@layer theme, base, components, utilities;`). Menurut spesifikasi CSS Cascade Layers, **rule yang TIDAK berada di dalam layer manapun selalu menang atas rule yang berada di dalam layer manapun** — berapa pun urutan importnya secara fisik di kode, dan meskipun spesifisitas selector-nya sama. Ini bertentangan dengan asumsi umum "yang diimport belakangan yang menang".

**Bug nyata yang pernah terjadi** (lihat `docs/known_bugs.md` #20): `material-symbols/outlined.css` diimport polos lewat `import 'material-symbols/outlined.css'` di `main.tsx` (bukan lewat CSS `@import`, jadi tidak pernah ikut sistem layer Tailwind). Rule bawaannya, `.material-symbols-outlined { font-size: 24px; }`, selalu menang atas **SELURUH** utility `text-[Npx]` yang dipasang di elemen ikon manapun di seluruh aplikasi — ikon selalu tampil 24px, tidak peduli class ukurannya apa. Bug ini nyaris tidak terlihat lewat review kode biasa karena class-nya ADA dan BENAR di JSX; masalahnya murni di urutan resolusi CSS, cuma kelihatan lewat `getComputedStyle()` di browser.

**Aturan wajib untuk import CSS baru dari `node_modules` (font, icon set, library CSS pihak ketiga apa pun) yang dipakai global:**
1. **JANGAN** `import 'package/file.css'` langsung di `main.tsx` (atau file `.tsx` mana pun) kalau CSS tersebut mendefinisikan class yang juga di-override oleh utility Tailwind (mis. `font-size`, `color`, `padding` lewat class serupa).
2. **WAJIB** import lewat CSS `@import` di `src/index.css`, diberi layer eksplisit dengan prioritas **lebih rendah** dari `utilities`:
   ```css
   @import "tailwindcss";
   @import "package/file.css" layer(base); /* atau layer(components) */
   ```
   Ini membuat CSS pihak ketiga ikut sistem cascade layer Tailwind (layer `base`/`components` selalu kalah dari layer `utilities`), sehingga utility Tailwind (termasuk `text-[Npx]`) bisa benar-benar menindihnya sesuai ekspektasi developer.
3. **WAJIB** posisikan `@import` baru itu **paling atas file**, tepat setelah `@import "tailwindcss";` dan **sebelum** rule non-`@import` apa pun (termasuk `@plugin "@tailwindcss/typography";`, `@tailwind base/components/utilities;` yang lama, `@theme`, dsb) — spesifikasi CSS mewajibkan semua `@import` berada di awal stylesheet (kecuali `@charset`); `@import` yang ditaruh setelah rule lain (seperti setelah `@plugin`) dianggap invalid dan **diabaikan browser** (linter SonarQube: `css:S8778`). Ini bukan teori — pernah kejadian nyata saat menambahkan `@import ... layer(base)` di atas, ditaruh setelah `@plugin` / `@tailwind`, dan baru ketahuan lewat SonarQube (lihat `docs/known_bugs.md` #20).
4. Kalau butuh override inline satu elemen saja (bukan aturan global), **inline style `style={{ fontSize: 'Npx' }}` tetap aman dipakai** — inline style selalu menang atas layer manapun tanpa perlu utak-atik cascade, jadi valid sebagai override lokal per-elemen. (Catatan: tidak ada lagi pemakaian nyata teknik ini di `frontend/src` saat ini — semua ukuran ikon sekarang konsisten lewat utility `text-[Npx]` langsung, seperti ikon footer `Sidebar.tsx`'s `text-[18px]`, berkat fix cascade layer di poin 1-3 di atas. Teknik inline style ini tetap didokumentasikan sebagai *fallback* valid kalau suatu saat butuh override super-lokal yang tidak mau diseragamkan lewat class.)

### 19.2 Cara Verifikasi Cepat (Sebelum Menyalahkan "Class Tidak Jalan")

Kalau sebuah utility Tailwind (apa pun, bukan cuma ikon) sepertinya "tidak berpengaruh" padahal class-nya sudah benar di JSX, JANGAN langsung asumsikan class-nya salah atau typo. Cek dulu apakah ini masalah cascade layer:
```js
// Jalankan di DevTools console / lewat automation (mis. Playwright evaluate)
getComputedStyle(document.querySelector('SELECTOR_ELEMEN')).PROPERTY_YANG_DICURIGAI
```
Kalau hasilnya berbeda dari yang diharapkan class Tailwind tersebut, curigai ada CSS lain (biasanya library pihak ketiga yang diimport global) yang mendefinisikan selector sama tapi tidak ikut sistem layer — cek urutan `<style>`/`<link>` di `<head>` browser DAN apakah masing-masing dibungkus `@layer` atau tidak, jangan cuma cek urutan import di kode sumber (urutan source TIDAK menentukan pemenang kalau salah satu unlayered).
