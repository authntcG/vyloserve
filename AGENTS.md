# VyloServe - Project Context & AI Guidelines

## 📌 Project Overview
**VyloServe** adalah aplikasi desktop pengelola server lokal (mirip XAMPP/Laragon) yang mengatur modul seperti Apache, PHP, Database, serta berbagai Runtimes (Node.js, Python, Java, Go). Aplikasi ini dibuat menggunakan Python untuk backend (menjalankan command tingkat OS) dan React untuk antarmuka pengguna (UI) modern.

## 🛠️ Tech Stack
- **Backend:** Python 3, `pywebview` (untuk Desktop GUI wrapper), `pystray` (untuk System Tray), `win11toast` (notifikasi native Windows), psutil.
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, `i18next` (untuk multi-bahasa).

## 📁 Struktur Folder Utama
```text
vyloserve/
├── core/                   # Logika Backend Python
│   ├── api.py              # Router/Facade API utama yang menjembatani React & Python
│   ├── utils/              # Helper untuk proses eksekusi OS, regex, file system, splash window (splash_window.py)
│   └── services/           # Modul Manager spesifik (Single Responsibility Principle)
│       ├── apache.py, php.py, database.py, runtimes_manager.py
│       ├── project.py, git_manager.py, gitlab_manager.py, ssl_manager.py, dashboard.py
│       ├── health_manager.py, mail_sandbox.py, webhook_inspector.py, port_manager.py, crypto_tools.py
│       └── settings.py, updater.py, tunnels.py, markdown_viewer.py, ai_assistant.py, terminal.py
├── frontend/               # Kode React UI
│   ├── src/
│   │   ├── components/     # Reusable UI generik (Modal.tsx, PageHeader.tsx, StatusBadge.tsx, ProgressStatusBlock.tsx, DataTable.tsx, FilterChips.tsx, ViewModeToggle.tsx, InstalledBadge.tsx, Input.tsx, TableActionMenu.tsx, dll)
│   │   │   └── skeleton/   # Primitif Skeleton Loading modular (Skeleton, SkeletonCard, SkeletonForm, SkeletonDocument, dll)
│   │   ├── context/        # React Context lintas-aplikasi & modul (Alert, Toast, Ai, Apache, Php, Database, Dashboard, Project, Runtimes, Tunnels, Git, GitLab)
│   │   ├── locales/        # File terjemahan JSON (en & id)
│   │   ├── menu/           # Halaman/Menu utama berdasarkan modul (apache, php, database, projects, runtimes, tools, utilities)
│   │   │   ├── tools/      # Developer tools (ai-assistant, git, terminal, tunnels, markdown-viewer, mail-sandbox, webhook-inspector, port-manager, base64, url, settings)
│   │   │   └── utilities/  # Developer utilities (json-studio, jwt-debugger, crypto-generator, regex-epoch, data-converter)
│   │   ├── hooks/          # Custom hooks lintas-komponen (useWindowPresence.ts, dll)
│   │   ├── utils/          # Helper murni non-komponen (a11y.ts, progress.ts, theme.ts, version.ts, clipboard.ts)
│   │   └── App.tsx         # Routing & Layout Utama
└── main.py                 # Entrypoint aplikasi (Setup window, Pywebview, & System Tray)
└── main.spec               # Spesifikasi PyInstaller executable bundling (datas, webview, certifi, hiddenimports)
```

## 🏗️ Arsitektur & Komunikasi (Python ↔ React)
1. **Fungsi Panggilan (React -> Python):**
   React memanggil fungsi backend menggunakan objek global yang diekspos oleh Pywebview:
   ```javascript
   const api = (window as any).pywebview.api;
   const response = await api.start_apache_server();
   ```
2. **Event Emitter (Python -> React):**
   Backend tidak mereturn progress bar, melainkan *menembakkan* event kustom (`vylo_log` dan `vylo_progress`) ke *window* UI secara *real-time*.
   ```python
   self.api.emit_log("backend.apache.starting", "info")
   self.api.emit_progress(50, "backend.apache.extracting")
   ```
   Pola yang sama dipakai untuk status jendela OS-level yang tidak bisa dideteksi murni dari DOM (minimize/hide-to-tray) — `self.api.emit_window_state(minimized=True)` menembakkan event `vylo_window_state`, dikonsumsi frontend lewat hook `useWindowPresence.ts` (dikombinasikan dengan `document.hasFocus()` untuk status "tidak fokus", yang MEMANG bisa dideteksi murni dari DOM). Dipakai untuk menggerbangi notifikasi native Windows (`win11toast`, lewat `api.show_native_notification()`) supaya hanya tampil saat window benar-benar backgrounded. Detail lengkap: `docs/known_bugs.md` #45.

### 🚨 WAJIB: Kontrak Nilai `percent` di `emit_progress()`
`percent` **selalu angka absolut 0-100**, bukan fraksi `0.0-1.0` — jangan pernah menulis kode yang mengalikan `percent` dengan rentang lain (`start + percent * span`) seolah ia fraksi. Frontend juga memperlakukan **`percent >= 100` atau `percent <= 0` sebagai sinyal "proses selesai total"** (memicu auto-hide widget progress) — **DILARANG** memanggil `emit_progress(100, ...)` untuk checkpoint di tengah alur multi-tahap, hanya untuk tahap paling akhir yang benar-benar tidak ada lanjutannya. Dua bug produksi nyata terjadi karena pelanggaran kontrak ini — lihat `docs/known_bugs.md` #16 dan #18.

## 🌐 Arsitektur Multi-Bahasa (i18n)
VyloServe menerapkan standar **Frontend-Driven i18n (Opsi 1)**.
- **Backend Python DILARANG mengembalikan pesan *hardcode*** (contoh: `"Aplikasi berhasil dijalankan"`).
- Backend **WAJIB** mengembalikan **Translation Key** beserta argumen opsional:
  ```python
  # BENAR (Dalam Python)
  return {"status": "success", "message": "backend.project.install_success", "args": {"framework": "Laravel"}}
  ```
- Frontend React menangkap kunci tersebut, lalu menerjemahkannya di UI secara otomatis:
  ```typescript
  // BENAR (Dalam React)
  showToast(t(res.message || '', res.args || {}) as string, res.status);
  ```

### 🚨 WAJIB: Translation Key Tidak Boleh Menyusul Belakangan
Setiap kali menambah **fitur baru, komponen UI baru, atau mengubah teks yang tampil ke pengguna** (baik translation key `backend.*` dari Python maupun key `ui.*`/`components.*`/dsb yang dipakai langsung di TSX), key barunya **WAJIB** ditambahkan ke **KEDUA** file locale — `frontend/src/locales/en/translation.json` **DAN** `frontend/src/locales/id/translation.json` — di commit/PR yang sama, bukan sebagai follow-up terpisah.
- **DILARANG** menyerahkan fitur dengan translation key yang hanya ada di salah satu bahasa (i18next akan fallback menampilkan key mentah seperti `"backend.apache.new_feature"` apa adanya ke pengguna jika key tidak ditemukan — ini bug yang mudah lolos karena aplikasi tidak crash, hanya terlihat "aneh").
- Sebelum menandai fitur selesai, jalankan pengecekan cepat: cari key baru yang kamu tambahkan di salah satu file locale, lalu pastikan key yang sama persis ada di file locale satunya.
- Ini konsisten dengan checklist *Definition of Done* di `docs/ai_development_guide.md` §8 (bagian Frontend) — jangan hanya dibaca, benar-benar dicentang sebelum serah terima.
- **Enforcement otomatis:** `tests/test_i18n_keys.py` memindai SEMUA literal `"backend.xxx.yyy"` di `core/` dan gagal jika ada yang tidak terdaftar di salah satu (atau kedua) file locale. Jalankan `python -m pytest tests/test_i18n_keys.py` sebelum serah terima — ini menangkap typo key dan key yang lupa ditambahkan, tapi TIDAK menangkap string hardcode yang belum diubah jadi key sama sekali (untuk itu, lihat aturan di bawah). Untuk key `ui.*`/`components.*`/`tools.*` yang murni dipakai dari TSX (tidak melalui Python), `frontend/tests/i18n.test.ts` punya test terpisah (`translation locale parity`) yang membandingkan SELURUH dot-path key set `en`/`id` dua arah — menutup celah yang tidak dijangkau `test_i18n_keys.py` (lihat `docs/known_bugs.md`).

### 🚨 WAJIB: Log & Progress Real-Time Juga Wajib Pakai Translation Key
Aturan "dilarang hardcode" di atas **tidak hanya berlaku untuk field `"message"` pada return value** — berlaku juga untuk SETIAP pemanggilan `self.api.emit_log(...)`, `self.api.emit_progress(...)`, dan wrapper privat tiap service (`self._log(...)`, `self._progress(...)`, `self._emit_log(...)`, `self._emit_progress(...)`). Ini pernah lolos secara nyata: `core/services/runtimes_manager.py` mengirim log deteksi instalasi eksternal (`"Memindai instalasi eksternal untuk engine 'node'..."`) sebagai string Indonesia mentah — muncul di panel Log meskipun bahasa aplikasi di-set ke English.
- **SETIAP** argumen `msg`/`text` pada keempat fungsi di atas **WAJIB** berupa translation key (`"backend.xxx.yyy"`), termasuk untuk log/progress yang sifatnya "cuma informasi proses" sekilas.
- Kontrak wajib untuk wrapper privat tiap service (`_log`/`_progress` di `core/services/*.py`): signature-nya **WAJIB** `def _log(self, msg: str, level: str = "info", args: dict = None)` dan **WAJIB meneruskan `args`** ke `self.api.emit_log(msg, level, args)` — jangan pernah membuat wrapper yang menelan/membuang parameter `args` (bug nyata: wrapper `_emit_log`/`_emit_progress` di `runtimes_manager.py` awalnya tidak punya parameter `args` sama sekali, sehingga semua log di file itu tidak bisa memakai interpolasi `{{engine}}`/`{{version}}` dan pengembangnya tergoda menulis f-string mentah sebagai jalan pintas).
- Saat menyalin salah satu template di `docs/ai_development_guide.md` §5, **jangan** ikut menyalin pola `except Exception as e: return {"message": str(e)}` — gunakan key generik `"backend.error.unexpected"` dengan `"args": {"e": str(e)}`, atau key spesifik service (`"backend.<service>.xxx_error"`) jika sudah ada.

### 🎨 Sistem Tema (Theming)
VyloServe punya 15 preset tema (`vyloserve-dark`/`-light`, Darcula, Solarized Dark/Light, High-Contrast Dark/Light, Monokai, Dracula, Nord, Windows XP Luna Light, Windows XP Zune Dark, Catppuccin Mocha, Tokyo Night, dan Gruvbox Dark), disimpan sebagai key `theme` di `data/settings.json` dan diterapkan lewat helper bersama `applyTheme(theme)` di `frontend/src/utils/theme.ts` (set atribut `data-theme` pada `<html>` + toggle class `dark` + override CSS variable per tema di `frontend/src/index.css` + memanggil `api.apply_titlebar_theme(theme)` untuk mensinkronkan warna caption dan teks titlebar native Windows via DWM). Helper ini dipanggil dari 2 tempat — bootstrap awal di `App.tsx` dan `handleThemeChange()` di `SettingsModals.tsx` — **WAJIB** tetap lewat `applyTheme()`, jangan menduplikasi logika `dataset.theme`/class `dark` secara manual lagi di tempat baru mana pun. Detail lengkap (daftar preset, mekanisme `data-theme`, pola override CSS variable): `docs/frontend_ui.md` §2.1.

## 📜 Coding Standards & Golden Rules untuk AI

### UI & Komponen (Frontend)
1. **Konsep DRY (Don't Repeat Yourself) di UI:**
   Selalu periksa `frontend/src/components/` sebelum membuat UI baru. 
   - Gunakan `<Modal>` untuk popup, jangan membuat layer absolute baru.
   - Gunakan `<PageHeader>` untuk judul halaman module.
   - Gunakan `<BackgroundProgressWidget>` untuk menangkap log loading dari OS.
   - Gunakan primitif di `frontend/src/components/skeleton/` (`<Skeleton>`, `<SkeletonCard>`, `<SkeletonForm>`, `<SkeletonDocument>`, `<SkeletonChatMessage>`, `<AppSkeletonLayout>`) untuk *loading state*, jangan membuat blok `animate-pulse` manual.
2. **Golden Standard UI:**
   Pola `PageHeader + SkeletonCard + EmptyState + Card + Modal` (fetch on mount → render 3-state loading/data/empty → handler aksi dengan toast+i18n) diterapkan konsisten di **Apache, PHP, Database, Runtimes, dan Git** — bukan eksklusif milik Apache/PHP. Jika membuat modul baru, ikuti struktur ini. Detail lengkap + diagram: `docs/frontend_ui.md` §5. Untuk halaman dengan banyak state bercabang (mis. multi-engine/multi-tab), lihat juga §5.1 di dokumen yang sama soal konvensi ekstraksi sub-komponen supaya *Cognitive Complexity* tetap rendah.
3. **Graceful Exit & Single-Instance IPC:**
   Penutupan aplikasi dikendalikan oleh `AppLifecycle.is_real_exit` di `main.py`. Menekan (X) pada window hanya akan menyembunyikan aplikasi ke System Tray jika `ENABLE_TRAY=True` — flag ini **sengaja independen dari `IS_PRODUCTION`** (tray aktif juga di dev mode, supaya fitur hide-to-tray + notifikasi native bisa dites tanpa build `.exe`; `IS_PRODUCTION` sendiri murni mengontrol entrypoint dist/dev-server dan flag devtools via `getattr(sys, "frozen", False)`). Kalau `ENABLE_TRAY=False`, menekan (X) langsung menutup aplikasi sepenuhnya apa pun nilai `IS_PRODUCTION`. Perintah mematikan total hanya lewat `api.close_app()` atau menu di System Tray.
   Aplikasi menerapkan single-instance terisolasi per mode: mutex `VyloServe_App_Mutex_v1` (prod) vs `VyloServe_Dev_App_Mutex_v1` (dev), window title terpisah, dan AppUserModelID terpisah. Pemanggilan ulang aplikasi membawa window utama ke depan melalui **Windows Named Pipe IPC** (`\\.\pipe\VyloServe_IPC_v1` / `\\.\pipe\VyloServe_Dev_IPC_v1`), bukan raw Win32 hijack cross-process, sehingga bebas crash saat window sedang disembunyikan di tray. Detail: `docs/known_bugs.md` #56.
4. **Patching UI Component Props:**
   Ketika melakukan patch/edit terhadap React Hooks (*useEffect*, *useContext*, *useTranslation*), deklarasikan di baris paling atas fungsi komponen untuk mencegah pelanggaran urutan aturan eksekusi Hooks bawaan React.
5. **🚨 WAJIB: Import CSS Pihak Ketiga Global Harus Pakai `layer()` & Berada Sebelum `@plugin`:**
   Tailwind v4 membungkus semua utility class-nya (`text-[Npx]`, dll) di dalam CSS Cascade Layer (`@layer utilities`). Rule CSS yang **tidak** berada di dalam layer apa pun **selalu menang** atas rule di dalam layer, tidak peduli urutan importnya. **DILARANG** `import 'package/file.css'` polos di file `.tsx` untuk CSS global pihak ketiga (font, icon set, dll) — **WAJIB** lewat CSS `@import "package/file.css" layer(base);` di `src/index.css` agar ikut sistem layer Tailwind dan bisa ditimpa utility. Selain itu, seluruh pernyataan `@import` di `src/index.css` **WAJIB** diletakkan di bagian paling atas sebelum direktif `@plugin` atau rule CSS lainnya (mematuhi spesifikasi CSS dan aturan SonarQube `css:S8778`). Bug nyata akibat pelanggaran ini: `docs/known_bugs.md` #20 (semua `text-[Npx]` pada ikon Material Symbols diam-diam tidak berfungsi). Detail & cara verifikasi lewat `getComputedStyle()`: `docs/frontend_ui.md` §15.
6. **🚨 WAJIB: Setiap `<label>` Harus Terhubung ke Input Pasangannya lewat `htmlFor`/`id`:**
   Pola berulang yang ditemukan di banyak form (`InstallWizard.tsx`, `ChangePassword.tsx`, `ProjectSettings.tsx`, kedua `NewInstance.tsx` PHP & Database, `Settings.tsx` PHP, `NewProject.tsx`, `qr-generator/Main.tsx` — 8 kemunculan terpisah): `<label>` ditulis bersebelahan dengan `<input>`/`<select>` secara visual, tapi TANPA `htmlFor` pada label dan `id` pada input/select pasangannya. Secara visual terlihat benar, tapi screen reader tidak bisa mengasosiasikan label dengan kontrolnya (pelanggaran a11y nyata), dan query `getByLabelText()` di test (lihat `docs/development_testing.md` §3) gagal menemukan elemennya. **WAJIB** setiap pasangan `<label>`+`<input>`/`<select>`/`<textarea>` baru diberi `htmlFor="id_unik"` pada label dan `id="id_unik"` pada kontrolnya — jangan andalkan kedekatan visual di JSX saja. Detail: `docs/known_bugs.md` #21.

### 🧹 Clean Code & DRY (Backend & Frontend)
7. **Fungsi Tunggal, Tanggung Jawab Tunggal (SRP) & Isolasi State Input:**
   - Setiap fungsi Python harus memiliki **satu tujuan yang jelas**. Jika sebuah fungsi panjangnya melebihi 40 baris atau memiliki lebih dari 2 tingkat indentasi *nested*, pertimbangkan untuk memecahnya.
   - Ekstrak logika yang berulang ke fungsi *helper* atau *private method* (prefix `_`).
   - Di frontend React, pisahkan logika bisnis dari logika presentasi (gunakan custom hooks dan Domain Context di `src/context/`).
   - **Isolasi State Input Frekuensi Tinggi:** Jangan menaruh state `useState` untuk teks input yang diketik cepat (seperti kolom input chat AI) langsung di komponen induk yang me-render daftar komponen berat (seperti balon pesan Markdown). Isolasikan *state* pengetikan di komponen anak terdedikasi (misal `AiChatInput.tsx`) dan bungkus item daftar berat dengan `React.memo` agar ketukan keyboard tidak memicu *re-render* seluruh daftar (lihat `docs/known_bugs.md` #65).
8. **Naming Convention:**
   - **Python (Backend):** Gunakan `snake_case` untuk variabel dan fungsi, `PascalCase` untuk kelas.
   - **TypeScript (Frontend):** Gunakan `camelCase` untuk variabel/fungsi, `PascalCase` untuk komponen React dan tipe/interface.
   - Hindari singkatan yang tidak jelas (`mgr`, `tmp`, `d`). Gunakan nama yang *self-documenting* (`manager`, `temp_dir`, `database`).
9. **Hindari Magic Number & Magic String:**
   - Ekstrak nilai konstan ke variabel bernama (`MAX_RETRY = 5`, `DEFAULT_PORT = 80`).
   - Jangan hardcode path, port, atau konfigurasi langsung di dalam logika fungsi.
10. **Komentar Kontekstual, Bukan Komentar Deskriptif:**
   - Tulis komentar yang menjelaskan **MENGAPA**, bukan **APA** (kode sudah cukup menjelaskan *apa*).
   - Hapus kode yang di-*comment-out* — gunakan Git untuk histori perubahan.

### 🔒 Security (Keamanan)
11. **Validasi Input dari Frontend:**
   - Setiap argumen yang diterima fungsi backend di `core/api.py` dari panggilan JavaScript **WAJIB** divalidasi tipe dan nilainya sebelum diproses lebih lanjut.
   - Jangan pernah langsung menggunakan string dari frontend sebagai bagian dari *shell command* (rentan **Command Injection**).
   - Gunakan `shlex.quote()` atau passing argumen sebagai *list* ke `subprocess` (bukan string).
12. **Proteksi Path Traversal:**
    - Setiap kali backend menerima *path* dari input user, gunakan `os.path.realpath()` / `os.path.abspath()` dan validasi bahwa path tersebut berada di dalam direktori yang diizinkan (misal: `bin/`, `www/`, `data/`).
    - **Contoh BENAR:**
      ```python
      safe_root = os.path.realpath(self.base_dir)
      target = os.path.realpath(os.path.join(self.base_dir, user_input))
      if not target.startswith(safe_root):
          return {"status": "error", "message": "backend.error.path_traversal"}
      ```
13. **Tidak Menyimpan Kredensial di Kode:**
    - Password, token, atau kunci sensitif **DILARANG** di-*hardcode* dalam source code.
    - Gunakan file konfigurasi di `data/` yang sudah masuk `.gitignore`.
14. **Sanitasi Output ke JavaScript (XSS Prevention):**
    - Saat menggunakan `window.evaluate_js()` di backend Python, pastikan nilai dinamis di dalam string JS di-*escape* dengan benar untuk mencegah injeksi skrip.
    - Gunakan `json.dumps()` untuk mengonversi data Python ke format aman sebelum disisipkan ke JS.
    - **Contoh BENAR:**
      ```python
      import json
      safe_msg = json.dumps(message_key)  # Handles quotes & special chars
      self.window.evaluate_js(f"window.dispatchEvent(new CustomEvent('vylo_log', {{detail: {safe_msg}}}))")
      ```

### 🧪 Unit Testing (Wajib untuk Setiap Fitur Baru)
15. **Test Wajib untuk Setiap Fitur:**
    - Setiap fungsi publik baru di `core/services/` atau `core/utils/` **WAJIB** disertai *unit test* di folder `tests/`.
    - Setiap perubahan logika signifikan pada fungsi yang sudah ada juga **WAJIB** memiliki test yang meng-cover perubahan tersebut.
16. **Struktur Test yang Wajib Dicover:**
    - ✅ **Happy path:** Skenario berhasil (input valid, output sesuai).
    - ✅ **Edge case:** Input kosong, nilai batas, tipe data salah.
    - ✅ **Error path:** Simulasi kegagalan OS (file tidak ada, port ditolak, proses crash).
    - ✅ **Mock wajib:** Semua operasi OS (*subprocess*, *registry*, *urllib*, *file I/O*) HARUS di-mock.
17. **Lokasi & Penamaan Test:**
    - Test untuk `core/services/xxx.py` → `tests/test_services/test_xxx.py`
    - Test untuk `core/utils/xxx.py` → `tests/test_utils/test_xxx.py`
    - Nama fungsi test harus deskriptif: `test_start_server_success()`, `test_start_server_port_already_in_use()`.
18. **Menjalankan Test sebelum Serah Terima:**
    - Pastikan `python -m pytest tests/ --cov=. --cov-report=xml` berjalan **tanpa error** sebelum menyerahkan perubahan.
19. **Patch Target Harus Presisi (Pelajaran dari Audit Coverage Backend):**
    - Saat mock dengan `@patch(...)`, selalu patch **path modul spesifik tempat fungsi itu dipakai** (contoh: `core.services.apache.os.path.exists`), **BUKAN** `os.path.exists` global secara serampangan tanpa mengecek apakah target-nya benar.
    - Patch yang salah sasaran membuat test "lulus" padahal tidak menguji apa-apa — ini persis penyebab bug typo `conf`/`con` di `sync_apache_vhosts()` lolos ke production selama berbulan-bulan tanpa terdeteksi (lihat `docs/known_bugs.md` #3).
20. **Assert Perilaku Nyata, Bukan Sekadar "Dipanggil":**
    - `mock.assert_called_once()` saja **tidak cukup**. Assert juga **argumen persis** (`call_args`) dan **return value/state akhir** yang benar-benar dihasilkan.
    - Untuk fungsi yang menulis path/file, assert path lengkap yang sebenarnya dipakai (`os.path.join(...)` yang sama), bukan hanya "makedirs terpanggil".
21. **Validasi Regression Test dengan Sengaja Merusak Kode:**
    - Untuk test yang khusus dibuat menjaga sebuah bug fix (regression test), **wajib divalidasi dulu**: sengaja kembalikan kode ke versi buggy → jalankan test → **harus GAGAL** → kembalikan lagi ke versi fix → jalankan test → **harus LULUS**. Jangan percaya test hanya dari lulus sekali di kode yang sudah benar.
22. **Jangan Kejar Coverage 100% secara Buta:**
    - Blok `except Exception: pass` yang sifatnya *best-effort swallow* murni (tanpa perbedaan perilaku yang bisa diverifikasi) **boleh dibiarkan tidak ter-cover** — menulis test untuknya hanya menaikkan angka tanpa nilai regresi nyata ("test palsu").
    - Prioritaskan cakupan pada fungsi dengan logika bercabang nyata, alur error yang punya pesan/state berbeda, dan kode yang baru saja diperbaiki bug-nya.
23. **Selesai Menambah Test ≠ Selesai — Verifikasi ke SonarQube:**
    - Setelah menambah/mengubah test, jalankan ulang suite penuh + coverage, **lalu** minta scan SonarQube dijalankan (atau jalankan sendiri jika diizinkan) untuk memastikan **tidak ada temuan baru** (bug/code smell) dari test yang ditulis, sebelum menyerahkan pekerjaan sebagai selesai.
24. **Entrypoint Aplikasi Harus Tetap Testable:**
    - Logika penting (exit handler, lifecycle window, dsb.) di `main.py` **DILARANG** ditulis sebagai closure di dalam `if __name__ == '__main__':` — itu membuatnya mustahil di-import dan ditest (`pytest` mengimpor modul sebagai `main`, bukan `__main__`, sehingga blok itu tidak pernah jalan).
    - Gunakan class/fungsi level-modul yang menerima dependency (`api`, `window`, dsb.) sebagai parameter/atribut, lalu `if __name__ == '__main__': main()` cukup memanggil wiring-nya. Lihat `main.py` (class `AppLifecycle`) sebagai contoh pola yang benar.
25. **Jangan Asumsikan Tipe Data dari I/O Tanpa Validasi:**
    - Nilai hasil baca file/JSON/registry bisa saja bertipe berbeda dari yang diasumsikan (file lama/rusak/edit manual). `read_json(path, default_type)` di `core/utils/file_utils.py` **menjamin** hasilnya selalu bertipe `default_type` (sudah divalidasi `isinstance` di dalamnya) — pakai fungsi ini alih-alih `json.load()` mentah, dan tetap jangan panggil `.get()`/iterasi pada hasil pemrosesan JSON lain (mis. hasil `api.xxx()` yang belum tentu `dict`) tanpa `isinstance` check kalau sumbernya bisa dikontrol pengguna/file eksternal. Insiden nyata: `docs/known_bugs.md` #17.
26. **Penempatan Komentar `// NOSONAR` Harus Presisi:**
    - Komentar `// NOSONAR <rule-id>` hanya menekan temuan SonarQube jika berada **persis di baris yang dilaporkan** — untuk tag JSX multi-baris, itu berarti baris **pembuka tag** (`<div // NOSONAR ...`), BUKAN baris atribut (`role="..."`) di dalamnya walau atribut itu penyebab temuannya. Verifikasi dengan scan ulang, bukan asumsi — sempat salah taruh sekali di `database/NewInstance.tsx` dan temuan tetap muncul di scan berikutnya.
27. **Utamakan `Edit` Daripada `Write` Full-File untuk File yang Sudah Ada:**
    - Menulis ulang seluruh isi file (lewat `Write`) padahal hanya sebagian yang berubah membuat git-blame menganggap **semua baris** sebagai "baru", bukan cuma baris yang benar-benar diubah. Ini memicu tool berbasis blame (SonarQube "new code period", `git blame` untuk investigasi bug) salah mengklasifikasikan baris lama yang tidak tersentuh sebagai perubahan baru — pernah terjadi pada `base64/Main.tsx`, menyebabkan temuan SonarQube lama muncul lagi sebagai "new violation". Pakai `Edit` (diff bertarget) untuk file yang sudah ada; `Write` penuh hanya untuk file baru atau saat benar-benar seluruh isi berubah drastis.
28. **Test yang Tiba-Tiba Lambat = Curigai I/O Nyata yang Lolos dari Mock:**
    - Kalau `pytest` untuk satu file/fungsi tiba-tiba jauh lebih lambat dari biasanya (detik → puluhan detik), itu tanda kuat ada panggilan jaringan/subprocess/file-system yang lolos dari mock (rule 14), bukan sekadar "mesin sedang lambat". Insiden nyata: `test_php_install_version` diam-diam mengunduh `composer.phar` sungguhan dari internet setiap kali dijalankan (~80 detik) karena `_install_composer()` tidak di-mock — baru ketahuan dari anomali durasi run, bukan dari assertion yang gagal.
29. **DILARANG Menggunakan `download_advanced` untuk Unduhan Reguler:**
    - Fungsi `download_advanced` di `core/utils/file_utils.py` menginjeksi persentase *progress bar* buatan secara *hardcode* (10-60%) yang hanya cocok untuk modul *Runtimes*. Untuk fitur yang hanya butuh mengunduh file 0-100% murni (seperti fitur *Auto-Updater* di `core/services/updater.py`), buat rutin `urllib.request.urlopen` sendiri dengan perhitungan murni `percent = int((downloaded / total_size) * 100)`.
30. **🚨 WAJIB: JANGAN Edit File `.md`/Teks Berisi Emoji via PowerShell `Set-Content`/`Add-Content`/`Out-File` Tanpa `-Encoding utf8` Eksplisit:**
    - PowerShell 5.1 secara default menulis file lewat `Set-Content`/`Add-Content` memakai *system ANSI code page* (BUKAN UTF-8), sehingga setiap emoji/simbol non-ASCII (📌, 🚨, │, →, §, — dsb.) di file `.md` yang diedit lewat cara ini akan berubah jadi *mojibake* yang secara diam-diam tetap valid UTF-8 secara teknis — command `file <nama>` masih bisa melaporkannya "UTF-8 text" walau isinya sudah rusak, jadi jangan mengandalkan itu sebagai pembuktian encoding benar. Bug nyata: `AGENTS.md` dan 3 file `docs/*.md` sempat rusak seperti ini di working tree, dan satu entri di `docs/known_bugs.md` bahkan sempat ter-*commit* dalam kondisi rusak (byte NULL tersisip + tanda kutip-balik berubah jadi backslash/karakter TAB). Lihat `docs/known_bugs.md` #29 untuk detail forensik lengkap.
    - **WAJIB** gunakan tool baca-tulis file yang sudah terverifikasi UTF-8-safe (tool `Edit`/`Write` Claude Code, atau `[System.IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding($false)))` kalau harus lewat PowerShell) untuk file apa pun yang mengandung karakter non-ASCII. Setelah editing besar-besaran ke file dokumentasi, verifikasi cepat dengan memastikan tidak ada byte `\x00` atau karakter `U+FFFD` tersisa sebelum commit.
31. **🚨 WAJIB: BAHAYA `vi.useFakeTimers` di Windows (Memory Leak / Zombie Process):**
    - **DILARANG** menggunakan `vi.useFakeTimers` (khususnya dengan `{ shouldAdvanceTime: true }`) di dalam file test React mana pun, terutama yang dikombinasikan dengan `act` di React 18. Pada sistem operasi Windows, ini akan memicu *infinite hang* pada test runner Vitest.
    - **DILARANG** menjalankan perintah `npm run test` baru di latar belakang jika perintah sebelumnya masih dalam status berjalan/hang. Setiap kegagalan terminasi Vitest akan meninggalkan *worker* `node.exe` yatim di memori (*zombie process*). Jika dibiarkan menumpuk, proses ini dengan cepat memakan seluruh kapasitas RAM sistem (insiden tercatat: 24GB RAM habis terpakai dan membuat sistem lumpuh).
    - **Solusi Wajib:** Selalu gunakan *real timers* (`await new Promise(r => setTimeout(r, ms))`). Jika kamu mencurigai Vitest sedang hang, **wajib** jalankan `taskkill /F /IM node.exe` untuk membunuh zombie process sebelum mencoba melanjutkan.
32. **🚨 WAJIB: Standar Lebar & Responsivitas Kontainer Halaman Desktop (Anti Layar Sempit / Mobile-Like Layout):**
    - VyloServe adalah aplikasi desktop dengan jendela tetap/resizable yang sudah memiliki padding global (`md:px-8 md:py-8`) dan sidebar tetap (`md:ml-sidebar-width`).
    - **DILARANG** membatasi lebar kontainer halaman utama secara sepihak dengan utility arbitrary/sempit seperti `max-w-md`, `max-w-lg`, `max-w-3xl`, atau `max-w-5xl mx-auto` seolah-olah halaman web artikel biasa — ini membuat antarmuka desktop terlihat sempit dan terisolasi seperti layar HP/tablet di tengah monitor yang luas.
    - **DILARANG** menambahkan pembatas sempit (`max-w-md`, `max-w-lg`) pada teks paragraf/subtitle di dalam kartu empty state atau header kartu desktop — gunakan `max-w-2xl mx-auto` atau biarkan teks membentang proporsional agar tidak memotong kalimat menjadi kolom sempit vertikal seperti tampilan smartphone.
    - Halaman modul/menu utama **WAJIB** mengisi ruang yang tersedia secara penuh (`w-full`). Untuk halaman yang mengelola layout tinggi penuh (seperti chat/editor), kontainer induk di `App.tsx` **WAJIB** mengaktifkan `flex flex-col h-full` dan wrapper modul **WAJIB** `flex-1 min-h-0 flex flex-col w-full` agar rantai flexbox tidak terputus dan tidak kolaps ke tinggi `auto` di bawah `overflow-y-auto`.
    - Di dalam halaman (*internal components* seperti empty state cards, suggestion buttons, form action rows), gunakan layout grid responsif desktop-first (`grid grid-cols-1 sm:grid-cols-3` dsb.) dengan kontainer luas (`max-w-5xl mx-auto`) alih-alih menumpuk elemen secara vertikal di dalam kontainer sempit (`max-w-lg flex flex-col`). Detail insiden: `docs/known_bugs.md` #57.
33. **Pola Pengujian Komponen `<Select>` Custom & Animasi `<Modal>` di Vitest:**
    - Seluruh dropdown di VyloServe telah dimigrasikan ke komponen `<Select>` kustom (`components/Select.tsx`) yang me-render `<button aria-haspopup="listbox">` dan menampilkan daftar opsi di dalam React Portal (`document.body`), **BUKAN** elemen `<select>` HTML native. Saat menulis unit test Vitest, **DILARANG** menggunakan `userEvent.selectOptions()` atau mencari `getByRole('combobox')` — klik tombol trigger terlebih dahulu (`fireEvent.click(trigger)`), lalu klik elemen opsi yang muncul di portal.
    - Komponen `<Modal>` menggunakan `requestAnimationFrame` ganda untuk menganimasikan transisi `invisible` → `visible` saat `isOpen` berubah menjadi `true`. Saat menguji interaksi di dalam modal yang baru saja dibuka pada test, gunakan `fireEvent.click` atau tunggu siklus animasi selesai jika menggunakan `userEvent` (karena `userEvent` memeriksa visibilitas CSS ancestor).
34. **🚨 WAJIB: Isolasi Mutlak Windows Registry pada Test Pytest (Anti-Pencemaran HKCU Environment):**
    - Setiap test yang memanggil fungsi servis yang berpotensi memodifikasi registry Windows (misal `install_go(..., set_as_active=True)`, `toggle_user_path`, `toggle_global_path`, `modify_user_path`) **WAJIB** meng-mock pemanggilan registry.
    - Sebagai jaring pengaman permanen, fixture autouse `guard_registry_and_env` terpasang di `tests/conftest.py` yang secara otomatis memblokir `winreg.SetValueEx`, `DeleteValue`, dan `DeleteKey` agar tidak pernah menyentuh registry fisik Windows pengembang. Jangan pernah menonaktifkan fixture ini (lihat `docs/known_bugs.md` #73).
35. **🚨 WAJIB: Framework Analisis Multi-Dimensi Sebelum Perencanaan & Eksekusi Fitur:**
    - Setiap perencanaan fitur baru (`/plan`), refactoring, investigasi masalah, maupun perubahan arsitektural **WAJIB** melalui analisis 4 pilar komprehensif untuk menjamin kualitas holistik, meminimalisir bug, dan mencegah regresi:
      - **1. UI/UX & Interaksi Manusia dan Komputer (HCI / IMK):**
        - *Mental Model Alignment:* Selaraskan antarmuka dengan mental model pengembang desktop lokal (server management suite, bukan website biasa). Alur navigasi dan aksi harus intuitif serta minim friksi.
        - *Visibility of System Status:* Tampilkan status sistem dan proses secara transparan dan seketika (real-time progress bar, spinner, status badge, log streaming). Pengguna tidak boleh dibiarkan menebak apakah aplikasi sedang memproses atau mengalami hang.
        - *Proactive Error Prevention & Barriers:* Bangun pembatas proaktif sebelum kesalahan terjadi (deteksi tabrakan port, validasi input form sebelum submit, deteksi kehilangan koneksi internet / offline barrier, dan konfirmasi pencegahan aksi destruktif).
        - *Desktop-First Ergonomics & Cognitive Load:* Maksimalkan ruang layar desktop secara proporsional (`w-full`, Rule 32), hindari pembatas sempit buatan (mobile-like). Terapkan *Progressive Disclosure* (tampilkan data esensial di muka, rincian teknis mendalam via modal/accordion) untuk menjaga beban kognitif tetap rendah.
        - *Aesthetic Consistency & Theming:* Pastikan kontras teks, palet warna, dan hierarki visual konsisten di seluruh 15 preset tema (`applyTheme`, CSS variables).
      - **2. Usability Testing & Heuristik (Nielsen & Shneiderman):**
        - *User Control & Freedom:* Sediakan jalan keluar yang jelas (tombol Cancel, Close modal, tombol Escape, penutupan graceful). Aksi berisiko (hapus database/instance) wajib membutuhkan konfirmasi eksplisit.
        - *Recognition over Recall:* Bantu pengguna dengan auto-fill, placeholder deskriptif, schema explorer, tooltip informatif, dan default yang aman agar mereka tidak perlu menghafal parameter teknis.
        - *Flexibility & Efficiency:* Sediakan aksesibilitas keyboard (a11y `htmlFor`/`id`, fokus yang tepat), filter/pencarian instan, dan aksi cepat (*quick actions*).
        - *Error Diagnosis & Graceful Recovery:* Pesan error wajib informatif via translation key i18n (`t(...)`), menjelaskan *apa yang terjadi* dan *solusi pemulihannya*, bukan menampilkan raw exception teknis yang membingungkan.
        - *Simulasi Skenario Riil:* Verifikasi kondisi batas: *first-time user* (empty state), data warisan/tidak lengkap (*sparse JSON/corrupted configs*), hak akses admin/UAC, dan tanpa koneksi internet.
      - **3. Security Testing & Defensive Engineering:**
        - *Boundary Validation & Sanitization:* Validasi ketat seluruh tipe dan rentang nilai input dari frontend di `core/api.py` sebelum menyentuh service backend (Rule 11).
        - *Injection & Traversal Prevention:* Jalankan perintah OS hanya via subprocess `list` tanpa `shell=True` (anti Command Injection), batasi path filesystem dengan `os.path.realpath` (anti Path Traversal), dan sanitasi payload JavaScript via `json.dumps()` (anti XSS).
        - *Data Integrity & System Protection:* Tulis file konfigurasi secara aman/atomik, proteksi registry Windows dan PATH sistem pengembang (Rule 34), serta amankan database default sistem agar tidak dapat dimodifikasi/dihapus sembarangan.
        - *Zero Hardcoded Credentials:* Jangan pernah menyimpan password atau secret key di source code atau expose ke frontend bundle.
      - **4. Prinsip Clean Code, DRY & Reusable Components:**
        - *Single Responsibility Principle (SRP):* Satu modul/service/komponen hanya menangani satu domain tanggung jawab. Pecah fungsi > 40 baris atau nesting > 2 level.
        - *Reusable Component First:* Selalu periksa dan gunakan komponen bersama yang sudah ada (`frontend/src/components/`, `skeleton/`, `hooks/`, `utils/`) sebelum membuat elemen visual baru.
        - *High-Frequency Input Isolation:* Pisahkan state pengetikan intensif ke komponen anak tersendiri dengan `React.memo` (Rule 7) untuk mencegah re-render berat pada list.
        - *Defensive Typing & Strict Parity:* Pengetikan TypeScript ketat, defensive fallback untuk data nullable (Rule 25), zero-tolerance SonarQube code smells, serta 100% paritas translation key antara `en` dan `id`.
36. **🚨 WAJIB: Isolasi Mutlak File Konfigurasi Fisik & Binaries pada Pytest/Vitest (Anti-Data Corruption):**
    - Test suite **DILARANG KERAS** memodifikasi, menimpa, atau menghapus file konfigurasi fisik di `data/*.json` (seperti `runtimes.json`, `git.json`, `settings.json`, `databases.json`, `projects.json`) maupun binary di `bin/` milik lingkungan pengembangan pengembang.
    - Setiap test yang memanggil fungsi servis yang membaca/menulis data JSON atau direktori bin wajib meng-mock `read_json`/`write_json` atau mengarahkan `base_dir` / `data_dir` ke fixture `tmp_path` Pytest. Mock cleanup pada test tidak boleh sampai menghapus file di direktori kerja riil (Pelajaran dari bug #92: unit test runtimes membersihkan file konfigurasi development sehingga list modul terinstall hilang di antarmuka).
37. **🚨 WAJIB: Pencegahan ReDoS (Catastrophic Backtracking) pada Regular Expression:**
    - **DILARANG** menggunakan regular expression dengan nested quantifiers atau overlapping capture groups (seperti `r"^(\s*)(.*?)\s*=\s*(.*?)\s*$"` atau `(a+)+`) untuk parsing string konfigurasi. Pola ambigu ini dapat memicu konsumsi CPU 100% dan membuat thread Python hang tanpa batas waktu (SonarQube `python:S8786` & `python:S6353`).
    - Utamakan penggunaan metode string deterministik (`str.partition("=")` atau `str.split("=", 1)`) yang linear dan kebal terhadap eksploitasi ReDoS. Jika regex tetap dibutuhkan, gunakan *character class* yang eksplisit dan batasi quantifiers secara ketat.
38. **🚨 WAJIB: Verifikasi Wajib Kompilasi Produksi Frontend (`npm run build`):**
    - Sebelum serah terima fitur atau commit yang melibatkan perubahan TypeScript/TSX di `frontend/`, jalankan `npm run build` (`tsc -b && vite build`) untuk memastikan tidak ada kesalahan kompilasi tipe atau prop mismatch yang terlewat oleh linting biasa (Pelajaran dari bug #95: `tsc -b` mengungkap kegagalan kompilasi prop mismatch pada modal dan overload type `TFunction` yang lolos dari test terisolasi).
39. **🚨 WAJIB: DILARANG Menggunakan Nilai Hardcode Magic Number untuk Tinggi Sticky / Fixed Panel terhadap Viewport (`calc(100vh - Npx)`):**
    - Komponen di dalam area konten halaman yang menggunakan `sticky` atau `fixed` terhadap batas vertikal layar **DILARANG** mengasumsikan tinggi panel bawah (*System Logs*) konstan (misal: `calc(100vh - 240px)`). Panel System Logs memiliki tinggi dinamis: dapat dilipat (*collapsed* ~52px), dibuka normal (*expanded* ~196px), atau di-resize interaktif oleh user (*drag* hingga 70% viewport). Asumsi statis memicu bug ganda: konten bawah terpotong (*clipped*) saat log terbuka, dan muncul gap kosong raksasa saat log dilipat (tidak memanjang otomatis).
    - **Pola Workspace Multi-Panel Wajib `isFillScreen`:** Untuk modul multi-panel kompleks (seperti Terminal, AI Assistant, dan Markdown Viewer/Docs Reader), halaman **WAJIB** dikonfigurasi sebagai **Fill-Screen Workspace** di `App.tsx` (`isFillScreen = true` dengan `flex-1 min-h-0 flex flex-col h-full overflow-hidden`) di mana setiap panel (Treeview, Document Reader, AI Copilot) memiliki tinggi penuh `h-full min-h-0` dan area scroll internal masing-masing. Jangan mengandalkan container luar ber-`overflow-y-auto` yang memicu double scrollbar dan mengubur kontrol input bawah.
    - **Solusi Elemen Fixed/Overlays:** Selalu gunakan CSS Custom Property `--system-logs-height` (disinkronkan real-time oleh `LogsPanel.tsx` via `ResizeObserver` ke `:root`) dan `--header-mobile-height`:
      - Fixed Bottom Offset (mis. Peek Drawer): `bottom: calc(var(--system-logs-height, 196px) + 16px)`
      - Dynamic Vertical Centering (mis. Edge Arrow Handle): `top: calc(var(--header-mobile-height, 0px) + (100vh - var(--header-mobile-height, 0px) - var(--system-logs-height, 196px)) / 2)`. Detail arsitektur: `docs/frontend_ui.md` §4.6 & `docs/known_bugs.md` #98.
40. **🚨 WAJIB: Prioritas Perencanaan Bertingkat (URGENT - LOW), Mandat Komponen Reusable, & Anti-Freeze Credential Helper di Windows:**
    - **Struktur Rencana Bertahap & Berprioritas Jelas:** Setiap rencana implementasi (`/plan`) wajib menyusun tugas ke dalam batch dengan tingkatan prioritas eksplisit (`URGENT` -> `HIGH` -> `MEDIUM` -> `LOW`), lengkap dengan inventaris file yang diubah dan detail modifikasi konkret agar eksekusi AI tidak ada yang terlewat.
    - **Mandat Komponen Reusable Pertama:** Setiap pembuatan UI baru pada semua modul wajib mengutamakan komponen reusable yang telah ada (`<Select>`, `<Button>`, `<InfoBox>`, `<FilterChips>`, `<EmptyState>`, `<Card>`, `<Modal>`). Dilarang membuat elemen form native mentah tanpa style jika padanan reusable sudah tersedia.
    - **Anti-Freeze Git Credential Helper di Windows:** Pemanggilan `git credential approve` atau `reject` lewat subprocess di Windows rentan memicu pembekuan tak berbatas waktu (*infinite hang*) karena Git for Windows mengaktifkan `helper-selector` interaktif. Setiap pemanggilan subprocess untuk Git credential helper **WAJIB** menyertakan `GIT_TERMINAL_PROMPT="0"` dan `GCM_INTERACTIVE="never"`, menggunakan `subprocess.Popen` dengan `stdin=PIPE, stdout=DEVNULL, stderr=DEVNULL`, serta timeout ketat (maksimal 2 detik) dengan fail-safe `proc.kill()`. Pada seluruh unit test, `_store_git_credential` dan `_delete_git_credential` **WAJIB** di-mock untuk mencegah I/O nyata membekukan test runner (lihat `docs/known_bugs.md` #102).
41. **🚨 WAJIB: Standar Isolasi Lingkungan Pengembang & Host Machine pada Unit Test (Anti-Host Leak):**
    - Unit test **DILARANG KERAS** membaca file konfigurasi pengguna pada host machine riil (seperti `%LOCALAPPDATA%\glab-cli\config.yml`, `%APPDATA%`, atau `~/.config`) maupun memicu *socket network reachability probe* yang bergantung pada status VPN/koneksi fisik developer.
    - Setiap fungsi yang mencari konfigurasi eksternal atau memicu probing jaringan (mis. `_find_glab_config_file`, `check_host_reachability`) **WAJIB** di-mock pada fixture test Pytest menggunakan `yield` agar isolasi terjaga di seluruh siklus test. (Pelajaran dari insiden test suite: `test_get_recent_issues` membaca `config.yml` riil developer yang memiliki host VPN korporat, memicu probe timeout dan mengembalikan issues kosong).
42. **🚨 WAJIB: Kontrak Packaging PyInstaller & Resolusi Path Runtime (`get_resource_path`):**
    - Setiap kali menambahkan aset file statis baru (ikon, font, gambar) atau file data yang wajib dibaca saat aplikasi berjalan (seperti folder translasi `frontend/src/locales`), file tersebut **WAJIB**:
      1. Didaftarkan ke dalam list `datas` di `main.spec`.
      2. Di backend Python, diakses menggunakan `get_resource_path("path/relatif")`, BUKAN `os.path.join(get_project_root(), ...)` semata, agar dapat diekstrak dan dibaca dengan benar dari folder sementara `sys._MEIPASS` saat aplikasi berjalan sebagai biner terkompilasi (`sys.frozen = True`). Pelanggaran kontrak ini menyebabkan teks translasi pada splash screen bootstrapper hilang di mode production (lihat `docs/known_bugs.md` #112).
    - Periksa juga modul pihak ketiga yang di-import secara dinamis atau via C-extension/interop (`clr`, `win11toast`, `pystray._win32`, plugin Pillow) — wajib didaftarkan ke `hiddenimports` di `main.spec`.

---
## 🧭 Product Fit Gate, Analisa Request Fitur Baru & Feature Freeze Guardrails

VyloServe adalah **pengelola local development server & developer workspace** (Apache, PHP, Database, Runtimes, Projects, Git, Tunnels, Logs, & dev tooling kontekstual) — **bukan** aplikasi konsumen serba ada (*general utility / password manager / note-taking app*). Untuk mencegah *feature bloat* dan *identity drift*, terapkan dua pagar berikut:

### 1. Product Fit Gate (Wajib untuk Setiap Ide / Request Fitur Baru)
Sebelum merancang (`/plan`) atau menerima ide fitur baru, evaluasi menggunakan **3 Pertanyaan Filter** berikut:
1. *Apakah fitur ini membantu developer menjalankan, mengonfigurasi, menguji, atau men-debug proyek lokal di komputer ini?*
2. *Apakah fitur ini terhubung langsung dengan minimal satu modul inti VyloServe (`Projects`, `Apache`, `PHP`, `Database`, `Runtimes`, `Tunnels`, `Logs`)?*
3. *Apakah VyloServe punya keunggulan nyata dibanding tool khusus yang sudah umum dipakai developer (browser, IDE, Bitwarden/1Password, dsb.)?*

- **Keputusan:** Jika **kurang dari 2 dari 3** dijawab **"Ya"**, AI **WAJIB** bersikap jujur (tidak asal mengiyakan) dan menyampaikan hasil analisa menggunakan framework multi-dimensi (*Product Context Fit*, UI/UX & IMK / Hick's Law, simulasi *Usability Test*, *Security Surface*, serta *Engineering ROI*), merekomendasikan penolakan/pembatalan fitur, atau menawarkan alternatif kontekstual yang menyatu dengan modul yang sudah ada (seperti memindahkan fungsi QR hanya ke URL aktif di `Tunnels`, alih-alih mempertahankan menu standalone `QR Generator`).

### 2. Feature Freeze Guardrails (Zona Risiko Bloat)
Modul berikut sudah mencukupi kebutuhan saat ini dan memiliki beban maintenance/bundle tinggi — **DILARANG** memperluas *scope*-nya tanpa alasan krusial:
- **`Markdown Viewer`:** Cukup sebagai pembaca dokumentasi proyek lokal + AI Doc Copilot. **Jangan** dikembangkan menjadi editor Markdown atau aplikasi pencatat (*note-taking* / Obsidian clone).
- **`GitLab CLI`:** Fokus pada stabilitas fitur yang ada. **Jangan** diperluas menjadi full Git/GitLab/GitHub desktop client.
- **`AI Assistant`:** Fokus pada keunggulan unik VyloServe (*Server Diagnostics*, *Log Analysis*, & *HITL Service Control*), **bukan** mengejar paritas fitur dengan aplikasi chat AI umum.

---
*File ini adalah sumber rujukan utama lintas-vendor untuk AI Assistant (Claude Code, OpenAI Codex CLI, Cursor, Amp, Jules, Gemini, dan tool lain yang mendukung standar terbuka [agents.md](https://agents.md)) agar bisa langsung memahami ekosistem VyloServe tanpa perlu menganalisa ulang seluruh repositori secara manual dari awal setiap memulai percakapan atau sesi baru.*

## 📖 Dokumentasi Ekstensif & Urutan Bacaan untuk AI

Untuk orientasi cepat dan pengembangan yang efektif, ikuti **urutan bacaan** berikut:

1. **`AGENTS.md`** (file ini) — Aturan dasar, arsitektur, coding standards ✅
2. **[`docs/ai_development_guide.md`](docs/ai_development_guide.md)** — **WAJIB DIBACA KEDUA.** Berisi: Peta lengkap semua endpoint API Backend↔Frontend, lokasi data JSON, pola debugging, template implementasi fitur, troubleshooting guide, dependency antar service, dan checklist *Definition of Done*.
3. **[`docs/development_testing.md`](docs/development_testing.md)** — Standar unit test, clean code, security, dan perintah SonarQube scan yang benar.
4. **[`docs/index.md`](docs/index.md)** — Pintu masuk ke semua dokumentasi mendalam lainnya (fitur, arsitektur, known bugs).

## 🛑 Aturan Strict (Wajib Dipatuhi)
1. **DILARANG** melakukan `git commit` tanpa persetujuan eksplisit dari pengguna.
2. **DILARANG** menjalankan command scan ulang SonarQube secara sembarangan (selalu baca spesifikasi command dari knowledge atau tanyakan pengguna).
3. **WAJIB** menghapus kembali (clean up) file-file *scratch/generator* yang dibuat secara dinamis oleh AI untuk keperluan perbaikan atau generate skrip sementara (seperti `gen_test_*.py`, `parse_*.py`) segera setelah selesai digunakan agar tidak menjadi sampah di dalam repositori.
4. **DILARANG** menyertakan watermark atau atribusi AI apa pun di commit message maupun deskripsi pull request — tidak ada trailer `Co-Authored-By: Claude ...`, tidak ada baris "Generated with Claude Code" atau sejenisnya. Berlaku untuk semua commit/PR ke depannya, bukan hanya sekali saat instruksi ini diberikan.
5. **WAJIB** memperbarui dokumentasi terkait (`AGENTS.md`, `docs/known_bugs.md`, `docs/ai_development_guide.md`, `docs/frontend_ui.md`, `docs/backend_services.md`, atau file `docs/*.md` lain yang relevan) **segera di turn/perubahan yang sama**, setiap kali sebuah aksi menghasilkan salah satu dari berikut — **jangan menunggu pengguna bertanya "perlu update dokumentasi tidak?"**:
   - Bug nyata ditemukan dan diperbaiki, terutama yang root cause-nya tidak jelas dari kode saja (catat di `docs/known_bugs.md` mengikuti format entri bernomor yang sudah ada: Deskripsi → Penyebab (Root Cause) → Solusi (Fixed)).
   - Konvensi/pola yang sudah mapan berubah (mis. cara import CSS global, cara emit log/progress, cara membangun translation key) — perbarui bagian dokumentasi yang mendeskripsikan pola lama tersebut supaya tidak menyesatkan pembaca berikutnya (manusia maupun AI).
   - Ditemukan gotcha arsitektur yang berpotensi terulang di kode lain (mis. Cascade Layers CSS, kontrak `percent` absolut di `emit_progress`) — catat sebagai aturan eksplisit di `AGENTS.md` dan/atau dokumen `docs/*.md` yang relevan, bukan cuma diperbaiki di satu tempat lalu dilupakan.
   - Nama file/struktur yang direferensikan dokumentasi lain berubah (seperti rename `GEMINI.md` → `AGENTS.md` ini sendiri) — grep seluruh `docs/*.md` dan file root untuk referensi nama lama, perbarui semuanya dalam perubahan yang sama, jangan biarkan sebagian dokumen menyebut nama yang sudah tidak ada.
6. **WAJIB** merespons pengguna menggunakan bahasa yang sama dengan bahasa yang dipakai pada prompt pengguna — kalau prompt ditulis dalam Bahasa Indonesia, respons juga dalam Bahasa Indonesia; kalau dalam Bahasa Inggris, respons dalam Bahasa Inggris; berlaku sama untuk bahasa lain. Aturan ini berlaku untuk semua sesi ke depannya, bukan cuma saat instruksi ini diberikan.
7. **WAJIB** menerapkan prinsip Clean Code dan DRY (Don't Repeat Yourself) pada setiap *development* kode baru maupun modifikasi. Perhatikan ketat aturan SonarQube: DILARANG membuat kode yang memicu temuan baru (Code Smells, Bugs, Vulnerabilities, atau Duplications) pada hasil *scan* (Zero-Tolerance untuk temuan baru). Kode yang dihasilkan harus memiliki standar keandalan tinggi, minim bug, dan berkinerja optimal.
8. **DILARANG** menjalankan `git checkout -- <file>`, `git restore <file>`, atau `git reset --hard` pada file manapun yang berstatus `M` (modified, belum di-commit) hanya untuk membatalkan satu eksperimen/typo kecil. Perintah-perintah ini mengembalikan file ke versi commit TERAKHIR, menghapus **SELURUH** perubahan working-tree yang belum pernah di-commit pada file itu — bukan cuma eksperimen yang baru saja dijalankan. Kejadian nyata: upaya membatalkan satu kesalahan `json.dump` (reformat indentasi tak disengaja) malah menghapus 89 key terjemahan Indonesia yang sudah ada di working tree sejak sesi-sesi sebelumnya namun belum pernah di-commit (lihat `docs/known_bugs.md`). Untuk membatalkan kesalahan sendiri pada file yang statusnya `M`, **WAJIB** salah satu dari: (a) `git diff <file>` dulu untuk memastikan ukuran dampak sebelum memutuskan cara membatalkan, (b) backup manual isi file (copy ke file lain) sebelum bereksperimen dengan operasi yang me-rewrite seluruh isi file (mis. `json.dump`, `write()` penuh), atau (c) perbaikan bertarget lewat Edit/text-replace pada bagian yang salah saja, bukan menimpa ulang seluruh file.
9. **WAJIB** menerapkan **Framework Analisis Multi-Dimensi** (UI/UX & HCI/IMK, Usability Testing & Heuristik, Security Testing & Defensive Engineering, serta Clean Code/DRY/Reusable Components) pada setiap tahap perencanaan (`/plan`), review arsitektur, dan perbaikan masalah. Dilarang merancang atau mengubah alur secara parsial tanpa mengevaluasi implikasi ergonomis, ketahanan error, proteksi keamanan, dan kebersihan arsitekturalnya secara holistik.
10. **WAJIB** menjalankan **Product Fit Gate** (lihat seksi *Product Fit Gate, Analisa Request Fitur Baru & Feature Freeze Guardrails*) setiap kali pengguna mengajukan ide fitur baru: evaluasi keselarasan terhadap domain *local dev server*, cek apakah melanggar *Feature Freeze Guardrails*, dan berikan rekomendasi jujur apabila fitur tersebut *out-of-context*.
