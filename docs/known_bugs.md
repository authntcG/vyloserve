# Bugs & Limitasi Diketahui (Known Issues)

Dokumen ini berisi daftar kendala, limitasi arsitektur, dan bug spesifik OS yang *telah ditemukan* (beserta jalan keluarnya). Daftar ini sangat penting untuk mencegah developer atau asisten AI mengulangi kesalahan pencarian (*troubleshooting*) yang sama di masa mendatang.

## 1. Isu Jaringan: PostgreSQL *Timeout* Meskipun Berjalan
**Deskripsi:** Service PostgreSQL versi 18.x seringkali menunjukkan pesan "Timeout waiting for database to start" pada UI, meskipun ketika dites koneksi, databasenya hidup dan memproses query dengan lancar.
**Penyebab (Root Cause):** Konfigurasi *localhost* pada Windows modern (seperti Win 11) untuk keluarga TCP. Fungsi `check_port_in_use()` bawaan awalnya hanya mengecek koneksi jaringan IPV4 (`AF_INET`, `127.0.0.1`), padahal PostgreSQL mengikat (*binding*) listener utamanya ke IPV6 (`::1`).
**Solusi (Fixed):** File `system_utils.py -> check_port_in_use()` telah diperbaiki dengan metode Fallback: jika `127.0.0.1` gagal dikoneksikan, ia akan beralih memeriksa IPv6 `::1`. 

## 2. Isu Hak Akses (UAC) Pada `hosts` Windows
**Deskripsi:** Pembuatan *Virtual Host* otomatis memerlukan modifikasi file rahasia OS `C:\Windows\System32\drivers\etc\hosts`. Ini membutuhkan akses Administrator. Jika Python dijalankan biasa tanpa "Run as Administrator", perubahan ditolak OS.
**Solusi (Fixed):** Pada `project.py`, diterapkan sebuah fungsi fallback `_write_hosts_with_uac`. Aplikasi tidak akan error (crash), namun ia akan membangkitkan popup izin administrator bawaan OS Windows secara parsial (dengan perintah `ctypes.windll.shell32.ShellExecuteW`). Jika diiyakan (return kode > 32), data `hosts` akan disalin.

## 3. ✅ Typo *Path* Ekstraksi Apache (`con` vs `conf`) — SUDAH DIPERBAIKI (ulang)
**Deskripsi:** Instalasi Apache pernah gagal karena tidak menemukan file konfigurasi `/con/httpd.con`.
**Penyebab:** Kesalahan fatal substitusi teks (Find/Replace) pada Regex saat fase refactoring massal, mengubah kata `conf` menjadi `con`.
**Riwayat:** `core/services/apache.py` dan `core/services/ssl_manager.py` sudah benar menggunakan `conf/`. Namun audit ulang menemukan `core/services/project.py` fungsi `sync_apache_vhosts()` **masih** menulis ke folder `con/extra` (typo yang sama, regresi yang lolos dari perbaikan sebelumnya).
**Solusi (Fixed — dikonfirmasi ulang):** `os.path.join(status["path"], 'con', 'extra')` telah diganti menjadi `os.path.join(status["path"], 'conf', 'extra')` di `project.py`. Virtual host yang dibuat lewat Project Manager sekarang ter-*load* dengan benar oleh Apache.
**Catatan pencegahan regresi:** Tambahkan unit test yang memvalidasi path `conf/extra` secara eksplisit (assert pada path yang dipakai, bukan hanya hasil akhir) agar typo serupa tidak lolos lagi di masa depan tanpa terdeteksi CI.

## 4. Limitasi `pywebview` dan Komponen React Absolute Z-Index
**Deskripsi:** `pywebview` membatasi fitur-fitur manipulasi *Browser Native* tingkat lanjut. Terkadang menggunakan React *Portal* atau *Z-Index* absolut untuk `Modal` atau `Dropdown` yang terlalu di luar batas layar dapat menyebabkan elemen tersebut terpotong, karena jendela VyloServe bersifat "Frameless Desktop App" (bukan Full Browser).
**Panduan:** Gunakan elemen-elemen UI dari komponen yang sudah disediakan agar tidak menabrak limitasi render EdgeHTML/WebView2.

## 5. Menghindari `git checkout -- <file>` Sembarangan
**Limitasi AI/Developer:** Ketika melakukan refactoring (terutama oleh Agen AI), hindari penggunaan *command terminal* `git checkout -- <file>` untuk melakukan undo jika direktori kerja belum di-*commit*. Itu akan menghapus total pekerjaan yang tidak ter-*track*. **Utamakan** merevisi langsung menggunakan alat baca-tulis file secara manual.

## 6. ✅ Proses Child (`httpd.exe`/`php-cgi.exe`/`mysqld.exe`) Tidak Dimatikan Saat Quit — SUDAH DIPERBAIKI
**Deskripsi:** Dokumentasi arsitektur sebelumnya mengklaim bahwa `api.close_app()` mematikan semua manager (`php.stop_all()`, `apache.stop_server()`, dst.) sebelum aplikasi benar-benar keluar, mencegah *zombie process*.
**Status yang ditemukan saat audit:** Fungsi `perform_exit()` di `main.py` ternyata **tidak memanggil fungsi stop manapun** — ia hanya menghentikan ikon System Tray dan men-destroy window, lalu langsung `os._exit(0)`, berpotensi meninggalkan `httpd.exe`/`php-cgi.exe`/`mysqld.exe` tetap berjalan di Task Manager setelah aplikasi ditutup.
**Solusi (Fixed):** `perform_exit()` sekarang memanggil `api.apache.stop_server()`, `api.php.stop_all()`, dan `api.database.stop_all()` (masing-masing dibungkus try/except sendiri agar satu kegagalan tidak menghentikan proses cleanup lainnya) sebelum tray/window dihentikan dan `os._exit(0)` dipanggil.

## 7. ✅ Event `vylo_progress` Berpotensi "Bocor" Antar Modul Frontend — SUDAH DIPERBAIKI
**Deskripsi:** Karena seluruh halaman modul (Apache/PHP/Database/Runtimes/Git) selalu ter-*mount* bersamaan di `App.tsx` (disembunyikan lewat CSS, bukan *unmount*), dan setiap halaman memasang listener `window.addEventListener('vylo_progress', ...)` sendiri tanpa memfilter sumber event, progress bar milik satu modul (misal instalasi Apache) berpotensi ikut ter-update di modal modul lain (misal Settings PHP) jika kebetulan sedang terbuka bersamaan.
**Solusi (Fixed):**
- **Backend** (`core/api.py`): `emit_log()`/`emit_progress()` sekarang otomatis mendeteksi nama class Manager pemanggil (via `inspect`) dan menyertakannya sebagai field `source` di payload event (mis. `"source": "ApacheManager"`) — tanpa perlu mengubah satu-per-satu titik panggilan di tiap service.
- **Frontend**: setiap listener `vylo_progress` (Apache, PHP × 2, Database, Runtimes, Git) kini memfilter `e.detail.source` dan mengabaikan event yang bukan miliknya sebelum meng-update state progress.
- Sebagai bagian dari perbaikan ini, 4 titik di `core/services/project.py` yang sebelumnya memanggil `window.evaluate_js()` secara manual (bypass `emit_progress`, dengan escaping string manual yang rawan) diubah untuk memakai `self._progress()` (→ `emit_progress`) sehingga otomatis ikut mendapat `source` yang benar dan escaping JSON yang aman.
Lihat `docs/frontend_ui.md` §3.3 untuk diagram lengkap.

## 8. Tidak Ada Verifikasi Checksum/Signature pada Binary yang Diunduh (belum diperbaiki — limitasi diterima)
**Deskripsi:** Semua alur instalasi (Apache, PHP, Node, Python, Java, Go, Git, MariaDB/PostgreSQL) mengunduh binary langsung dari URL vendor tanpa memverifikasi checksum (SHA256) atau signature sebelum mengekstrak/mengeksekusinya.
**Mitigasi saat ini:** Risiko dianggap rendah karena seluruh URL sumber di-*hardcode* ke domain resmi vendor (ApacheLounge, php.net, nodejs.org, Adoptium, go.dev, GitHub Releases, archive.mariadb.org) — bukan input bebas dari user.
**Kenapa belum diotomasi-perbaiki:** Setiap vendor mempublikasikan checksum dengan format/lokasi URL yang berbeda-beda dan tidak selalu konsisten antar versi — menambahkan verifikasi otomatis berisiko membuat instalasi gagal jika format checksum vendor berubah, dan perlu pengujian menyeluruh per-vendor sebelum diaktifkan.
**Tindak lanjut (opsional, hardening — perlu keputusan eksplisit sebelum dikerjakan):** Pertimbangkan menambahkan verifikasi checksum SHA256 secara bertahap per-vendor, dimulai dari yang paling berisiko (PortableGit, karena file `.7z.exe` dieksekusi langsung).

## 9. ✅ Klaim "Zip Slip Protection" yang Tidak Akurat — SUDAH DIPERBAIKI
**Deskripsi:** Dokumentasi sebelumnya mengklaim `extract_archive()` "mencegah zip slip vulnerability", padahal audit kode menunjukkan tidak ada validasi path traversal sama sekali di `_extract_zip`/`_extract_tar_gz`.
**Solusi (Fixed):** Ditambahkan fungsi `_is_safe_extract_path()` di `core/utils/file_utils.py` yang memvalidasi setiap member arsip (baik `.zip` maupun `.tar.gz`) memakai `os.path.realpath()` sebelum diekstrak — member dengan path yang keluar dari direktori tujuan (mis. `../../evil.exe` atau path absolut) akan menggagalkan seluruh proses ekstraksi dengan `RuntimeError` yang jelas, bukan diam-diam dieksekusi.

## 10. ✅ `NameError` Tersembunyi di 3 Error Handler — SUDAH DIPERBAIKI
**Deskripsi:** Tiga tempat memakai pola `except Exception: return {..., "message": str(e)}` — variabel `e` tidak pernah terikat (`except Exception:` tanpa `as e`), sehingga saat error path benar-benar terpicu, kode melempar `NameError` baru yang menutupi pesan error asli.
**Lokasi:** `core/services/php.py` (`get_versions()`), `core/services/database.py` (`_fetch_mariadb_versions()` dan `open_path()`).
**Solusi (Fixed):** Ketiganya diganti menjadi `except Exception as e:` sehingga pesan error asli (mis. kegagalan koneksi internet) benar-benar sampai ke pengguna, bukan tertutup `NameError`.

## 11. ✅ `PROJECT_NOT_LOADED_MSG` Tidak Terdefinisi — SUDAH DIPERBAIKI
**Deskripsi:** Beberapa fallback branch di `core/api.py` (`get_projects`, `delete_project`, `retry_sync_host`, `open_in_explorer`, `update_project`) mereferensikan konstanta `PROJECT_NOT_LOADED_MSG` yang tidak pernah didefinisikan — `NameError` laten jika `self.project` pernah tidak ter-set.
**Solusi (Fixed):** Konstanta `PROJECT_NOT_LOADED_MSG = "backend.error.project_module_not_loaded"` didefinisikan di level modul `core/api.py`.

## 12. ✅ Migrasi Legacy `apache_active_version.txt` Selalu Gagal Diam-diam di Windows — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan saat menulis unit test baru untuk `_get_active_version()`: kode memanggil `os.remove(txt_file)` **di dalam** blok `with open(txt_file, 'rb') as f:` yang masih membuka file tersebut. Di Windows, menghapus file yang masih terbuka melempar `PermissionError`, yang kemudian tertelan oleh `except Exception: pass` di baris berikutnya — akibatnya migrasi dari format lama (`apache_active_version.txt`) ke format baru (`apache.json`) **selalu gagal secara diam-diam** tanpa pernah terdeteksi (fungsi selalu mengembalikan `None` alih-alih versi hasil migrasi).
**Solusi (Fixed):** `os.remove(txt_file)` dipindahkan ke luar blok `with`, dijalankan setelah file handle ditutup. Regression test ditambahkan di `tests/test_services/test_apache.py::test_get_active_version_migrates_legacy_txt_file` yang menulis file `.txt` sungguhan ke disk dan memverifikasi migrasi benar-benar berhasil serta file lama terhapus.

## 13. ✅ `uninstall_go()` Tidak Punya `return` Statement — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan saat menulis unit test untuk `RuntimesManager`: `uninstall_go()` (berbeda dari `uninstall_node`/`uninstall_python`/`uninstall_java` yang semuanya mengembalikan `{"status": "success"}`) tidak memiliki `return` sama sekali di akhir fungsi, sehingga implisit mengembalikan `None`. Frontend yang mengecek `res.status === 'success'` akan gagal (menampilkan toast error) walau proses uninstall Go sebenarnya berhasil.
**Solusi (Fixed):** Ditambahkan `return {"status": "success"}` di akhir `uninstall_go()`, konsisten dengan 3 fungsi uninstall runtime lainnya.

## 14. ✅ `install_java()`/`install_go()` Hanya Menangkap `OSError`, Melewatkan `RuntimeError` — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan saat menulis unit test untuk skenario "folder JDK tidak ditemukan setelah ekstraksi": `install_java()` melempar `RuntimeError("Folder biner JDK tidak ditemukan...")`, namun blok `except` di sekitarnya hanya menangkap `except OSError as e:` — `RuntimeError` **tidak tertangkap** dan crash keluar dari fungsi tanpa pernah dikembalikan sebagai `{"status": "error", ...}` yang rapi ke frontend. `install_go()` memakai pola except yang sama (`except OSError`), berpotensi rawan masalah serupa di masa depan meski belum ada `raise` non-OSError di dalamnya saat ini.
**Solusi (Fixed):** Kedua fungsi diubah menjadi `except Exception as e:`, konsisten dengan `install_node()`/`install_python()` yang sudah menangkap `Exception` secara umum.

## 15. ✅ Tombol Tray "Exit Engine" Melewatkan Cleanup Engine — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan saat me-refactor `main.py` agar testable: aplikasi punya **dua jalur keluar terpisah** — tombol "Quit" di UI (lewat `api.close_app()` → `perform_exit()`, yang sudah memanggil `apache.stop_server()`/`php.stop_all()`/`database.stop_all()` sejak perbaikan #6) dan menu "Exit Engine" di System Tray (`on_exit_clicked` di `setup_systray()`). Jalur kedua ini punya logic exit-nya sendiri (`is_real_exit=True; icon.stop(); window.destroy(); os._exit(0)`) yang **tidak pernah memanggil cleanup engine sama sekali** — sehingga bug zombie-process #6 sebenarnya masih bisa terjadi lewat jalur tray ini walau sudah "diperbaiki" untuk tombol Quit di UI.
**Solusi (Fixed):** `on_exit_clicked` sekarang memanggil `lifecycle.perform_exit()` yang sama persis dengan tombol Quit UI, menghilangkan jalur pintas terpisah. Sekaligus bagian dari refactor `main.py` menjadi class `AppLifecycle` (lihat §11 `docs/backend_services.md`) agar seluruh logic exit hanya ada di satu tempat dan bisa diuji lewat unit test.

## 16. ✅ Progress Instalasi Runtimes/Git Meluber Ribuan Persen Lalu "Melompat Mundur" — SUDAH DIPERBAIKI
**Deskripsi:** Saat instalasi Node.js/Python/Java/Go (dan Git) mengunduh binary dari internet, progress bar sempat menampilkan angka ribuan persen, lalu tiba-tiba turun kembali ke nilai wajar (mis. 80%) begitu fase unduhan selesai.
**Penyebab (Root Cause):** `download_advanced()`/`extract_archive()` di `core/utils/file_utils.py` memanggil `progress_cb(pct, msg)` dengan `pct` berupa persentase **ABSOLUT** (0-100, mis. 10-60 untuk unduhan, 65-80 untuk ekstraksi) — bukan fraksi `0.0-1.0`. Namun `RuntimesManager._get_cbs()` (dan `GitManager.install_git`) memperlakukan `pct` seolah fraksi, lalu menghitung ulang `start_pct + int(pct * span)`. Karena `pct` sebenarnya sudah bernilai puluhan, hasil perkaliannya meluber jauh di atas 100 (mis. `65 + int(80 * 20) = 1665`). Begitu tahap berikutnya memanggil `_emit_progress()` dengan nilai tetap (mis. 80 untuk "Mengonfigurasi environment..."), tampilan "melompat mundur" dari angka ribuan ke 80%. `core/services/apache.py`, `database.py`, dan `php.py` tidak terkena bug ini karena `prog_cb`-nya meneruskan `pct` apa adanya (kontrak yang benar).
**Solusi (Fixed):**
- **Backend** (`core/services/runtimes_manager.py`): `_get_cbs()`'s `download_cb` sekarang meng-*clamp* `pct` ke rentang `[start_pct, end_pct]` (`max(start_pct, min(pct, end_pct))`), bukan mengalikannya dengan `span`.
- **Backend** (`core/services/git_manager.py`): `download_prog_cb` di `install_git()` memakai pola clamp yang sama (`max(5, min(pct, 74))`) — bug yang sama ada di sini juga (multiplier `0.65` menutupi gejalanya sehingga tidak sampai meluber ribuan, tapi tetap salah kontrak).
- Regression test ditambahkan: `tests/test_services/test_runtimes_manager.py::test_get_cbs_clamps_out_of_range_percent` dan `tests/test_services/test_git_manager.py::test_install_git_download_progress_is_clamped_not_scaled`. Test `test_get_cbs` yang lama (memvalidasi perilaku bug lama sebagai "benar") diperbaiki agar menguji kontrak pct-absolut yang sesungguhnya.
- **Frontend** (pengaman tambahan): fungsi `frontend/src/utils/progress.ts::clampPercent()` dibuat dan dipakai di seluruh listener `vylo_progress` (`runtimes/Main.tsx`, `apache/Main.tsx`, `apache/NewProject.tsx`, `php/Main.tsx`, `php/NewInstance.tsx`, `database/Main.tsx`, `tools/git/Main.tsx`) agar UI tidak pernah menampilkan nilai progress di luar `[0, 100]` mentah-mentah, apa pun penyebabnya di sisi backend.

## 17. ✅ `'str' object has no attribute 'get'` Saat Membaca `dashboard.json` Rusak/Legacy — SUDAH DIPERBAIKI
**Deskripsi:** Alert error `"'str' object has no attribute 'get'"` bisa muncul (mis. saat men-toggle service PHP/Database dari Sidebar), meski secara manual semua fungsi tampak berjalan normal saat dicek ulang — karena pemicunya bergantung pada isi file `data/dashboard.json` di disk saat itu, bukan bug yang selalu ter-reproduksi.
**Penyebab (Root Cause):** `read_json(file_path, default_type)` di `core/utils/file_utils.py` **tidak benar-benar menjamin** tipe kembalian sesuai `default_type` — parameter itu cuma dipakai sebagai fallback saat file tidak ada/kosong/JSON tidak valid. Jika file ADA dan berisi JSON yang VALID tapi bukan objek (mis. sisa string dari file lama/rusak/hasil edit manual), `read_json()` meneruskan apa adanya. Dua caller — `PhpManager._get_preferred_versions()` (`core/services/php.py`) dan `DatabaseManager._get_preferred_dbs()` (`core/services/database.py`) — memanggil `.get('selected_php'/'selected_database', [])` **langsung** pada hasil `read_json(dashboard_json, dict)` tanpa `isinstance` check, sehingga crash persis dengan pesan `'str' object has no attribute 'get'` jika `dashboard.json` berisi string. Caller lain seperti `DashboardManager.get_config()` dan `project.py` sudah memakai `isinstance(..., dict)`/spread-check yang aman, sehingga tidak terkena bug ini.
**Solusi (Fixed):**
- **Root cause** (`core/utils/file_utils.py`): `read_json()` sekarang memvalidasi `isinstance(data, default_type)` setelah parsing — jika isi file valid JSON tapi bertipe berbeda dari yang diminta caller, otomatis fallback ke `default_type()` kosong. Ini menutup seluruh kelas bug ini untuk *semua* 10+ caller `read_json()` di codebase, bukan cuma dua yang ditemukan.
- **Defense in depth**: `_get_preferred_versions()` dan `_get_preferred_dbs()` tetap ditambahkan `isinstance(dashboard_data, dict)` eksplisit di titik pemanggilannya sendiri, konsisten dengan pola yang sudah dipakai `DashboardManager.get_config()`.
- Regression test: `tests/test_utils/test_file_utils.py::test_read_json_returns_default_when_content_type_mismatches` (memvalidasi `read_json()` tak pernah balikin tipe yang salah), `tests/test_services/test_php.py::test_get_preferred_versions_falls_back_when_dashboard_json_is_not_a_dict`, dan `tests/test_services/test_database.py::test_get_preferred_dbs_falls_back_when_dashboard_json_is_not_a_dict`. Ketiganya diverifikasi gagal saat fix di-revert sementara, sebelum fix dikembalikan.

## 18. ✅ `BackgroundProgressWidget` Menghilang Mid-Instalasi PHP (Widget Hilang, Instalasi Tetap Lanjut) — SUDAH DIPERBAIKI
**Deskripsi:** Saat instalasi PHP diminimize (widget `BackgroundProgressWidget` aktif), begitu proses mencapai tahap instalasi Composer, widget progress menghilang — padahal instalasi masih berjalan di backend dan pada akhirnya tetap berhasil (terkonfirmasi lewat modal "Tambah Versi PHP").
**Penyebab (Root Cause):** Dua bug yang saling memperparah:
1. **Backend** (`core/services/php.py::install_version`): tahap "configuring" (sebelum Composer dipasang) memanggil `self._progress(100, "backend.php.configuring")` — memakai **100%** padahal instalasi belum benar-benar selesai (Composer, langkah berikutnya, belum dipasang).
2. **Frontend** (`menu/php/Main.tsx`): listener `vylo_progress` punya logic "kalau `percent >= 100`, jadwalkan `setTimeout(() => setProgress(0), 3000)`" untuk auto-hide widget setelah instalasi *benar-benar* selesai. Timer ini **tidak pernah dibatalkan** kalau ada progress event baru yang datang sebelum 3 detik berlalu. Akibatnya: event 100% "configuring" (bug #1) menjadwalkan hide-timer; ~sepersekian detik kemudian event 95% "installing_composer" datang dan mengembalikan progress (widget tampil lagi sebentar); tapi begitu proses download `composer.phar` (blocking, tanpa progress callback, bisa makan waktu lebih dari 3 detik di koneksi lambat) belum selesai, timer basi dari langkah 1 tetap menembak `setProgress(0)` — dan `BackgroundProgressWidget` punya guard internal `if (progress <= 0 || progress >= 100) return null;` yang langsung menyembunyikan widget begitu `progress` jadi 0, walau instalasi (state `isInstalling`) sebenarnya masih `true`.
**Solusi (Fixed):**
- **Backend** (`core/services/php.py`): langkah "configuring" sekarang melapor `92%` (bukan 100%) — 100% dicadangkan khusus untuk `"backend.php.installation_complete"` yang benar-benar menandai akhir proses.
- **Frontend**, di 3 file yang berbagi pola timer yang sama (`php/Main.tsx`, `apache/Main.tsx`, `database/Main.tsx`): setiap event `vylo_progress` baru sekarang membatalkan (`clearTimeout`) timer auto-hide yang masih pending sebelum menjadwalkan yang baru — sehingga event 100%/0% yang ternyata bukan akhir proses tidak bisa lagi menyembunyikan widget di tengah instalasi, siapa pun pemicunya di masa depan. `apache.py`/`database.py` saat ini tidak punya bug backend yang sama (100% cuma dipakai di titik akhir sungguhan), tapi kerentanan frontend-nya identik sehingga tetap dikeraskan sebagai pencegahan.
- Regression test ditambahkan: `tests/test_services/test_php.py::test_php_install_version_configuring_step_is_not_terminal_progress` (memverifikasi `_progress` untuk "configuring" selalu `92`, tidak pernah `100`), diverifikasi gagal saat fix di-revert sementara.
- **Temuan sampingan**: saat menambahkan test di atas, ditemukan `test_php_install_version` yang sudah ada **tidak me-mock `_install_composer()`**, sehingga diam-diam melakukan unduhan `composer.phar` sungguhan dari internet setiap kali suite test dijalankan (test berjalan ~80 detik alih-alih ~15 detik). Ini diperbaiki dengan menambahkan `@patch.object(PhpManager, '_install_composer')` pada test tersebut — test kini hermetik dan konsisten cepat.

## 19. ✅ Log/Progress Internal Terkirim Sebagai String Mentah, Bukan Translation Key — SUDAH DIPERBAIKI
**Deskripsi:** Panel Log (System Logs) menampilkan teks Bahasa Indonesia mentah (mis. `"Memindai instalasi eksternal untuk engine 'node'..."`, `"Instalasi eksternal python (Python 3.10.11) terdeteksi pada sistem."`) walaupun bahasa aplikasi sudah di-set ke English. Ditemukan juga beberapa log/pesan yang menampilkan literal key translation-nya sendiri (mis. `"backend.git.found_external"`) karena key yang dipanggil kode tidak pernah didaftarkan di `translation.json`.
**Penyebab (Root Cause):** Dua kelas bug berbeda yang bercampur:
1. **String mentah, bukan key sama sekali.** Puluhan pemanggilan `self._log(...)`/`self._emit_log(...)`/`self._progress(...)`/`self._emit_progress(...)` di `core/services/runtimes_manager.py`, `project.py`, `database.py`, dan `core/api.py` mengirim f-string/`.format()` Bahasa Indonesia langsung sebagai argumen `msg`, bukan translation key `"backend.xxx.yyy"` — padahal key yang sepadan **sudah tersedia** di `translation.json` sejak awal (locale sudah disiapkan lebih dulu, kode-nya yang belum pernah memakainya). Audit awal (yang melahirkan perbaikan i18n sebelumnya) hanya memeriksa field `"message"` pada return value API dan string di `.tsx`, sehingga kelas bug ini — pesan log/progress *real-time*, bukan return value — lolos tidak terdeteksi.
2. **Root cause spesifik `runtimes_manager.py`:** wrapper privat `_emit_log(self, msg, level="info")`/`_emit_progress(self, percent, msg)` di file ini **tidak punya parameter `args` sama sekali** — berbeda dari wrapper `_log()`/`_progress()` di `project.py`/`database.py`/`php.py`/`git_manager.py` yang semuanya sudah menerima `args: dict = None` dan meneruskannya ke `self.api.emit_log/emit_progress`. Tanpa slot `args`, mustahil melakukan interpolasi (`{{engine}}`, `{{version}}`) lewat translation key, sehingga kode di file ini "terpaksa" ditulis pakai f-string mentah sebagai jalan pintas — bug arsitektur yang mendorong lahirnya bug #1 secara berulang khusus di file ini.
3. **Key hilang/typo, terpisah dari dua di atas:** beberapa pemanggilan sudah benar memakai bentuk key, tapi key-nya tidak pernah didaftarkan di `translation.json` sama sekali (`backend.git.found_external`, `backend.apache.starting_service`, `backend.php.starting_service`, `backend.apache.stopping_service`, `backend.php.stopping_service`, `backend.api.closing_app`), atau memakai nama konstanta yang menyimpang dari key aslinya (`DB_NOT_FOUND_MSG = "backend.database.db_not_found"` padahal key yang benar-benar terdaftar adalah `backend.database.not_found`). i18next diam-diam fallback menampilkan key mentah tanpa crash, sehingga bug jenis ini nyaris tidak pernah terlihat kecuali membaca log secara langsung.
**Solusi (Fixed):**
- Seluruh pemanggilan log/progress mentah di `core/api.py` dan `core/services/{runtimes_manager,project,database,git_manager,php,apache,dashboard,settings}.py` diganti memakai translation key + `args` (lihat riwayat commit untuk daftar lengkap — mencakup ~45 titik di `runtimes_manager.py` saja).
- `RuntimesManager._emit_log()`/`_emit_progress()` diberi parameter `args: dict = None` dan meneruskannya ke `self.api.emit_log/emit_progress`, konsisten dengan wrapper di service lain. Closure `log_cb`/`download_cb` di `_get_cbs()` juga diperbarui agar ikut meneruskan `args`.
- Semua key yang hilang ditambahkan ke **kedua** `frontend/src/locales/{en,id}/translation.json`; key yang salah nama/typo diperbaiki agar konsisten dengan definisi aslinya.
- **Regression test permanen ditambahkan:** `tests/test_i18n_keys.py` — memindai setiap literal `"backend.xxx.yyy"` di `core/` dan gagal jika key tersebut tidak terdaftar di salah satu (atau kedua) file locale. Ini mencegah kelas bug #3 (key hilang/typo) terulang secara otomatis di CI, tanpa bergantung pada disiplin baca dokumentasi. **Test ini tidak bisa mendeteksi kelas bug #1** (string mentah yang belum pernah diubah jadi key sama sekali) — untuk itu tetap perlu review manual atau menjalankan aplikasi dan membaca Log Panel langsung di kedua bahasa.
- Dokumentasi diperbarui agar aturan "dilarang hardcode" ditegaskan berlaku untuk log/progress internal juga, bukan cuma field `"message"`: lihat `AGENTS.md` §"Arsitektur Multi-Bahasa (i18n)", `docs/backend_services.md` §2.2, dan `docs/ai_development_guide.md` §6.3 & §8 (Definition of Done).

## 20. ✅ CSS Cascade Layers Membuat Semua `text-[Npx]` pada Ikon Material Symbols Tidak Berfungsi — SUDAH DIPERBAIKI
**Deskripsi:** Di seluruh aplikasi, elemen `<span className="material-symbols-outlined text-[Npx]">` (ikon dengan ukuran custom lewat Tailwind arbitrary value) selalu tampil di ukuran default 24px, tidak peduli angka `N` yang dipasang (14px, 16px, 18px, 20px, 32px, dst — semuanya computed jadi 24px). Ditemukan saat memperbaiki bug UI Sidebar mode collapsed: badge kecil `chevron_right` yang seharusnya 12px malah render 24px dan menabrak/merusak tampilan ikon "construction" di sebelahnya.
**Penyebab (Root Cause):** Proyek memakai Tailwind v4 (`@import "tailwindcss";` di `src/index.css`), yang membungkus seluruh utility class-nya (termasuk `text-[Npx]`) di dalam **CSS Cascade Layer** (`@layer theme, base, components, utilities;`). Sesuai spesifikasi CSS Cascade Layers, **rule yang TIDAK berada di dalam layer manapun SELALU menang atas rule di dalam layer manapun**, berapa pun urutan importnya secara fisik dan meski spesifisitas selector-nya sama. `material-symbols/outlined.css` diimport polos lewat `import 'material-symbols/outlined.css'` di `main.tsx` (import JS biasa, bukan CSS `@import`), sehingga rule bawaannya, `.material-symbols-outlined { font-size: 24px; }`, tidak pernah ikut sistem layer Tailwind — otomatis selalu menang atas utility `.text-\[Npx\] { font-size: Npx; }` mana pun, walau class Tailwind tersebut ADA dan BENAR terpasang di JSX. Percobaan pertama untuk memperbaiki ini (memindah urutan `import` di `main.tsx` supaya material-symbols "diimport lebih dulu") **tidak menyelesaikan masalah** — dikonfirmasi lewat inspeksi `getComputedStyle()` di browser bahwa font-size tetap 24px setelah reorder, karena cascade layer tidak peduli urutan source sama sekali selama salah satu pihak unlayered.
**Solusi (Fixed):**
- `src/index.css`: `material-symbols/outlined.css` sekarang diimport lewat CSS `@import "material-symbols/outlined.css" layer(base);` (bukan import JS di `main.tsx`), sehingga ikut sistem cascade layer Tailwind di layer `base` — prioritas terendah di antara layer bawaan Tailwind, sehingga `@layer utilities` (termasuk semua `text-[Npx]`) benar-benar bisa menindihnya.
- `main.tsx`: baris `import 'material-symbols/outlined.css';` dihapus (dipindah ke `index.css`) untuk menghindari duplikasi.
- **Diverifikasi lewat `getComputedStyle()` langsung di browser** (Playwright + Microsoft Edge lokal, bukan cuma visual): sebelum fix, semua ikon `text-[14/16/18/20/32px]` di berbagai halaman computed jadi 24px; setelah fix, semuanya sesuai ukuran aslinya masing-masing. Tidak ada regression test otomatis untuk bug ini (proyek belum punya test suite frontend/browser-based — hanya `pytest` untuk backend Python) — verifikasi ulang manual di browser tetap diperlukan kalau pipeline import CSS global berubah lagi.
- Dokumentasi ditambahkan: `docs/frontend_ui.md` §15 (aturan wajib `layer()` untuk CSS pihak ketiga baru + cara verifikasi cepat lewat `getComputedStyle()`), dan `docs/frontend_ui.md` §2.4 (konvensi badge ukuran-kecil pakai inline `style={{fontSize}}`, bukan `text-[Npx]`, untuk kasus yang butuh override lokal cepat tanpa bergantung urutan cascade).
- **Follow-up bug (ditemukan lewat SonarQube, rule `css:S8778`):** fix di atas sendiri sempat menaruh `@import "material-symbols/outlined.css" layer(base);` **setelah** `@tailwind base; @tailwind components; @tailwind utilities;` di `index.css` — CSS mewajibkan SEMUA `@import` berada paling atas file, sebelum rule non-`@import` apa pun (kecuali `@charset`). Posisi salah membuat `@import` tersebut invalid/diabaikan browser. Diperbaiki dengan memindahkannya jadi baris kedua, tepat setelah `@import "tailwindcss";`. Pelajaran: setiap menambah `@import` baru ber-`layer()`, taruh selalu di **paling atas** file, sebelum rule apa pun lainnya, jangan cuma "sebelum `@theme`" atau posisi lain yang terasa logis secara pembacaan.

## 21. ✅ Banyak `<label>` Tidak Terhubung ke Input Pasangannya (`htmlFor`/`id` Hilang) — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan saat menulis unit test frontend (lihat `docs/development_testing.md` §3): di banyak form, `<label>` ditulis langsung bersebelahan dengan `<input>`/`<select>` pasangannya secara visual (satu sama lain sebagai *sibling* di JSX), tapi labelnya **tidak** punya atribut `htmlFor`, dan kontrolnya **tidak** punya `id`. Secara visual di browser terlihat sepenuhnya normal (label dan input tampil berdekatan), sehingga bug ini luput dari review manual maupun testing manual — baru ketahuan saat test butuh mencari elemen lewat `getByLabelText()` dan query-nya gagal menemukan apa pun, meski labelnya jelas-jelas terlihat di layar.
**Penyebab (Root Cause):** Kelalaian pola yang sama diulang-ulang di banyak file berbeda, kemungkinan karena pola `<label className="...">{t('key')}</label>` + `<input className="..." .../>` bersebelahan "terlihat benar" tanpa asosiasi eksplisit — tidak ada linter/aturan otomatis yang menegur ketiadaan `htmlFor`/`id` sebelum ini. Ditemukan di **8 lokasi terpisah**:
- `frontend/src/menu/apache/InstallWizard.tsx` (field HTTP Port & HTTPS Port)
- `frontend/src/menu/database/ChangePassword.tsx` (field username, current password, new password)
- `frontend/src/menu/apache/ProjectSettings.tsx` (field project name, local domain, PHP FastCGI routing)
- `frontend/src/menu/php/NewInstance.tsx` (field listening port)
- `frontend/src/menu/database/NewInstance.tsx` — sebagian field sudah benar (memakai `htmlFor`/`id`), tapi beberapa belum
- `frontend/src/menu/php/Settings.tsx` (field FastCGI port)
- `frontend/src/menu/apache/NewProject.tsx` (field project name)
- `frontend/src/menu/tools/qr-generator/Main.tsx` (field URL, email to/subject/body, WiFi SSID/password, logo scale)

Akibatnya bukan cuma masalah testability: ini juga pelanggaran aksesibilitas nyata — *screen reader* tidak bisa mengumumkan label yang benar saat kontrol tersebut fokus, karena tidak ada asosiasi program (*programmatic association*) antara label dan kontrolnya.
**Solusi (Fixed):**
- Semua 8 lokasi di atas diperbaiki dengan menambahkan `htmlFor="id_unik"` pada `<label>` dan `id="id_unik"` yang cocok pada `<input>`/`<select>` pasangannya.
- Aturan eksplisit ditambahkan sebagai Golden Rule baru di `AGENTS.md` §"Coding Standards & Golden Rules" → "UI & Komponen (Frontend)" #6, supaya pasangan label/input baru ke depannya otomatis mengikuti pola ini alih-alih mengulang bug yang sama.
- Tidak ada regression test tunggal yang mencegah SEMUA kemungkinan pengulangan bug ini (karena bug-nya berupa *pola penulisan*, bukan satu fungsi terpusat yang bisa di-assert) — pencegahan utamanya adalah unit test per-komponen di `tests/menu/**/*.test.tsx` yang memakai `getByLabelText()` untuk field-field ini, yang otomatis GAGAL kalau `htmlFor`/`id` hilang lagi di kemudian hari.

## 22. ✅ Tombol Start/Stop Server Tidak Sinkron Antar Halaman Modul — SUDAH DIPERBAIKI
**Deskripsi:** Ketika service (Apache/PHP/Database) dinyalakan lewat tombol "Start Selected"/"Stop Selected" di halaman Dashboard, service-nya benar-benar menyala/mati di backend — tapi tombol toggle "Start Server"/"Stop Server" di halaman modul terkait (`apache/Main.tsx`, `php/Main.tsx`, `database/Main.tsx`) tetap menampilkan state lama sampai aplikasi di-restart penuh.
**Penyebab (Root Cause):** Seluruh halaman saling menyinkronkan status service lewat custom event `service_status_changed` yang dibaca dari `e.detail.service`/`e.detail.running`. Handler `handleToggleAll` di `dashboard/Main.tsx` men-dispatch event ini sebagai `new Event('service_status_changed')` **tanpa payload `detail`**, sehingga di setiap listener modul (`apache/Main.tsx`, `php/Main.tsx`) ekspresi `e.detail.service` melempar `TypeError` (karena `e.detail` adalah `undefined`) sebelum sempat memperbarui state lokal — errornya senyap karena terjadi di dalam callback event listener, tidak pernah terlihat di UI. Selain itu, tombol toggle di `apache/Main.tsx` sendiri (`handleToggleServer`) ternyata **tidak pernah** men-dispatch `service_status_changed` sama sekali — hanya mengubah state lokalnya sendiri — sehingga start/stop dari halaman Apache pun tidak pernah tersebar ke halaman lain (Dashboard/Sidebar/PHP/Database). Bug ini tidak kelihatan dari Dashboard atau Sidebar sendiri karena keduanya juga melakukan polling berkala (Dashboard tiap 3 detik, Sidebar tiap 2 detik) yang menutupi event yang gagal; halaman modul (apache/php/database) tidak punya polling fallback, jadi murni bergantung pada event yang justru rusak.
**Solusi (Fixed):**
- `dashboard/Main.tsx` `handleToggleAll`: event sekarang di-dispatch sebagai `new CustomEvent('service_status_changed', { detail: { service: 'all' } })`.
- `dashboard/Main.tsx`: seluruh listener di `apache/Main.tsx`, `php/Main.tsx`, `database/Main.tsx` diperbarui agar (a) memakai optional chaining (`e.detail?.service`) supaya tidak crash kalau `detail` kosong, dan (b) juga bereaksi terhadap `service: 'all'`, tidak cuma nama service spesifiknya sendiri.
- `apache/Main.tsx` `handleToggleServer`: sekarang ikut men-dispatch `service_status_changed` dengan `detail: { service: 'apache', running: ... }` setelah toggle berhasil, konsisten dengan pola yang sudah dipakai `php/Main.tsx` dan `database/Main.tsx`.
- Pelajaran untuk ke depannya: setiap kali men-dispatch `service_status_changed` di titik baru, **wajib** selalu sertakan `detail: { service: '<nama_service_atau_all>' }` — jangan pernah dispatch sebagai `new Event(...)` polos tanpa payload, karena semua listener yang ada saat ini mengasumsikan `detail` selalu tersedia.

## 23. ✅ List Project Baru di Dashboard Tidak Muncul Tanpa Restart Aplikasi — SUDAH DIPERBAIKI
**Deskripsi:** Setelah membuat project baru lewat halaman Apache (`apache/NewProject.tsx`), project baru tersebut langsung muncul di list project halaman Apache sendiri, tapi **tidak** muncul di list "recent projects" pada halaman Dashboard sampai aplikasi di-restart penuh.
**Penyebab (Root Cause):** `apache/NewProject.tsx` (dan `apache/ProjectSettings.tsx` saat edit) sudah benar men-dispatch `window.dispatchEvent(new CustomEvent('project_list_updated'))` setelah project dibuat/diubah, dan `apache/Main.tsx` sudah benar mendaftarkan listener untuk event ini (`window.addEventListener('project_list_updated', fetchProjects)`) — mekanisme event-nya sendiri bekerja dengan benar, terbukti dari halaman Apache yang selalu ter-update. Tapi `dashboard/Main.tsx` **tidak pernah mendaftarkan listener** untuk event `project_list_updated` sama sekali; `fetchRecentProjects()` di halaman Dashboard hanya dipanggil satu kali di `useEffect` saat mount, dan `setInterval` pollingnya cuma memanggil ulang `fetchServicesStatus` (status CPU/RAM/service), bukan `fetchRecentProjects`.
**Solusi (Fixed):**
- `dashboard/Main.tsx`: menambahkan `window.addEventListener('project_list_updated', fetchRecentProjects)` di `useEffect` mount yang sama dengan listener `service_status_changed`, plus cleanup `removeEventListener` yang sepadan.
- Pelajaran untuk ke depannya: setiap halaman yang menampilkan data project/list yang bisa berubah dari halaman lain **wajib** mendaftarkan listener untuk event broadcast terkait (`project_list_updated`, `service_status_changed`, dst.), bukan hanya fetch sekali di mount — terutama untuk halaman ringkasan/dashboard yang secara desain menampilkan agregasi dari modul lain.

## 24. ✅ Lokasi Folder Default di Modal "New Project" Hilang Setiap Restart Aplikasi — SUDAH DIPERBAIKI
**Deskripsi:** Field lokasi instalasi (workspace folder) di modal Apache "New Project" (`apache/NewProject.tsx`) seharusnya mengingat folder terakhir dipakai user, tapi setiap aplikasi ditutup dan dibuka ulang, field ini kembali kosong seolah-olah belum pernah diisi sama sekali.
**Penyebab (Root Cause):** Nilai ini disimpan lewat `localStorage.setItem('vylo_install_loc', ...)` di browser, bukan lewat backend. Aplikasi ini berjalan di dalam shell **pywebview dengan backend EdgeChromium (WebView2)**, dan `main.py` tidak pernah mengonfigurasi `storage_path` eksplisit saat memanggil `webview.start()`/`webview.create_window()`. Tanpa `storage_path`, WebView2 memakai folder profil sementara (ephemeral user-data folder) yang tidak dijamin bertahan antar sesi aplikasi — sehingga `localStorage` di app ini pada praktiknya *tidak reliable* untuk penyimpanan jangka panjang, meski API-nya sama seperti browser biasa. Grep di seluruh `frontend/src` mengonfirmasi ini adalah **satu-satunya** pemakaian `localStorage` di seluruh aplikasi — semua state lain yang perlu persisten sudah lewat backend (`data/*.json`).
**Solusi (Fixed):**
- Proyek ini sudah punya mekanisme penyimpanan preferensi global yang generik dan extensible: `core/services/settings.py` (`SettingsManager.get_settings()`/`save_settings()`) yang membaca/menulis `data/settings.json` dengan pola **auto-merge** (key baru otomatis fallback ke default kalau belum ada di file lama, dan `save_settings()` mem-merge parsial tanpa menimpa key lain) — sebelumnya cuma dipakai untuk key `"language"`. Sudah ada juga endpoint pywebview-nya: `get_app_settings()`/`save_app_settings()` di `core/api.py`.
- `core/services/settings.py`: menambahkan key baru `"default_apache_install_location": ""` ke `default_config`.
- `apache/NewProject.tsx`: `localStorage.getItem/setItem('vylo_install_loc', ...)` diganti dengan memuat nilainya lewat `get_app_settings()` di `useEffect` saat mount, dan menyimpannya lewat `save_app_settings({ default_apache_install_location: val })` setiap kali user mengubah lokasi (baik lewat input manual maupun tombol "Browse").
- **Pelajaran untuk ke depannya:** di app pywebview ini, `localStorage`/`sessionStorage` browser **tidak boleh** dipakai untuk apa pun yang perlu bertahan antar sesi aplikasi — selalu pakai `get_app_settings()`/`save_app_settings()` (untuk preferensi umum) atau manager JSON khusus di `data/*.json` (untuk data terstruktur seperti project/database/dsb). Kalau ada preferensi baru yang perlu "diingat" ke depannya (tema, filter terakhir, dsb.), tambahkan saja key baru ke `default_config` di `settings.py` — jangan buat file JSON baru di `data/` kecuali datanya benar-benar berbeda struktur/domain (mis. daftar project, daftar database) dari sekadar preferensi UI sederhana.

## 25. ✅ `LogFileViewerModal` Fetch Berulang-ulang Setiap Render Karena `t` Tidak Stabil — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan lewat unit test saat membangun fitur "lihat isi file log Apache/Database di dalam aplikasi" (`LogFileViewerModal.tsx`, dipakai di `apache/Settings.tsx` dan `database/Main.tsx`): komponen ini memanggil API `fetchContent()` **berkali-kali** (3x pada test render awal, 6x setelah klik tombol Refresh sekali) padahal seharusnya cuma 1x per pembukaan modal / 1x per klik Refresh.
**Penyebab (Root Cause):** Fungsi `loadContent` dibungkus `useCallback(..., [fetchContent, t])`, lalu `useEffect(() => { if (isOpen) loadContent(); }, [isOpen, loadContent])` dipakai untuk memicu fetch otomatis saat modal dibuka. Masalahnya: `t` dari `useTranslation()` **tidak dijamin stabil identitasnya antar render** (mock `useTranslation()` di `tests/setup.ts` sengaja membuat fungsi `t` baru setiap kali dipanggil, meniru kemungkinan perilaku serupa di react-i18next asli tergantung konfigurasi). Setiap kali `t` berganti identitas → `loadContent` ikut berganti identitas (karena ada di deps-nya) → `useEffect` yang bergantung pada `loadContent` mendeteksi perubahan deps → fetch dipanggil ulang → `setIsLoading()`/`setContent()` memicu render baru → siklus berulang sampai state stabil. Efeknya murni performa/beban API berlebih (bukan crash), tapi tetap nyata: setiap buka modal log memanggil backend berkali-kali secara sia-sia.
**Solusi (Fixed):** `t` dikeluarkan dari dependency array `useCallback` (`[fetchContent]` saja, dengan `// eslint-disable-next-line react-hooks/exhaustive-deps` dan komentar penjelasan) — `t` tetap dipakai di dalam closure-nya, hanya tidak lagi memicu re-creation function setiap render. Diverifikasi lewat unit test yang menghitung persis jumlah pemanggilan `fetchContent` (`toHaveBeenCalledTimes(1)` setelah buka, `toHaveBeenCalledTimes(2)` setelah 1x klik Refresh) — test ini akan langsung merah lagi kalau pola bug ini terulang.
- **Pelajaran untuk ke depannya:** kalau sebuah `useEffect` memicu operasi dengan efek samping (fetch API, dispatch state, dst.) berdasarkan sebuah `useCallback`, pastikan SEMUA dependency `useCallback` tersebut benar-benar stabil identitasnya antar render (props yang berasal dari `useCallback`/`useMemo` di parent, atau primitif) — jangan masukkan `t` dari `useTranslation()` ke deps sebuah `useCallback` yang dipakai untuk memicu efek samping otomatis, kecuali sudah dipastikan stabil. Test dengan `toHaveBeenCalledTimes()` yang presisi (bukan `toHaveBeenCalled()` longgar) adalah cara paling efektif menangkap kelas bug ini karena test biasa yang cuma cek "akhirnya data muncul" tidak akan mendeteksi pemanggilan berulang yang sia-sia.

## 26. ✅ Filter "System Logs" Terlihat Tidak Tersimpan Saat Semua Checkbox Di-uncheck, dan Kategori Tidak Bisa Dipisah Log Sistem vs File Log — SUDAH DIPERBAIKI
**Deskripsi:** Dua masalah terkait modal pengaturan "System Logs" ditemukan oleh user lewat pengetesan manual:
1. Kalau user meng-uncheck SEMUA checkbox di satu kelompok (level atau kategori) lalu klik Save, saat modal dibuka lagi semua checkbox kembali tercentang seolah-olah pilihan user tidak pernah tersimpan — padahal `save_app_settings()` benar-benar terpanggil dan `data/settings.json` benar-benar tertulis.
2. User bertanya: kalau kategori "Apache" di-uncheck, apakah itu cuma mematikan baris dari file `error_log`/`access_log`, atau ikut mematikan pesan sistem Apache biasa (install/start/stop/error)? Jawabannya sebelum fix ini: **keduanya ikut mati sekaligus**, karena tidak ada cara memisahkan keduanya — kategori terlalu kasar ("non-atomic").

**Penyebab (Root Cause) — masalah 1:** Desain awal memakai **array kosong (`[]`) sebagai sentinel ganda** untuk dua makna berbeda: "belum pernah dikustomisasi user, tampilkan semua" DAN "user sengaja uncheck semua, jangan tampilkan apa pun". Saat modal Apply menyimpan, kode secara sengaja "mengompres" pilihan balik jadi `[]` setiap kali SEMUA checkbox tercentang (`logLevels.length === ALL_LOG_LEVEL_KEYS.length ? [] : logLevels`) — tapi kalau user uncheck SEMUA (bukan checked semua), `logLevels` JUGA berakhir jadi array kosong secara alami, sehingga tidak bisa dibedakan dari kasus "checked semua". Saat modal dibuka lagi, kode membaca `savedLevels.length > 0 ? savedLevels : ALL_LOG_LEVEL_KEYS` — array kosong SELALU diperlakukan sebagai "tampilkan semua", jadi checkbox kembali tercentang semua, membuat perubahan user seolah hilang. `LogsPanel.tsx` sendiri juga ikut salah menafsirkan array kosong sebagai "tampilkan semua" di runtime, jadi log memang benar-benar tidak tersaring meski file JSON sudah berisi `[]` yang (secara tidak sengaja) benar.
**Penyebab (Root Cause) — masalah 2:** `source` pada setiap event `vylo_log` di-deteksi otomatis dari nama class Manager pemanggil (`_resolve_event_source()`, lihat §3 di `docs/frontend_ui.md`). Karena baris file log (`ApacheManager.tail_new_logs()`) dan pesan sistem biasa (`ApacheManager.start_server()`, dst.) sama-sama dipanggil dari method class `ApacheManager` yang sama, keduanya otomatis mendapat `source: "ApacheManager"` yang identik — tidak ada cara bagi modal pengaturan untuk membedakan keduanya sebagai kategori terpisah.
**Solusi (Fixed):**
- **Masalah 1** — desain sentinel diganti dari "array kosong = tampilkan semua" menjadi **`None`/`null` = belum dikustomisasi (tampilkan semua)**, sedangkan **array APAPUN yang tersimpan (termasuk array kosong) dipakai apa adanya**. `core/services/settings.py`: `default_config["system_log_levels"]`/`["system_log_sources"]` diubah dari `[]` ke `None`. `SettingsModals.tsx`: berhenti "mengompres" pilihan balik ke `[]` saat semua tercentang — sekarang selalu menyimpan array literal apa adanya, termasuk array kosong kalau user memang uncheck semua. `LogsPanel.tsx`: state filter (`shownLevels`/`shownSources`) sekarang bertipe `string[] | null`, dengan `null` berarti "tampilkan semua" (dipakai juga sebagai nilai awal sebelum settings selesai di-fetch, supaya log tidak sempat "berkedip hilang" saat aplikasi baru dibuka).
- **Masalah 2** — `Api.emit_log()` mendapat parameter baru `source_override` untuk memaksa label kategori tertentu, mem-bypass auto-detection nama class. `ApacheManager.tail_new_logs()`/`DatabaseManager.tail_new_logs()` sekarang memanggil `emit_log(..., source_override='ApacheFileLog')`/`'DatabaseFileLog'` (bukan biarkan ter-auto-detect jadi `'ApacheManager'`/`'DatabaseManager'`), sehingga baris file log punya kategori sendiri yang terpisah dari pesan sistem biasa. Modal "System Logs" (`SettingsModals.tsx`) direstruktur dari daftar checkbox datar menjadi satu baris per modul (`LOG_SOURCE_GROUPS`) — Apache & Database masing-masing menampilkan **dua toggle sejajar dalam satu baris**, "Log Sistem" dan "Log File", user sekarang bisa mematikan salah satu tanpa mematikan yang lain. Modul tanpa file log (PHP, Project, dst.) cukup satu toggle "Log Sistem". Lihat juga `docs/frontend_ui.md` §12 (`SettingsModals.tsx`) untuk detail struktur komponennya.
- File `data/settings.json` milik environment development yang sempat berisi `[]`/`[]` dari pengetesan sebelumnya diperbaiki manual ke kondisi default (key dihapus, biar fallback ke `None` lewat merge).
- **Pelajaran untuk ke depannya:** kalau sebuah field preferensi berbentuk array/list punya makna default implisit ("belum diatur"), JANGAN pakai nilai kosong dari tipe yang sama (`[]`, `""`, `0`) sebagai sentinel default — nilai kosong itu sendiri bisa jadi input SAH dari user (uncheck semua, kosongkan teks, dst.), dan begitu terjadi, sentinel akan salah menafsirkan input sah user sebagai "belum diatur". Pakai `None`/`null` (nilai di luar himpunan nilai valid `T`) sebagai sentinel "belum diatur", supaya nilai kosong yang SAH dari `T` tetap bisa dibedakan.

## 27. ✅ Auto-Scroll Log Berhenti Bekerja Saat Di-Scroll ke Bawah dan Level Apache Error Log Salah Terbaca — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan 2 masalah oleh pengguna saat mengecek log: (1) Saat pengguna secara manual men-scroll ke bagian paling bawah log, auto-scroll tidak kembali aktif (log tidak berjalan otomatis lagi). (2) Hampir semua baris log Apache yang berasal dari file `error_log` diberi label `[ERROR]` (contoh: `[core:warn]` atau `[mpm_winnt:notice]` ikut dilabeli error).
**Penyebab (Root Cause):**
1. **Frontend (Auto-Scroll):** Di `LogsPanel.tsx`, fungsi pembatal auto-scroll dipicu oleh event `onWheel`. Saat pengguna menggunakan *mouse wheel* untuk scroll ke paling bawah, logika `onScroll` (yang mencoba mengaktifkan auto-scroll karena mencapai dasar) kalah dengan event `onWheel` yang menyala setelahnya dan mematikan kembali `isAutoScroll`.
2. **Backend (Apache Log Parsing):** Fungsi `tail_new_logs()` di `core/services/apache.py` menerapkan *hardcode* `level = 'error'` secara serampangan untuk setiap baris yang dibaca dari file `error_log`, terlepas dari struktur asli log Apache tersebut.
**Solusi (Fixed):**
- **Frontend:** Menghapus atribut `onWheel` dari kontainer scroll. Logika dijembatani murni melalui event `onScroll`: jika posisi scroll menyentuh batas bawah (toleransi 10px), otomatis menyalakan `isAutoScroll=true`. Jika bergeser dari bawah, set `isAutoScroll=false`. Race condition hilang.
- **Backend:** Mengubah `tail_new_logs()` untuk mem-parsing isi string `line`. Jika terdapat `[warn]` atau `:warn]`, diregistrasi sebagai `warn`. Jika `[notice]` atau `[info]`, menjadi `info`. Selain itu (termasuk `[error]` atau `[emerg]`) tetap menjadi `error`.

## 28. ✅ Fitur Auto-Updater: 3 Bug Ditemukan Sebelum Sempat Di-*commit* — SUDAH DIPERBAIKI
**Deskripsi:** Saat audit menyeluruh terhadap fitur Auto-Updater (`core/services/updater.py`, `Api.get_app_version`/`check_for_updates`/`get_update_status`/`start_download_update`/`install_update`, modal `UpdatesModal` di `SettingsModals.tsx`) yang masih berupa perubahan belum ter-*commit*, ditemukan 3 bug independen. Karena ditemukan **sebelum** fitur ini diserahkan, tidak pernah sempat berdampak ke pengguna nyata — didokumentasikan di sini murni sebagai pembelajaran pola kesalahan yang bisa terulang.
**Penyebab (Root Cause) — 3 bug terpisah:**
1. **Method mismatch antara facade dan service:** `Api.install_update()` (di `core/api.py`) memanggil `self.updater.install_update()`, padahal method yang benar-benar ada di `UpdaterManager` saat itu bernama `execute_update()`. Frontend (`SettingsModals.tsx`) dan test sudah lebih dulu konsisten memakai nama `install_update`, jadi backend-lah yang salah nama. Akan melempar `AttributeError` di runtime setiap kali user menekan tombol "Install & Restart" — bug ini tidak terdeteksi oleh test manapun karena `execute_update()`/`install_update()` sama sekali belum punya unit test saat itu (lihat poin 3).
2. **String hardcode Bahasa Inggris lolos ke `emit_progress()`:** `_download_thread()` mengirim literal `"Ready to install"` dan `"Error"` langsung sebagai argumen `text` ke `self.api.emit_progress(...)`, dan `UpdatesModal.tsx` juga punya beberapa teks statis (`"Download Complete. Ready to install!"`, `"Install & Restart"`, `"Checking..."`, hint "boleh tutup modal saat download") tanpa `t()`/translation key sama sekali. Ini melanggar aturan WAJIB di `AGENTS.md` (§ "Log & Progress Real-Time Juga Wajib Pakai Translation Key" dan § "Translation Key Tidak Boleh Menyusul Belakangan") — persis kelas bug yang sudah pernah terjadi di `runtimes_manager.py` (lihat entri lain di dokumen ini) dan seharusnya sudah diwaspadai, tapi tetap lolos karena fitur baru ditulis dari nol tanpa menyalin pola existing dengan disiplin.
3. **Patch target salah di unit test (pelanggaran rule #19):** `tests/test_services/test_updater.py` melakukan `patch('core.services.updater.APP_VERSION', ..., create=True)` untuk mengontrol versi "terpasang" saat test. Namun kode produksi (`check_for_updates()`) melakukan `from main import APP_VERSION` **di dalam badan method**, bukan di top-level module — artinya nama `APP_VERSION` yang benar-benar dibaca saat runtime adalah `main.APP_VERSION`, bukan atribut apa pun yang ditempel ke modul `core.services.updater`. Patch tersebut secara diam-diam **tidak pernah efektif**; seluruh test yang memakainya kebetulan tetap "lulus" hanya karena nilai asli `main.APP_VERSION` (`"0.0.3-beta"`) kebetulan sama dengan nilai yang di-patch — bukan karena mekanisme patch-nya bekerja. Contoh nyata lain dari kelas bug yang sama seperti `docs/known_bugs.md` #3 (patch/target salah sasaran membuat test lulus padahal tidak menguji apa-apa).
**Solusi (Fixed):**
- Method di `UpdaterManager` disamakan namanya jadi `install_update()` (menghapus `execute_update()`).
- String hardcode di backend diganti key `backend.updater.ready_to_install` dan `backend.updater.download_failed` (ditambahkan ke `en`/`id`); string hardcode di frontend diganti key baru di bawah `ui.update.*` (`checking`, `downloading_fallback`, `close_hint_background`, `download_complete`, `install_restart`, `no_changelog`) di kedua locale.
- Target patch test diganti jadi `patch('main.APP_VERSION', ...)`, ditambah test regresi baru (`test_check_for_updates_respects_patched_app_version`) yang mem-patch ke **dua nilai berbeda** dan memastikan hasil `is_update_available` benar-benar berubah — memvalidasi bahwa patch-nya sekarang benar-benar dibaca, bukan sekadar "lulus tanpa efek" seperti sebelumnya. Ditambah 18 test baru lain untuk method yang sebelumnya sama sekali tidak punya test (`start_download_update`, `_download_thread`, `install_update`, `_find_installer_asset`, `_cleanup_temp`), menaikkan coverage `updater.py` ke 98%.
**Pelajaran untuk ke depannya:** Saat menambah service baru dari nol (bukan modifikasi service existing), risiko melanggar konvensi projek (translation key, penamaan method konsisten dengan pemanggilnya, patch target presisi) lebih tinggi justru karena tidak ada kode existing yang "menuntun" lewat pola copy-paste. Untuk fitur baru, audit checklist `docs/ai_development_guide.md` §8 (Definition of Done) **sebelum** menyerahkan pekerjaan, jangan sesudahnya.

## 29. ✅ Korupsi Encoding (Mojibake) pada File Dokumentasi `.md` — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan dua kejadian korupsi encoding UTF-8 yang terpisah, keduanya pada file `docs/*.md`/`AGENTS.md` (tidak pernah ditemukan di file kode `.py`/`.tsx`/`.json`):
1. **Working tree (belum ter-commit):** `AGENTS.md`, `docs/backend_services.md`, `docs/frontend_ui.md`, `docs/known_bugs.md` berisi teks *mojibake* di semua karakter non-ASCII (emoji, simbol box-drawing `│`/`└─`, tanda panah `→`/`↔`, section sign `§`, em dash `—`) — contoh: `📌` berubah jadi `ðŸ“Œ`. Isi tekstual (kata-kata Bahasa Indonesia/Inggris) tetap terbaca normal karena murni ASCII; hanya karakter simbol/emoji yang rusak.
2. **Sudah ter-commit ke Git (HEAD):** Entri bug #27 di `docs/known_bugs.md` (ditulis di commit sebelumnya) berisi 2 byte NULL (`\x00`) tersisip di antara paragraf, 1 karakter replacement (`�`, U+FFFD) di judul, **dan** setiap tanda kutip-balik (`` ` ``) di seluruh isi entri berubah jadi backslash tunggal (`` ` ``→`\`) — beberapa di antaranya (yang diikuti huruf `t`) bahkan berubah jadi karakter TAB literal (`` `t ``→ tab), mengindikasikan isi entri ini sempat melalui proses *escape-sequence decoding* yang salah (`\t` diinterpretasikan sebagai tab) di atas kerusakan backtick→backslash yang sudah terjadi lebih dulu.
**Penyebab (Root Cause):** Belum bisa dipastikan tool persis mana yang menyebabkannya (kerusakan terjadi di sesi kerja AI sebelumnya, sebelum sesi audit ini), namun polanya sangat konsisten dengan kesalahan encoding klasik: teks UTF-8 yang ditulis ulang oleh sebuah tool yang membaca/menulis file sebagai *code page* satu-byte (Windows-1252/ANSI) tanpa mendeteksi UTF-8 terlebih dulu — persis pola yang didokumentasikan sebagai *caveat* bawaan `Set-Content`/`Add-Content` di PowerShell (defaultnya memakai *system ANSI code page*, BUKAN UTF-8, kecuali diberi `-Encoding utf8` secara eksplisit). Kejadian #2 (backtick→backslash, lalu `\t`→TAB) menunjukkan kerusakan berlapis: kemungkinan besar melalui alat berbasis skrip yang memproses *escape sequence* mentah, bukan sekadar salah code page tunggal.
**Solusi (Fixed):**
- 4 file working-tree yang korup di-*restore* ke versi `HEAD` (`git checkout HEAD -- <file>`) sebagai baseline bersih, lalu konten baru (fitur Auto-Updater, dsb.) ditulis ulang secara manual dengan karakter UTF-8 yang benar — **bukan** mencoba mendekode-balik teks mojibake secara algoritmik (dicoba lewat reversal cp1252↔UTF-8 berlapis, terbukti tidak reliable karena sebagian file sudah bercampur teks yang benar dan yang rusak dengan jumlah "putaran" korupsi yang tidak konsisten per karakter).
- Entri bug #27 di `docs/known_bugs.md` (HEAD) ditulis ulang manual mempertahankan makna aslinya (masih bisa dipahami dari konteks), dengan backtick, em dash, dan emoji `✅` yang benar, serta byte NULL dihapus.
**Pelajaran untuk ke depannya:**
- **Jangan pernah** mengedit file `.md`/teks berisi emoji atau karakter non-ASCII lewat `Set-Content`/`Add-Content`/`Out-File` di PowerShell tanpa `-Encoding utf8` eksplisit — lihat juga peringatan yang sama soal `.gitleaksignore` yang sebelumnya tersimpan sebagai UTF-16 (sudah diperbaiki di sesi yang sama dengan penemuan bug ini).
- Setelah sebuah sesi AI melakukan editing besar-besaran ke file dokumentasi (terutama yang banyak memakai emoji/simbol), verifikasi cepat lewat pengecekan byte NULL/`U+FFFD` dan bandingkan `git diff` sebelum commit — jangan asumsikan `file <nama>` yang melaporkan "ASCII text"/"UTF-8 text" berarti kontennya pasti benar; heuristik `file` bisa salah menebak ("data") pada file yang justru valid UTF-8, dan sebaliknya tidak selalu menangkap mojibake yang tetap berupa UTF-8 valid secara teknis.
- **⚠️ Kekambuhan (ditemukan lagi saat audit dokumentasi menyeluruh berikutnya):** Pola kerusakan yang SAMA PERSIS (backtick diikuti huruf tertentu berubah jadi karakter kontrol C-style: `` `a``→BEL `\x07`, `` `b``→Backspace `\x08`, `` `t``→TAB `\x09`) ditemukan lagi di entri `docs/known_bugs.md` lain (bug Modal Alert/Toast) dan di `docs/frontend_ui.md` §6.7 (kata `backdrop-blur-xl`, `bg-white/70`, `toast-out`, `await` kehilangan huruf pertamanya, diganti karakter kontrol literal). Ini membuktikan sumber kerusakannya **belum benar-benar hilang** dari alur kerja proyek ini — kemungkinan besar sebuah tool/skrip (bukan `Edit`/`Write` milik Claude Code, yang sudah terverifikasi UTF-8-safe) yang menginterpretasikan backtick+huruf sebagai escape sequence C/shell (mis. `printf`/`echo -e` tanpa penanganan backtick, atau proses template string yang keliru). **Jangan anggap insiden ini sudah final diperbaiki** hanya karena pernah didokumentasikan sekali — tetap jalankan pengecekan `grep -rlP '[\x00-\x08\x0b\x0c\x0e-\x1f]' docs/*.md AGENTS.md` sesekali, terutama setelah sesi kerja yang melibatkan banyak penulisan ulang file dokumentasi oleh AI (termasuk oleh subagent/fork).

## 30. ✅ Bug Ditemukan & Diperbaiki: Modal Alert Terlihat "Terjepit" & Animasi Toast Hilang
**Deskripsi:** Saat pertama kali mengimplementasikan AlertContext.tsx untuk global konfirmasi dialog, dialog tampil sangat sempit (terjepit) di layar beresolusi kecil secara horizontal. Di sisi lain, komponen Toast (ToastContext.tsx) tidak memiliki efek animasi sama sekali saat muncul dan menghilang.
**Penyebab (Root Cause):**
- **Modal Terjepit:** Properti default maxWidthClass="sm:max-w-md" pada implementasi awal AlertContext mengubah ukuran modal dibandingkan dengan sisa aplikasi yang secara global menggunakan standar lebar sm:w-[500px] pada Modal.tsx. Kombinasi whitespace-pre-wrap yang tidak difilter pada ReactNode juga merusak ukuran kotak dialog karena indentasi baris JSX ikut dirender sebagai ruang kosong yang luas.
- **Animasi Toast Hilang:** Implementasi awal menggunakan kelas `animate-in slide-in-from-bottom-5 fade-in` yang merupakan fitur dari plugin `tailwindcss-animate`. Karena proyek ini telah menggunakan Tailwind v4 di mana dukungan native terhadap plugin-plugin usang tersebut dihapus/tidak dipasang, kelas utilitas animasi tersebut diabaikan total oleh browser.
**Solusi (Fixed):**
- **Modal:** Parameter override maxWidthClass dihapus agar otomatis memakai standar global Modal.tsx. whitespace-pre-wrap diubah menjadi *conditional* hanya bagi `typeof message === 'string'`.
- **Toast & UI Mica:** Daripada memasang plugin usang, animasi dikodekan langsung melalui definisi kustom @keyframes toast-in dan @keyframes toast-out di dalam fail index.css. Desain visual juga ditingkatkan menjadi desain *Mica* (*frosted glass*) dengan `backdrop-blur-xl` dan warna semi-transparan `bg-white/70` agar teks tampil lebih kontras terhadap background yang di-blur.
- Hal ini kini tertuang dalam standarisasi resmi UI yang bisa dilihat di docs/frontend_ui.md seksi 6.7.

## 31. ✅ Fitur Tunnels (Zrok): 2 Bug Fungsional Ditemukan Saat Audit Dokumentasi Menyeluruh — SUDAH DIPERBAIKI
**Deskripsi:** Saat melakukan audit dokumentasi menyeluruh (membandingkan seluruh `docs/*.md` terhadap kode aktual), ditemukan fitur **Tunnels** (`core/services/tunnels.py` + `frontend/src/menu/tools/tunnels/`, integrasi zrok/OpenZiti untuk sharing project ke publik) sudah lengkap dan ter-*wire* penuh ke UI, tapi tidak pernah terdokumentasikan sama sekali — dan ternyata menyimpan 2 bug fungsional nyata yang belum sempat ditemukan lewat testing manual.
**Penyebab (Root Cause) — 2 bug terpisah:**
1. **Method hilang:** `Api.uninstall_zrok()` (di `core/api.py`) memanggil `self.tunnels.uninstall_zrok()`, padahal method tersebut **tidak pernah ada** di `TunnelsManager` — hanya `install_zrok`, `enable_zrok`, `disable_zrok`, `start_zrok_share`, `stop_zrok_share` yang ada. Frontend (`tunnels/Main.tsx` baris 223) memang memanggil `api.uninstall_zrok()` di tombol "Uninstall", jadi ini bukan dead code — setiap kali user menekan tombol tersebut, akan melempar `AttributeError: 'TunnelsManager' object has no attribute 'uninstall_zrok'` yang menjalar sampai ke bridge pywebview.
2. **Key setting yang tidak pernah ada:** `TunnelsManager.start_zrok_share()` membaca port Apache lewat `self.api.settings.get_settings().get("apache_port", 80)` — padahal `SettingsManager.get_settings()`'s `default_config` **tidak pernah** mendefinisikan key `apache_port` sama sekali (lihat §11 `docs/backend_services.md`). Akibatnya baris ini SELALU jatuh ke default `80`, berapa pun port Apache yang sebenarnya dikonfigurasi user — kalau Apache di-set ke port lain (mis. 8080 karena 80 dipakai aplikasi lain), fitur share project via zrok akan mengarah ke port yang salah dan gagal diam-diam (zrok tetap jalan, tapi meneruskan ke server yang tidak merespons di port 80).
**Solusi (Fixed):**
- `TunnelsManager.uninstall_zrok()` ditambahkan: menghentikan semua share aktif (`stop_zrok_share()` untuk tiap entri `active_shares`) lalu menghapus folder `bin/zrok/` (`shutil.rmtree(..., ignore_errors=True)`). Key translation baru `backend.zrok.uninstalled` ditambahkan ke kedua locale.
- `ApacheManager` mendapat method baru `get_http_port()` yang membaca port HTTP aktual langsung dari `httpd.conf` (`Listen <port>`, mengabaikan baris `Listen 443` yang khusus SSL), fallback ke `80` kalau Apache belum terinstall/conf tidak terbaca. `TunnelsManager.start_zrok_share()` diubah memanggil `self.api.apache.get_http_port()` ini, bukan key setting yang tidak pernah ada.
- Sekalian dibersihkan: 7 method delegasi zrok di `core/api.py` sebelumnya memakai pola `getattr(self, "tunnels").xxx() if hasattr(self, "tunnels") else {}` yang tidak konsisten dengan pola delegasi langsung (`self.xxx.method()`) di seluruh file lainnya — `self.tunnels` SELALU di-set di `__init__`, jadi guard `hasattr` ini kode mati murni. Disederhanakan jadi `self.tunnels.xxx()` langsung.
- Ditambahkan test baru: `tests/test_services/test_tunnels.py` (4 test untuk `uninstall_zrok`, termasuk regresi memastikan semua share aktif dihentikan dulu, dan `start_zrok_share` memanggil `apache.get_http_port()` bukan `settings.get_settings()`) dan `tests/test_services/test_apache.py` (6 test untuk `get_http_port()`, termasuk kasus `Listen 443` tidak ikut terhitung).
**Pelajaran untuk ke depannya:** Fitur yang ditulis dari nol tanpa menyalin pola existing dengan disiplin rentan terhadap 2 kelas kesalahan yang sama berulang kali di proyek ini: (a) nama method yang diasumsikan ada di service lain tanpa verifikasi langsung (bandingkan dengan bug serupa di entri #28 soal `execute_update`/`install_update`), dan (b) key konfigurasi yang "terasa seharusnya ada" (`apache_port`) tapi sebenarnya tidak pernah didefinisikan di mana pun — selalu `grep` nama method/key persis sebelum memakainya di file berbeda, jangan mengandalkan asumsi penamaan yang masuk akal.

## 32. ✅ Kategori Filter "SSL" di System Logs Tidak Pernah Match Apa Pun (Typo `SSLManager` vs `SslManager`) — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan saat audit dokumentasi `docs/frontend_ui.md`: di tab "Logs" pada modal Settings (`SettingsModals.tsx`), checkbox kategori "SSL" (bagian dari `LOG_SOURCE_GROUPS`) memakai `systemKey: 'SSLManager'` (huruf besar semua "SSL"). Meng-uncheck/centang checkbox ini **tidak pernah berefek apa pun** terhadap log SSL yang benar-benar tampil di System Logs.
**Penyebab (Root Cause):** Class Python yang sebenarnya menangani SSL adalah `core/services/ssl_manager.py: class SslManager` (`S` besar, `sl` kecil, bukan `SSL` semua besar). Mekanisme `_resolve_event_source()` di `core/api.py` (dipakai `emit_log()`/`emit_progress()` untuk auto-deteksi kategori) selalu menghasilkan string **persis nama class Python** lewat `caller_self.__class__.__name__` — artinya nilai `source` yang benar-benar dikirim ke frontend selalu `"SslManager"`, tidak pernah `"SSLManager"`. Filter di `LogsPanel.tsx` mencocokkan `shownSources.includes(log.source)` secara case-sensitive, jadi `'SSLManager' !== 'SslManager'` selalu `false` — checkbox SSL secara efektif tidak pernah terhubung ke log manapun, baik saat dicentang maupun di-uncheck.
**Solusi (Fixed):** Key di `LOG_SOURCE_GROUPS` diperbaiki jadi `systemKey: 'SslManager'` (menyamakan persis kapitalisasi nama class Python aslinya).
**Pelajaran untuk ke depannya:** Setiap kali menuliskan ulang nama class Python sebagai string literal di frontend (untuk keperluan apa pun — filter kategori, pemetaan ikon, dsb.), **jangan mengetik ulang dari ingatan/asumsi kapitalisasi** — salin persis dari definisi `class XxxManager:` di file service terkait, atau lebih baik lagi, `grep` nama class tersebut untuk memverifikasi kapitalisasinya sebelum dipakai sebagai string key.

## 33. ✅ Test `Sidebar.test.tsx` Menguji Interaksi Dropdown "Tools" yang Sudah Tidak Ada — SUDAH DIPERBAIKI
**Deskripsi:** Ditemukan saat audit dokumentasi: test `'opens the Tools dropdown and shows tool items when clicked (expanded mode)'` gagal deterministik dengan error `toHaveAttribute() received null` — menandakan UI section "Tools" di `Sidebar.tsx` sudah tidak lagi berupa dropdown yang perlu diklik untuk dibuka (tidak ada `aria-expanded`, tidak ada `<button>` pembungkus label "Tools" sama sekali lagi), melainkan daftar item yang **selalu langsung tampil** (flat list) begitu section-nya punya hasil filter. Perubahan UI ini kemungkinan terjadi di commit/sesi sebelumnya saat menu "Tunnels" ditambahkan ke daftar Tools, tapi test lama tidak ikut diperbarui.
**Penyebab (Root Cause):** Test lama memanggil `screen.getByText('sidebar.tools').closest('button')!` lalu langsung `expect(...).toHaveAttribute('aria-expanded', ...)` pada hasilnya — begitu markup berubah dari `<button>` interaktif menjadi `<div>` label statis, `.closest('button')` mengembalikan `null`, dan assertion pada `null` melempar error secara langsung (bukan sekadar assertion gagal). Ditemukan juga test SEJENIS lain (`'calls onSelectMenu when a tool item in the expanded dropdown is clicked'`) yang memanggil pola `.closest('button')` yang sama persis tapi **tidak pernah gagal** — ternyata `user.click(null!)` pada versi `userEvent` yang dipakai proyek ini diam-diam tidak melakukan apa-apa (bukan melempar error), sehingga test tersebut "lulus" murni karena baris klik "Git" setelahnya tetap berhasil terlepas dari apakah dropdown "dibuka" atau tidak (karena item Tools sekarang memang selalu tampil) — bukan karena interaksi dropdown-nya benar-benar diuji.
**Solusi (Fixed):**
- Test `'opens the Tools dropdown...'` ditulis ulang jadi `'always shows the Tools section items without needing any toggle interaction (expanded mode)'` — menegaskan perilaku SEBENARNYA (item selalu tampil tanpa interaksi apa pun), sekaligus menambahkan assertion baru untuk "Tunnels" supaya item baru ini juga tercakup.
- Baris `.closest('button')!` yang sudah tidak relevan dihapus dari test `'calls onSelectMenu when a tool item in the expanded dropdown is clicked'` (di-rename jadi `'...expanded Tools section...'`) — test ini sekarang murni mengetes bahwa klik item tool memanggil `onSelectMenu` dengan id yang benar, tanpa pretense interaksi dropdown yang tidak lagi ada.
- Diverifikasi 3x run `vitest run` berturut-turut (492/492 lulus setiap kali) — laporan *flakiness* suite yang sempat muncul di audit sebelumnya kemungkinan besar berasal dari warning React "not wrapped in act(...)" yang dipicu interaksi dropdown fiktif ini, dan tidak muncul lagi setelah fix.
**Pelajaran untuk ke depannya:** Test yang memakai pola `.closest(...)`/query DOM berbasis asumsi struktur elemen (bukan `getByRole` dengan nama aksesibel) rawan "lulus diam-diam tanpa menguji apa-apa" ketika markup berubah, persis seperti yang dijelaskan di `AGENTS.md` Golden Rule #20 ("Assert Perilaku Nyata, Bukan Sekadar Dipanggil") — tapi di sini masalahnya lebih halus: bukan assertion yang longgar, melainkan **interaksi test itu sendiri yang diam-diam jadi no-op** saat elemen targetnya hilang. Kalau sebuah UI pattern (dropdown, modal, dsb.) dihapus/diubah, audit SEMUA test yang mereferensikan elemen pemicunya, bukan cuma yang langsung gagal di CI.

## 34. ✅ Share Project via Zrok Gagal Total: "URL Publik Tidak Ditemukan" Padahal Share Sukses Dibuat di Cloud Zrok (Berakhir Bad Gateway) — SUDAH DIPERBAIKI
**Deskripsi:** Dilaporkan user: saat mencoba men-share project lokal (vhost `laravel.test`) lewat fitur Tunnels, aplikasi menampilkan alert error "tidak dapat menemukan url publik dari zrok" dan tidak ada entri muncul di daftar "tautan aktif" VyloServe. Namun saat user memeriksa langsung dashboard zrok (`https://api-v1.zrok.io/`), ternyata ADA share yang tercatat dengan target `http://127.0.0.1:80` — dan ketika URL share tersebut diakses, browser menampilkan **Bad Gateway**.
**Penyebab (Root Cause):** `start_zrok_share()` membaca output `zrok.exe share public ... --headless` lewat `proc.stdout.readline()` yang **blocking di thread utama**, dengan batas waktu cuma 15 detik dan SATU pola regex kaku (`"access your zrok share:\s+URL"`). Dua kelemahan ini bergabung menghasilkan persis gejala yang dilaporkan:
1. **Pembacaan stdout rentan tersandera buffering OS/pipe**: kalau output `zrok.exe` tidak langsung ter-*flush* per baris (umum terjadi saat stdout proses diarahkan ke pipe, bukan terminal interaktif), `readline()` bisa menunggu lama lalu tiba-tiba menerima banyak baris sekaligus — bisa saja PERSIS setelah batas waktu 15 detik keburu habis. Padahal di sisi zrok, share **sudah benar-benar terbentuk** di cloud (makanya tetap muncul di dashboard `api-v1.zrok.io`) — hanya saja VyloServe gagal membaca baris URL-nya tepat waktu, lalu memanggil `proc.kill()` dan melaporkan `url_not_found` ke user.
2. **Proses lokal yang sudah di-*kill* meninggalkan share "yatim"**: setelah `proc.kill()`, share di sisi cloud zrok tidak langsung hilang dari dashboard (tetap tercatat untuk sesaat), tapi backend lokalnya (proses `zrok.exe` di komputer user) sudah mati. Akibatnya kalau user mengakses URL share tersebut (ditemukan lewat dashboard), zrok edge tidak bisa meneruskan request ke backend yang sudah tidak ada → **Bad Gateway**. Ini BUKAN soal `ServerAlias`/vhost Apache yang salah (mekanisme `update_project({"tunnel_url": ...})` → `sync_apache_vhosts()` sudah benar dirancang) — kode itu bahkan **tidak pernah sempat jalan** karena fungsi sudah `return` error di baris deteksi URL, sebelum mencapai baris injeksi alias.
**Solusi (Fixed):**
- Pembacaan `stdout` dipindah ke **thread terpisah** yang terus-menerus mengiterasi `proc.stdout` dan menaruh tiap baris ke `queue.Queue()` — loop deteksi di thread utama sekarang `queue.get(timeout=...)`, tidak lagi `readline()` blocking langsung ke pipe proses. Ini menghilangkan risiko tersandera buffering OS, karena pembacaan aktual tidak lagi terikat pada window waktu deteksi.
- Batas waktu dinaikkan dari 15 detik → 30 detik (`ZROK_SHARE_DETECT_TIMEOUT_SECONDS`, konstanta bernama, bukan angka ajaib) — memberi ruang lebih untuk handshake OpenZiti yang kadang lambat.
- Ditambahkan **pola regex cadangan** (`https?://[a-z0-9.-]*zrok\.io\S*`) yang menangkap URL domain zrok apa pun, dipakai sebagai fallback kalau frasa persis "access your zrok share:" berubah di versi `zrok.exe` yang berbeda.
- **Setiap baris stdout sekarang di-log ke System Logs SELAMA fase deteksi juga** (dulu hanya SETELAH URL berhasil ditemukan) — kalau deteksi gagal lagi di masa depan, output asli `zrok.exe` tetap terlihat untuk diagnosis, tidak hilang begitu saja.
- Ditambahkan 3 test regresi baru: pola cadangan menangkap frasa berbeda, timeout benar-benar men-*kill* proses dan tidak meninggalkan entri di `active_shares`, dan setiap baris ter-log selama fase deteksi.
**Pelajaran untuk ke depannya:** Membaca `stdout` sebuah subprocess interaktif (terutama binary pihak ketiga yang perilaku buffering-nya tidak kita kontrol) **jangan pernah** dilakukan lewat `readline()` blocking langsung di thread yang juga menjalankan logika timeout berbasis wall-clock — kombinasi ini rawan race antara "kapan OS benar-benar mem-flush buffer pipe" vs "kapan kode kita menyerah menunggu". Pola yang aman: thread pembaca khusus yang terus mengisi `queue.Queue()`, dipisah dari logika timeout/keputusan di thread lain yang tinggal `queue.get(timeout=...)`. Selain itu, kalau proses eksternal (zrok, atau binary pihak ketiga manapun) punya kemungkinan mengubah format output-nya antar versi, selalu sediakan pola deteksi cadangan yang lebih longgar, jangan bergantung pada satu frasa persis.

> ⚠️ **Koreksi jujur (lihat #35):** Perbaikan di atas (thread terpisah + timeout 30 detik + regex cadangan) adalah hardening yang VALID dan tetap dipertahankan, tapi setelah user melaporkan **bug yang sama persis masih terjadi**, investigasi lanjutan dengan benar-benar MENJALANKAN `zrok.exe` v2.0.7 asli (bukan cuma membaca kode) mengungkap bahwa analisis "buffering/timeout" di atas **bukan akar masalah sebenarnya** — root cause sesungguhnya jauh lebih sederhana dan fundamental: regex-nya mencari frasa dan format URL yang **sama sekali tidak pernah muncul** di output zrok v2, terlepas dari berapa lama ditunggu. Lihat #35 untuk detail lengkap dan perbaikan yang benar-benar menyelesaikan masalah ini.

## 35. ✅ Akar Masalah Sesungguhnya dari Bug #34: `zrok.exe` v2 Mencetak Log sebagai JSON Terstruktur, Bukan Teks Biasa — Regex Lama Tidak Mungkin Pernah Match — SUDAH DIPERBAIKI
**Deskripsi:** User melaporkan bug "tidak dapat menemukan url publik dari zrok" (persis seperti #34) **masih terjadi** meski perbaikan timeout/buffering di #34 sudah diterapkan. Analisis #34 ternyata salah diagnosis — perbaikannya memang valid secara umum (praktik baik membaca stdout subprocess), tapi tidak menyentuh akar masalah sama sekali.
**Penyebab (Root Cause) — ditemukan dengan cara menjalankan LANGSUNG binary `zrok.exe` v2.0.7 yang sudah terunduh di `bin/zrok/zrok.exe` (bukan menebak dari dokumentasi/kode saja):** Output asli `zrok share public <target> --headless` ternyata **satu objek JSON per baris** (gaya Go `log/slog`), BUKAN teks biasa berwarna ANSI seperti diasumsikan SEMUA versi kode sebelumnya (baik versi asli maupun perbaikan #34). Contoh output asli yang diverifikasi langsung:
```json
{"time":"2026-10-03T22:44:05.1990113+07:00","level":"INFO","source":{...},"msg":"access your zrok share at the following endpoints:\n 1yiutxunuio0.shares.zrok.io"}
```
Dua detail yang membuat regex lama (`"access your zrok share:\s+(https?://...)"`, termasuk pola cadangan di #34 yang mensyaratkan `https?://`) **mustahil pernah match**, berapa lama pun ditunggu atau seberapa canggih mekanisme baca stdout-nya:
1. Frasanya **"...at the following endpoints:"**, bukan sekadar "...share:" seperti yang dicari regex.
2. Domainnya (`1yiutxunuio0.shares.zrok.io`) **tidak pernah punya skema `http://`/`https://` di depannya** — regex cadangan di #34 yang mewajibkan `https?://` juga ikut gagal karena alasan yang sama.

Jadi bug #34 **BUKAN soal timing/buffering sama sekali** — share selalu gagal terdeteksi 100% dari waktu, karena pola yang dicari memang tidak pernah ada di output zrok versi ini.
**Solusi (Fixed):**
- Ditambahkan method `_extract_zrok_public_url()` yang mem-parsing baris sebagai **JSON** dulu (ambil field `"msg"`), baru mencari frasa endpoint zrok di dalamnya dengan pola yang lebih fleksibel (`"access your zrok share[^:]*:\s*(domain\.zrok\.io)"`) — domain yang ditemukan otomatis diberi prefix `https://` karena share publik zrok selalu HTTPS. Tetap ada fallback ke pola URL lengkap (dengan skema) untuk kompatibilitas dengan versi zrok lain yang mungkin masih memakai teks biasa.
- **Diverifikasi dengan pengetesan ASLI, bukan cuma unit test bermock**: dijalankan skrip end-to-end yang benar-benar memanggil `zrok.exe` sungguhan, men-share server HTTP lokal, lalu meng-akses URL publik yang dihasilkan dari internet — berhasil mendapat response HTTP 200 dengan body yang benar (bukan Bad Gateway), membuktikan perbaikan ini benar-benar berfungsi end-to-end, bukan cuma lolos test yang mock-nya salah asumsi.
- Ditambahkan 5 test regresi baru untuk `_extract_zrok_public_url()`, termasuk satu yang memakai **baris JSON asli hasil tangkapan langsung dari `zrok.exe`** (bukan contoh karangan) sebagai input test — kalau format zrok berubah lagi di masa depan dan ternyata regex perlu disesuaikan lagi, test ini akan gagal duluan sebelum sempat jadi laporan bug dari user.
- **Dikonfirmasi oleh user setelah pengujian nyata di lingkungannya sendiri**: share project `laravel.test` lewat Tunnels berhasil dan berjalan dengan baik — bukan cuma lolos test/e2e internal, tapi sudah tervalidasi di kasus penggunaan asli yang pertama kali melaporkan bug ini.
**Pelajaran untuk ke depannya — yang terpenting dari seluruh insiden #34/#35 ini:** Saat men-debug integrasi dengan binary/CLI pihak ketiga yang perilakunya tidak sepenuhnya diketahui, **analisis kode semata tanpa benar-benar MENJALANKAN binary tersebut bisa menghasilkan diagnosis yang masuk akal secara teori tapi salah total**. Root cause #34 (buffering/timing) terdengar sangat meyakinkan dan merupakan kelas bug yang memang nyata di dunia nyata — tapi dalam kasus ini sama sekali bukan penyebabnya. Begitu binary asli (`bin/zrok/zrok.exe`) ternyata tersedia di lingkungan kerja, menjalankannya langsung (`zrok.exe share public http://127.0.0.1:PORT --headless`, tangkap stdout-nya) menyelesaikan investigasi dalam hitungan menit dan memberi kepastian 100% — jauh lebih cepat dan akurat daripada menebak dari nama fungsi/variabel atau asumsi format log yang "terlihat masuk akal". **Kalau ada binary/tool eksternal yang tersedia untuk diajak bicara langsung, selalu coba itu dulu sebelum menganalisis lebih lanjut dari kode semata** — terutama untuk bug yang sudah "diperbaiki" sekali tapi ternyata masih terjadi, itu sinyal kuat bahwa diagnosis sebelumnya salah arah, bukan sekadar perlu tuning parameter (timeout/retry) lebih lanjut.

## 36. ✅ Log dari Modul Tunnels Tidak Pernah Tampil di System Logs — Kategori `TunnelsManager` Tidak Pernah Terdaftar di Checkbox Filter — SUDAH DIPERBAIKI
**Deskripsi:** User melaporkan: tidak ada satupun log yang tampil di System Logs saat melakukan aksi apa pun di modul Tunnels (install/enable/share/stop zrok), padahal backend sudah dilengkapi `emit_log()` menyeluruh di setiap tahap (lihat #31/#34/#35).
**Penyebab (Root Cause):** `LOG_SOURCE_GROUPS` di `SettingsModals.tsx` — daftar kategori yang dipakai tab "Logs" untuk menampilkan checkbox filter per modul — **tidak pernah punya entri untuk `TunnelsManager`** sejak awal fitur System Logs dibuat (modul Tunnels ditambahkan ke codebase belakangan, setelah daftar kategori ini sempat disusun, dan tidak ada yang memperbarui daftarnya). Akibatnya:
1. Tidak ada checkbox "Tunnels" sama sekali di tab Logs — user tidak bisa menyalakan/mematikannya secara eksplisit.
2. **Lebih parah dari sekadar "tidak bisa diatur"**: begitu user pernah menyimpan filter kategori apa pun (array `system_log_sources` eksplisit, bukan `null`/default), `LogsPanel.tsx` memfilter log lewat `shownSources.includes(log.source)` — dan karena `"TunnelsManager"` **tidak mungkin pernah masuk** ke array tersimpan manapun (tidak pernah ada checkbox untuk menambahkannya), log dari modul Tunnels otomatis **permanen tersembunyi** begitu user menyentuh pengaturan filter sekali saja, terlepas dari niat user. Ini persis kelas bug yang sama dengan #32 (typo `SSLManager`/`SslManager`) — kategori yang string-nya tidak cocok dengan `source` asli yang dikirim backend (`_resolve_event_source()` selalu menghasilkan nama class persis, `"TunnelsManager"`) akan selalu gagal match.
**Solusi (Fixed):**
- Ditambahkan entri `{ icon: 'router', labelKey: 'settings.log_source_tunnels', systemKey: 'TunnelsManager' }` ke `LOG_SOURCE_GROUPS` — ikon `router` dipilih sama seperti ikon menu "Tunnels" di `Sidebar.tsx` untuk konsistensi visual.
- Key translation baru `settings.log_source_tunnels` ("Tunnels") ditambahkan ke kedua locale.
- File `data/settings.json` milik environment development yang sempat menyimpan filter tanpa `TunnelsManager` (dan masih menyisakan jejak typo lama `SSLManager` dari bug #32 yang belum sempat tersimpan ulang) diperbaiki manual supaya efeknya langsung terasa tanpa user perlu mencari-cari checkbox baru.
- Ditambahkan 2 test regresi baru di `SettingsModals.test.tsx`, **divalidasi dengan sengaja mengembalikan kode ke versi buggy dulu** (menghapus entri `TunnelsManager` dari `LOG_SOURCE_GROUPS`) — kedua test terbukti gagal di versi buggy, lalu lulus lagi setelah fix dikembalikan, sesuai `AGENTS.md` Golden Rule #21.
**Pelajaran untuk ke depannya:** Kalau ada daftar "kategori/sumber yang diketahui sistem" yang dikelola manual di satu tempat (`LOG_SOURCE_GROUPS` ini), dan sumber datanya ternyata di-*generate* otomatis di tempat lain (di sini: `_resolve_event_source()` yang otomatis mendeteksi nama class APAPUN yang memanggil `emit_log()`, termasuk class yang belum ada saat daftar kategori pertama kali ditulis) — daftar manual itu **akan selalu basi setiap kali ada modul/service baru ditambahkan**, kecuali ada pengingat eksplisit untuk memperbaruinya. Tambahkan catatan di dekat `LOG_SOURCE_GROUPS` (atau di checklist Definition of Done untuk service baru) bahwa SETIAP `core/services/*.py` baru yang punya wrapper `_log()`/memanggil `emit_log()` **wajib** ditambahkan juga sebagai entri baru di `LOG_SOURCE_GROUPS`, bukan diasumsikan otomatis muncul.

## 37. ✅ 6 Temuan SonarQube di `core/services/tunnels.py` — Termasuk Bug Nyata `NameError` Laten yang Diam-Diam Ditelan `except Exception` — SUDAH DIPERBAIKI
**Deskripsi:** Hasil pipeline scanning SonarQube pada modul backend (`vyloserve-be`) melaporkan 6 *open findings*, seluruhnya di `core/services/tunnels.py`: `python:S7504` (unnecessary `list()` di `uninstall_zrok`), `python:S1192` (literal `"localhost:"` terduplikasi 4x), 2x `python:S1481` (variabel lokal `is_custom` tidak terpakai, di `stop_zrok_share` dan `_resolve_share_target`), `python:S1172` (parameter `proc` tidak terpakai di `_wait_for_zrok_url`), dan `python:S3776` (Cognitive Complexity `start_zrok_share` = 20, melebihi batas 15).
**Penyebab (Root Cause):** Kode `stop_zrok_share()`, `_resolve_share_target()`, dan blok injeksi alias Apache di `start_zrok_share()` menduplikasi pengecekan `":" in X and X.lower().startswith("localhost:")` secara manual di 4 tempat berbeda alih-alih lewat satu helper — sisa dari iterasi cepat saat bug #31/#34/#35 diperbaiki. Saat duplikasi ini ditulis ulang di `stop_zrok_share()`, kondisinya salah ketik mereferensikan `target` (nama parameter di `_resolve_share_target`) padahal di method tersebut variabel yang benar adalah `project_id` — `target` **tidak pernah didefinisikan** di `stop_zrok_share()`. Karena seluruh isi method dibungkus `try/except Exception`, `NameError` ini **tidak pernah terlihat**: `stop_zrok_share()` tetap mengembalikan `{"status": "error", "message": "backend.error.unexpected"}` secara senyap setiap kali dipanggil dengan `project_id` berupa id project VyloServe biasa (bukan target custom `localhost:port`) — share tetap ter-*stop* dan terhapus dari `active_shares`, tapi **alias vhost Apache (`tunnel_url`) tidak pernah dihapus**. Tidak terdeteksi test yang ada sebelumnya karena satu-satunya test yang memanggil `stop_zrok_share()` dengan `project_id` non-localhost (`test_uninstall_zrok_stops_all_active_shares_first`) hanya memverifikasi `active_shares` sudah kosong, bukan isi `status` dari return value.
**Solusi (Fixed):**
- Ditambahkan helper statis `TunnelsManager._is_localhost_target(value)` + konstanta modul `ZROK_LOCALHOST_PREFIX = "localhost:"`, dipakai di keempat lokasi duplikat (`start_zrok_share`, `stop_zrok_share`, `_resolve_share_target` x2) — sekaligus menghilangkan duplikasi literal (S1192) dan memperbaiki bug `target` yang salah referensi di `stop_zrok_share` (sekarang benar memakai `project_id`).
- Variabel `is_custom` yang tidak terpakai di `stop_zrok_share` dan `_resolve_share_target` dihapus (S1481) — logikanya sudah tercakup lewat pemanggilan `_is_localhost_target()`.
- Parameter `proc` yang tidak terpakai di `_wait_for_zrok_url()` dihapus dari signature (S1172); satu-satunya pemanggil (`start_zrok_share`) diperbarui menyesuaikan.
- `start_zrok_share()` dipecah menjadi beberapa helper method (`_spawn_zrok_process`, `_start_stdout_reader`, `_start_stdout_consumer`, `_sync_apache_alias_for_share`) untuk menurunkan Cognitive Complexity dari 20 ke di bawah batas 15 (S3776), tanpa mengubah urutan/alur eksekusi aslinya.
- `list(self.active_shares)` di `uninstall_zrok()` **sengaja dipertahankan apa adanya** (ditandai `# NOSONAR`) karena body loop-nya memanggil `stop_zrok_share()` yang men-*delete* key dari `self.active_shares` saat iterasi berjalan — menghapus `list()` di sini (saran literal dari S7504) justru akan memicu `RuntimeError: dictionary changed size during iteration`. Ini contoh *false positive* yang harus dikenali, bukan diterapkan mentah-mentah, khususnya karena instruksi task ini eksplisit meminta untuk tidak mengubah logika yang sudah ada.
  **⚠️ Koreksi jujur:** penempatan awal `# NOSONAR` di baris KOMENTAR TERPISAH di atas kode (bukan di baris yang sama dengan `for share_id in list(self.active_shares):`) ternyata tidak dikenali SonarQube — scan berikutnya tetap melaporkan S7504 di baris yang sama persis. SonarQube **mewajibkan** marker `# NOSONAR` berada di baris kode yang sama dengan temuan, bukan di baris penjelasan sebelumnya. Sudah diperbaiki: komentar penjelasan tetap di atas, tapi `# NOSONAR (python:S7504): ...` kini menempel langsung di akhir baris `for share_id in list(self.active_shares):`.
- Ditambahkan test regresi baru `test_stop_zrok_share_removes_apache_alias_for_project_target` di `test_tunnels.py`, **divalidasi dengan sengaja mengembalikan baris kondisi ke versi buggy** (`target` bukan `project_id`) — test terbukti gagal persis dengan pesan `name 'target' is not defined`, lalu lulus lagi setelah fix dikembalikan, sesuai `AGENTS.md` Golden Rule #21.
**Pelajaran untuk ke depannya:** `except Exception` yang membungkus seluruh body method itu praktis namun punya risiko nyata: dia bisa menelan bug programming murni (`NameError`, `AttributeError` akibat salah ketik) dan menyamarkannya sebagai "unexpected runtime error" biasa, membuatnya nyaris mustahil terdeteksi lewat pemakaian normal/manual testing — hanya test yang memeriksa *return value* secara spesifik (bukan sekadar efek samping seperti isi dict `active_shares`) yang bisa menangkapnya. Saat memperbaiki temuan SonarQube soal duplikasi/literal berulang, selalu baca ulang tiap lokasi duplikat satu per satu daripada asumsi semuanya identik persis — salah satunya ternyata punya bug tersembunyi karena variabel yang direferensikan salah.

## 38. ⚠️ Insiden: `git checkout --` Menghapus 89 Key Terjemahan yang Belum Pernah Di-*commit* — SUDAH DIPULIHKAN
**Deskripsi:** Saat menambah test paritas i18n baru (`frontend/tests/i18n.test.ts`), sebuah eksperimen validasi memakai `json.dump(..., indent=2)` untuk memformat ulang `id/translation.json` secara tidak sengaja mengubah SELURUH indentasi file dari 4 spasi menjadi 2 spasi. Untuk "membatalkan" eksperimen itu, perintah `git checkout -- frontend/src/locales/id/translation.json` dijalankan — tapi karena file ini statusnya `M` (modified, **belum pernah di-commit**) sejak beberapa sesi sebelumnya, perintah tersebut mengembalikan file ke versi commit terakhir (`733f783`), **menghapus 89 key terjemahan Bahasa Indonesia** yang sudah ada di working tree (seluruh UI & backend untuk fitur Tunnels/Zrok, beberapa pesan progres unduhan Runtimes, dan beberapa key lain) — bukan cuma membatalkan eksperimen `json.dump` yang baru saja dijalankan.
**Penyebab (Root Cause):** Asumsi keliru bahwa `git checkout -- <file>` adalah operasi "undo" yang aman untuk membatalkan satu kesalahan kecil. Pada file yang statusnya `M` (bukan file baru/belum tracked), perintah ini **selalu** mengembalikan ke snapshot commit terakhir, menghapus **SEMUA** working-tree change pada file itu tanpa pandang bulu — termasuk pekerjaan sah dari sesi-sesi sebelumnya yang belum sempat di-commit. Tidak ada mekanisme git (stash, reflog) yang bisa memulihkan perubahan working-tree yang belum pernah di-commit; reflog hanya mencatat commit, bukan edit file yang belum di-stage/commit.
**Solusi (Fixed):**
- Kerugian dipulihkan secara manual: 89 key dibangun ulang dengan menerjemahkan nilai Inggris dari `en/translation.json` (yang tidak terdampak) ke Bahasa Indonesia, mengikuti gaya/istilah yang sudah mapan di proyek ini (terutama untuk domain Zrok/Tunnels, yang sudah banyak dibahas di sesi-sesi sebelumnya).
- Setiap key disisipkan lewat Edit bertarget (bukan `json.dump` ulang) untuk menjaga indentasi 4-spasi asli file dan meminimalkan diff — hasil akhirnya tervalidasi 1:1 lewat script Python yang membandingkan seluruh dot-path key set `en` vs `id` (0 key hilang, 0 key yatim, total 1040 = 1040 di kedua file).
- Test paritas i18n baru (lihat entri enhancement terkait) langsung dijalankan ulang untuk mengonfirmasi tidak ada lagi key yang hilang setelah pemulihan.
- Ditambahkan **Aturan Strict #8** baru di `AGENTS.md` yang melarang `git checkout --`/`git restore`/`git reset --hard` pada file berstatus `M` hanya untuk membatalkan eksperimen kecil, dan mewajibkan backup manual atau edit bertarget sebagai gantinya.
**Pelajaran untuk ke depannya:** Sebelum menjalankan operasi apa pun yang bisa membuang isi file (`git checkout --`, `git restore`, menulis ulang seluruh file via `json.dump`/`write()` penuh), **selalu** tanya: "apakah file ini punya perubahan working-tree yang belum pernah di-commit, dan seberapa besar?" (`git diff --stat <file>` dulu). Untuk eksperimen validasi yang berisiko merusak file asli (mis. "coba rusak dulu untuk membuktikan test menangkapnya"), **jangan** operasikan file aslinya secara langsung dengan operasi yang me-*rewrite* isi penuh — lakukan modifikasi bertarget (text replace pada bagian kecil yang relevan saja) seperti yang sudah dipraktikkan berulang kali di sesi ini untuk validasi regression test lain (lihat entri #36, #37) — pendekatan itu terbukti aman karena hanya menyentuh baris yang relevan, bukan menimpa ulang seluruh struktur file.

## 39. ✅ `detect_framework()` Salah Mendeteksi Project Custom Berbasis Zend (dan Project Raw Apapun) sebagai Laravel — SUDAH DIPERBAIKI
**Deskripsi:** User melaporkan bahwa saat menambahkan project existing lewat menu Apache, modul kadang mendeteksi project raw PHP atau project dengan framework custom berbasis Zend yang dimodifikasi (contoh nyata: `D:\Projects\TLKM\PHP\utonline`) sebagai framework **Laravel**. Akibatnya salah: `frontend/src/menu/apache/NewProject.tsx` (`detectFrameworkForPath()`) secara otomatis menambahkan suffix `/public` ke document root setiap kali `detect_framework()` mengembalikan `"laravel"` atau `"codeigniter"` — untuk project yang sebenarnya bukan Laravel, ini membuat Apache mengarah ke folder `public/` yang salah struktur (atau tidak ada artinya sama sekali untuk project tersebut).
**Penyebab (Root Cause):** `ProjectManager.detect_framework()` (`core/services/project.py`) hanya memeriksa **nama file secara heuristik**, bukan isi project yang sebenarnya:
```python
if "artisan" in files and "composer.json" in files: return "laravel"
if "spark" in files and "public" in files: return "codeigniter"
```
`"artisan"` hanyalah NAMA file/folder — bukan properti eksklusif Laravel. Project custom (termasuk yang berbasis Zend yang dimodifikasi) bisa saja punya skrip CLI custom yang kebetulan dinamai `artisan`, dan hampir semua project PHP modern (termasuk yang bukan Laravel) punya `composer.json` untuk manajemen dependency. Begitu juga `"public"` adalah nama folder yang sangat umum dipakai banyak framework (Laravel, CodeIgniter, Symfony, Zend Expressive, Slim, dan banyak struktur custom) — bukan sinyal unik CodeIgniter. Heuristik nama-file ini tidak pernah memverifikasi apakah project BENAR-BENAR bergantung pada package `laravel/framework`/`codeigniter4/framework`.
**Solusi (Fixed):**
- Ditambahkan helper `_composer_requires(directory, package)` yang membaca `composer.json` project (lewat `read_json()` yang sudah aman terhadap file hilang/rusak) dan memeriksa apakah `package` (mis. `"laravel/framework"`, `"codeigniter4/framework"`) benar-benar terdaftar di section `require`/`require-dev` — ini adalah identitas yang stabil dan tidak ambigu di ekosistem Composer, berbeda dari sekadar menebak dari nama file.
- `detect_framework()` sekarang mensyaratkan KEDUA kondisi: nama-file heuristik LAMA (untuk kecepatan — hindari baca file kalau jelas bukan kandidat) DAN verifikasi dependency Composer yang sebenarnya, sebelum menyimpulkan `"laravel"` atau `"codeigniter"`. Project yang tidak benar-benar bergantung pada package tersebut sekarang jatuh ke `"raw"` seperti seharusnya.
- Ditambahkan test regresi baru (`test_detect_framework_custom_zend_project_with_artisan_script_is_not_laravel`, `test_detect_framework_raw_project_with_coincidental_artisan_file_is_not_laravel`) yang merepresentasikan persis skenario yang dilaporkan user, **divalidasi dengan sengaja mengembalikan kode ke versi heuristik lama** — kedua test terbukti gagal (`'laravel' == 'raw'`) di versi buggy, lalu lulus lagi setelah fix dikembalikan, sesuai `AGENTS.md` Golden Rule #21. Test `test_detect_framework_laravel`/`_codeigniter` yang sudah ada juga diperbarui untuk ikut mem-mock isi `composer.json` yang valid, supaya tetap merepresentasikan kasus true-positive.
**Pelajaran untuk ke depannya:** Mendeteksi "jenis" sebuah project (framework, tipe konfigurasi, dsb) HANYA dari nama file/folder yang ada adalah heuristik rapuh begitu nama itu bukan sesuatu yang eksklusif dimiliki satu teknologi — terutama nama generik (`public`) atau nama yang bisa ditiru/dipakai ulang oleh project custom (`artisan`). Kalau ekosistem project tersebut (di sini: Composer/PHP) punya sumber kebenaran yang lebih otoritatif (`composer.json` → `require`), verifikasi ke situ dulu sebelum menyimpulkan, alih-alih berhenti di nama file yang kebetulan cocok.

## 40. ✅ Analisa Usability: Menu "Runtimes" Salah Kategori di Sidebar, Grup "Tools" Mencampur Dua Sifat Berbeda — SUDAH DIRESTRUKTURISASI
**Deskripsi:** Audit usability atas struktur menu `Sidebar.tsx` (3 grup: `MAIN_MENU`/`SERVICES`/`TOOLS`) menemukan dua masalah kategorisasi nyata, bukan cuma soal urutan: (1) **Runtimes** duduk di grup `SERVICES` bersama Apache/PHP/Database padahal tidak pernah punya toggle switch yang berfungsi; (2) grup `TOOLS` mencampur item yang terikat ke project/environment aktif (Git, Tunnels) dengan konverter data berdiri sendiri yang tidak terkait project sama sekali (QR Generator, Base64 Encoder, URL Encode/Decode).
**Penyebab (Root Cause):** (1) Saat Runtimes ditambahkan ke `SERVICES`, ditemukan belakangan bahwa tidak ada endpoint `start_service`/`stop_service('runtimes')` di backend (`core/api.py`) — alih-alih memindahkan Runtimes ke kategori yang memang cocok (aksi environment tanpa status running, seperti Git/Tunnels), gejalanya ditambal dengan menambahkan flag `hasToggle: false` di `ServiceConfig`. Ini menyembunyikan symptom (toggle yang tidak pernah berfungsi) tanpa memperbaiki akar masalah (kategori yang salah sejak awal). (2) Grup `TOOLS` tumbuh organik dari dropdown collapsible lama (lihat `docs/known_bugs.md` #33) yang awalnya cuma wadah generik "semua yang bukan Dashboard/Service" — begitu dropdown diratakan jadi flat list, tidak ada yang meninjau ulang apakah isinya masih satu kategori yang koheren. `docs/features.md` sendiri sebenarnya sudah lama memisahkan ini secara konseptual (§6 "Git & SSL Manager", §10 "Tunnels" vs §11 "Developer Tools" yang eksplisit hanya berisi Base64/URL/QR) — sidebar hanya belum pernah mengikuti pemisahan yang sama.
**Solusi (Fixed):**
- Ditetapkan kriteria kategorisasi eksplisit (didokumentasikan di `docs/frontend_ui.md` §4.4): **Services** = status running/stopped + toggle nyata; **Tools** = aksi project/environment tanpa status running persisten; **Utilities** = konverter data berdiri sendiri, nol keterkaitan project/backend.
- Runtimes dipindah dari `SERVICES` ke `TOOLS` — `hasToggle: false` tidak lagi diperlukan di mana pun karena setiap item di `SERVICES` sekarang memang benar-benar punya toggle yang berfungsi.
- `TOOLS` dipecah jadi dua grup: **Tools** (Tunnels, Runtimes, Git) dan **Utilities** (QR Generator, Base64 Encoder, URL Encode/Decode) — masing-masing dengan label section sendiri di UI (key i18n baru `sidebar.utilities`, ditambahkan ke kedua locale).
- Urutan di dalam grup `Tools` disusun ulang berdasarkan observasi pemilik produk (bukan data telemetri nyata — aplikasi ini tidak punya analytics): Tunnels naik urutan (lebih sering dipakai dari perkiraan awal), Git turun (di VyloServe cuma "handler" status, tidak bisa menjalankan perintah git dari aplikasi, sehingga relatif jarang disentuh).
- Komponen render tombol Tools lama diekstrak jadi `PlainNavItem` yang dipakai ulang untuk `TOOLS` **dan** `UTILITIES`, mencegah duplikasi JSX (proyek ini ketat soal SonarQube new-code duplication).
- `App.tsx` ikut dirapikan: urutan blok kondisional `activeMenu` disinkronkan ulang supaya persis mengikuti urutan final Sidebar (sebelumnya sempat drift tanpa ada yang sadar — tidak berdampak fungsional karena cuma show/hide CSS, tapi tetap diperbaiki untuk maintainability).
- Test lama yang mengecek Tools (`'always shows the Tools section items...'`) ternyata lemah — hanya mengecek teks ada DI MANA SAJA di dokumen, bukan pengelompokan DOM yang sebenarnya, sehingga tidak akan pernah menangkap kasus Runtimes salah kategori. Ditambahkan test baru berbasis urutan posisi teks (`container.textContent.indexOf(...)`) yang benar-benar memverifikasi Runtimes berada di antara label Tools dan Utilities (bukan di Services), **divalidasi dengan sengaja mengembalikan struktur lama** — test terbukti gagal (`expected 100 to be greater than 108`) di versi lama, lalu lulus lagi setelah fix dikembalikan, sesuai `AGENTS.md` Golden Rule #21.
**Pelajaran untuk ke depannya:** Kalau sebuah item butuh flag pengecualian (`hasToggle: false`, dsb) supaya tidak menampilkan fitur yang memang tidak pernah berfungsi untuknya, itu sinyal kuat bahwa item tersebut salah kategori sejak awal — perbaiki kategorinya, jangan cuma menambal gejalanya dengan flag. Test yang hanya mengecek `getByText(...)` ada "di suatu tempat" di dokumen tanpa memverifikasi parent/pengelompokannya bisa memberi rasa aman palsu (false confidence) — tidak akan pernah menangkap regresi kategorisasi/pengelompokan, hanya regresi "konten hilang total".

## 41. ✅ 4 Temuan Follow-up Audit Konsistensi UI (Dropdown Terpotong Modal, Warna Tombol "Installed", Mismatch Ukuran Form) — SUDAH DIPERBAIKI
**Deskripsi:** Setelah audit konsistensi UI Fase 1-3 (lihat `docs/ui_consistency_guide.md`), user melaporkan 4 temuan dari pemakaian nyata: (1) panel dropdown `<Select>` terpotong saat dibuka di dalam modal dan isinya panjang; (2) dropdown pemilihan versi PHP saat instalasi PHP baru tidak punya kotak pencarian; (3) warna tombol status "Installed" berbeda antara modul Tunnels, Runtimes, dan Git; (4) tinggi & ukuran font label/input di modal pengaturan Database berbeda antara field dropdown dan field lainnya.
**Penyebab (Root Cause):**
1. `components/Select.tsx`'s panel dropdown dirender `position: absolute` sebagai anak langsung dari trigger-nya. `components/Modal.tsx` membungkus `children` dalam `<div className="... max-h-[70vh] overflow-y-auto">` DAN kotak modal terluar punya `overflow-hidden` — keduanya ancestor clipping yang independen, masing-masing cukup untuk memotong panel yang posisinya absolute di dalam DOM tree tersebut.
2. `menu/php/NewInstance.tsx` secara eksplisit memasang `searchable={false}` pada `<Select>` pemilih versi PHP saat instalasi — properti ini seharusnya memang untuk kasus opsi sedikit, bukan untuk daftar versi online yang bisa panjang.
3. `InstallHeaderButton` di Tunnels (`tools/tunnels/Main.tsx`) secara eksplisit punya cabang warna `bg-emerald-500` saat `installed`. `RuntimesHeaderActions` di `runtimes/Main.tsx` TIDAK punya cabang serupa — ia cuma mengandalkan pseudo-class native `disabled:bg-slate-400` (lagipula sambil memakai hover hardcoded `hover:bg-blue-600`, bug kelas yang sama dengan yang sudah diperbaiki di tempat lain saat Fase 1), sehingga tombol "Installed" di Runtimes jatuh abu-abu, bukan emerald. Git tidak punya tombol status "Installed" sama sekali (tombol "Install Git" disembunyikan total begitu `gitData.installed` true). Sebagai bonus temuan: badge status "Installed" milik `ZrokEngineCard` di Tunnels SENDIRI ternyata ikut salah tema (abu-abu, bukan emerald) karena `Card.tsx`'s `getStatusTheme()` tidak pernah mengenali kata kunci "install" di daftar pencocokan tema sukses/hijau.
4. `menu/database/Settings.tsx`'s 13 input native memakai padding `p-2` (tinggi efektif ~38px) sedangkan trigger `<Select>` punya tinggi tetap `h-[42px]` — berbeda ~4px. Label-labelnya juga eksplisit `size="xs"` (`FieldLabel`) sedangkan label internal `<Select label="character_set_server">` memakai default `size="sm"` — beda ukuran font label yang terlihat jelas berdampingan.
**Solusi (Fixed):**
1. `Select.tsx` direfaktor memakai `createPortal` (React) untuk merender panel ke `document.body`, posisi dihitung manual dari `triggerRef.current.getBoundingClientRect()` (disimpan di state, dihitung ulang di `useLayoutEffect` saat `isOpen` berubah agar tidak ada flicker). Resize window memicu reposisi; scroll pada ancestor manapun (capture-phase listener di `window`) menutup panel alih-alih mencoba reposisi berkelanjutan — proyek ini tidak punya dependency positioning library (Popper/Floating UI), jadi close-on-scroll dipilih sebagai pendekatan pragmatis yang konsisten dengan skala proyek. Deteksi klik-di-luar (`handleClickOutside`) diperbarui untuk mengecualikan baik `containerRef` maupun `panelRef` (sebelumnya cukup satu ref karena panel adalah anak DOM dari container; dengan portal keduanya jadi subtree terpisah). Event keyboard tetap berfungsi karena portal React tetap mem-bubble event lewat REACT tree (bukan DOM tree) — `handleKeyDown` dipasang baik di container maupun wrapper panel yang di-portal-kan, karena keduanya kini sibling di React tree, bukan parent-child.
2. `searchable={false}` dihapus dari `<Select>` pemilih versi PHP di `php/NewInstance.tsx` (default `true` berlaku).
3. `RuntimesHeaderActions` diberi cabang warna sama persis dengan `InstallHeaderButton` Tunnels (`bg-emerald-500 hover:bg-emerald-600 disabled:opacity-100 disabled:cursor-default border-transparent` saat installed, `bg-primary hover:bg-primary/90 border border-transparent` saat belum) — sekaligus menghilangkan hardcoded `hover:bg-blue-600`. `Card.tsx`'s `getStatusTheme()` ditambah kata kunci `'install'` ke cabang tema sukses/hijau, sehingga badge "Installed" di `ZrokEngineCard` (dan badge serupa di modul manapun di masa depan) otomatis konsisten emerald. Git TIDAK diubah — modul ini memang tidak pernah menampilkan tombol status "Installed" yang persisten (bukan bug warna, melainkan pola UX berbeda: tombol install hilang total begitu terpasang); kalau user menginginkan Git juga menampilkan indikator serupa, itu perubahan perilaku terpisah di luar lingkup "samakan warna" yang diminta.
4. Di `database/Settings.tsx` SAJA (sesuai permintaan eksplisit, tidak menyentuh `<Select>`-nya): seluruh 13 `<input>` native diubah dari `p-2` ke `p-2.5` (≈42px, menyamai tinggi trigger `Select`), dan seluruh `<FieldLabel size="xs">` diubah ke `size="sm"` (menyamai default label internal `Select`). **Catatan:** `php/Settings.tsx` punya pola identik (`p-2` + label `size="xs"`) dan belum ikut diubah karena permintaan user eksplisit berlingkup modul Database saja — dicatat di sini sebagai kandidat follow-up kalau konsistensi ingin diperluas.
- Ditambahkan test regresi: 3 test baru untuk perilaku portal `Select` (render ke `document.body` bukan di ancestor yang clipping, tutup saat scroll, klik di dalam panel tidak dianggap "klik di luar") — **divalidasi dengan sengaja mengembalikan render ke versi non-portal**, test target terbukti gagal, lalu lulus lagi setelah fix dikembalikan; 1 test baru untuk kotak pencarian versi PHP; 1 baris baru di test parametrized `Card.test.tsx` untuk status "Installed" → `bg-emerald-100`.

**⚠️ Koreksi (ditemukan dari smoke test manual setelah fix di atas dipasang):** Listener `scroll` capture-phase di `window` (poin 1 solusi) ternyata TERLALU AGRESIF — `addEventListener(..., true)` di capture phase menjangkau event `scroll` dari DESCENDANT manapun, termasuk listbox opsi `role="listbox"` **di dalam panel itu sendiri** (`max-h-[180px] overflow-y-auto`), meski event `scroll` tidak bubble. Akibatnya: menggulir daftar opsi yang panjang di dalam dropdown (bukan menggulir ancestor di luar panel) ikut menutup panelnya sendiri — persis kebalikan dari yang diinginkan. Diperbaiki dengan mengecualikan scroll yang `event.target`-nya berada di dalam `panelRef` (`panelRef.current?.contains(event.target)`), dengan guard tambahan `event.target instanceof Node` karena `event.target` bisa berupa `window`/`document` (bukan `Node`) saat yang di-scroll adalah halaman penuh, dan `Node.prototype.contains()` throw `TypeError` kalau argumennya bukan `Node`. Test regresi baru `'does NOT close the panel when scrolling the options listbox itself'` ditambahkan, **divalidasi dengan sengaja mengembalikan `handleScroll` ke versi tanpa pengecualian panel** — test terbukti gagal (listbox hilang padahal seharusnya tetap ada) persis seperti laporan user, lalu lulus lagi setelah fix dikembalikan.
**Pelajaran untuk ke depannya:** Dropdown/popover custom yang dirender `position: absolute` **akan selalu berisiko terpotong** begitu dipakai di dalam container manapun yang punya `overflow-hidden`/`overflow-y-auto`/`overflow-scroll` di ancestor manapun (modal, panel scrollable, dsb) — kalau komponen tsb dipakai luas lintas aplikasi (seperti `Select` di sini), portal ke `document.body` dengan posisi dihitung manual adalah pola yang lebih tahan lama daripada menambal CSS di satu tempat pakai. Saat menambahkan cabang warna kondisional baru untuk sebuah state (mis. "installed"), selalu grep literal status text yang sama (di sini "Installed") ke semua tempat yang memakai pencocokan keyword generik (`Card.tsx`'s `getStatusTheme`) — kalau tidak, komponen bersama yang seharusnya otomatis konsisten malah diam-diam tetap berbeda di satu tempat. Soal listener capture-phase di `window` untuk "tutup saat scroll di luar": **capture phase menjangkau SEMUA descendant tanpa peduli bubbling**, jadi kalau komponennya sendiri punya area scrollable internal (seperti listbox opsi di sini), WAJIB filter berdasarkan `event.target` untuk membedakan "scroll di dalam komponen sendiri" vs "scroll di ancestor luar" — smoke test manual (bukan cuma unit test) penting justru untuk menangkap kelas bug interaksi seperti ini, yang mudah lolos dari test otomatis kalau skenario spesifiknya (scroll konten internal yang panjang) tidak eksplisit ditulis sejak awal.

**Temuan lanjutan (follow-up kedua dari smoke test manual):** Highlight baris opsi yang SEDANG TERPILIH di dalam panel `Select` (`SelectOptionRow`) memakai `bg-blue-50 dark:bg-blue-900/30 ... dark:text-blue-400` — hardcoded, bukan token theme-aware, persis kelas bug `bg-blue-*`/`dark:text-blue-400` yang sudah diperbaiki di banyak tempat selama Fase 1. Diperbaiki ke `bg-primary/10 dark:bg-primary/20 text-primary` (tanpa `dark:` terpisah untuk warna teks karena `text-primary` sendiri SUDAH theme-aware penuh — `--theme-primary` di-switch lewat atribut `[data-theme]`, bukan lewat strategi dark-mode Tailwind), menyamai konvensi "item aktif" yang sudah dipakai di tab sidebar `SettingsModals.tsx` (`bg-primary/10 text-primary dark:bg-primary/20`). Test regresi baru ditambahkan, **divalidasi dengan sengaja mengembalikan ke kelas hardcoded lama** — test terbukti gagal, lalu lulus lagi setelah fix dikembalikan.
**⚠️ Catatan skala:** Grep lanjutan menemukan pola `bg-blue-*`/`text-blue-*` hardcoded serupa tersebar di **puluhan lokasi lain** di luar `Select.tsx` (badge info di `Card.tsx`'s tema biru, kotak peringatan `database/ChangePassword.tsx`/`php/NewInstance.tsx`, badge versi di `dashboard/Main.tsx`, dsb) — beberapa di antaranya memang theme-aware di teks (`text-primary`) tapi background/border-nya tetap biru statis. Ini DILUAR lingkup laporan user (spesifik dropdown) sehingga TIDAK ikut diubah di sini — dicatat sebagai kandidat audit lanjutan kalau konsistensi tema ingin diperluas ke seluruh aplikasi secara menyeluruh, bukan cuma komponen `Select`.

## 42. ✅ Fase 4: Audit Menyeluruh Warna Hardcoded Non-Dropdown (Badge, Kotak Info/Warning, dll) — SUDAH DIPERBAIKI
**Deskripsi:** Follow-up dari catatan skala di #41 — user meminta audit mendalam terhadap pola `bg-blue-*`/badge/kotak info yang tersebar di luar dropdown. Tiga agen eksplorasi paralel + verifikasi manual langsung ke `index.css` menemukan skala jauh lebih besar dari dugaan awal: **81 kemunculan** `bg-blue-*`/`text-blue-*`/`border-blue-*`/`focus:ring-blue-*` hardcoded di 21 file (10 pola struktural), **14 kotak info/alert/warning/danger terduplikasi** tanpa komponen bersama (9 identik + 2 near-identik butuh slot children, 3 sengaja tetap terpisah), dan — temuan paling dalam — **shade warna yang "terlihat" theme-aware ternyata cuma sebagian**: hanya `emerald-400/500/600`, `amber-500/600`, `primary`, dan `slate-50..950` (lengkap) yang benar-benar punya CSS variable `--theme-*` di `index.css`. Shade lain di family yang sama (`emerald-50/100/700/800/900`, `amber-50/100/200/300/700/800/900`) adalah stok Tailwind biasa yang TIDAK ikut tema sama sekali, meski "secara keluarga" terlihat sudah di-cover.
**Penyebab (Root Cause):** (1) Tone "info" di banyak kotak notice & badge ditulis langsung pakai `bg-blue-*` alih-alih token `primary`, pola yang sama persis dengan bug hover Fase 1 tapi belum pernah di-audit menyeluruh di luar tombol. (2) Saat `--theme-emerald-400/500/600` dan `--theme-amber-500/600` ditambahkan di Fase 1, developer (termasuk sesi-sesi sebelumnya di proyek ini) menganggap "emerald"/"amber" SEBAGAI FAMILY sudah theme-aware, lalu bebas memakai shade mana saja dari family itu (`emerald-100`, `amber-800`, dst.) untuk kebutuhan tint/badge — padahal hanya 2-3 shade spesifik per family yang benar-benar di-override. Akibatnya badge status "Installed"/"Running" di `Card.tsx` dan `OsCompatibilityCard.tsx` cuma SEBAGIAN theme-aware (teks dark-mode ikut tema, background/border tetap stok) — di tema Solarized (`--theme-emerald-500` = `#268bd2`, BIRU) ini menghasilkan clash visual nyata: teks badge bergeser biru sementara background-nya tetap hijau stok Tailwind.
**Solusi (Fixed):**
1. **Komponen baru `<InfoBox>`** (`components/InfoBox.tsx`) — konsolidasi 11 kotak info/warning/danger terduplikasi (`tone: 'info'|'warning'|'danger'`, mode flat-text vs title+description, slot `children` untuk elemen interaktif tambahan). Body teks mode title+description diwariskan warnanya lewat CSS inheritance (bukan div pembungkus terpisah) supaya elemen interaktif anak (input/button) yang sudah punya class warna sendiri tidak ikut terpaksa jadi warna body. Tone `danger` sengaja tetap 2-shade merah (red tidak punya kendala tema); tone `info`/`warning` disederhanakan jadi 1 accent class + slate netral untuk deskripsi (karena cuma 1 shade per family yang theme-aware). 3 pola yang sengaja TIDAK dimigrasikan (chip deteksi inline, suggestion row dashboard, label checkbox-danger) didokumentasikan di `docs/ui_consistency_guide.md`.
2. **Badge/status theme yang cuma sebagian theme-aware** dikonversi ke pola **opacity-of-covered-shade** (`bg-emerald-500/10 dark:bg-emerald-500/20` alih-alih `bg-emerald-100 dark:bg-emerald-900/30`, dst.) — BUKAN menambah CSS variable baru per shade (akan jadi puluhan deklarasi × 10 tema untuk manfaat marjinal). Diterapkan di: `Card.tsx`'s `getStatusTheme()` (branch emerald DAN branch blue→primary), `OsCompatibilityCard.tsx`'s badge "Compatible", `ToastContext.tsx` (toast info/success/warning), update-checker `SettingsModals.tsx` (3 lokasi), `App.tsx`'s changelog box, `url-encode-decode/Main.tsx`'s param badge, `dashboard/Main.tsx`'s suggestion-engine array (3 varian: amber/blue/emerald), `apache/NewProject.tsx`'s workspace-warning input+button dan detection-chip (kedua cabang blue DAN emerald), `database/NewInstance.tsx`'s warning input border, `runtimes/Main.tsx` dan `SettingsModals.tsx`'s badge dot `amber-400`→`amber-500`.
3. **81 kemunculan blue** dikonversi ke token `primary` (progress %, chip terpilih dashboard, badge, link, focus ring, file-input accent, icon-chip git, dsb) — pola seragam: `dark:text-blue-400` setelah `text-primary` dihapus (primary tidak perlu varian dark terpisah), `bg-blue-XX ... dark:bg-blue-900/XX` → `bg-primary/10 dark:bg-primary/20`.
4. **Minor**: `LogsPanel.tsx`'s `text-purple-400` (log source tag, tanpa makna semantik) → `text-slate-400` netral. Gradient SVG `dashboard/Main.tsx` — leg amber/emerald → `var(--theme-amber-500, #f59e0b)`/`var(--theme-emerald-500, #10b981)`; leg merah tetap hex statis (sengaja).
5. **Ditemukan via grep verifikasi susulan SAAT implementasi** (bukan dari 3 agen eksplorasi awal) — bukti kenapa langkah "grep ulang setelah fix" di rencana implementasi wajib dilakukan, bukan formalitas: `php/Settings.tsx`'s extension-chip background (`bg-blue-50/50`), dan ~8 instance emerald/amber tambahan di `SettingsModals.tsx`/`App.tsx`/`apache/NewProject.tsx`/`database/NewInstance.tsx`/`runtimes/Main.tsx` yang luput dari audit awal karena pola grep riset pertama tidak mencakup shade-shade spesifik tsb.
- Ditambahkan test regresi: `InfoBox.test.tsx` (9 test baru, termasuk cek literal tidak ada `bg-blue-*`), 2 test baru di `Card.test.tsx` untuk badge "Native OS" dan "Running" — keduanya **divalidasi dengan sengaja mengembalikan ke class lama**, terbukti gagal, lalu lulus lagi setelah fix dikembalikan. Test lama yang assert literal class (`tests/menu/dashboard/Main.test.tsx` — 13 assertion `toHaveClass('bg-blue-50')`, `tests/components/FieldLabel.test.tsx` — tone "primary") diperbarui ke class baru.
**Pelajaran untuk ke depannya:** "Family warna X sudah theme-aware" BUKAN berarti SEMUA shade di family itu theme-aware — cek `index.css` langsung untuk tahu shade MANA PERSIS yang punya `--theme-*`, jangan asumsi dari nama family. Kalau butuh shade lain (tint lebih lembut/gelap) untuk badge/kotak info, JANGAN pakai shade lain dari family yang sama — pakai opacity modifier di atas shade yang sudah covered (pola yang sama dengan aturan hover Fase 1, sekarang didokumentasikan eksplisit mencakup background/border tinting juga di `docs/ui_consistency_guide.md` §1). Audit berbasis grep awal (meski dilakukan 3 agen paralel) tetap bisa melewatkan instance — WAJIB grep ulang dengan pola yang lebih luas (termasuk shade-shade spesifik yang baru dikonfirmasi non-covered) setelah fix utama selesai, sebelum menganggap pekerjaan tuntas; 3 dari ~15 lokasi fix di temuan ini baru ketemu di langkah verifikasi susulan, bukan di audit awal.

## 43. ✅ Modul Git Tidak Pernah Menampilkan Tombol Status "Installed" Persisten (Beda Pola dari Tunnels/Runtimes) — SUDAH DISERAGAMKAN
**Deskripsi:** Follow-up dari catatan di #41 poin 3 — tombol "Install Git" di header `tools/git/Main.tsx` disembunyikan TOTAL begitu `gitData.installed` menjadi `true` (`actions={!gitData.installed && <Button ...>}`), berbeda dari Tunnels (`InstallHeaderButton`) dan Runtimes (`RuntimesHeaderActions`) yang SELALU menampilkan tombolnya, cuma berganti warna+ikon+label ("Install" primer → "Installed" emerald, disabled) begitu terpasang. User mengonfirmasi ingin pola ini diseragamkan.
**Solusi (Fixed):** Ditambahkan komponen lokal `GitInstallButton` di `tools/git/Main.tsx`, meniru persis kelas warna `InstallHeaderButton` (`bg-emerald-500 hover:bg-emerald-600 disabled:opacity-100 disabled:cursor-default border-transparent` saat installed, `bg-primary hover:bg-primary/90 border border-transparent` saat belum). Tombol SELALU dirender; `disabled` sekarang kombinasi `installed || isLoading || isBlockedByExternal` (kondisi "ada git eksternal terdeteksi" yang sebelumnya cuma berlaku saat belum terpasang, sekarang jadi bagian dari disabled check yang sama tanpa mengubah perilakunya). `<Button>` (komponen bersama) tidak lagi dipakai di file ini untuk tombol ini — konsisten dengan `ServiceToggleButton`/`InstallHeaderButton`/`RuntimesHeaderActions`, warna yang merupakan FUNGSI dari state runtime (bukan intent statis per lokasi) sengaja ditulis sebagai komponen presentational lokal, bukan varian `<Button>`. Import `Button` yang jadi tak terpakai dihapus.
**Bonus temuan saat verifikasi (tidak terkait fitur ini, ⚠️ status: BERKURANG SIGNIFIKAN tapi BELUM 100% tuntas):** test `'closes the uninstall modal via its own close control without uninstalling'` di `Main.test.tsx` ternyata **flaky pra-eksisting** — dikonfirmasi via `git stash` (menyimpan HANYA perubahan `GitInstallButton` sementara, bukan seluruh working tree) bahwa baseline TANPA perubahan fitur di atas pun sudah flake ~80-100% saat menjalankan seluruh file `Main.test.tsx` (21 test) berulang kali, jadi bukan regresi dari `GitInstallButton`. Root cause: `Modal.tsx` menunda unmount ~300ms untuk animasi keluar, sementara `waitFor` di test ini memakai timeout default 1000ms yang tidak cukup saat banyak test/file berjalan bersamaan (kontensi CPU antar worker vitest). Timeout `waitFor` diperpanjang bertahap (1000ms → 2000ms → **5000ms**) — pada level file tunggal (21 test, dijalankan berulang) ini menghasilkan 100% lulus, TAPI saat dijalankan sebagai bagian dari SELURUH suite (52 file) masih sesekali flake (~1 dari 3 run penuh dalam sampel verifikasi) karena kontensi CPU level-suite jauh lebih berat daripada level-file. **Tidak dikejar lebih jauh** (mis. refactor ke `vi.useFakeTimers()` untuk menghilangkan ketergantungan real-time sepenuhnya) karena di luar lingkup permintaan "perubahan ringan" — perbaikan saat ini adalah peningkatan nyata (jauh lebih jarang flake) bukan solusi tuntas 100%.
**Pelajaran untuk ke depannya:** Kalau 2+ implementasi "tombol yang warnanya berubah mengikuti state" sudah ada (Tunnels, Runtimes) dan modul ketiga butuh pola sama, pertimbangkan ekstraksi ke komponen bersama alih-alih menulis komponen lokal ketiga yang nyaris identik — untuk kasus ini sengaja TETAP lokal karena user eksplisit minta "perubahan ringan", tapi dicatat di sini sebagai kandidat ekstraksi (`<InstallStatusButton>` atau serupa) kalau pola ini perlu dipakai modul keempat di masa depan. Soal flaky test: `waitFor` yang bergantung pada `setTimeout` animasi/transisi di komponen akan SELALU punya risiko residual flaky sebanding dengan beban sistem saat test dijalankan — melonggarkan timeout mengurangi frekuensi flake secara signifikan tapi TIDAK menghilangkannya 100% selama assertion masih bergantung pada real-time timer; solusi tuntas butuh `vi.useFakeTimers()` (kontrol waktu deterministik) yang merupakan refactor terpisah, bukan sekadar ubah angka timeout — jangan laporkan "sudah 100% lulus" hanya berdasarkan sampel run level-file kecil, verifikasi juga di level full-suite sebelum mengklaim tuntas.

## 44. ✅ `php/Settings.tsx`: Toggle Ekstensi Duplikat Markup `ToggleSwitch`, dan Mismatch Ukuran Form dengan Konvensi Aplikasi — SUDAH DIPERBAIKI
**Deskripsi:** Follow-up dari dua catatan terpisah di #41 — (1) toggle ekstensi di `php/Settings.tsx` (`relative inline-flex items-center cursor-pointer pointer-events-none` + `<input type="checkbox" className="sr-only peer">` + div track manual) secara visual identik dengan markup internal `components/ToggleSwitch.tsx`, ditulis ulang manual alih-alih memakai komponen bersama; (2) 4 input native di file yang sama masih `p-2` (tinggi efektif ~38px) dan label masih `<FieldLabel size="xs">`, tidak sejajar dengan konvensi `p-2.5`/`h-[42px]` yang dipakai form "Settings" lain (sama persis pola yang sudah diperbaiki di `database/Settings.tsx`, lihat #41 poin 4).
**Penyebab (Root Cause):** (1) `ToggleSwitch.tsx` saat diekstrak di Fase 1 dirancang SELALU interaktif (klik langsung men-trigger `onChange`) dengan SATU ukuran (`w-9 h-5`) — toggle ekstensi di `php/Settings.tsx` butuh dua hal berbeda: murni DEKORATIF (klik sebenarnya ditangani `<button>` pembungkus seluruh baris chip, bukan oleh toggle-nya sendiri) dan ukuran LEBIH KECIL (`w-7 h-4`, supaya pas di grid chip padat 2-3 kolom) — dua gap kapabilitas yang membuatnya "tidak bisa langsung dipakai" saat Fase 1, sehingga ditulis ulang manual alih-alih diperbaiki/diperluas. (2) `php/Settings.tsx` ditulis terpisah dari `database/Settings.tsx` tanpa ada satu pun yang menyadari keduanya adalah pola "form config modal" yang sama persis dan seharusnya konsisten.
**Solusi (Fixed):**
1. `ToggleSwitch.tsx` diperluas dengan 2 prop baru, DEFAULT-nya menjaga 100% perilaku/tampilan existing (nol perubahan visual untuk 6+ konsumen lama): `size?: 'sm' | 'md'` (default `'md'` = `w-9 h-5` seperti sebelumnya; `'sm'` = `w-7 h-4`, persis ukuran toggle ekstensi php lama) dan `interactive?: boolean` (default `true`; `false` menambahkan `pointer-events-none` pada `<label>` pembungkus, untuk kasus klik sebenarnya ditangani elemen pembungkus di luar).
2. `php/Settings.tsx`'s toggle ekstensi (12 baris markup manual) diganti satu baris `<ToggleSwitch checked={ext.active} onChange={() => {}} label={ext.name} size="sm" interactive={false} />`. Tampilan nyaris identik (shade track unchecked bergeser dari `bg-slate-200` stok ke `bg-slate-300` milik `ToggleSwitch`, thumb kehilangan border tipis yang sebelumnya ada) — trade-off konsolidasi yang disengaja, konsisten dengan prinsip yang sama dipakai sepanjang audit ini (Button/FieldLabel/InfoBox).
3. 4 input native (`php_fastcgi_port`, `php_memory_limit`, `php_max_execution_time`, `php_upload_max_filesize`) diubah `p-2`→`p-2.5`, dan ke-4 `<FieldLabel size="xs">`-nya diubah ke `size="sm"` — pola identik persis dengan fix `database/Settings.tsx` di #41.
- Ditambahkan 4 test baru di `ToggleSwitch.test.tsx` (default size, size="sm", interactive=false menambah `pointer-events-none`, interactive=true default TIDAK menambahkannya) dan 1 assertion baru di `tests/menu/php/Main.test.tsx` (`getByRole('checkbox', {name: 'curl'})` tetap `toBeChecked()` setelah migrasi) — seluruhnya lulus tanpa perlu break/restore karena ini konsolidasi/refactor murni, bukan perbaikan bug perilaku.
**Pelajaran untuk ke depannya:** Saat komponen bersama "tidak bisa langsung dipakai" oleh suatu konsumen karena beda satu-dua detail kecil (ukuran, interaktivitas), opsi pertama adalah memperluas komponennya dengan prop baru yang DEFAULT-nya menjaga perilaku lama (nol risiko ke konsumen existing) — bukan diam-diam menulis ulang markup-nya secara lokal "untuk sementara", yang ujungnya ditemukan lagi sebagai duplikasi bertahun-tahun kemudian saat audit berikutnya.

## 45. ✅ Fitur Histori Toast (Bell Icon) + Notifikasi Native Windows — DITERAPKAN, 2 Bug Nyata Ditemukan Saat Implementasi
**Deskripsi:** Fitur baru: `NotificationBell.tsx` di footer Sidebar menampilkan riwayat toast (`ToastContext.tsx` diperluas dengan `history`/`unreadCount`/`clearHistory`/`markHistoryRead`, session-only, cap 100 entri), terintegrasi dengan notifikasi native Windows (`win11toast`) yang HANYA tampil saat window backgrounded (tidak fokus/minimized/hidden ke tray, lewat hook baru `useWindowPresence.ts`). Lihat `docs/ui_consistency_guide.md` (`<NotificationBell>`), `docs/frontend_ui.md` §5.5 dan §14.4 (backend), `docs/backend_services.md` §14.4 untuk detail desain lengkap. Entri ini fokus ke **dua bug nyata** yang ditemukan (bukan cuma diasumsikan) lewat regresi test selama implementasi, bukan di tahap desain.

**Bug #1 — `showToast` kehilangan stabilitas referensial, memicu re-fetch tak terduga di 120+ call site:**
Implementasi awal menaruh `isBackgrounded`/`desktopNotificationsEnabled` di dependency array `useCallback` milik `showToast`, supaya closure-nya selalu baca nilai terbaru. Ini SECARA TAK SENGAJA membuat identity `showToast` berubah setiap window fokus/blur berganti — dan banyak komponen existing (mis. `apache/Settings.tsx`) menaruh `showToast` di dependency array `useEffect`-nya SENDIRI (pola "fetch sekali saat mount + toast error"), sehingga setiap kali `showToast` berganti identity, efek-efek itu **ikut re-run**, memicu refetch di tengah interaksi user. Terdeteksi lewat `tests/menu/apache/Settings.test.tsx` — 8 dari 14 test gagal ("Unable to find option Apache 2.4.58") SETELAH test lain dalam file yang sama berinteraksi dengan dropdown `<Select>`-nya (klik trigger → fokus bergeser → `isBackgrounded` sempat flip → `showToast` berganti identity → `fetchInstalledVersions()` re-run di tengah klik berikutnya → dropdown reset/tertutup). Diisolasi lewat `git stash` (hanya `ToastContext.tsx`) yang membuktikan baseline tanpa perubahan ini 100% lulus.
**Fix:** `showToast` (dan `clearHistory`/`markHistoryRead`) dibungkus `useCallback` dengan dependency array **tetap `[]`** seperti semula — state yang berubah-ubah (`isBackgrounded`, `desktopNotificationsEnabled`) dibaca lewat `useRef` yang di-sync tiap render (`isBackgroundedRef.current = isBackgrounded`), bukan ditambahkan ke dependency array. Kontrak ini sekarang didokumentasikan eksplisit di `docs/frontend_ui.md` §5.5 supaya tidak terulang saat fitur berikutnya menambah state ke `ToastProvider`.

**Bug #2 — `window.addEventListener('blur', ...)` false-positive saat elemen PERTAMA di halaman menerima fokus (bukan OS-level blur sungguhan):**
`useWindowPresence.ts`'s `handleBlur` awalnya langsung `setHasFocus(false)` setiap event `blur` di-terima di level `window`. Ternyata `userEvent.click()` (dan juga interaksi nyata di browser/Chromium/WebView2) bisa memicu event `blur` di level **window** murni karena perpindahan fokus ANTAR ELEMEN DI DALAM HALAMAN YANG SAMA — ini bagian dari prosedur *focus target adjustment* di spec UI Events (W3C), yang diterapkan browser (dan jsdom, terverifikasi lewat `node_modules/jsdom/.../focusing.js`) saat sebelumnya belum ada elemen yang betul-betul fokus (`document.activeElement` masih default). Akibatnya `isBackgrounded` sempat `true` padahal window sebenarnya tetap fokus penuh — persis skenario yang memicu Bug #1 di atas. Ditemukan lewat debugging bertahap (`console.log` di dalam `handleBlur`, termasuk `new Error().stack`) yang menunjukkan trace persis `userEvent.click()` → `HTMLElement.focus()` → `fireFocusEventWithTargetAdjustment` → `window` 'blur'.
**Fix:** `handleBlur` tidak lagi percaya mentah-mentah ke event `blur` itu sendiri — cross-check ke `document.hasFocus()` sebagai sumber kebenaran (`setHasFocus(document.hasFocus())`). Kalau window SEBENARNYA masih fokus (target-adjustment edge case), nilai ini tetap `true`; kalau benar-benar blur OS-level (alt-tab, dsb.), `document.hasFocus()` juga akan `false` di titik itu, jadi perilaku untuk blur sungguhan tidak berubah. Test regresi baru `'ignores a spurious window blur when document.hasFocus() still reports true'` di `tests/hooks/useWindowPresence.test.ts`, **divalidasi dengan sengaja mengembalikan `handleBlur` ke versi lama** — test terbukti gagal, lalu lulus lagi setelah fix dikembalikan.
**Implikasi untuk kode test:** Mock `document.hasFocus` di semua test terkait (`useWindowPresence.test.ts`, `ToastContext.test.tsx`) harus **stateful** (`vi.spyOn(document, 'hasFocus').mockImplementation(() => focused)` dengan variabel `focused` yang di-toggle helper `simulateBlur()`/`simulateFocus()`), bukan `mockReturnValue(true)` statis — kalau statis, cross-check di atas membuat `simulateBlur()` berbasis event mentah jadi tidak pernah benar-benar mengubah apa pun. Test integrasi "backgrounded" lain (showToast → native notification) sengaja memakai jalur `vylo_window_state` (`minimized`) alih-alih `blur` sama sekali, untuk menghindari nuansa jsdom ini secara total.

**Bug minor #3 — Duplikasi `get_app_settings()` fetch (ditemukan sebelum sempat jadi regresi test, langsung diperbaiki di desain):** Rancangan awal `ToastProvider` memanggil `api.get_app_settings()` sendiri untuk tahu nilai `enable_desktop_notifications` saat mount — ini fetch DUPLIKAT (App.tsx sudah memanggilnya sekali saat boot untuk theme/language) yang juga "mencuri" satu slot `mockResolvedValueOnce()` di banyak test lain yang mem-mock `get_app_settings` dengan urutan response spesifik untuk komponennya sendiri (terdeteksi lewat `App.test.tsx`'s `toHaveBeenCalledTimes(1)` gagal). **Fix:** `ToastProvider` TIDAK memanggil `get_app_settings()` sendiri — `App.tsx` mem-broadcast nilai `enable_desktop_notifications` lewat event `vylo_desktop_notifications_changed` (event yang sama dipakai `SettingsModals.tsx` untuk live-update) setelah fetch awalnya sendiri sukses. Satu event, dua emitter (initial load + live toggle), satu listener.

**Pelajaran untuk ke depannya:** (1) Referensial stability sebuah fungsi yang di-expose lewat Context dan dipakai luas (120+ call site) adalah KONTRAK IMPLISIT yang mudah dilanggar tanpa sadar begitu fungsi itu perlu membaca state baru — selalu pertimbangkan `useRef` dulu sebelum menambah dependency ke `useCallback`/`useMemo` yang hasilnya di-expose lewat Context Provider yang dipakai luas. (2) `window.addEventListener('blur'/'focus')` TIDAK bisa diasumsikan 1:1 dengan "window OS-level kehilangan/mendapat fokus" — selalu cross-check ke `document.hasFocus()` sebagai sumber kebenaran, terutama untuk fitur yang baru pertama kali membaca state fokus di codebase ini. (3) Sebelum menambah fetch API baru di sebuah Provider/Context yang dipakai luas, cek dulu apakah data yang sama sudah di-fetch di tempat lain (mis. bootstrap `App.tsx`) — broadcast lewat event lebih murah dan tidak mengganggu test yang sudah mem-mock urutan response API tsb.

## 46. ✅ Follow-up Smoke Test #45: Ikon Hilang di Notifikasi Native + Bug Crash Pra-Eksisting `prog_cb()`/`download_cb() takes 2 positional arguments but 3 were given` di SEMUA Modul Download — SUDAH DIPERBAIKI
**Deskripsi:** User melakukan smoke test manual atas fitur #45 dan melaporkan dua temuan: (1) notifikasi native Windows tampil tanpa ikon aplikasi (biasanya muncul di samping title); (2) crash `prog_cb()`/`download_cb() takes 2 positional arguments but 3 were given` di SEMUA modul yang punya fitur download (Apache, PHP, Database, Git, Runtimes Node/Python/Java/Go).

**Bug #1 — Ikon notifikasi:** `main.py` sudah meresolve `icon_path` (`.ico`, untuk window/tray), tapi **tidak pernah diteruskan ke `Api`** — `show_native_notification()` memanggil `win11toast.toast(...)` tanpa parameter `icon` sama sekali.
**Fix:** Ditambahkan `Api.set_notification_icon(icon_path)` (pola sama persis `set_window()`), dipanggil dari `main()` tepat setelah `api.set_window(window)`. **Dipakai path PNG terpisah** (`icons-nobg.png`, aset yang sama persis sudah ada di folder aset, cuma format berbeda) — BUKAN `.ico` yang dipakai window/tray — karena WinRT toast XML `<image>` butuh format yang reliable didekode WIC image pipeline-nya; `.ico` adalah container format yang tidak konsisten didukung untuk use-case ini. `show_native_notification()` meneruskan `icon=self._notification_icon_path` ke `win11toast.toast(...)` (default `None` kalau belum di-set, win11toast menanganinya dengan baik — tidak crash, cuma tanpa ikon).

**Bug #2 — Crash download, PRA-EKSISTING (bukan regresi dari fitur #45), sudah ada di `HEAD` sebelum sesi ini dimulai:** `core/utils/file_utils.py`'s `download_advanced()`/`extract_archive()` (dipakai SEMUA modul download) memanggil `progress_cb` dengan **3 argumen posisional** `(percent, message_key, args_dict)` di beberapa titik (`_extract_zip` saat melaporkan index/total file; `_download_multi_part`/`_download_single_stream` saat melaporkan persentase sub-step) — perubahan ini masuk di commit `5b2f7f8` ("Add Tunnels (Zrok) module, theming system, and backend hardening fixes"), commit TERAKHIR di `HEAD` sebelum sesi kerja ini dimulai. Tapi **5 closure lokal** `prog_cb`/`download_cb`/`download_prog_cb` di masing-masing service — `core/services/apache.py`, `database.py`, `php.py`, `git_manager.py`, `runtimes_manager.py`'s `_get_cbs()` (dipakai bersama oleh install Node/Python/Java/Go, jadi satu closure ini menyebabkan crash di 4 modul sekaligus) — masih didefinisikan dengan **2 parameter saja** (`def prog_cb(pct, msg):`), warisan dari commit `62c861` (jauh lebih lama) sebelum `file_utils.py` diubah untuk mengirim `args_dict` tambahan. Tidak ada satu pun test yang menangkap ini sebelumnya karena tidak ada test yang memanggil callback-nya dengan 3 argumen — hanya test `download_advanced`/`extract_archive` ITU SENDIRI (di `test_file_utils.py`) yang di-mock total di level service, sehingga argumen asli yang dikirim `progress_cb` tidak pernah benar-benar dieksekusi lewat closure 2-parameter yang nyata.
**Fix:** Kelima closure diubah jadi 3 parameter (`def prog_cb(pct, msg, args=None):`), args diteruskan ke `self.api.emit_progress(pct, msg, args)` / `self._progress(pct, msg, args)` / `self._emit_progress(pct, msg, args)`. `php.py` dan `git_manager.py`'s method `_progress()` sendiri JUGA cuma 2 parameter (closure-nya memanggil `self._progress(pct, msg)`, bukan langsung `self.api.emit_progress`) — keduanya ikut diperluas jadi 3 parameter juga. `database.py`/`apache.py`'s closure memanggil `self.api.emit_progress` langsung (tidak lewat method `_progress` perantara), jadi cukup closure-nya saja yang diperbaiki. `project.py`, `tunnels.py`, dan `runtimes_manager.py`'s `_emit_progress()` (method, BUKAN closure `download_cb`-nya) **sudah benar sejak awal** (sudah 3 parameter) — hanya closure `download_cb` di `runtimes_manager.py` yang perlu diperbaiki, method `_emit_progress`-nya sendiri tidak perlu disentuh.
- Ditambahkan 5 test regresi baru (satu per file: `test_apache.py`, `test_database.py`, `test_php.py`, `test_git_manager.py`, `test_runtimes_manager.py`), masing-masing memanggil closure-nya langsung dengan 3 argumen posisional (meniru persis pola panggilan nyata `file_utils.py`) dan memverifikasi tidak `TypeError` DAN `args` diteruskan dengan benar ke `emit_progress`. **Divalidasi dengan sengaja mengembalikan `runtimes_manager.py`'s `download_cb` ke versi 2-parameter** — test representatif (`test_get_cbs_download_cb_forwards_three_positional_args`) terbukti gagal dengan pesan error **PERSIS SAMA** dengan laporan user (`takes 2 positional arguments but 3 were given`), lalu lulus lagi setelah fix dikembalikan. 3 test lama yang mem-assert pemanggilan `emit_progress`/`_emit_progress` dengan 2 argumen eksplisit (`test_install_git_download_progress_is_clamped_not_scaled`, `test_php_install_version_configuring_step_is_not_terminal_progress`, `test_get_cbs`) diperbarui untuk menyertakan argumen ketiga (`None` atau menggunakan unpacking `*_` yang toleran) — bukan perbaikan bug, cuma penyesuaian asersi mengikuti signature baru yang benar.
**Pelajaran untuk ke depannya:** (1) Saat mengubah signature sebuah fungsi yang dipanggil lewat callback/parameter tidak langsung (`progress_cb=some_closure`), grep SEMUA closure yang BISA diteruskan sebagai argumen itu di seluruh codebase — pengubahan `file_utils.py`'s call site di commit `5b2f7f8` tidak disertai audit ke 5 file consumer-nya, dan tidak terdeteksi karena test unit untuk masing-masing service me-mock `download_advanced`/`extract_archive` secara total (sehingga closure asli tidak pernah benar-benar terpanggil oleh kode yang di-mock itu) — test regresi yang BENAR untuk pola callback harus memanggil closure-nya SECARA LANGSUNG dengan argumen yang sama persis seperti pemanggil aslinya, bukan cuma memverifikasi `mock_download.assert_called_once()`. (2) Smoke test manual oleh user setelah fitur baru shipped tetap krusial — bug #2 di sini SUDAH ADA sebelum sesi kerja fitur toast-history dimulai (bukan regresi dari pekerjaan fitur itu), tapi baru ketahuan lewat smoke test manual karena coverage test otomatis punya gap persis di titik ini.

## 47. ✅ Enhancement: Penempatan `<NotificationBell>` Direvisi — Bersampingan dengan Settings (Expanded), Di Atas System-Load (Collapsed)
**Deskripsi:** Follow-up langsung dari fitur #45 — desain awal menaruh `<NotificationBell>` di baris TERPISAH, selalu di atas baris system-load/Settings, di KEDUA mode (expanded maupun collapsed). User meminta penempatan yang berbeda per mode: **mode expanded** bell bersampingan dengan tombol Settings (satu baris, bukan dua), **mode collapsed** bell tetap di atas ikon system-load (vertikal, sesuai desain awal).
**Solusi (Fixed):** `SidebarFooter` (`Sidebar.tsx`) direstrukturisasi dari dua `<div>` baris terpisah (satu SELALU berisi bell, satu lagi berisi system-load+Settings) menjadi SATU wrapper dengan percabangan `isDesktopCollapsed`:
- **Collapsed**: `<div className="flex flex-col items-center gap-2">` — `<NotificationBell />` lalu blok ikon+persen system-load di bawahnya (urutan DOM persis menentukan urutan visual vertikal).
- **Expanded**: system-load di kiri (`flex items-center gap-2`), lalu grup baru `<div className="ml-auto flex items-center gap-1">` berisi `<NotificationBell />` DAN tombol Settings bersebelahan (`ml-auto` mendorong grup ini ke ujung kanan, menggantikan `justify-between` pada wrapper induk yang sebelumnya dipakai untuk memisahkan system-load vs Settings menjadi dua ujung).
- `settingsRef` (dipakai `handleClickOutside` popover Settings di `Sidebar()`) sekarang membungkus SELURUH `SidebarFooter` (sebelumnya cuma baris settings/system-load) — efek sampingnya klik di `NotificationBell` tidak lagi otomatis dihitung "klik di luar" popover Settings, tapi ini tidak masalah karena `NotificationBell` independen mengelola outside-click untuk panelnya sendiri (lihat `docs/ui_consistency_guide.md`).
- Test lama (`'places the notification bell beside the Settings button'`, sebelumnya `'shows the notification bell ... above the system-load/Settings row'`) ditulis ulang untuk memverifikasi STRUKTUR DOM yang benar (bukan cuma presence) — expanded: `settingsButton.parentElement.contains(bellButton)` (satu grup yang sama); collapsed: `bellButton.compareDocumentPosition(systemLoadIcon) & DOCUMENT_POSITION_FOLLOWING` (bell mendahului system-load di DOM, bukan sebaliknya) — pola yang sama dengan pelajaran di #40 soal `getByText(...)` presence-only memberi false confidence untuk regresi pengelompokan/urutan. **Divalidasi dengan sengaja mengembalikan ke layout lama** (bell baris terpisah di atas, urutan DOM collapsed dibalik) — kedua test baru terbukti gagal, lalu lulus lagi setelah fix dikembalikan.
**Pelajaran untuk ke depannya:** Permintaan placement UI yang berbeda per breakpoint/mode (di sini: expanded vs collapsed) sering butuh STRUKTUR DOM yang benar-benar berbeda per mode (bukan cuma CSS `flex-direction`/`order` di atas struktur yang sama) terutama saat satu mode butuh elemen digabung ke grup yang sudah ada (bell+Settings) sementara mode lain butuh urutan vertikal independen — pertimbangkan percabangan render eksplisit (`isDesktopCollapsed ? (...) : (...)`) alih-alih mencoba memaksakan satu struktur DOM yang di-style ulang lewat class kondisional saja.

## 48. ✅ Bug: Kegagalan Evaluasi Cognitive Complexity & String Literals (SonarQube) — SUDAH DIPERBAIKI
**Deskripsi:** Log pipeline SonarQube melaporkan masalah `S3776` (Cognitive Complexity > 15), `S1192` (String literals duplicate), dan `S5869` (Flow control restructuring) pada service tunnels dan utils.
**Solusi (Fixed):**
- Mengubah struktur kode `core/services/tunnels.py` dengan mengekstrak method-method baru (seperti `_handle_zrok_install`, `_handle_cloudflare_install`) untuk mengurangi Cognitive Complexity.
- Memindahkan string literal yang berulang ("status", "message", "args") menjadi variable konstan `STATUS`, `MESSAGE`, `ARGS` di level modul.
- Menyederhanakan flow di `core/api.py` dan memperbaiki penamaan variable sesuai kaidah naming Python.
**Pelajaran untuk ke depannya:** Selalu perhatikan *Cognitive Complexity* dan standar *clean code* saat membuat logika *branching* yang panjang. Gunakan method ekstraksi dan konstanta untuk nilai-nilai yang dipakai berulang.

## 49. ✅ Bug: Modal Install/Uninstall Tunnels Salah Target Engine & Zrok Fallback Gagal — SUDAH DIPERBAIKI
**Deskripsi:** Saat Tunnels memiliki dua opsi engine (Zrok dan Cloudflare), menekan tombol install/uninstall di satu modul justru membuka state terkait engine yang salah, atau crash karena engine "zrok" mengalami kegagalan versi fallback.
**Solusi (Fixed):**
- Diekstrak satu komponen generik `InstallTunnel.tsx` (bukan dua sub-komponen `InstallTunnel`+`TunnelsBody` seperti catatan awal — `Main.tsx` tetap satu file, hanya logika form instalasi yang diekstrak) yang TIDAK tahu apa-apa soal engine mana yang dipakai — ia menerima `fetchVersionsApi`/`installApi` sebagai **props berupa fungsi yang SUDAH terikat ke engine tertentu** dari pemanggilnya. `Main.tsx` me-render dua instance `<InstallTunnel>` terpisah (satu untuk Cloudflare dengan `installApi={(v) => api.install_cloudflare(v)}`, satu untuk Zrok dengan `installApi={(v) => api.install_zrok(v)}`) — isolasi dicapai lewat *dependency injection* fungsi yang sudah di-bind, bukan lewat argumen string `engine` yang diteruskan ke dalam komponen.
- Memperbaiki test coverage dan memastikan `core/api.py` serta `core/services/tunnels.py` memproses engine yang tepat.
**Pelajaran untuk ke depannya:** Gunakan *Single Source of Truth* untuk argumen `engine` yang spesifik pada sebuah modal interaktif, terutama saat satu komponen dapat menangani banyak varian modul — meneruskan CALLBACK yang sudah terikat ke parameter yang benar (bukan meneruskan parameter mentahnya ke komponen generik) juga valid dan bahkan lebih aman dari salah ketik/salah oper string di titik pemanggilan.

## 50. ✅ Bug: Tombol Manage di Modul Tunnels Kehilangan Key `common.manage` — SUDAH DIPERBAIKI
**Deskripsi:** Saat *smoke test*, tombol "Manage" pada modul Tunnels tidak menampilkan terjemahan, melainkan menampilkan *fallback key* `common.manage` karena key tersebut belum ditambahkan ke file terjemahan.
**Solusi (Fixed):**
- Menambahkan key `manage: "Manage"` di `frontend/src/locales/en/translation.json` di bawah nested object `common`.
- Menambahkan key `manage: "Kelola"` di `frontend/src/locales/id/translation.json` di bawah nested object `common`.
**Pelajaran untuk ke depannya:** Sesuai *Golden Rules i18n*, setiap kali menambah teks statis di UI, periksa dan tambahkan selalu ke *kedua* file locale `.json` sebelum menganggap fitur UI tersebut selesai.

## 51. ✅ Database Baru Terinstal Tidak Muncul di List Modul Database
**Deskripsi:** Setelah proses instalasi database (MySQL/MariaDB atau PostgreSQL) selesai sukses di backend, instance yang baru terpasang tidak muncul di daftar modul Database — UI menutup modal instalasi tapi list tetap kosong/tidak ter-update, seolah instalasi gagal padahal sebenarnya berhasil.
**Penyebab (Root Cause):** Dua bug terpisah yang saling memperparah:
1. `DatabaseManager.get_installed()`'s `enrich_status()` memanggil `check_port_in_use(db['port'])` untuk SETIAP entri di `data/database.json` lewat `ThreadPoolExecutor.map()`. Kalau SATU entri saja punya field `port` yang hilang/`None` (mis. entri lama dari skema versi sebelumnya, atau sisa duplikat dari bug #2 di bawah), `check_port_in_use(None)` melempar `TypeError` (`int(None)` di `core/utils/system_utils.py`) yang TIDAK tertangkap oleh `except OSError` internal fungsi itu — exception ini merambat sampai ke `try/except` di level `get_installed()`, membuat **SELURUH** panggilan API mengembalikan `{"status": "error", ...}`, bukan cuma entri yang rusak. Frontend (`fetchDatabases()` di `Main.tsx`) sebelumnya HANYA menangani `status === 'success'` secara eksplisit — pada `status === 'error'` tidak melakukan apa pun (bahkan tanpa toast), sehingga list database yang SEBENARNYA valid (termasuk yang baru selesai diinstal) ikut tidak tampil sama sekali.
2. `DatabaseManager._register_database()` tidak pernah memeriksa apakah `db_id` yang sama sudah ada di `data/database.json` sebelum `data.append(...)` — kalau sebuah instalasi sempat gagal/terputus di tengah jalan lalu di-retry dengan `db_id` yang sama, hasilnya DUA entri dengan id identik, salah satunya bisa jadi entri "stale" yang tidak lengkap (termasuk `port` kosong) — persis skenario yang memicu bug #1 di atas.
3. Secara terpisah, `handleInstallDatabase()` di `Main.tsx` sebelumnya TIDAK menangani cabang `status === 'success'` dari hasil `await install_database(...)` sama sekali — refresh list (`fetchDatabases()`) hanya dipicu dari listener event `vylo_progress` terpisah saat `percent` mencapai 100, dengan delay `setTimeout` 3 detik. Ini membuat refresh list bergantung pada SISI LAIN (event progress) yang tidak selalu sinkron sempurna dengan response `await` yang sebenarnya — kalau event progress akhir tidak persis mengirim 100% (race kondisi/urutan event), list tidak pernah ter-refresh meski instalasi backend-nya sendiri sukses.
**Solusi (Fixed):**
1. `enrich_status()` sekarang fallback ke port default per engine (`3306` untuk MySQL/MariaDB, `5432` untuk PostgreSQL) kalau `db.get('port')` bernilai `None` — satu entri rusak tidak lagi menjatuhkan seluruh daftar. `fetchDatabases()` di frontend juga sekarang menampilkan toast pada `status === 'error'` (sebelumnya silent).
2. `_register_database()` sekarang menyaring entri lama dengan `id` yang sama (`data = [db for db in data if db.get('id') != db_id]`) SEBELUM `append`, mencegah duplikat tertinggal di `database.json`.
3. `handleInstallDatabase()` sekarang memanggil `fetchDatabases()` dan menutup modal LANGSUNG dari cabang sukses hasil `await install_database(...)` — tidak lagi bergantung pada event `vylo_progress` untuk refresh list (event progress itu sekarang murni untuk animasi persentase, lewat `setProgress(0)` saja saat selesai).
- Ditambahkan 2 test regresi backend (`test_db_get_installed_falls_back_to_default_port_when_missing`, `test_register_database_replaces_existing_entry_with_same_id`) dan 1 test regresi frontend diperkuat (`'installs a new instance...'` di `Main.test.tsx`, sekarang memakai `mockResolvedValueOnce`/`mockResolvedValue` dua tahap untuk benar-benar memverifikasi database baru MUNCUL di list — bukan cuma memverifikasi widget progress tertutup seperti versi sebelumnya). **Divalidasi dengan sengaja mengembalikan ketiga fix ke versi lama satu per satu** — ketiganya terbukti gagal (dua backend dengan pesan error yang cocok persis skenario bug, satu frontend dengan `getInstalled` cuma terpanggil 1x alih-alih 2x), lalu lulus lagi setelah fix dikembalikan.
**Catatan proses:** Perbaikan ini awalnya dikerjakan sesi Gemini CLI yang terhenti di tengah jalan (token habis) sebelum sempat menulis test regresi atau membersihkan file scratch (`patch_*.py`, `core/api.py.tmp`, dll — belasan file di root repo). Investigasi lanjutan menemukan sesi itu sebenarnya sedang membangun fitur jauh lebih besar ("Update Engine" — kemampuan upgrade versi Apache/PHP/Database/Runtimes/Git/Tunnels tanpa uninstall) yang TIDAK diminta dalam task ini; fitur itu sudah separuh jalan (backend `update_database`/`update_php` lengkap dengan rollback, translation key, 2 test backend) tapi belum ada UI pemicunya sama sekali saat temuan ini pertama kali ditulis. `core/api.py.tmp` yang ditemukan ternyata berisi hasil patch GAGAL/korup (`def get_installed_phpXXX` — sintaks tidak valid) dan dihapus.

**Update susulan (permintaan terpisah dari user, bukan bagian dari bug fix di atas):** UI untuk `update_database` sudah dilengkapi, dan sudah direvisi sekali — percobaan pertama memakai `<InfoBox>` (notice "Update Available" + progress bar terpisah inline di body kartu), tapi user minta disamakan dengan pola modul PHP yang sudah lebih dulu punya UI update serupa (peninggalan sesi Gemini yang sama, belum sempat ditemukan saat catatan di atas pertama ditulis). Hasil akhir: `database/Main.tsx` kini mengecek update tersedia otomatis per engine unik (`checkForUpdates()`, dibandingkan via `compareVersions()` semantik bukan `!==` string mentah), menampilkan badge kecil "Update" di judul kartu instance dan tombol "Update to {versi}" di menu "..." — identik visualnya dengan `php/Main.tsx`. Satu-satunya beda yang dipertahankan (bukan cosmetic, tapi fungsional): Database punya langkah konfirmasi backup tambahan sebelum update (PHP tidak, karena `update_php()` backend tidak punya `backup_data`). `compareVersions()` diekstrak dari `php/Main.tsx` ke `frontend/src/utils/version.ts` (mengikuti preseden `clampPercent()`) supaya tidak terduplikasi di kedua modul. Lihat `docs/features.md` §3 dan `docs/ai_development_guide.md`'s tabel Database Endpoints untuk detail.

Saat menyamakan badge ini, ditemukan juga badge "Update" PHP (sumber yang ditiru Database) masih memakai shade amber stok (`bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300`) — persis anti-pola yang sudah diaudit habis di Fase 4 (`docs/ui_consistency_guide.md` §1, `docs/known_bugs.md` #42), cuma luput karena badge ini ditambahkan Gemini SETELAH audit Fase 4 selesai. Kedua badge (PHP dan Database) dikonversi ke pola opacity-of-covered-shade yang benar: `bg-amber-500/10 dark:bg-amber-500/20 text-amber-600 dark:text-amber-500` (sama seperti tone warning `<InfoBox>`).
**Pelajaran untuk ke depannya:** (1) Satu entri data yang malformed di sebuah file JSON config bisa menjatuhkan SELURUH operasi baca kalau diproses lewat `executor.map()`/list comprehension tanpa isolasi per-item — pertimbangkan membungkus body `enrich_status`-semacam-ini dengan try/except PER ITEM (bukan cuma di level pemanggil) kalau satu entri rusak seharusnya tidak boleh menjatuhkan entri lain yang valid. (2) Refresh state UI setelah operasi async idealnya dipicu LANGSUNG dari resolusi `await` operasi itu sendiri, bukan dari side-channel event terpisah (seperti progress event) yang punya kontrak timing berbeda — kalau keduanya memang perlu (mis. progress bar visual + refresh data), pisahkan tanggung jawabnya secara eksplisit alih-alih menumpuk keduanya di satu listener yang sama. (3) Saat melanjutkan pekerjaan AI lain yang terhenti, SELALU audit `git status`/`git diff` penuh dulu sebelum asumsi perubahan yang ada hanya mencakup scope yang diminta — sesi ini ternyata menyentuh 6 modul berbeda untuk fitur yang sama sekali tidak diminta di task ini.

## 52. ✅ Instalasi PostgreSQL Gagal: `DB installation failed: [WinError 2] The system cannot find the file specified.`
**Deskripsi:** User melaporkan instalasi PostgreSQL gagal dengan pesan mentah `[WinError 2] The system cannot find the file specified.` — pesan ini tidak menyebutkan file APA yang hilang, membuatnya nyaris tidak bisa ditindaklanjuti dari sisi user.

**Investigasi:** Format pesan `install_failed_log` (`"DB installation failed: {{e}}"`) TANPA prefix tambahan ("Gagal mengekstrak arsip: ..." dari `extract_archive()`, atau awalan lain) menunjukkan exception ini TIDAK berasal dari proses ekstraksi arsip — artinya terjadi SETELAH ekstraksi+`_unwrap_single_subdir()` selesai tanpa error, di titik `_init_database()` memanggil `initdb.exe` lewat `run_silent_command()`. Format `[WinError N] pesan` TANPA path yang diikutkan (beda dari `FileNotFoundError` hasil operasi file biasa yang SELALU menambahkan `: 'path/nya'`) adalah signature KHAS kegagalan `subprocess`/`CreateProcess` saat executable (`cmd[0]`) itu sendiri tidak ditemukan di path yang diberikan.

Direproduksi penuh secara live: unduh biner resmi EnterpriseDB (~373MB, 21.799 entri zip) untuk 4 versi PostgreSQL yang saat ini ditawarkan (14.24, 15.19, 16.15, 18.6) dan jalankan `download_advanced` → `extract_archive` → `_unwrap_single_subdir` → `initdb.exe` end-to-end nyata (bukan mock) — SEMUA tahap sukses sempurna (`initdb` keluar dengan `returncode 0`, cluster berhasil dibuat), dan struktur arsip ZIP keempat versi tersebut konsisten (satu folder top-level `pgsql/`, sudah ditangani benar oleh `_unwrap_single_subdir()`). Pengecekan Windows Defender (`Get-MpThreatDetection`/`Get-MpThreat`) juga tidak menunjukkan riwayat deteksi/karantina apa pun terkait postgres/initdb di mesin yang sama. **Kesimpulan AWAL (kemudian terbukti kurang tepat, lihat update di bawah): logika inti sudah benar untuk kondisi normal — kegagalan user kemungkinan besar dipicu kondisi transien di lingkungannya sendiri** (unduhan 373MB terputus sebagian, antivirus pihak ketiga/heuristik lain yang mengarantina sebagian hasil ekstraksi tanpa tercatat di Defender, atau proses lain yang mengunci/menghapus file tepat setelah ekstraksi) — akar penyebab PASTI tidak bisa dipastikan 100% karena tidak ada log persisten dari percobaan asli user (Logs Panel bersifat session-only, lihat fitur #45).

**Update — akar penyebab SEBENARNYA ditemukan setelah smoke test ulang user:** Fix defensif `_assert_installer_present()` (lihat "Perbaikan" di bawah) berhasil mengubah error jadi actionable, dan pesan barunya langsung membongkar bug SEBENARNYA: `D:\...\bin\database\postgres_13_1_1\bin\initdb.exe` tidak ditemukan — perhatikan **`postgres_13_1_1`**. PostgreSQL TIDAK PERNAH memakai skema versi 3-segmen (`14.24`, `16.15`, `18.6`, dst — selalu `major.minor`); `13.1.1` justru persis format versi MariaDB (`databases.json` user memang punya entri `"MariaDB 13.1.1"` terinstal sebelumnya). Ini bukti telak `engine`+`version`+`url` yang dikirim ke `install_database()` TIDAK KONSISTEN — engine terkirim benar (`postgres`, makanya `PostgreSQL Init Error` yang muncul, bukan `MariaDB Init Error`), tapi `version`/`url`-nya kebawa dari MariaDB, sehingga arsip yang BENAR-BENAR terunduh & terekstrak adalah MariaDB (isinya `mysql_install_db.exe`, BUKAN `initdb.exe`) — menjelaskan kenapa biner itu "hilang": dia memang tidak pernah ada di arsip yang terunduh.

**Root cause: race condition respons async BASI (stale) di `frontend/src/menu/database/NewInstance.tsx`.** `useEffect(() => { fetchOnlineVersions(engineFamily); }, [engineFamily])` tidak punya guard terhadap urutan resolve yang terbalik. `get_available_databases('mysql')` di backend jauh lebih LAMBAT (`_fetch_mariadb_versions()` resolve URL TIAP versi lewat scraping halaman HTML terpisah via `ThreadPoolExecutor`) dibanding `get_available_databases('postgres')` (`_fetch_postgres_versions()`, satu kali fetch halaman saja). Modal "New Instance" default mount dengan `engineFamily='mysql'` (memicu fetch mysql yang lambat), lalu user mengganti dropdown engine ke "PostgreSQL" (memicu fetch postgres KEDUA yang jauh lebih cepat). Karena TIDAK ADA mekanisme pembatalan/pengabaian untuk request yang sudah usang, fetch mysql yang lebih lambat itu **resolve BELAKANGAN** dan MENIMPA `availableVersions` dengan data MariaDB — padahal `engineFamily` state sudah berubah jadi `'postgres'`. `getFormData()` lalu mengambil `engine` dari state TERKINI (`'postgres'`, benar) tapi `version`/`url` dari `availableVersions` yang sudah basi (MariaDB) — persis kombinasi yang dikirim ke backend dan memicu bug ini.
**Fix:** `fetchOnlineVersions` dipindah ke dalam `useEffect` dengan flag `ignore` standar pola React (`let ignore = false; ...; return () => { ignore = true; }`) — tiap kali `engineFamily` berubah, efek sebelumnya di-cleanup dan response-nya nanti diabaikan (`if (ignore) return;` sebelum `setAvailableVersions`/`setSelectedVersion`), sehingga HANYA response dari fetch TERAKHIR/TERKINI yang pernah commit ke state, independen dari urutan resolve-nya.
- Ditambahkan 1 test regresi baru di `NewInstance.test.tsx` (`'ignores a stale engine fetch that resolves AFTER a newer one (out-of-order race)'`) yang menggantung promise mysql secara manual (`resolveMysql` dipanggil belakangan, SETELAH postgres sudah tampil di UI) untuk mereproduksi urutan resolve terbalik secara deterministik, lalu assert `getFormData()` tetap konsisten (engine+version+url postgres, bukan campuran). **Divalidasi dengan sengaja menghapus guard `ignore`** — test terbukti gagal (`"MySQL 8.0"` muncul lagi padahal UI sudah menampilkan PostgreSQL), lalu lulus lagi setelah fix dikembalikan. Full suite frontend (664 test) dan backend (541 test) tetap hijau.
**Pelajaran untuk ke depannya:** (1) SETIAP `useEffect` yang memicu fetch async berbasis dependency yang bisa berubah CEPAT (toggle/dropdown, bukan cuma mount sekali) WAJIB punya guard against-stale-response (`ignore` flag atau `AbortController`) — tanpa ini, urutan RESOLVE promise TIDAK DIJAMIN sama dengan urutan DIPANGGIL, terutama kalau endpoint-nya punya variabilitas latensi antar-parameter (di sini: mysql vs postgres beda total request HTTP yang dilakukan backend). (2) Fix defensif (pesan error yang actionable) TIDAK MENGGANTIKAN pencarian root cause — tapi di kasus ini pesan error yang lebih baik itu SENDIRI yang jadi petunjuk kunci (`postgres_13_1_1` sebagai nama folder institutsi langsung menunjukkan versi yang salah) begitu user mencoba ulang dan melapor lagi; investasi pada pesan error yang jelas selalu terbayar untuk diagnosis BERIKUTNYA meski tidak langsung menuntaskan root cause saat itu juga. (3) Kesimpulan "kemungkinan transien/lingkungan" HARUS ditandai eksplisit sebagai HIPOTESIS, bukan vonis akhir, kalau investigasi tidak bisa membuktikan/menyangkalnya 100% — di sini hipotesis awal itu ternyata SALAH, dan yang membuktikannya adalah smoke test manual user berikutnya, bukan investigasi tambahan dari AI.

**Perbaikan (defensif, bukan root-cause fix untuk pemicu eksternalnya):** Karena pemicu pastinya di luar kendali kode (tidak bisa mengontrol AV pihak ketiga atau kestabilan jaringan user), perbaikan diarahkan ke mengubah kegagalan dari **cryptic & tidak actionable** menjadi **jelas & actionable**. Ditambahkan `DatabaseManager._assert_installer_present(installer, error_prefix)`, dipanggil di `_init_database()` SEBELUM memanggil `run_silent_command()` untuk kedua engine (MySQL `mysql_install_db.exe` dan PostgreSQL `initdb.exe`) — kalau biner installer tidak ditemukan di path yang diharapkan, melempar `RuntimeError` dengan pesan yang (1) menyebutkan PATH LENGKAP installer yang dicari, (2) menjelaskan dua penyebab paling umum (ekstraksi tidak lengkap / antivirus mengarantina), dan (3) menyarankan install ulang atau menambah exclusion antivirus — jauh lebih actionable dibanding `[WinError 2]` mentah.
- Ditambahkan 2 test regresi baru (`test_init_database_mysql_raises_when_installer_missing`, `test_init_database_postgres_raises_when_installer_missing`) yang memverifikasi `RuntimeError` dengan pesan jelas dilempar SEBELUM `run_silent_command` sempat dipanggil (`mock_run.assert_not_called()`) ketika installer tidak ada. 4 test `_init_database` existing lainnya diperbarui untuk mem-mock `os.path.exists` secara eksplisit (sebelumnya sebagian mengandalkan path dummy yang kebetulan tidak pernah dicek). **Divalidasi dengan sengaja menghapus kedua pemanggilan `_assert_installer_present()`** — kedua test baru terbukti gagal (satu dengan `FileNotFoundError` pada `open(pw_file)` yang justru lebih cryptic lagi, membuktikan nilai fix ini), lalu lulus lagi setelah fix dikembalikan. Full suite backend (541 test) tetap hijau.
**Pelajaran untuk ke depannya:** (1) Sebelum memanggil `subprocess`/`CreateProcess` terhadap sebuah biner hasil ekstraksi arsip pihak ketiga (bukan biner yang di-bundle sendiri di repo), SELALU validasi keberadaannya dulu dengan pesan error yang jelas — biner hasil unduhan+ekstraksi punya banyak titik kegagalan di luar kendali kode (jaringan, antivirus, disk) yang sebaiknya terdeteksi SEDINI mungkin dengan pesan actionable, bukan dibiarkan meledak jadi `WinError 2` mentah di titik eksekusi. (2) Format pesan error (ada/tidaknya prefix wrapper, ada/tidaknya path yang disertakan) adalah petunjuk diagnostik yang valid untuk MEMPERSEMPIT lokasi bug tanpa akses log asli — manfaatkan konvensi pesan proyek sendiri (lihat `MSG_UNEXPECTED_ERROR`/`install_failed_log` di `database.py`) sebagai sumber informasi, bukan cuma teks tampilan. (3) Reproduksi end-to-end LANGSUNG terhadap sumber data pihak ketiga asli (bukan mock) adalah validasi paling kuat untuk MENYANGKAL teori root-cause yang salah (di sini: struktur arsip ZIP postgres) sebelum menghabiskan waktu memperbaiki sesuatu yang sebenarnya sudah benar.

## 53. ✅ Asset Path Icon Notifikasi Native Windows & PyInstaller Executable — SUDAH DIPERBAIKI
**Deskripsi:** Saat aplikasi dikompilasi menggunakan PyInstaller (`.exe` standalone), notifikasi native Windows (`win11toast`) gagal memuat ikon aplikasi atau mengalami fallback tanpa gambar. Selain itu, aset frontend/icon yang diasumsikan berada di relative path `./frontend/src/assets/...` gagal ditemukan saat berjalan dalam mode `sys.frozen`.
**Penyebab (Root Cause):**
1. PyInstaller mengekstrak bundle ke temporary directory `sys._MEIPASS` (pada mode OneFile/Frozen). Mengakses file menggunakan `os.path.dirname(os.path.abspath(__file__))` atau relative path langsung dari working directory saat runtime compiled menunjuk ke lokasi yang salah.
2. Windows WinRT toast image decoder (WIC) memiliki kompatibilitas bermasalah terhadap decoding format `.ico` dengan multi-layer resolusi pada notifikasi native toast, sementara format `.png` (`frontend/src/assets/icons-nobg.png`) didukung penuh secara universal.
**Solusi (Fixed):**
- Dibuat helper terpusat `get_resource_path(*relative_path_parts)` di `core/utils/system_utils.py` yang memeriksa apakah aplikasi berjalan di bawah `getattr(sys, 'frozen', False)`: jika frozen, path dibentuk dari `sys._MEIPASS` (atau fallback ke executable root); jika development, path dibentuk dari root repository `get_project_root()`.
- `api.show_native_notification()` di `core/api.py` dan tray icon di `main.py` dialihkan menggunakan `get_resource_path()` dan memilih file icon `.png` (`frontend/src/assets/icons-nobg.png`) alih-alih path hardcode atau format `.ico`.
- Konfigurasi `main.spec` dan `vite.config.ts` diperbarui untuk memastikan struktur folder bundle asset (`frontend/dist` dan `frontend/src/assets`) terdistribusi rapi ke dalam packaging.
- Ditambahkan unit test regresi di `tests/test_utils/test_system_utils.py` (`test_get_resource_path_dev_and_frozen`) dan `tests/test_services/test_api.py`.
**Pelajaran untuk ke depannya:** Selalu gunakan helper abstraksi resource path (`get_resource_path`) untuk setiap file statis (icon, font, asset bundled) yang harus diakses oleh Python backend, agar kompatibel transparan baik di development maupun packaging PyInstaller. Hindari format `.ico` untuk API Windows modern (WinRT/UWP toast) yang lebih menyukai `.png`.

## 54. ✅ Safeguard Terhadap Respon Basi (Stale Response) dan Race Condition Update Check Antar-Engine — SUDAH DIPERBAIKI
**Deskripsi:** Saat bernavigasi cepat antar engine/submodul atau saat auto-check update berjalan secara asinkron di modul Runtimes, Tunnels, atau Database, respon fetch dari engine sebelumnya yang lambat (mis. scraping halaman external) dapat me-resolve setelah user beralih ke engine lain. Akibatnya, badge atau state update dari engine lama menimpa state engine yang sedang aktif (race condition out-of-order response).
**Penyebab (Root Cause):** `useEffect` atau callback asinkron tidak membatalkan atau mengabaikan promise yang masih terbang saat dependency berubah atau saat user berpindah konteks.
**Solusi (Fixed):**
- Menerapkan pola React cleanup guard (`let ignore = false; ... return () => { ignore = true; }`) di setiap `useEffect` pemanggilan fetch online version atau update checker di `Main.tsx` modul Database, Runtimes, Git, dan Tunnels.
- Menstandarkan isolasi penulisan state hanya jika `!ignore` atau jika `selectedEngine === targetEngine`.
- Menambahkan test regresi di frontend (`NewInstance.test.tsx`, `Main.test.tsx`) yang mensimulasikan resolusi promise lambat yang datang setelah pergantian target.
**Pelajaran untuk ke depannya:** Setiap panggilan API asinkron yang terpicu oleh interaksi dinamis pengguna (klik tab, dropdown engine, mount) wajib memiliki mekanisme pembatalan/pengabaian stale response untuk menghindari state corrupt di UI.

## 55. ✅ Ketidakselarasan Alur Update Modul Apache dengan Spesifikasi UI/UX — SUDAH DIPERBAIKI
**Deskripsi:** Tombol update dari burger option (`Card` dropdown menu) pada modul Apache sebelumnya langsung mengeksekusi update tanpa konfirmasi dialog, tidak menampilkan widget progress minimized, dan ketika tombol maximize ditekan tidak merestore form wizard instalasi Apache dengan pre-selected target version.
**Penyebab (Root Cause):** Implementasi awal update Apache langsung memanggil API backend tanpa mengintegrasikan konfirmasi modal `useAlert().confirm` dan belum menghubungkan state instalasi dengan `BackgroundProgressWidget` serta modal `InstallWizard` yang mem-passing target version ke dropdown form.
**Solusi (Fixed):**
- Di `frontend/src/menu/apache/Main.tsx`, tombol update di burger option kini memicu modal konfirmasi `useAlert().confirm({ title: t('apache.update_confirm_title'), message: t('apache.update_confirm_msg', { version: targetVersion }), ... })`.
- Jika user menyetujui, modal konfirmasi menutup dan progress update berjalan di latar belakang dengan widget progress terminimalisasi (`BackgroundProgressWidget`).
- Ditambahkan handler `onMaximize` pada `BackgroundProgressWidget` yang membuka kembali modal `InstallWizard` dengan `initialTargetVersion` diset ke versi tujuan update.
- Menambahkan test regresi komprehensif di `frontend/tests/menu/apache/Main.test.tsx` untuk memverifikasi alur konfirmasi dialog, penolakan cancel, minimasi progress, dan maximize restore wizard modal.
**Pelajaran untuk ke depannya:** Aksi destruktif atau mutasi besar seperti in-place update engine server lokal wajib melewati dialog konfirmasi eksplisit kepada user, dan state progress multi-langkah harus mendukung siklus minimize/maximize yang terhubung kembali dengan form konteksnya.

## 56. ✅ Bentrokan (Collision) Instance Development dan Production pada Single-Instance Mutex serta Crash Aplikasi Saat Restore dari Tray — SUDAH DIPERBAIKI
**Deskripsi:** Saat aplikasi versi Production (`.exe`) sedang berjalan di background/tray, menjalankan instance Development (`python main.py`) menyebabkan bentrokan Mutex Windows: instance Development mendeteksi Mutex sudah ada, lalu mencoba mengaktifkan instance Production ke depan. Fatalnya, instance Production yang sedang di-tray/hidden mengalami crash, window tidak bisa di-restore, dan proses menggantung serta tidak bisa ditutup via taskbar.
**Penyebab (Root Cause):**
1. Nama Named Mutex Windows (`VyloServe_App_Mutex_v1`) dan AppUserModelID sebelumnya di-hardcode sama untuk Development dan Production. Ketika instance Dev dijalankan saat Prod aktif, Dev mengira dirinya adalah instance kedua dari Prod.
2. Mekanisme pengaktifan window lama mengandalkan Win32 raw cross-process API (`FindWindowW`, `AttachThreadInput`, `ShowWindow(SW_SHOW)`, `SetForegroundWindow`) yang dijalankan dari thread process Dev terhadap window process Prod. Operasi ini rentan crash/deadlock di Windows jika window target sedang di-hidden (`Hide()` WinForms pywebview) atau berada di thread message loop yang berbeda (terisolasi di System Tray).
**Solusi (Fixed):**
- Memisahkan isolasi Mutex, AppUserModelID, dan Window Title berdasarkan mode aplikasi:
  - Production: Mutex `VyloServe_App_Mutex_v1`, Named Pipe `\\.\pipe\VyloServe_IPC_v1`, Title `VyloServe`.
  - Development: Mutex `VyloServe_Dev_App_Mutex_v1`, Named Pipe `\\.\pipe\VyloServe_Dev_IPC_v1`, Title `VyloServe (Development)`.
  Dengan isolasi ini, instance Development dan Production dapat berjalan berdampingan di mesin yang sama tanpa saling mengganggu.
- Mengganti Win32 cross-process hijack dengan Windows Named Pipe IPC thread-safe:
  - Instance pertama menjalankan Named Pipe IPC server listener di latar belakang (`_start_ipc_server()`).
  - Instance kedua yang mendeteksi Mutex terpasang akan menghubungkan diri ke Named Pipe (`_notify_primary_instance_via_ipc()`), mengirim sinyal aktivasi string UTF-8 (`b"SHOW_WINDOW"`), lalu keluar secara bersih (graceful exit code 0).
  - Saat menerima sinyal IPC, instance pertama memanggil `show_and_bring_to_front()` pada UI thread internalnya sendiri (WinForms `Invoke`/DWM interop), sehingga bebas dari race condition antar-proses dan tidak memicu crash.
- Menambahkan unit test komprehensif di `tests/test_main.py` (42 test coverage) yang menguji Mutex name resolution, IPC server listener, IPC notification client, fallback handling, dan penanganan graceful exit.
**Pelajaran untuk ke depannya:** (1) Jangan pernah berbagi Mutex atau identifier single-instance antara environment Development dan Production. (2) Hindari memanipulasi GUI thread proses lain menggunakan raw Win32 cross-process pointer/hook; gunakan mekanisme IPC yang bersih (Named Pipe / socket lokal) agar proses utama sendiri yang mengelola transisi state jendelanya secara thread-safe.

## 57. ✅ Tampilan AI Assistant Terlihat Sempit Secara Horizontal (Mobile-Like Layout di Layar Desktop) — SUDAH DIPERBAIKI
**Deskripsi:** Saat membuka antarmuka penuh AI Assistant (`ai-assistant`) di layar desktop normal/lebar, tampilan halaman terlihat sangat sempit secara horizontal, terpusat di tengah layar dengan margin kosong yang sangat luas di sisi kiri dan kanan. Kartu empty state yang berisi judul "AI Assistant", subtitle "Asisten pengembang server lokal Anda", dan teks "Secara otomatis memberikan informasi modul aktif ke AI" terhimpit rapat seperti tampilan layar smartphone (mobile screen) di tengah monitor desktop.
**Penyebab (Root Cause):**
1. **Restriksi Lebar Artifisial pada Root Komponen & Subtitle Empty State:** Kontainer terluar `frontend/src/menu/tools/ai-assistant/Main.tsx` awalnya dibungkus dengan kelas `max-w-5xl mx-auto`. Lebih lanjut, paragraf teks subtitle di dalam kartu empty state chat (`{t('ai.subtitle')} — {t('settings.ai_auto_context_desc')}`) secara eksplisit dibatasi dengan kelas `max-w-md` (hanya 448px = lebar tipikal layar smartphone), memaksa teks deskripsi desktop yang panjang terpotong menjadi 3-4 baris sempit di tengah kartu.
2. **Terputusnya Rantai Flexbox di `App.tsx` di Bawah `overflow-y-auto`:** Kontainer induk di `App.tsx` (`<div className="flex-1 min-h-0 overflow-y-auto ...">`) berstatus `display: block` tanpa kelas `h-full` atau `flex flex-col`. Menurut spesifikasi CSS, anak elemen dengan `h-full` di dalam elemen block yang tingginya tidak ditentukan secara eksplisit akan dievaluasi menjadi `height: auto`. Akibatnya, seluruh kartu chat kolaps secara vertikal dan horizontal menjadi kotak stubby kecil alih-alih mengisi viewport desktop secara penuh.
3. **Empty State Menggunakan Single-Column Stack Sempit:** Tombol Quick Questions dibungkus dalam `w-full max-w-lg flex flex-col gap-2` (512px vertikal bertumpuk), alih-alih memanfaatkan ruang horizontal desktop dengan grid multi-kolom yang seimbang.
**Solusi (Fixed):**
- Mengubah kontainer root `AiAssistantMain.tsx` dari `max-w-5xl mx-auto` menjadi `flex flex-col flex-1 min-h-0 w-full h-full min-h-[500px]` agar membentang selaras dengan seluruh modul lain di aplikasi dan memiliki batas tinggi minimum yang kokoh.
- Memperbaiki rantai flexbox di `App.tsx`: kontainer induk dinamis mengaktifkan `${activeMenu === 'ai-assistant' ? 'flex flex-col h-full' : ''}` dan wrapper halaman AI diset ke `flex-1 min-h-0 flex flex-col w-full` sehingga tinggi dan lebar viewport terisi 100% tanpa kolaps.
- Menghapus kelas sempit `max-w-md` pada paragraf empty state di `Main.tsx` dan menggantinya dengan `max-w-2xl mx-auto`, serta memperluas kontainer kartu saran menjadi `w-full max-w-5xl mx-auto grid grid-cols-1 sm:grid-cols-3 gap-3` dengan `rounded-xl` selaras standar kartu VyloServe.
- Menyesuaikan lebar kartu popup `AiFloatingWidget.tsx` dari `sm:w-[410px]` menjadi responsif `sm:w-[420px] md:w-[440px]` untuk memberikan kenyamanan membaca pesan dan cuplikan blok kode.
- Mendokumentasikan aturan pencegahan layout sempit/mobile-like ini secara permanen sebagai **Golden Rule #32** di `AGENTS.md`.
**Pelajaran untuk ke depannya:** Antarmuka aplikasi desktop memiliki karakteristik spatial yang berbeda dari web artikel. Jangan pernah menambahkan utility pembatas lebar (`max-w-md`, `max-w-lg`, `max-w-5xl mx-auto`) pada root container modul/halaman desktop maupun teks deskripsi kartu utama karena akan memicu ilusi layout mobile sempit di tengah monitor lebar. Gunakan selalu `w-full` untuk root halaman, pertahankan rantai flexbox (`flex flex-col h-full`) agar tidak kolaps di bawah `overflow-y-auto`, dan gunakan grid responsif multi-kolom untuk elemen-elemen aksi di dalamnya.

## 58. ✅ Model Google Gemini Deprecated / HTTP 404 (`gemini-2.0-flash` Tidak Lagi Tersedia) — SUDAH DIPERBAIKI
**Deskripsi:** Saat user menghubungkan Google AI Studio / Gemini API Key di Pengaturan AI Assistant, tombol *Test Connection* dan fitur chat mengalami kegagalan dengan pesan error: `HTTP 404: This model models/gemini-2.0-flash is no longer available. Please update your code to use models/gemini-3.8-flash for the latest features and improvements`.
**Penyebab (Root Cause):**
Google telah menghentikan akses (*deprecated / sunset*) ke model `gemini-2.0-flash` dan `gemini-1.5-*`. Endpoint API Google Gemini (`v1beta`) secara eksplisit menolak request ke identifier model lama dengan respon HTTP 404. Model flagship terbaru Google adalah generasi Gemini 3 (`gemini-3.8-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`), di mana `gemini-3.5-flash-lite` dan `gemini-3.1-flash-lite` terbukti stabil, cepat, dan tidak terdampak lonjakan antrean (503).
**Solusi (Fixed):**
- Memperbarui daftar `PROVIDER_MODELS.gemini` di `frontend/src/menu/tools/settings/AiTabContent.tsx` menjadi:
  - `gemini-3.5-flash-lite` — *Gemini 3.5 Flash Lite (Fast & Recommended)*
  - `gemini-3.8-flash` — *Gemini 3.8 Flash (Latest Flagship)*
  - `gemini-3.1-flash-lite` — *Gemini 3.1 Flash Lite*
  - `gemini-flash-latest` — *Gemini Flash Latest*
- Menetapkan `gemini-3.5-flash-lite` sebagai default model baru di `core/services/settings.py`, `core/services/ai_assistant.py`, dan `frontend/src/context/AiContext.tsx`.
- Menambahkan auto-migration safeguard di backend (`settings.py`, `ai_assistant.py`) dan frontend (`AiTabContent.tsx`, `AiContext.tsx`): jika konfigurasi tersimpan masih menggunakan model lama yang sudah 404 (`gemini-2.0-flash`, `gemini-1.5-flash`, `gemini-1.5-pro`, `gemini-2.5-flash`), sistem secara otomatis memigrasikannya ke `gemini-3.5-flash-lite`.
- Memperbarui file konfigurasi lokal `data/settings.json` user yang sedang aktif.
- Menambahkan unit test backend di `tests/test_services/test_ai_assistant.py` (`test_send_message_auto_migrates_deprecated_model`).
**Pelajaran untuk ke depannya:** Penyedia layanan LLM publik (terutama Google dan OpenAI) memiliki siklus *model deprecation* yang dinamis. Selalu sertakan mekanisme auto-migration fallback untuk model default yang sudah kadaluarsa, sediakan opsi alias *latest* (`gemini-flash-latest`), dan uji latensi/stabilitas endpoint langsung secara empiris sebelum menetapkannya sebagai model default.

## 59. ✅ Pengambilan Daftar Model Dinamis Langsung dari API Provider (Live Models Fetch) — SELESAI
**Kebutuhan:** Mencegah terjadinya *hardcode model obsolescence* (model kadaluwarsa/deprecated) di masa mendatang pada semua AI provider (Google Gemini, Groq, OpenRouter, Ollama) dengan mengambil daftar model langsung dari API masing-masing penyedia layanan.
**Solusi:**
- Backend Python: Menambahkan metode `get_available_models(provider, api_key, base_url)` di `AIAssistantManager` (`core/services/ai_assistant.py`) dan diekspos melalui `api.ai_get_available_models()` di `core/api.py`.
  - Google Gemini: Mengambil dari endpoint `https://generativelanguage.googleapis.com/v1beta/models?key={key}`, memfilter metode `generateContent`, nama yang mengandung `gemini`, serta menyaring model non-chat/audio/embedding.
  - Groq Cloud: Mengambil dari endpoint OpenAI-compatible `https://api.groq.com/openai/v1/models`, menyaring model aktif dan mengecualikan whisper.
  - OpenRouter: Mengambil dari `https://openrouter.ai/api/v1/models` (dapat dipanggil gratis tanpa key), memprioritaskan dan melabeli model `:free`.
  - Ollama: Mengambil dari `{base_url}/api/tags` untuk mendeteksi model lokal yang terinstal; mendeteksi status offline jika service belum berjalan.
- Frontend React:
  - `AiContext.tsx` mengelola state `availableModels`, `isLoadingModels`, dan `fetchAvailableModels(provider, apiKey, baseUrl, silent)` dengan in-memory caching per provider.
  - `AiTabContent.tsx` menyediakan tombol refresh (🔄) interaktif di samping label *AI Model* serta memicu pengambilan otomatis di latar belakang saat provider atau kunci API berubah.
  - `Main.tsx` dan `AiFloatingWidget.tsx` mengonsumsi `availableModels` dinamis dari context dan menyediakan tombol refresh cepat di header.
  - Mekanisme fallback tangguh: Jika pengguna sedang offline atau belum memasukkan API key, dropdown tetap menampilkan starter models bawaan (`PROVIDER_MODELS`) sehingga UI tidak pernah kosong.
  - Translation key parity di kedua locale `en` dan `id` (`backend.ai.fetch_models_failed`, `backend.ai.ollama_offline`, `ai.refresh_models`, `ai.fetching_models`, `ai.models_refreshed`).
- Unit Test: 100% lulus di backend (`tests/test_services/test_ai_assistant.py`, `tests/test_services/test_api.py`, `tests/test_i18n_keys.py`) dan frontend Vitest suite (60 test files, 697 passed).

## 60. ✅ Deteksi Akun API Key (Free Tier vs Pro / Pay-As-You-Go) & Penyesuaian Alur Setup AI Assistant — SELESAI
**Deskripsi & Kebutuhan:**
1. Dropdown model AI sebelumnya berisiko menampilkan model yang berbayar (paid-only/tier Pro) atau model yang sudah discontinue (HTTP 404/429) ketika pengguna memakai akun Free Tier.
2. Diperlukan alur setup AI yang terstruktur: `Pilih Provider` -> `Masukkan API Key` (auto-detect tier akun) -> `Menampilkan Model yang Sesuai dengan Tier` -> `Tes Koneksi`.
3. Diperlukan deteksi otomatis apakah API Key pengguna merupakan Free Tier atau Pro/Pay-As-You-Go, sehingga dropdown model disesuaikan secara presisi.

**Solusi & Implementasi Teknis:**
- **Empirical Tier Probing:**
  - Google Gemini: Mengirim ping inferensi ultra-ringan (1 token) ke `gemini-pro-latest`. Akun Free Tier ditandai dengan error kuota eksplisit `limit: 0` (`GenerateContentInputTokensPerModelPerDay-FreeTier` atau HTTP 429). Akun Pro/Pay-As-You-Go merespons HTTP 200. Kunci invalid merespons HTTP 400/403.
  - OpenRouter: Mengonsumsi endpoint resmi `GET https://openrouter.ai/api/v1/auth/key` dengan header Bearer token, membaca atribut `is_free_tier`, `limit`, dan `usage`.
  - Groq Cloud: Memvalidasi kunci melalui endpoint `/openai/v1/models` (semua akun Groq saat ini adalah Free Tier dengan kuota LPU).
  - Ollama: Memvalidasi endpoint `/api/tags` untuk mendeteksi service lokal offline/online.
- **Backend Python (`core/services/ai_assistant.py` & `core/api.py`):**
  - Menambahkan metode `detect_account_tier(provider, api_key, base_url)` dan mengeksposnya lewat `api.ai_detect_account_tier()`.
  - Memperbarui `get_available_models(provider, api_key, base_url, tier)`:
    - Gemini Free: Hanya memuat model gratis teruji (`gemini-3.5-flash-lite`, `gemini-3.8-flash`, `gemini-3.1-flash-lite`, `gemini-flash-latest`), membuang seluruh model 404 dan model Pro/research/argon.
    - Gemini Pro: Memuat seluruh model Flash ditambah model Pro (`gemini-3.1-pro-preview`, `gemini-pro-latest`).
    - OpenRouter Free: Hanya memuat model gratis (`:free` pricing 0).
    - OpenRouter Pro: Memuat model gratis ditambah 30 model premium unggulan (GPT-4o, Claude 3.5 Sonnet, dll).
  - Ekstraksi pesan error HTTP menggunakan helper modular `_extract_http_error_detail(e)` untuk kejelasan pesan kesalahan.
- **Frontend React (`AiContext.tsx`, `AiTabContent.tsx`):**
  - Mengatur ulang urutan alur setup: `Provider Selection` -> `API Key Input (dengan Tier Status Badge)` -> `Model Selection (terkunci jika API key belum valid)` -> `Test Connection`.
  - Menampilkan badge visual interaktif:
    - Spinner: `Memeriksa status akun...`
    - Free Tier: Badge hijau `[Free Tier]`
    - Pro Tier: Badge amber/emas `[Pro / Pay-As-You-Go]`
    - Local: Badge sky/biru `[Lokal Offline]`
    - Invalid Key: Badge merah `[Kunci Tidak Valid]`
  - Model selection dropdown otomatis dinonaktifkan (`disabled`) dengan pesan petunjuk jika API key kosong atau invalid pada Gemini/Groq.
- **Translation & Test Parity:**
  - Kunci terjemahan lengkap di kedua locale (`en` & `id`): `backend.ai.key_invalid`, `ai.tier_checking`, `ai.tier_free`, `ai.tier_pro`, `ai.tier_local`, `ai.tier_invalid`, `ai.tier_offline`, `ai.api_key_required_hint`.
  - 100% test lulus di unit test backend Python (85 tests) dan Vitest frontend (61 test files, 702 tests passed).

## 61. ✅ Tindakan Server Ganda, Sinkronisasi Event Status Halaman Modul, dan Persistensi State Action Card pada AI Assistant

- **Deskripsi Bug:**
  1. Ketika user memerintahkan AI untuk menjalankan 2 service sekaligus (misalnya "hidupkan apache dan database" atau "start all services"), hanya satu service yang tereksekusi.
  2. Saat service dijalankan melalui konfirmasi tombol AI, service hidup namun tombol di halaman modul terkait (`/apache`, `/php`, `/database`) tidak berubah statusnya dan tetap tersangkut di state "Start" (hanya Dashboard dan Sidebar yang sinkron).
  3. Ketika bubble chat AI ditutup lalu dibuka kembali, atau user berpindah ke tab `/ai-assistant`, tombol aksi sistem yang sebelumnya telah dieksekusi muncul kembali dalam kondisi belum dieksekusi ("Konfirmasi & Jalankan").

- **Penyebab (Root Cause):**
  1. **Dual Service Execution:** `extractVyloActions` di `AiChatMessage.tsx` awalnya hanya menerima objek JSON tunggal. Jika model mengembalikan array JSON `[ { "service": "apache", ... }, { "service": "database", ... } ]` dalam blok ````vylo_action ````, `parsed.service` bernilai `undefined` sehingga array diabaikan. Selain itu, handler di `AiActionCard` untuk PHP dan Database mengharuskan parameter `target` terisi atau bertuliskan `'all'`. Jika user meminta start service secara umum tanpa target versi tertentu, handler tidak melakukan pemanggilan API (`res` bernilai `null`).
  2. **Sinkronisasi Event Modul:** Halaman `apache/Main.tsx`, `php/Main.tsx`, dan `database/Main.tsx` secara ketat mendengarkan event `service_status_changed` dengan payload `{ detail: { service, running } }`. `AiActionCard` sebelumnya hanya men-dispatch `vylo_service_change`, sehingga listener halaman modul tidak ter-trigger.
  3. **Persistensi State Aksi:** State eksekusi aksi sistem sebelumnya hanya disimpan dalam state lokal React `useState` di dalam `AiActionCard`. Begitu bubble chat ditutup atau unmount karena navigasi menu, state lokal tersebut hilang dan kembali ke default `'proposed'`.

- **Solusi & Perbaikan:**
  - **Backend Prompt (`core/services/ai_assistant.py`):** Memperbarui `DEFAULT_SYSTEM_PROMPT` dengan instruksi eksplisit dan contoh format array JSON `vylo_action` saat user meminta kontrol lebih dari satu service sekaligus.
  - **Array Parsing (`AiChatMessage.tsx`):** `extractVyloActions` kini mendukung baik objek tunggal maupun array JSON multi-aksi. Jika terdapat lebih dari 1 aksi, ditampilkan header ringkasan "Proposed System Actions (count)".
  - **Fallback Execution (`AiActionCard.tsx`):** Menambahkan fallback bila aksi `start` atau `stop` pada PHP/Database tidak menyertakan versi target spesifik, fungsi otomatis memanggil `api.start_service(service)` atau `api.stop_service(service)`.
  - **Event Bus Parity (`AiActionCard.tsx`):** Men-dispatch event `service_status_changed` dengan detail `{ service: action.service, running: isStarting }` dan `{ service: 'all' }` sehingga seluruh modul (`apache`, `php`, `database`, `sidebar`, `dashboard`, `tunnels`) memperbarui state secara instan.
  - **Persistensi State di AiContext (`AiContext.tsx`):** Menambahkan `actionStates: Record<string, ActionExecutionState>` dan helper `setActionState(key, state)` di `AiContext`. Setiap `AiActionCard` diberi `actionKey` unik berdasarkan ID pesan dan aksi. Sekali dieksekusi, status aksi tetap tersimpan (`success`, `failed`, `cancelled`) saat bubble dibuka-tutup atau saat berpindah menu.

---

## 62. ✅ Koreksi UX Input Chat Bubble, Tombol New Chat, dan Sinkronisasi Posisi Scroll Percakapan

- **Deskripsi Bug:**
  1. Pada floating chat bubble, posisi placeholder textarea ("Ask anything about server configs, errors or code...") berada terlalu di bawah, tidak vertikal center dengan tombol Send.
  2. Pada header menu AI Assistant, tombol "New Chat" terlihat lebih kecil dibanding tombol lain di toolbar header, serta menggunakan ikon `restart_alt` (ikon refresh/restart) yang membingungkan alih-alih ikon chat baru.
  3. Setiap kali membuka menu AI Assistant di sidebar, tampilan percakapan tidak langsung berada di pesan terbawah/terbaru. Sebaliknya, saat membuka chat bubble floating, terjadi scrolling animasi lambat yang membuat seolah chat bubble me-refresh setiap dibuka.

- **Penyebab (Root Cause):**
  1. Kontainer input chat bubble menggunakan `items-end` bersama padding dan tombol icon dengan height lebih tinggi, sehingga textarea single-line terdorong ke baseline bawah.
  2. Tombol New Chat di header menggunakan `size="sm"` tanpa penyeragaman tinggi baris (`h-9`), sementara tombol Settings di sebelahnya menggunakan `size="icon"` dengan padding berbeda. Ikonnya keliru memakai `restart_alt`.
  3. Menu utama AI Assistant di `App.tsx` dirender dengan CSS hiding (`display: none` saat tidak aktif). Saat un-hide, komponen tidak me-remount sehingga `useEffect` auto-scroll tidak berjalan. Pada floating bubble, dependensi `isFloatingOpen` memicu `scrollIntoView({ behavior: 'smooth' })` setiap kali popup dibuka, menyebabkan efek animasi gulir dari atas ke bawah yang mengganggu.

- **Solusi & Perbaikan:**
  - **Input Textarea Alignment (`AiFloatingWidget.tsx`):** Mengubah pembungkus input menjadi `items-center` dan menyetel `leading-normal m-0` pada textarea sehingga teks placeholder dan tombol berada tepat di tengah vertikal.
  - **Ikon & Dimensi Tombol (`ai-assistant/Main.tsx`, `AiFloatingWidget.tsx`):** Mengganti ikon New Chat menjadi `add` di kedua tampilan, dan menetapkan ukuran standar `h-9` seragam pada semua kontrol header (Select, Refresh, New Chat, dan Settings).
  - **Sinkronisasi Scroll Cerdas (`App.tsx`, `ai-assistant/Main.tsx`, `AiFloatingWidget.tsx`):**
    - `App.tsx` meneruskan prop `isActive={activeMenu === 'ai-assistant'}` ke `AiAssistantMain`. Saat menu menjadi aktif, dilakukan scroll instan (`behavior: 'auto'`) setelah layout paint (50ms timer) sehingga pesan terbaru langsung terlihat tanpa delay.
    - Pada `AiFloatingWidget.tsx`, saat popup pertama kali dibuka (`isJustOpened`), scroll dilakukan secara instan (`behavior: 'auto'`). Efek `behavior: 'smooth'` hanya diaktifkan saat streaming respons sedang berjalan atau saat ada pesan baru masuk ketika popup telah terbuka.

---

## 63. ✅ Perbaikan Eksekusi Stop Service PHP/Database, Persistensi Disk Action States Antar Sesi Aplikasi, dan Penyelarasan Input Menu AI Assistant

- **Deskripsi Bug:**
  1. Ketika pengguna memerintahkan AI untuk menghentikan seluruh layanan ("stop semua service" saat Apache dan PHP aktif), Apache berhasil berhenti, namun PHP memunculkan pesan error `"PHP {{version}} is already running!"` (terjadi juga potensi hal yang sama pada Database).
  2. Ketika aplikasi ditutup dan dibuka kembali, riwayat pesan AI masih tersimpan tetapi semua tombol Action Card di riwayat chat reset kembali ke kondisi belum dieksekusi ("Confirm & Execute").
  3. Pada menu utama AI Assistant (`/ai-assistant`), teks placeholder di kolom prompt input terlihat terlalu ke bawah (tidak vertikal center).

- **Penyebab (Root Cause):**
  1. **Logika Percabangan di `AiActionCard.tsx`:** Pada blok eksekusi aksi PHP dan Database, terdapat kondisi `else if (action.action === 'start' || action.action === 'start_all' || action.target === 'all')`. Ketika AI mengirimkan payload stop dengan target `all` (`{ "service": "php", "action": "stop", "target": "all" }`), evaluasi `action.target === 'all'` bernilai `true` sehingga alur eksekusi justru memanggil `api.start_service('php')` alih-alih `api.stop_service('php')`. Karena PHP sudah berjalan, backend mengembalikan pesan error "already running".
  2. **Persistensi State Hanya di Memori:** State `actionStates` sebelumnya hanya disimpan dalam memori React (`useState` di `AiContext.tsx`). Ketika aplikasi keluar total (`close_app`), memori terhapus sementara file `data/ai_chat_history.json` tetap memuat pesan lama yang memiliki action proposal tanpa status eksekusinya.
  3. **Alignment Composer Menu AI:** Kontainer form textarea di `menu/tools/ai-assistant/Main.tsx` menggunakan kelas flexbox `items-end`, sehingga textarea satu baris merapat ke dasar bawah tombol Send.

- **Solusi & Perbaikan:**
  - **Pemisahan Alur Start vs Stop (`AiActionCard.tsx`):**
    - Mengisolasi blok logika: `isStart` (`action === 'start' || action === 'start_all'`) vs `isStop` (`action === 'stop' || action === 'stop_all'`).
    - Bila `isStop` terpenuhi dan target berupa `'all'` atau kosong, secara eksplisit memanggil `api.stop_service('php')` atau `api.stop_service('database')`. Bila target adalah versi spesifik, memanggil `api.stop_php(target)` atau `api.stop_database(target)`.
  - **Dual-Layer Persistence Action States:**
    - **Backend (`core/services/ai_assistant.py` & `core/api.py`):** Menambahkan `data/ai_action_states.json` serta metode `get_action_states()`, `save_action_states()`, dan integrasi reset pada `clear_chat_history()`.
    - **Frontend (`AiContext.tsx`):** Menyimpan dan memuat state secara sinkron via `localStorage` (untuk 0ms initial render) dan sinkronisasi dua arah dengan backend file JSON `data/ai_action_states.json`. Status tombol aksi (`success`, `failed`, `cancelled`) kini awet bahkan setelah aplikasi ditutup dan dibuka kembali.
  - **Penyelarasan Vertikal Input Box (`ai-assistant/Main.tsx`):**
    - Mengganti kelas pembungkus input dari `items-end` menjadi `items-center` dan menambahkan `leading-normal m-0 py-1.5 px-2` pada textarea agar teks placeholder berada tepat di tengah vertikal sejajar dengan tombol aksi.

---

## 64. ✅ Ikon System Tray Menjadi Ghost/Tidak Hilang dan Deadlock Saat Terminasi Melalui Ctrl+C di Console/CMD

- **Deskripsi Bug:**
  Ketika pengguna menjalankan VyloServe via command prompt/terminal (CMD/PowerShell) dan menekan `Ctrl+C` untuk menghentikan proses, aplikasi Python berhenti namun ikon VyloServe di area notifikasi taskbar Windows (System Tray) tetap tertinggal (menjadi ghost icon). Ketika ikon tersebut diklik kanan lalu memilih "Exit Engine", aplikasi tidak merespon dan ikon tetap tidak hilang atau proses mengalami deadlock.

- **Penyebab (Root Cause):**
  1. **Deadlock IPC `evaluate_js` saat Shutdown:**
     Saat `AppLifecycle.perform_exit()` mematikan engine (`apache.stop_server()`, `php.stop_all()`), manager service memanggil `self.api.emit_log(...)` yang diteruskan ke `window.evaluate_js(...)`. Pada backend EdgeChromium/WinForms pywebview, `evaluate_js` memanggil `self.webview.Invoke(...)` dan menunggu sinkron (`semaphore.acquire()`). Karena jendela GUI sedang dalam proses penutupan atau disembunyikan di tray, UI message loop WinForms tidak lagi memproses invokasi JavaScript, menyebabkan `semaphore.acquire()` terblokir selamanya (deadlock total) sebelum mencapai baris `tray_icon.stop()` dan `os._exit(0)`.
  2. **Intersepsi Sinyal SIGINT Dibatalkan oleh `on_closing`:**
     Ketika user menekan `Ctrl+C`, pywebview menangkap SIGINT di thread WinForms dan memanggil `Application.Exit()`, yang memicu event form closing (`window.events.closing`). Namun `lifecycle.on_closing()` memeriksa `self.is_real_exit == False` dan mengembalikan nilai `False` (membatalkan penutupan form), mengira pengguna menekan tombol (X) jendela biasa untuk hide-to-tray. Akibatnya, `app.Exit()` dibatalkan dan proses tetap berjalan di background tanpa GUI.
  3. **Uncaught `KeyboardInterrupt` & Hilangnya Cleanup Post-Loop:**
     Pada `main()`, pemanggilan `webview.start(...)` tidak diikuti oleh `lifecycle.perform_exit()` saat loop GUI selesai. Selain itu, blok error handling hanya menangkap `except Exception:`, sehingga `KeyboardInterrupt` (yang mewarisi `BaseException`, bukan `Exception`) lolos dan tidak mengeksekusi shutdown engine.
  4. **Pystray Win32 Loop Deadlock pada Callback Tray:**
     Pada menu tray ("Exit Engine"), `on_exit_clicked` memanggil `lifecycle.perform_exit()` secara sinkron di dalam thread message pump pystray itu sendiri. Ketika `perform_exit` mencoba memanggil `tray_icon.stop()`, terjadi recursive deadlock di message loop pystray Win32.

- **Solusi & Perbaikan:**
  - **Shutdown Guard di `core/api.py`:**
    Menambahkan `self._is_shutting_down = False` dan metode `set_shutting_down()`. Seluruh method emitter UI (`emit_log`, `emit_progress`, `emit_window_state`, `emit_ai_chunk`) dijaga dengan `if self._is_shutting_down: return` untuk mencegah pemanggilan `evaluate_js` selama alur shutdown.
  - **Urutan Shutdown yang Aman di `main.py` (`perform_exit`):**
    1. Memanggil `api.set_shutting_down()` terlebih dahulu agar pemanggilan stop engine tidak pernah memicu event UI yang memblokir proses.
    2. Menyetel `tray_icon.visible = False` dan `tray_icon.stop()` secara instan (mengirimkan `NIM_DELETE` ke Windows Explorer untuk segera menghapus ikon dari taskbar sebelum proses berat pematian engine berjalan).
    3. Menutup IPC Named Pipe listener dan menghentikan thread log watcher.
    4. Mematikan seluruh engine server (Apache, PHP, Database).
    5. Menghancurkan jendela GUI (`window.destroy()`).
    6. Eksekusi `os._exit(0)` di dalam blok `finally:` untuk menjamin proses OS berakhir bersih tanpa thread zombie.
    7. Dilengkapi proteksi re-entrancy flag `self._exit_in_progress` agar pemanggilan ganda tidak saling tumpang tindih.
  - **Deteksi Interupsi Terminal & Hooking WinForms (`main.py`):**
    - Pada `on_closing()`, menambahkan pengecekan `getattr(webview.platforms.winforms, '_sigint_received', False)` sehingga saat interrupt terjadi, form tidak lagi dibatalkan melainkan langsung menjalankan `perform_exit()` dan mengembalikan `True`.
    - Menambahkan `setup_signal_handlers(lifecycle)` yang meregistrasi handler `SIGINT`, `SIGTERM`, `SIGBREAK`, serta handler konsol native Windows via `ctypes.windll.kernel32.SetConsoleCtrlHandler` (`CTRL_C_EVENT`, `CTRL_CLOSE_EVENT`, dll.) untuk menangkap interupsi terminal bahkan ketika Python sedang terblokir di unmanaged code.
    - Meng-hook handler internal pywebview `_sigint_handler`.
    - Pada `setup_systray()`, aksi `on_exit_clicked` dijalankan dalam daemon thread (`threading.Thread(target=lifecycle.perform_exit, daemon=True).start()`) agar tidak memblokir message pump pystray.
    - Pada `main()`, menambahkan penanganan `except KeyboardInterrupt: lifecycle.perform_exit()` dan pemanggilan `lifecycle.perform_exit()` setelah `webview.start(...)` selesai.

---

## 65. ✅ Perbaikan Glitch Layout Kolom Input Saat Streaming AI, Optimasi Performa Ketikan (Zero-Lag Input), Pemantauan Kuota Token, & Rekomendasi Pertanyaan Lanjutan — SELESAI
- **Lokasi:**
  - `frontend/src/menu/tools/ai-assistant/Main.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiFloatingBubble.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiChatInput.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiChatMessage.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiUsageBadge.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiSuggestionChips.tsx`
  - `frontend/src/context/AiContext.tsx`
  - `core/services/ai_assistant.py` & `core/api.py`
- **Masalah:**
  1. **Glitch Layout Kolom Input Naik ke Atas Saat Streaming AI:**
     Saat pengguna mengirim pesan dan AI mulai melakukan streaming jawaban, kolom input tiba-tiba berpindah ke bagian atas dan menutupi area chat. Setelah streaming selesai, kolom input kembali ke bawah diikuti lompatan scroll. Penyebab utamanya adalah container flex parent tidak memiliki `min-h-0` dan `overflow-hidden`, serta area input bawah tidak dikunci dengan `shrink-0`, sehingga kalkulasi tinggi flexbox (`flex-1`) kolaps saat child melakukan re-layout cepat selama streaming. Selain itu, pemanggilan `scrollIntoView({ behavior: 'smooth' })` pada setiap chunk streaming memicu *layout thrashing* beruntun di mesin WebView2.
  2. **Input Lag Saat Mengetik di Kolom Chat AI:**
     State teks input (`input`) sebelumnya disimpan langsung di komponen induk (`Main.tsx` / `AiFloatingBubble.tsx`). Setiap ketikan satu karakter memicu re-render seluruh daftar riwayat pesan (`messages.map(...)`) beserta parsing Markdown (`MarkdownContent`), sehingga ketikan terasa berat saat percakapan mulai panjang.
  3. **Visibilitas Penggunaan Token & Kuota API Key:**
     Pengguna yang menggunakan API Key (Gemini, Groq, OpenRouter) maupun Ollama belum memiliki indikator pemakaian token harian/mingguan atau sisa kuota langsung di UI.
  4. **Rekomendasi Pertanyaan Lanjutan (Follow-up Suggestions):**
     Belum tersedia rekomendasi pertanyaan kontekstual yang memudahkan pengguna mengeksplorasi langkah lanjutan setelah AI selesai menjawab.
- **Solusi:**
  1. **Stabilisasi Flexbox & Auto-Scroll Tanpa Thrashing:**
     Menambahkan `min-h-0 overflow-hidden` pada container flex utama, `min-h-0` pada viewport scroll pesan, dan `shrink-0` pada header serta footer input di `Main.tsx` dan `AiFloatingBubble.tsx`. Mengganti `scrollIntoView({ behavior: 'smooth' })` saat streaming aktif menjadi penugasan langsung `scrollContainer.scrollTop = scrollContainer.scrollHeight` via `requestAnimationFrame` agar transisi tinggi selalu instan dan bebas lompatan layout.
  2. **Isolasi State Ketikan (`AiChatInput.tsx`) & Memoisasi Pesan (`AiChatMessage.tsx`):**
     Mengekstrak state ketikan lokal (`text`) dan kalkulasi auto-resize `<textarea>` ke komponen mandiri `AiChatInput.tsx` dengan ekspos metode imperatif `setInputText(text)` via `forwardRef`, serta membungkus `AiChatMessage` dengan `React.memo`. Hasilnya, mengetik di kolom chat hanya me-render ulang `<textarea>` itu sendiri (0 ms lag).
  3. **Pelacakan Penggunaan Token Harian/Mingguan (`data/ai_usage.json` & `AiUsageBadge.tsx`):**
     Menambahkan pencatatan token (*prompt*, *completion*, *total*) dan jumlah request per provider di `core/services/ai_assistant.py` (dengan ekstraksi `usageMetadata` Gemini, `x-ratelimit-*` headers Groq, `/api/v1/auth/key` OpenRouter, dan `eval_count` Ollama, serta estimasi fallback `len(text) // 4`) yang disimpan secara persisten di `data/ai_usage.json`. Menampilkan lencana & popover `AiUsageBadge` di header chat dengan statistik harian, akumulasi 7 hari terakhir, sisa limit real-time provider, dan tombol reset.
  4. **Chip Rekomendasi Pertanyaan Lanjutan (`AiSuggestionChips.tsx`):**
     Memperbarui *system prompt* di `core/services/ai_assistant.py` agar menyertakan blok ```` ```vylo_suggestions ```` berisi 2–3 pertanyaan lanjutan kontekstual di akhir respons. `AiContext.tsx` mengekstrak dan menyembunyikan blok tersebut dari teks gelembung chat utama, lalu merendernya melalui `AiSuggestionChips` tepat di atas kolom input dengan aksi klik-kirim langsung atau klik-edit ke kolom input.

---

## 66. Developer Terminal: Integrasi Backend Subprocess/PTY Bridge, Multi-Tab Streaming xterm.js, & Deteksi CWD Real-Time — SELESAI
- **Lokasi:**
  - `core/services/terminal.py` & `core/api.py`
  - `frontend/src/menu/tools/terminal/Main.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalInstance.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalTabBar.tsx`
- **Masalah:**
  Sebelumnya, VyloServe tidak memiliki terminal pengembang terintegrasi mandiri dan mengandalkan command prompt eksternal Windows yang tidak mewarisi konfigurasi biner runtime portable aplikasi. Selain itu, eksekusi subprocess shell interaktif di Windows sering kali menghadapi buffer blocking dan ketidakmampuan melacak direktori kerja aktif (*Current Working Directory* / CWD) secara dinamis.
- **Solusi:**
  1. **Backend Terminal Manager & Reader Threads (`core/services/terminal.py`):**
     Membangun `TerminalManager` dengan arsitektur multi-sesi independen. Setiap sesi shell diluncurkan via `subprocess.Popen(stdin=PIPE, stdout=PIPE, stderr=STDOUT, bufsize=0)` dengan background thread `_reader_thread_func()` yang terus membaca output dan menembakkannya secara real-time via `api.emit_terminal_output(session_id, data)`.
  2. **Pelacakan CWD Real-Time:**
     Mengimplementasikan `get_session_cwd(session_id)` yang memadukan inspeksi handle proses Win32 dan parsing konsol prompt terakhir, memungkinkan tab UI secara otomatis menyelaraskan label direktori aktif saat developer berpindah folder via perintah `cd`.
  3. **Multi-Tab xterm.js UI:**
     Menerapkan antarmuka multi-tab berbasis `xterm.js` dengan penanganan keyboard shortcut (`Ctrl+C`, `Ctrl+V`, shortcut tambah tab `+`, tutup tab `x`, dan tombol pembersihan konsol).

---

## 67. Developer Terminal: Kustomisasi Tampilan/Perilaku, Presets & Environment Scoping Modal — SELESAI
- **Lokasi:**
  - `frontend/src/menu/tools/terminal/components/TerminalSettingsModal.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalPresetsMenu.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalSavePresetModal.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalEnvModal.tsx`
  - `core/services/terminal.py`
- **Masalah:**
  Pengembang membutuhkan kemampuan menjalankan sesi shell dengan versi bahasa pemrograman tertentu (misal: sesi A membutuhkan Node.js v20, sesi B membutuhkan Python 3.11 dan Go) tanpa mengubah variabel Windows User PATH global yang dapat merusak aplikasi lain di sistem.
- **Solusi:**
  1. **Environment Scoping (`_build_session_env`):**
     Menambahkan metode penyuntikan direktori bin runtime tertentu ke variabel `PATH` lokal sesi terminal tanpa pernah menyentuh registry Windows (`HKCU\Environment\Path`).
  2. **Saved Presets & Workspaces:**
     Menyediakan penyimpanan konfigurasi stack favorit pengguna ke `data/terminal_presets.json` dan pemulihan sesi aktif di `data/terminal_sessions.json`.
  3. **Pengaturan Tampilan & Perilaku Konsol (`TerminalSettingsModal.tsx`):**
     Menyediakan kustomisasi font family, font size, kursor (`block`, `underline`, `bar`, serta animasi blink), ukuran buffer scrollback, dan opsi *copy on select* yang disimpan persisten di `data/terminal_config.json`.

---

## 68. Migrasi Projects Hub Mandiri, Scaffolding 5 Runtime, Dev Server Management & Modal CLI PTY — SELESAI
- **Lokasi:**
  - `frontend/src/menu/projects/` (`Main.tsx`, `ProjectsTable.tsx`, `ProjectCards.tsx`, `NewProjectModal.tsx`, `ProjectSettingsModal.tsx`, `ProjectCliInstallModal.tsx`)
  - `frontend/src/context/ProjectContext.tsx`
  - `core/services/project.py` & `core/api.py`
- **Masalah:**
  Manajemen proyek sebelumnya tergabung di dalam modul Apache dan hanya mendukung proyek berbasis PHP/Composer. Framework modern (Next.js, Vite/React, Express, FastAPI, Django, Gin, Spring Boot) yang memerlukan server pengembangan tersendiri (*dev server*) dan tanya-jawab CLI interaktif saat instalasi tidak dapat ditangani.
- **Solusi:**
  1. **Pemisahan Modul Mandiri:**
     Membuat menu tingkat atas **Projects Hub** di navigasi utama dengan dukungan tampilan ganda (`ProjectsTable.tsx` dan `ProjectCards.tsx`).
  2. **Dukungan Scaffolding Multi-Runtime:**
     Menambahkan pembuatan proyek otomatis untuk 5 engine runtime: PHP, Node.js, Python, Go, dan Java.
  3. **Dev Server Process Manager & Live Logs:**
     Menyediakan API `start_project_server`, `stop_project_server`, dan `get_project_server_logs` yang mengontrol proses server dev latar belakang secara mandiri dan mengalirkan log ke `data/logs/projects/<project_id>.log`.
  4. **Reverse Proxy VHost Otomatis:**
     Men-generate virtual host Apache dengan konfigurasi `ProxyPass` dan tunneling WebSocket (`ws://` / `wss://`) untuk mendukung HMR.
  5. **Modal Terminal CLI Interaktif (`ProjectCliInstallModal.tsx`):**
     Menyediakan jembatan bidirectional PTY (`send_project_cli_input`, `resize_project_cli`, `cancel_project_install`) dengan deteksi prompt otomatis sehingga CLI framework tidak pernah terblokir diam-diam.

---

## 69. Penyelarasan Modul Tunnels: Dual View Mode & Searchable Project Selector — SELESAI
- **Lokasi:**
  - `frontend/src/menu/tools/tunnels/Main.tsx`
  - `frontend/src/menu/tools/tunnels/TunnelsComponents.tsx`
- **Masalah:**
  Modul Tunnels sebelumnya hanya memiliki tampilan kartu dengan dropdown statis yang sulit dinavigasi ketika pengguna memiliki banyak proyek terdaftar, serta belum selaras dengan standar densitas tabel di modul lain.
- **Solusi:**
  Menerapkan `<ViewModeToggle>` (Card View & Table View) dengan `<DataTable>`, serta mengintegrasikan pemilih proyek pencarian instan (*searchable project selector*) lengkap dengan status zero-state hint saat pencarian tidak menemukan hasil.

---

## 70. Arsitektur Multi-Versi Runtimes: Konkurensi Per-Engine & Portable Go Unpacking — SELESAI
- **Lokasi:**
  - `core/services/runtimes_manager.py`
  - `frontend/src/menu/runtimes/`
- **Masalah:**
  Modul Runtimes sebelumnya hanya mengizinkan 1 versi per engine (menimpa instalasi lama saat versi baru diinstal). Selain itu, ekstraksi biner Go versi Google sering kali menyisakan subdirektori root `go/` yang merusak struktur direktori bin.
- **Solusi:**
  1. Mengubah struktur penyimpanan menjadi `bin/runtimes/<engine>/<version>/` sehingga pengguna dapat menginstal banyak versi Node.js, Python, Java, dan Go secara berdampingan.
  2. Menambahkan metode `get_installed_engine_versions`, `get_engine_versions`, `set_active_version`, `deactivate_active_version`, dan `uninstall_engine_version`.
  3. Menyempurnakan penanganan ekstraksi arsip Go portable agar folder root `go/` otomatis diekstrak langsung ke folder target versi.

---

## 71. Centralized `RuntimePathHub`: Orkestrasi PATH & 100% Simetri Kartu Versi — SELESAI
- **Lokasi:**
  - `frontend/src/menu/runtimes/RuntimePathHub.tsx`
  - `frontend/src/menu/runtimes/RuntimeEnginePanel.tsx`
  - `frontend/src/menu/runtimes/RuntimeTable.tsx`
- **Masalah:**
  Pada implementasi awal multi-versi, kontrol registrasi PATH dan tombol "Set as Active" tersebar di bagian bawah masing-masing kartu versi lokal. Ini memicu asimetri visual yang membingungkan: kartu versi aktif memiliki toggle PATH, sedangkan kartu versi lain memiliki tombol teks "Set as Active", serta tata letak kartu menjadi tidak konsisten.
- **Solusi:**
  1. **Pemisahan Level 1 & Level 2 UX:**
     Mengekstrak kontrol registrasi PATH dan pemilihan versi aktif ke komponen terpusat **`RuntimePathHub`** di bagian atas halaman (berlaku seragam untuk Card View maupun Table View).
  2. **100% Simetri Kartu Versi:**
     Seluruh kartu versi lokal kini memiliki struktur visual identik: badge status, detail versi/subtools/path, dan footer standar yang hanya berisi dua tombol aksi primer: `[ Buka Folder ]` dan `[ Buka di Terminal ]`. Aksi mutasi (*Set as Active*, *Deactivate*, *Update*, *Uninstall*) dipindahkan secara teratur ke dropdown menu tiga titik.

---

## 72. Integrasi In-Card Contextual Native OS Alert & Eliminasi Warning Banner Redundan — SELESAI
- **Lokasi:**
  - `frontend/src/menu/runtimes/RuntimePathHub.tsx`
  - `frontend/src/menu/runtimes/RuntimeEnginePanel.tsx`
- **Masalah:**
  Ketika runtime native OS terdeteksi, aplikasi merender banner peringatan kuning terpisah (`ExternalWarningBanner`) yang menumpuk di atas konten dan memicu kelelahan visual (*warning fatigue*).
- **Solusi:**
  Menghapus `ExternalWarningBanner` terpisah dan mengintegrasikan callout peringatan amber kontekstual langsung di dalam kartu **`RuntimePathHub`** (`data-testid="path-hub-external-alert"`). Menampilkan versi native terdeteksi, path biner di Windows, dan penjelasan penguncian toggle PATH secara transparan dan terpadu.

---

## 73. Pencemaran Registry Windows Pengembang oleh Pytest & Permanent Autouse Winreg Guard — SELESAI
- **Lokasi:**
  - `tests/conftest.py`
  - `tests/test_services/test_runtimes_manager.py`
  - `tests/test_services/test_service_lifecycles.py`
  - `tests/test_services/test_php.py`
- **Masalah:**
  Ditemukan 9 entri path pengujian unit sementara (seperti `...\pytest-of-Lenovo\pytest-1390\test_install_go_latest0\...`) tersimpan di dalam registry pengguna fisik Windows (`HKCU\Environment\Path`). Hal ini terjadi karena beberapa test service (`install_go`, `start_php`) memanggil fungsi yang memodifikasi registry tanpa melakukan mock terhadap operasi `winreg.SetValueEx`.
- **Solusi:**
  1. Membersihkan seluruh path residu `pytest-` dari `HKCU\Environment\Path` menggunakan skrip Python langsung dan mem-broadcast `WM_SETTINGCHANGE`.
  2. Menambahkan fixture autouse permanen `guard_registry_and_env(monkeypatch)` di `tests/conftest.py` yang mencegat setiap pemanggilan `winreg.SetValueEx`, `winreg.DeleteValue`, dan `winreg.DeleteKey` selama eksekusi test runner, sehingga tidak ada pengujian unit baru apa pun yang dapat memodifikasi registry Windows pengembang.
  3. Memperbaiki mock eksplisit pada `test_runtimes_manager.py`, `test_service_lifecycles.py`, dan `test_php.py`.

---

## 74. Penyelarasan Modul Git: Status Badge Adaptif & In-Card Alert Box Kontekstual — SELESAI
- **Lokasi:**
  - `frontend/src/menu/tools/git/GitComponents.tsx`
  - `frontend/src/locales/en/translation.json` & `frontend/src/locales/id/translation.json`
  - `frontend/tests/menu/tools/git/Main.test.tsx`
- **Masalah:**
  Tampilan kartu Git Core System sebelumnya menggunakan info box kuning yang memotong konten di atas detail versi biner dan belum selaras dengan pola in-card alert dan status badge adaptif yang telah diadopsi oleh modul Runtimes.
- **Solusi:**
  1. Menyelaraskan status badge kartu: menampilkan `Native OS` (`amber`) saat Git terpasang di level OS, `PATH Active` (`emerald`) saat aktif di registry, dan `Isolated` (`primary`) saat berjalan terisolasi.
  2. Menghapus info box lama dan menambahkan in-card alert box terpadu (`data-testid="git-external-alert"`) di bawah toggle registrasi PATH, menampilkan versi Git native, direktori biner, serta alasan penguncian toggle.
  3. Menonaktifkan toggle PATH secara visual dan fungsional saat instalasi native terdeteksi dengan subteks deskripsi pelindung (`tools.git.external_locked`).
  4. Menambahkan translation key `tools.git.external_overview_title` dan `tools.git.external_overview_desc` di kedua file locale.

---

## 75. Flash of Incorrect Theme (FOIT) & Glitch Transisi Tema Saat Restart Aplikasi (WebView2 Private Mode & Skeleton Loading) — SELESAI
- **Lokasi:**
  - `frontend/index.html`
  - `frontend/public/vylo-theme.js` & `frontend/dist/vylo-theme.js`
  - `frontend/src/utils/theme.ts`
  - `frontend/src/main.tsx`
  - `frontend/src/App.tsx`
  - `frontend/src/menu/tools/settings/SettingsModals.tsx`
  - `core/utils/system_utils.py`
  - `core/api.py`
  - `main.py`
  - `frontend/tests/utils/theme.test.ts`
  - `tests/test_main.py`
  - `tests/test_utils/test_system_utils.py`
- **Masalah:**
  Setelah pengguna memilih tema baru (misal: *Gruvbox Dark*, *Tokyo Night*, *Catppuccin*, *XP Luna*, *Darcula*, dll) dan menutup aplikasi, saat aplikasi dibuka kembali (baik dari terminal `python main.py` maupun shortcut desktop), warna komponen skeleton loading (`AppSkeletonLayout`) masih menggunakan palet tema default (`vyloserve-dark`), baru kemudian melompat ke warna tema pilihan setelah antarmuka selesai dimuat. Akar masalah terjadi secara bertingkat:
  1. **WebView2 InPrivate Mode Purge:** `pywebview.start` secara default berjalan dengan `private_mode=True`. Pada backend `edgechromium`, ini mengaktifkan `IsInPrivateModeEnabled=True` pada WebView2 dan membuat direktori cache sementara yang otomatis dimusnahkan saat aplikasi ditutup. Akibatnya, `localStorage` selalu terhapus setiap kali aplikasi ditutup, sehingga `localStorage.getItem('vylo_theme')` selalu mengembalikan `null` saat aplikasi baru dinyalakan.
  2. **Jeda Asinkron IPC vs First Contentful Paint (FCP):** Tanpa cache instan, frontend harus menunggu IPC asinkron `pywebview.api.get_app_settings()` dari backend Python untuk mengetahui tema terpilih. Selama jeda rendering awal, browser mengeksekusi `<AppSkeletonLayout>` dengan warna fallback `vyloserve-dark`.
- **Solusi:**
  1. **Persistensi WebView2 UserDataFolder di `main.py`:** Mematikan mode InPrivate (`private_mode=False`) dan menentukan direktori penyimpanan persisten (`storage_path=os.path.join(get_project_root(), 'data', 'webview')`). Hal ini menjamin `localStorage`, cookies, dan cache WebView2 tersimpan permanen lintas restart aplikasi.
  2. **Dual-Layer Bootstrap File (`vylo-theme.js`):** Menambahkan fungsi `sync_theme_bootstrap_file(theme)` di `core/utils/system_utils.py` yang menuliskan `window.__VYLO_INITIAL_THEME__ = "<theme>";` secara langsung ke file statis `frontend/public/vylo-theme.js` dan `frontend/dist/vylo-theme.js`. Fungsi ini dipanggil di dua titik krusial:
     - Saat user mengganti tema (`api.save_app_settings` di `core/api.py`).
     - Saat aplikasi pertama kali di-boot di `main.py` sebelum jendela `webview.create_window` dibuat.
  3. **Pemuatan Sinkron di `<head>` `index.html`:** Memuat `<script src="./vylo-theme.js"></script>` secara sinkron di `<head>`. Skrip inline di `<head>` kemudian memprioritaskan `window.__VYLO_INITIAL_THEME__` disusul `localStorage.getItem('vylo_theme')`, lalu menetapkan atribut `document.documentElement.dataset.theme` dan toggle kelas `dark` pada 0 milidetik sebelum DOM mulai diparsing.
  4. **Frontend Theme Pre-Mount di `theme.ts` & `main.tsx`:** Mengoptimalkan `getCachedTheme()` untuk membaca `window.__VYLO_INITIAL_THEME__` sebelum `localStorage`, serta mengeksekusi `applyTheme(getCachedTheme())` sebelum React me-mount komponen root di `main.tsx`.
  5. **Window Background & Titlebar Synchronization di `main.py`:** Mengimplementasikan helper `get_saved_theme()` dan `get_theme_bg_color()` di `main.py` yang membaca `data/settings.json` secara sinkron agar jendela native OS memiliki background awal yang tepat (termasuk `#f4f2e8` untuk *XP Luna Light*).
  6. **Unit Tests Komprehensif:** Menambahkan pengujian di `theme.test.ts` (verifikasi window state priority, fallback, dan error tolerance), `test_system_utils.py` (verifikasi penulisan target file bootstrap), dan `test_main.py` (verifikasi `get_saved_theme`, sinkronisasi tema saat boot, serta argumen `private_mode=False` dan `storage_path` pada `webview.start`).

---

## 76. Celah Keamanan Path Traversal pada Markdown Viewer Service & Standarisasi UI/UX Seluruh Modul Utilitas — SELESAI
- **Lokasi:**
  - `core/services/markdown_viewer.py`
  - `frontend/src/menu/tools/markdown-viewer/Main.tsx`
  - `frontend/src/menu/tools/markdown-viewer/FolderTreeView.tsx`
  - `frontend/src/menu/tools/markdown-viewer/MarkdownRenderer.tsx`
  - `frontend/src/menu/tools/qr-generator/Main.tsx`
  - `frontend/src/menu/tools/base64-encode-decode/Main.tsx`
  - `frontend/src/menu/tools/url-encode-decode/Main.tsx`
  - `frontend/src/locales/en/translation.json` & `frontend/src/locales/id/translation.json`
  - `tests/test_services/test_markdown_viewer.py`
  - `frontend/tests/menu/tools/markdown-viewer/Main.test.tsx`
  - `frontend/tests/menu/tools/qr-generator/Main.test.tsx`
  - `frontend/tests/menu/tools/base64-encode-decode/Main.test.tsx`
  - `frontend/tests/menu/tools/url-encode-decode/Main.test.tsx`
- **Masalah:**
  1. **Keamanan Backend (Path Traversal):** Metode `read_markdown_file` dan `get_local_media_base64` di `core/services/markdown_viewer.py` sebelumnya tidak memverifikasi apakah `file_path` yang diminta oleh frontend berada di dalam direktori dokumentasi root yang sedang dibuka (`current_root`). Eksploitasi path traversal (`../`) memungkinkan pembacaan berkas arbitrer di luar direktori dokumentasi (pelanggaran Aturan 12 `AGENTS.md`).
  2. **Inkonsistensi UI/UX Antar Utilitas:** Empat modul utilitas (`qr-generator`, `base64-encode-decode`, `url-encode-decode`, `markdown-viewer`) memiliki tata letak yang sangat berbeda:
     - QR Generator memakai dropdown untuk memilih tipe konten alih-alih tab/segmented control standar, tidak memiliki tombol salin gambar ke clipboard, tidak memiliki pemilih tingkat koreksi error (ECC), dan kontrol form belum mematuhi Aturan 6 (`htmlFor`/`id` association).
     - Base64 belum mendukung URL-Safe encoding RFC 4648, line wrapping MIME, drag-and-drop file langsung ke textarea, dan unduh binary file.
     - URL Encode/Decode tidak membedakan scope encoding (`encodeURI` vs `encodeURIComponent`), tidak mendukung mode spasi `%20` vs `+`, dan tidak memiliki editor parameter query dua arah (two-way interactive table).
     - Markdown Viewer memiliki tombol light/dark lokal yang bentrok dengan 15 sistem tema global aplikasi, tidak memiliki pencarian pada pohon berkas (file tree search/filter), tidak memiliki ringkasan statistik baca (word count & reading time), serta tidak memiliki riwayat folder terakhir (recent folders).
- **Solusi:**
  1. **Path Traversal Protection di Backend:** Menambahkan validasi `self.current_root` dan metode `_is_safe_path(target_path)` pada `MarkdownViewerManager` menggunakan `os.path.commonpath([real_root, real_target]) == real_root`. Jika path di luar root diminta, kembalikan status error dengan translation key `backend.error.path_traversal`.
  2. **Penyeragaman Tata Letak & Toolbar Standar:**
     - Semua utilitas mengadopsi layout grid 12-kolom responsif (split 7:5 pada desktop) dan tab bar standar aplikasi `<Tabs>`.
     - Toolbar kartu input terstandarisasi dengan tombol aksi cepat: *Sample* (`auto_fix_high`), *Paste* (`content_paste`), dan *Clear* (`clear`).
     - Kartu output terstandarisasi dengan penghitung karakter/byte, pratinjau langsung, dan tombol aksi salin/unduh.
  3. **Fitur Baru QR Code Generator:** Menambahkan tab segmented (URL, Teks, Wi-Fi, Email, vCard 3.0, SMS), pemilih Error Correction Level (ECC L/M/Q/H), salin gambar langsung ke Clipboard (`navigator.clipboard.write([new ClipboardItem(...)])`), preset contoh data, dan penyelarasan a11y label `htmlFor`/`id` 100%.
  4. **Fitur Baru Base64:** Menambahkan mode URL-Safe RFC 4648 (`-`/`_`), pemformatan Line Wrapping (tanpa wrap, 64 karakter MIME, 76 karakter), unduh decoded binary file melalui bridge desktop `save_base64_file`, dan drag-and-drop berkas langsung ke textarea input.
  5. **Fitur Baru URL Encode/Decode:** Menambahkan toggle Scope (`component` vs `full`), mode encoding spasi (`%20` vs `+`), dan Tabel Interaktif Parameter Query yang mendukung penambahan, pengeditan dua arah secara langsung (live URL sync), dan penghapusan parameter URL.
  6. **Fitur Baru Markdown Viewer:** Sinkronisasi otomatis dengan 15 tema global melalui MutationObserver DOM, filter pencarian instan pada pohon berkas di `FolderTreeView`, ekstraksi Outline / Daftar Isi (TOC) dinamis dengan smooth scroll anchor jump, kartu riwayat folder terakhir (`localStorage`), serta statistik baca (kata dan estimasi menit membaca).
  7. **Verifikasi Tes Menyeluruh:** Seluruh 215 tes vitest tools frontend, 19 tes pytest backend markdown viewer, tes paritas i18n dua arah, dan pengecekan build produksi TypeScript berhasil lulus 100% tanpa regresi.

## 77. Simplifikasi Antarmuka Modul QR Generator & Base64 Converter — SELESAI
- **Lokasi:**
  - `frontend/src/components/CompactFileDropzone.tsx` (Komponen baru)
  - `frontend/src/menu/tools/base64-encode-decode/Main.tsx`
  - `frontend/src/menu/tools/qr-generator/Main.tsx`
  - `frontend/src/locales/en/translation.json` & `frontend/src/locales/id/translation.json`
  - `frontend/tests/components/CompactFileDropzone.test.tsx` (Test suite baru)
  - `frontend/tests/menu/tools/base64-encode-decode/Main.test.tsx`
  - `frontend/tests/menu/tools/qr-generator/Main.test.tsx`
- **Masalah:**
  1. *Fatik Keputusan pada QR Code Generator (Hick's Law):* Pemisahan 6 tab teratas (URL, Teks Bebas, Wi-Fi, Email, vCard, SMS) terlalu granular dan memecah alur pikir pengguna. Input URL pada dasarnya adalah string teks biasa. Selain itu, susunan vertikal 3 kartu di kolom kiri (Data Konten, Desain Visual, Sisipkan Logo) menimbulkan fatik gulir vertikal (~40% tinggi layar terbuang) dan membuat halaman terasa tidak seimbang dengan kartu Live Preview di kolom kanan.
  2. *Friksi Mode Biner/Teks pada Base64:* Penggunaan toggle biner [Text Input] vs [File Input] memutus alur pengguna karena mengetik teks dan menyeret berkas seharusnya dapat dilakukan secara serentak tanpa saling menghapus teks sebelumnya atau beralih tampilan. Selain itu, mode Decode sebelumnya tidak memiliki fasilitas unggah berkas `.b64` / teks encoded.
  3. *Duplikasi Kode Pengunggah Berkas:* Kode upload berkas di Base64 dan input logo di QR Generator menggunakan elemen input file native yang tidak seragam dan belum memiliki komponen dropzone visual bersama yang terisolasi dan dapat diuji.
- **Solusi:**
  1. *Ekstraksi Komponen Bersama `CompactFileDropzone`:* Membuat komponen dropzone serbaguna dengan dua varian (standar vertikal untuk Base64 dan horizontal ringkas untuk Logo QR), dilengkapi penanganan drag-and-drop, validasi tipe/ukuran, badge file terlampir, tombol hapus (X), dan pemenuhan aksesibilitas `id`/`htmlFor` Aturan 6.
  2. *Konsolidasi 3 Kategori Tab pada QR Generator:* Menyederhanakan 6 tab menjadi 3 kategori tingkat atas yang intuitif (`text_url`, `wifi`, `contact` dengan sub-pill vCard/Email/SMS). Tab `text_url` memiliki deteksi otomatis format URL dengan badge indikator `tools.qr.url_detected`.
  3. *Penyatuan Kartu Desain & Logo QR:* Menggabungkan Card 2 (*Visual Design*) dan Card 3 (*Insert Logo*) menjadi 1 kartu seimbang 2-kolom (*Appearance & Logo*), memangkas ~250px tinggi vertikal dan menghadirkan tata letak proporsional berdampingan dengan Live Preview di desktop.
  4. *Universal Dual-Input Area pada Base64:* Mengeliminasi toggle pemisah Text/File dan menghadirkan input universal di mana pengguna dapat mengetik teks atau menyeret berkas kapan saja, baik pada mode Encode maupun Decode. Pengaturan URL-Safe dan Line Wrap diintegrasikan rapi ke toolbar kartu input.
  5. *Paritas i18n Dua Arah & Verifikasi Uji:* Seluruh translation key baru terdaftar serentak di `en` dan `id`, 213 pengujian unit tools vitest lulus 100%, 5 pengujian unit `CompactFileDropzone` lulus 100%, 62 pengujian pytest backend lulus, dan build produksi TypeScript bersih tanpa peringatan.

## 78. Glitch Tampilan Outline pada Markdown Viewer saat Jumlah Heading Besar (> 60) — SELESAI
- **Lokasi:**
  - `frontend/src/menu/tools/markdown-viewer/Main.tsx`
  - `frontend/src/menu/tools/markdown-viewer/MarkdownRenderer.tsx`
  - `frontend/src/locales/en/translation.json` & `frontend/src/locales/id/translation.json`
  - `frontend/tests/menu/tools/markdown-viewer/Main.test.tsx`
- **Masalah:**
  1. *CSS Flexbox Collapse Bug (Text Smudge / Overlap):* Tombol item heading outline berada di dalam flex container berkolom (`flex flex-col gap-1 max-h-56 overflow-y-auto`). Tombol tersebut menerapkan class Tailwind `truncate`, yang menerapkan `overflow: hidden`. Sesuai spesifikasi W3C CSS Flexible Box Layout Module Level 1 §4.5, elemen flex dengan `overflow` selain `visible` memiliki ukuran minimum otomatis `min-height: 0`. Karena tombol tidak memiliki `shrink-0` (`flex-shrink: 0`), saat jumlah heading banyak (misal > 60), total tinggi konten (~1500px) jauh melebihi batas `max-h-56` (224px). Alih-alih membuat scrollbar vertikal, browser Edge WebView2/Blink mengecilkan (*shrink*) ke-60 tombol secara serentak menjadi masing-masing ~3.7px tinggi. Akibatnya, baris-baris teks heading bertumpuk dan saling tumpang tindih (*overlap*) menjadi coretan yang sama sekali tidak terbaca, dan kontainer tidak dapat di-scroll karena tinggi total yang telah diciutkan muat di dalam 224px. Sebaliknya, saat jumlah heading sedikit (misal 3), total tinggi (< 80px) tidak memicu negative space pada flexbox sehingga terlihat normal.
  2. *Code Block Contamination:* Ekstraksi heading sebelumnya memindai baris markdown dengan regex tanpa mengecualikan blok kode (```` ``` ```` / `~~~`). Akibatnya, baris komentar Python/Bash/Shell (`# ...`) di dalam blok kode ikut terdaftar sebagai heading palsu pada outline, membuat jumlah outline membengkak secara tidak wajar.
  3. *Ketiadaan Filter & Scroll Offset:* Ketika dokumen memiliki puluhan heading, tinggi kontainer 224px terlalu sempit dan tidak ada kolom pencarian cepat untuk melompat ke seksi tertentu, serta loncatan anchor tidak memiliki margin atas (`scroll-mt`).
- **Solusi:**
  1. *Eliminasi Flexbox Shrink:* Menambahkan `shrink-0 w-full` pada setiap tombol heading outline dan memindahkan class `truncate` ke elemen teks internal (`<span>`), sehingga tombol mempertahankan tinggi minimum alami (~28px) dan kontainer memunculkan scrollbar vertikal yang mulus.
  2. *Exclusion Code Block:* Menambahkan pelacakan state `inCodeBlock` pada parser regex heading untuk mengabaikan seluruh baris komentar di dalam blok kode.
  3. *Search/Filter Bar Outline:* Menambahkan kolom filter pencarian instan pada outline ketika jumlah heading > 8 dengan indikator pencocokan real-time (misal `1/65`), pembersihan filter instan (X), dan pesan fallback jika tidak ada judul yang cocok.
  4. *Visual Hierarchy & Scroll Comfort:* Menambahkan lencana level heading (`H1`, `H2`, `H3`), menambah kapasitas ketinggian (`max-h-72 sm:max-h-84`), serta menyematkan `scroll-mt-6` pada elemen heading di `MarkdownRenderer.tsx` agar perpindahan smooth scroll menyisakan jarak baca yang lega di bawah header.
  5. *Unit Testing & i18n Parity:* Menambahkan unit test komprehensif di `Main.test.tsx` untuk dokumen ber-heading 60+ dengan pengecekan `shrink-0` dan pengabaian komentar blok kode, memastikan seluruh tes lulus 100%.

## 79. Markdown Viewer: Kebocoran Tag Metadata RAG `<!-- section:... -->`, Menu Klik Kanan Salin Teks Seleksi, Gap Penjajaran Toolbar (< 1233px), & Optimasi Performa Resize — SELESAI
- **Lokasi:**
  - `frontend/src/components/AppInterceptor.tsx`
  - `frontend/src/menu/tools/markdown-viewer/MarkdownRenderer.tsx`
  - `frontend/src/menu/tools/markdown-viewer/FolderTreeView.tsx`
  - `frontend/src/menu/tools/markdown-viewer/Main.tsx`
  - `frontend/src/locales/en/translation.json` & `frontend/src/locales/id/translation.json`
  - `frontend/tests/components/AppInterceptor.test.tsx`
  - `frontend/tests/menu/tools/markdown-viewer/MarkdownRenderer.test.tsx`
  - `frontend/tests/menu/tools/markdown-viewer/Main.test.tsx`
- **Masalah:**
  1. *Kebocoran Tag Komentar HTML RAG (`<!-- section:... -->`):* Pada dokumen panduan (seperti `docs/user_guide.md`), terdapat baris metadata seperti `<!-- section: getting-started, module: general, tags: [...] -->`. Tag ini bukanlah kesalahan penulisan dokumen, melainkan metadata indeks RAG (Retrieval-Augmented Generation) yang digunakan backend AI Assistant (`core/services/ai_assistant.py` pada class `DocRetriever._parse_sections`). Format komentar HTML (`<!-- ... -->`) sengaja dipilih agar machine-readable bagi parser backend namun invisible bagi pembaca manusia di viewer Markdown standar. Namun, karena `ReactMarkdown` secara default mematikan HTML parsing demi keamanan (XSS protection), tag komentar HTML di luar code block diperlakukan sebagai teks biasa dan bocor ke layar sebagai raw text.
  2. *Ketiadaan Menu Konteks Klik Kanan untuk Blok Kalimat & Collapse Seleksi pada Chromium:* Komponen `GlobalAppInterceptor` sebelumnya memanggil `e.preventDefault()` pada event `contextmenu` global dan hanya memunculkan menu salin jika target klik berada di dalam `.vylo-log-area`. Akibatnya, ketika pengguna melakukan *text block* (menyeleksi kalimat atau kata) pada Markdown Viewer maupun area dokumen lainnya, klik kanan tidak memunculkan opsi "Salin" (*Copy*) sama sekali. Selain itu, pada WebView2/Chromium, event `mousedown` klik kanan (button 2) dapat membatalkan atau meng-collapse seleksi DOM sebelum event `contextmenu` sempat membaca string seleksi.
  3. *Glitch Tata Letak & Gap Offset Toolbar Top Bar pada Layar < 1233px:* Baris atas dokumen (*Document Top Bar*) yang memuat judul berkas, statistik kata, estimasi waktu baca, tombol salin markdown, tombol outline, dan tombol switch tema sebelumnya menggunakan `flex flex-wrap items-center justify-between`. Pada lebar layar < 1233px (atau ketika sidebar terbuka), ruang horizontal berkurang sehingga tombol-tombol aksi terdorong sebagian ke bawah secara canggung. Ketika baris dipindahkan ke bawah, muncul gap indentasi horizontal karena tombol aksi pertama (`Button`) memiliki padding default `px-3` (12px), sehingga ikon tombol terlihat tidak rata kiri (tidak sejajar vertikal) dengan ikon judul dokumen di baris atasnya.
  4. *Lag & Stutter Performa saat Resizing Jendela:* Pada modul Markdown Viewer, saat jendela aplikasi di-resize (diubah ukurannya), UI mengalami stutter/lag berat. Penyebab utamanya adalah kontainer TOC menerapkan utility CSS `transition-all` yang memaksa browser me-recalculate style dan layout reflow ribuan node AST Markdown secara terus menerus selama resize, dikombinasikan dengan ketiadaan memoization (`React.memo`) pada komponen-komponen berat seperti `MarkdownRenderer`, `MermaidBlock`, `MarkdownPre`, dan `FolderTreeView`/`TreeItem`.
- **Solusi:**
  1. *Penyaringan Komentar HTML Bertarget (`stripHtmlComments`):* Mengembangkan parser pembersih komentar HTML multi-baris dan sebaris pada fase preprocessing di `MarkdownRenderer.tsx`. Parser ini melacak status code fence (```` ``` ```` dan `~~~`) sehingga seluruh komentar HTML di luar blok kode dibersihkan tuntas dari DOM, sementara komentar HTML di dalam blok kode (misalnya contoh markup HTML/XML) tetap dipertahankan 100% tanpa modifikasi.
  2. *Menu Konteks Klik Kanan Universal untuk Seleksi Teks & Persistent Selection Ref:* Memperbarui `GlobalAppInterceptor.tsx` dengan listener `selectionchange` pada `document` yang menyelaraskan `savedSelectionRef.current` secara real-time agar seleksi teks tidak pernah hilang akibat mousedown collapse. Ketika pengguna mem-blok kalimat atau teks di area manapun (termasuk Markdown Viewer) dan melakukan klik kanan, menu pop-up konteks "Salin Teks" (`components.interceptor.copy_selection_btn`) muncul secara presisi pada koordinat kursor, menyalin teks terpilih ke clipboard (dengan fallback `document.execCommand`), dan memunculkan notifikasi toast konfirmasi. Jika tidak ada teks yang diblok dan klik kanan dilakukan pada area log, menu tetap menampilkan "Salin Teks Log" secara konsisten.
  3. *Layout Responsif & Penjajaran Rata Kiri Presisi (< 1233px):* Mengonfigurasi Document Top Bar di `Main.tsx` dengan tata letak adaptif `flex flex-col min-[1233px]:flex-row min-[1233px]:items-center justify-between`. Pada lebar layar < 1233px, baris tombol aksi (Salin Markdown, Outline, dan Pengalih Tema) secara otomatis berpindah ke baris baru di bawah judul dokumen (`w-full`) dengan koreksi offset `-ml-2.5 min-[1233px]:ml-0` dan `gap-2.5 min-[1233px]:gap-3`. Hal ini membuat ikon tombol Salin Markdown berada persis sejajar vertikal di bawah ikon judul berkas tanpa gap.
  4. *Optimasi Performa Resizing & Pohon Komponen:* Mengganti `transition-all` pada kontainer TOC dengan `transition-colors` untuk menghentikan layout thrashing saat window resizing. Membungkus `FolderTreeView`, `TreeItem`, `MarkdownRenderer`, `MermaidBlock`, dan `MarkdownPre` dengan `React.memo`, serta me-memoize seluruh handler aksi (`handleLinkClick`, `handleFileClick`, `handleCloseFolder`, `handleCopyDoc`, `handleJumpToHeading`) dengan `useCallback`.
  5. *Kartu Blok Kode dengan Tombol Salin Mandiri (`MarkdownPre`):* Menggantikan tag `<pre>` standar dengan kontainer kartu kode interaktif (`MarkdownPre`). Kontainer ini menyajikan header gelap elegan dengan lencana bahasa (misal `JAVASCRIPT`, `PYTHON`, `BASH`, `CODE`) dan tombol salin snippet kode (`tools.docs_reader.copy_code`) dengan status feedback visual instan (`tools.docs_reader.copied`).
  6. *Pengujian Menyeluruh & Paritas i18n:* Menambahkan unit test di `AppInterceptor.test.tsx` (menu konteks untuk seleksi teks pada dokumen), `MarkdownRenderer.test.tsx` (pembersihan komentar RAG dan tombol copy code), serta `Main.test.tsx` (verifikasi breakpoint responsif < 1233px, alignment gap, dan tombol copy markdown). Seluruh 252 tes unit komponen, 25 tes vitest markdown viewer, tes paritas i18n, 20 tes pytest backend, dan build produksi TypeScript lulus 100%.

## 80. Optimasi Performa Window Resize: Eliminasi Layout Thrashing CSS (`transition-all`), ConPTY IPC Throttling, W3C CSS Containment & Native WinForms Frame Throttling Tanpa Mematikan Animasi CSS — SELESAI
- **Lokasi:**
  - `frontend/src/components/Card.tsx`
  - `frontend/src/components/Sidebar.tsx`
  - `frontend/src/components/Modal.tsx`
  - `frontend/src/components/ProgressBar.tsx`
  - `frontend/src/components/ToggleSwitch.tsx`
  - `frontend/src/components/DataTable.tsx`
  - `frontend/src/components/FilterChips.tsx`
  - `frontend/src/components/ViewModeToggle.tsx`
  - `frontend/src/components/ServiceToggleButton.tsx`
  - `frontend/src/components/CompactFileDropzone.tsx`
  - `frontend/src/components/NotificationBell.tsx`
  - `frontend/src/components/Select.tsx`
  - `frontend/src/menu/dashboard/components/GlobalControlPanel.tsx`
  - `frontend/src/menu/dashboard/components/RecentProjectsSection.tsx`
  - `frontend/src/menu/apache/Main.tsx`
  - `frontend/src/menu/php/Main.tsx`
  - `frontend/src/menu/php/Settings.tsx`
  - `frontend/src/menu/projects/Main.tsx`
  - `frontend/src/menu/projects/NewProject.tsx`
  - `frontend/src/menu/projects/ProjectCard.tsx`
  - `frontend/src/menu/projects/ProjectTable.tsx`
  - `frontend/src/menu/runtimes/InstallJava.tsx`
  - `frontend/src/menu/runtimes/InstallNode.tsx`
  - `frontend/src/menu/runtimes/InstallPython.tsx`
  - `frontend/src/menu/runtimes/RuntimeEnginePanel.tsx`
  - `frontend/src/menu/tools/ai-assistant/Main.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiActionCard.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiChatInput.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiFloatingWidget.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiSuggestionChips.tsx`
  - `frontend/src/menu/tools/git/GitComponents.tsx`
  - `frontend/src/menu/tools/qr-generator/Main.tsx`
  - `frontend/src/menu/tools/settings/SettingsModals.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalConfigModal.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalEnvModal.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalSettingsModal.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalPresetsMenu.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalTabBar.tsx`
  - `frontend/src/menu/tools/terminal/components/TerminalInstance.tsx`
  - `frontend/src/menu/tools/tunnels/TunnelsComponents.tsx`
  - `frontend/src/menu/tools/tunnels/TunnelsInstallModal.tsx`
  - `frontend/src/index.css`
  - `frontend/src/App.tsx`
  - `main.py`
  - `tests/test_main.py`
- **Masalah:**
  1. *Forced Reflow & Layout Thrashing akibat `transition-all` Global:* Pada seluruh aplikasi, utility Tailwind CSS `transition-all` diterapkan secara bebas pada kontainer struktural utama (seperti `Card`, `Sidebar`, modal overlay/dialog, `GlobalControlPanel`, form input collapse, dan tombol-tombol modul). Saat pengguna melakukan drag resize pada jendela aplikasi, engine Chromium WebView2 memicu kalkulasi ulang style (*forced reflow/layout*) pada setiap perubahan ukuran piksel untuk semua properti geometris (`width`, `height`, `padding`, `margin`, `box-shadow`, dll). Pada layout lebar dan kompleks dengan puluhan elemen bersarang, hal ini menyebabkan CPU spike dan visual stuttering/lag yang sangat terasa saat memperbesar atau memperkecil jendela.
  2. *ConPTY Pseudoconsole IPC Flooding saat Window Resizing:* Pada modul Terminal, callback `ResizeObserver` memanggil `fitAddon.fit()` dan langsung mengeksekusi panggilan IPC `api.resize_terminal(sessionId, cols, rows)` secara sinkron tanpa jeda/debounce pada setiap perubahan fraksi dimensi container. Selama drag window resize (yang dapat menembakkan puluhan event per detik), antrean IPC backend Python ke Windows ConPTY pseudoconsole (`ptyprocess` / `winpty`) mengalami saturasi thread lock contention (`TerminalManager._lock`), menyebabkan bottleneck berat di proses Python dan UI freeze sekilas pada xterm.js.
  3. *Unthrottled `window.addEventListener('resize')` pada Pop-up & Dropdown Floating:* Sejumlah komponen portal dan pop-up mengambang (`NotificationBell`, `Select`, `TerminalTabBar`, `TerminalPresetsMenu`) memasang listener event `resize` pada `window` untuk memperbarui koordinat posisi (`updatePosition`). Panggilan `getBoundingClientRect()` yang dieksekusi terus-menerus tanpa pembatas frame menyebabkan style recalculation berulang-ulang di tengah proses rendering browser.
  4. *Saturasi Message Pump Win32 & Synchronous COM IPC `put_Bounds` saat Drag Frame Jendela:* Ketika pengguna melakukan drag resize pada border native jendela Windows, Windows masuk ke modal sizing loop (`WM_ENTERSIZEMOVE` / `WM_SIZING`). Kontrol WebView2 di WinForms terpasang dengan `Dock = DockStyle.Fill`, memicu panggilan COM sinkron `ICoreWebView2Controller::put_Bounds()` di setiap piksel pergeseran mouse (100-200 kali per detik). Panggilan COM sinkron ini memblokir main UI thread Windows, sehingga kursor mouse bergerak mendahului border jendela dan menimbulkan delay/stutter fisik yang berat.
- **Solusi:**
  1. *Eliminasi Total `transition-all` & Pergantian ke Transisi Bertarget:* Menghapus 100% kemunculan utility `transition-all` di seluruh source code frontend (`frontend/src/`). Menggantikannya dengan transisi spesifik yang GPU-friendly dan tidak memicu layout reflow:
     - Efek warna/tema: `transition-colors` (atau `transition-[colors,border-color]`).
     - Efek interaksi hover/press: `transition-[transform,colors]` atau `transition-transform`.
     - Efek shadow: `transition-shadow`.
     - Efek modal/overlay dan visibility: `transition-[opacity,visibility]`.
     - Indikator progress bar: `transition-[width] ease-out`.
     - Accordion/collapse expand: `transition-[max-height,opacity]` atau `transition-[max-width,opacity]`.
     - Sidebar container width: `transition-[width,transform]`.
  2. *Pemisahan Render Fit & ConPTY Debouncing pada `TerminalInstance.tsx`:*
     - Membungkus kalkulasi visual `fitAddon.fit()` di dalam `requestAnimationFrame` dengan guard status frame (`isRafScheduledRef`), membatasi eksekusi layout xterm.js maksimal 1 kali per vsync frame (60/120 Hz).
     - Menerapkan debouncing 100ms dengan trailing edge untuk IPC backend `api.resize_terminal()`, sehingga ConPTY Windows pseudoconsole hanya menerima pembaruan ukuran baris/kolom ketika gerakan resize pengguna telah stabil atau selesai, menghapus thread contention sepenuhnya.
     - Membersihkan seluruh timer rAF dan timeout secara aman saat unmount komponen (`cleanup`).
  3. *Throttling Event Listener Viewport via `requestAnimationFrame`:* Membungkus fungsi `updatePosition` pada event listener `resize` di `NotificationBell`, `Select`, `TerminalTabBar`, dan `TerminalPresetsMenu` dengan rAF throttling. Hal ini memastikan pembacaan `getBoundingClientRect()` dan penyesuaian posisi floating dropdown hanya berjalan satu kali per animation frame.
  4. *Direct GPU Painting, Eliminasi GDI+ DoubleBuffering & Pemeliharaan Animasi CSS Live (`main.py`):*
     - Menghapus penggunaan `self.SuspendLayout()` dan throttling layout form pada saat resizing. Penangguhan layout (`SuspendLayout`) sebelumnya menyebabkan WinForms menghentikan *paint dispatching* ke kontrol anak, yang memicu Chromium menahan (*pause*) loop `requestAnimationFrame` dan timer animasi CSS selama mouse bergerak. Tanpa `SuspendLayout`, seluruh animasi CSS, keyframe spinner, dan transisi UI tetap hidup dan berputar 100% *live* saat jendela di-drag.
     - Mematikan `self.DoubleBuffered = False` pada `BrowserForm`. Pada WinForms, `DoubleBuffered = True` memaksa Form mengalokasikan bitmap GDI+ CPU berukuran penuh yang berbenturan dengan DirectX DirectComposition swapchain milik WebView2 dan memicu lonjakan penggunaan CPU.
     - Menyetel style WinForms host secara selektif:
       ```python
       self.SetStyle(cs.AllPaintingInWmPaint, True)
       ```
       Hal ini mengabaikan `WM_ERASEBKGND` dan mengurangi flicker tanpa mematikan `UserPaint` bawaan WinForms (`UserPaint=True`). CATATAN PENTING: `UserPaint=False` atau `Opaque=True` dilarang disetel di sini karena membatalkan lukisan `self.BackColor` tema gelap WinForms dan memicu Windows `DefWindowProc` melukis kuas `COLOR_WINDOW` (putih polos), yang sempat menimbulkan regresi *Flash of White* (FOIT) selama 100–300ms saat startup.
     - Untuk evaluasi masa depan bila antarmuka bertambah kompleks dan limitasi jembatan COM WinForms membutuhkan fluiditas 144Hz selevel aplikasi native/VS Code, roadmap migrasi shell desktop ke **Electron + Python Sidecar Architecture** telah didokumentasikan di `docs/architecture_and_flow.md` §13.
  5. *Akselerasi Grafis Chromium & Eliminasi Occlusion Stall Tanpa Mematikan Animasi CSS:*
     - Mengabaikan pendekatan penonaktifan CSS (`transition: none !important` / `html.is-resizing`) agar seluruh animasi antarmuka, hover button, badge, dan transisi UI tetap hidup dan interaktif 100% setiap saat.
     - Menyetel flag hardware acceleration Chromium via `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`:
       `--enable-gpu-rasterization --ignore-gpu-blocklist --enable-zero-copy --disable-features=CalculateNativeWinOcclusion`.
       Flag `--disable-features=CalculateNativeWinOcclusion` secara khusus menghentikan algoritma kalkulasi oklusi native Windows di Chromium yang sering menyebabkan render stall dan stutter ketika jendela di-drag/di-resize pada wrapper desktop.
  6. *Pengujian & Verifikasi Menyeluruh:* Seluruh 252 tes unit komponen (`tests/components/`), 15 tes terminal vitest, 569 tes modul menu (`tests/menu/`), tes paritas i18n (`tests/i18n.test.ts`), 67 tes backend pytest (`test_main.py`, `test_terminal.py`, `test_i18n_keys.py`), serta build produksi TypeScript (`tsc -b && vite build`) lulus 100% tanpa error maupun regresi.

## 81. Modal Viewport Trapping Akibat CSS Containment & Diskoneksi Warna Header/Startup Tema Baru — SELESAI
- **Lokasi:**
  - `frontend/src/App.tsx`
  - `frontend/src/index.css`
  - `core/utils/system_utils.py`
  - `tests/test_utils/test_system_utils.py`
- **Masalah:**
  1. *Modal Terperangkap di Area Konten (`fixed inset-0` Viewport Clipping):* Pada pengujian sebelumnya, utility `.contain-content { contain: content; }` diterapkan pada kontainer scrollable utama di `App.tsx`. Sesuai spesifikasi W3C CSS Containment, `contain: content` (yang mencakup `contain: paint`) menciptakan *containing block* baru bagi seluruh elemen turunan berposisi `position: fixed`. Akibatnya, seluruh modal aplikasi (`<Modal>` di `Modal.tsx`, modal settings, form wizard, alert dialog, dsb.) yang menggunakan `fixed inset-0 z-[100]` terperangkap di dalam area konten utama (terjepit di antara sidebar navigasi dan panel log) dan gagal menutupi seluruh layar viewport.
  2. *Inkonsistensi Warna Header (Titlebar DWM) & Background Startup pada 4 Tema Baru:* Pada 4 preset tema baru (`tokyo-night-dark`, `gruvbox-dark`, `xp-zune-dark`, `catppuccin-dark`), nilai `"bg"` pada `THEME_TITLEBAR_CONFIGS` di `system_utils.py` menggunakan warna `slate-950` yang lebih gelap daripada warna latar kanvas aplikasi (`slate-900`). Hal ini menciptakan diskoneksi kontras visual: titlebar jendela native Windows dan warna kanvas awal saat aplikasi dibuka lebih gelap dibanding warna antarmuka aplikasi, berbeda dari tema-tema sebelumnya (`vyloserve-dark`, `darcula-dark`, `solarized-dark`, `monokai-dark`, `dracula-dark`, `nord-dark`) yang selalu 100% identik dengan warna latar aplikasi.
- **Solusi:**
  1. *Eliminasi `contain-content` dari Layout App & CSS:* Menghapus kelas `contain-content` dari elemen pembungkus utama di `App.tsx` dan menghapus definisinya dari `index.css`. Seluruh modal aplikasi kini kembali menutupi seluruh viewport jendela secara penuh di atas Sidebar, HeaderMobile, dan LogsPanel.
  2. *Penyelarasan Palet Header & Startup Tema Baru:*
     - Di `core/utils/system_utils.py`, menyelaraskan nilai `"bg"` pada `THEME_TITLEBAR_CONFIGS` agar identik dengan warna kanvas aplikasi (`slate-900`):
       - `tokyo-night-dark`: `"bg": "#1a1b26"` (sebelumnya `#16161e`)
       - `gruvbox-dark`: `"bg": "#282828"` (sebelumnya `#1d2021`)
       - `xp-zune-dark`: `"bg": "#1e1e21"` (sebelumnya `#1b1b1d`)
       - `catppuccin-dark`: `"bg": "#1e1e2e"` (sebelumnya `#181825`)
     - Di `frontend/src/index.css`, menyelaraskan `--theme-slate-900` pada `catppuccin-dark` ke `#1e1e2e` (Catppuccin Mocha Base, sesuai dengan swatch di pengaturan) dan `--theme-slate-800` ke `#313244` (Surface0 untuk border).
  3. *Pembaruan Unit Test & Verifikasi:* Memperbarui nilai ekspektasi pada `test_get_theme_titlebar_palette_presets` di `tests/test_utils/test_system_utils.py`. Seluruh 93 tes pytest backend, 38 tes vitest Modal/Sidebar, tes paritas i18n, serta build produksi TypeScript/Vite lulus 100% tanpa error. Format baris LF murni (`\n`) terjaga pada semua berkas.
## 82. Glitch Animasi Fade-In Modal Pertama Kali, Visibilitas Floating AI, & Persistensi Status Maximized/View Mode — SELESAI
- **Lokasi:**
  - `frontend/src/components/Modal.tsx`
  - `frontend/src/menu/tools/ai-assistant/components/AiFloatingWidget.tsx`
  - `frontend/src/context/AiContext.tsx`
  - `frontend/src/menu/tools/settings/SettingsModals.tsx`
  - `frontend/src/hooks/usePersistedViewMode.ts`
  - `frontend/src/menu/projects/Main.tsx`
  - `frontend/src/menu/database/Main.tsx`
  - `frontend/src/menu/php/Main.tsx`
  - `frontend/src/context/RuntimesContext.tsx`
  - `core/services/settings.py`
  - `main.py`
  - `tests/test_services/test_settings.py`
  - `frontend/tests/hooks/usePersistedViewMode.test.ts`
  - `frontend/tests/menu/tools/settings/SettingsModals.test.tsx`
- **Masalah:**
  1. *Modal Fade-In Glitch pada Pembukaan Pertama Kali:* Ketika modal dibuka untuk pertama kali pada setiap modul, animasi fade-in & scale-up terlewati (modal muncul kaku/abrupt). Pada penutupan dan pembukaan berikutnya, animasi berjalan normal. Hal ini terjadi akibat commit DOM React 18 yang baru memasang elemen ke render tree dan memproses `requestAnimationFrame` tanpa layout reflow paksa (`offsetHeight`), sehingga Chromium/WebView2 tidak memiliki computed style awal (`opacity: 0`) dan langsung melompat ke style akhir. Selain itu, kotak dialog modal sebelumnya hanya memiliki `transition-transform` tanpa `opacity`.
  2. *Floating AI Widget Tidak Muncul Saat Diaktifkan:* Pengguna menyalakan opsi "Enable Floating Assistant" (`enable_floating_ai`) di modal pengaturan AI, namun widget tidak muncul di layar. Masalah ini disebabkan oleh:
     - Guard `activeScreen === 'ai-assistant'` di `AiFloatingWidget.tsx` yang secara sengaja menyembunyikan widget saat berada di layar penuh AI Assistant (tempat modal pengaturan AI dibuka).
     - Koordinat default saat inisialisasi belum di-clamp terhadap viewport, dan widget tidak memiliki window `resize` listener sehingga koordinat lama di `localStorage` dapat berada di luar batas layar (misal setelah jendela diperkecil dari maximized) dan terpotong oleh `overflow: hidden`.
     - Ketiadaan kontrol pengaturan Floating AI di modal Pengaturan Utama (`SettingsModals.tsx`).
  3. *Tidak Ada Persistensi Status Maximized:* Jendela desktop selalu terbuka dalam ukuran normal (1200x800) setiap kali restart aplikasi, meskipun pengguna sebelumnya meninggalkannya dalam mode Maximized.
  4. *Tidak Ada Persistensi Pilihan View Mode (Table vs Card):* Pilihan tampilan Table vs Card di Projects Hub, Database, PHP, dan Runtimes selalu kembali ke default saat navigasi menu atau restart.
- **Solusi:**
  1. *Forced Reflow & Transisi Opacity Modal:* Menambahkan `containerRef` dan `void dialogRef.current.offsetHeight` di dalam `requestAnimationFrame` pada `Modal.tsx` sebelum kelas `isVisible` diaktifkan, serta menambahkan transisi `opacity` pada kotak modal (`transition-[transform,opacity] duration-250 ease-out`).
  2. *Viewport Clamping & Sinkronisasi Pengaturan Floating AI:*
     - Membuat fungsi `clampFloatingPosition` yang menjamin koordinat FAB selalu berada dalam rentang aman (`[16, innerWidth - 64]`, `[16, innerHeight - 64]`) baik saat inisialisasi, perubahan state, maupun event window `resize`.
     - Memvalidasi pembacaan posisi dari `localStorage` agar kebal terhadap data korup atau non-finite.
     - Menambahkan kontrol toggle "Enable Floating Assistant" pada tab `General` di modal Pengaturan Utama (`SettingsModals.tsx`) yang tersinkronisasi instan via event `vylo_ai_settings_changed`.
  3. *Persistensi Mode Jendela Maximized Native WinForms:*
     - Menambahkan konfigurasi default `"window_maximized": False` di `core/services/settings.py`.
     - Di `main.py`, membaca preferensi `get_saved_window_maximized()` dan meneruskannya ke parameter `maximized` pada `webview.create_window(...)`.
     - Mendengarkan event WinForms `window.events.maximized` dan `window.events.restored` untuk memperbarui `window_maximized` ke `settings.json` secara real-time.
  4. *Hook `usePersistedViewMode` Terdedikasi:*
     - Membuat custom hook `frontend/src/hooks/usePersistedViewMode.ts` dengan validasi whitelist ketat (`'card' | 'table'`).
     - Mengintegrasikan hook ini ke modul Projects (`'projects'`, default `'table'`), Database (`'database'`, default `'card'`), PHP (`'php'`, default `'card'`), dan Runtimes (`'runtimes'`, default `'card'`).
  5. *Pengujian & Verifikasi Menyeluruh:*
     - Menambahkan unit test baru `frontend/tests/hooks/usePersistedViewMode.test.ts` (6 tes lulus).
     - Menambahkan unit test toggle Floating AI di `frontend/tests/menu/tools/settings/SettingsModals.test.tsx` (23 tes lulus).
     - Memperbarui `tests/test_services/test_settings.py` di backend pytest (5 tes lulus).
     - Seluruh 923 tes unit Vitest frontend dan 93 tes pytest backend lulus 100%. Build produksi TypeScript/Vite sukses tanpa error. Seluruh berkas mempertahankan format baris LF (`\n`).

### 83. WinForms UI Thread Deadlock pada Window Close, Edge WebView2 Watchdog Crash, dan Terbentuknya Python/WebView2 Zombie Processes
- **Lokasi:**
  - `core/api.py`
  - `main.py`
  - `tests/test_main.py`
  - `tests/test_services/test_api.py`
- **Masalah:**
  1. *WinForms UI Thread Deadlock:* Di `main.py`, event penutupan jendela `window.events.closing` (`on_closing()`) berjalan secara sinkron langsung di WinForms UI thread (`should_lock=True`). Ketika jendela ditutup, `on_closing()` memanggil `self.api.emit_window_state(hidden=True)` yang mengeksekusi `evaluate_js()`. Di pywebview backend `edgechromium`, `evaluate_js()` memanggil `semaphore.acquire()` pada thread pemanggil (WinForms STA UI thread, yang di Python terdeteksi sebagai `_DummyThread` / `Dummy-X`, BUKAN `threading.main_thread()`) sambil menunggu kelanjutan skrip (`ContinueWith`) yang dijadwalkan pada `self.syncContextTaskScheduler` (yang juga WinForms UI thread). Karena UI thread terblokir menunggu semaphore, message pump terhenti, continuation tidak pernah dieksekusi, dan aplikasi mengalami deadlock total permanen sehingga jendela menjadi "Not Responding".
  2. *Edge WebView2 Watchdog Crash:* Karena proses host UI thread membeku dan tidak memompa pesan Windows, watchdog internal IPC Chromium menganggap host macet dan menerminasi proses pembantu WebView2 (`msedgewebview2.exe`). Selain itu, flag `--disable-features=CalculateNativeWinOcclusion` melarang Chromium mendeteksi oklusi native secara wajar, sehingga unmapping HWND saat `window.hide()` memicu crash DXGI swapchain / DirectComposition.
  3. *Zombie Processes (Python & WebView2):* Karena Python terhenti di `semaphore.acquire()`, aplikasi tidak pernah mencapai alur shutdown bersih di `lifecycle.perform_exit()` atau `os._exit(0)`. Saat jendela disembunyikan (`window.hide()`), visual jendela dan ikon taskbar hilang dari pandangan, tetapi proses `python.exe` dan proses anak `msedgewebview2.exe` tetap hidup di latar belakang Windows Task Manager sebagai proses zombie.
- **Solusi:**
  1. *Helper Evaluasi JS Asinkron & Non-Blocking (`_safe_eval_js`):* Menambahkan metode `_safe_eval_js(self, script: str)` di `core/api.py`. Pada runtime pywebview nyata (bukan mock), seluruh evaluasi skrip selalu dialihkan ke background daemon thread (`threading.Thread(target=_execute, daemon=True).start()`) tanpa mempedulikan thread pemanggil (karena WinForms STA UI thread adalah .NET dummy thread dan pemanggilan sinkron dari thread mana pun yang memegang kaitan UI berisiko deadlock). Untuk lingkungan pengujian (`MagicMock`), evaluasi tetap berjalan sinkron agar asersi unit test terpenuhi tanpa race condition.
  2. *Penghapusan Flag `--disable-features=CalculateNativeWinOcclusion`:* Menghapus flag ini dari argumen browser WebView2 di `main.py` dan tetap mempertahankan flag akselerasi GPU (`--enable-gpu-rasterization --ignore-gpu-blocklist --enable-zero-copy`). Hal ini memungkinkan Chromium mendeteksi status oklusi dan unmapping HWND secara native tanpa memicu crash swapchain GPU.
  3. *Urutan Non-Blocking pada `AppLifecycle.on_closing()`:* Memanggil `self.api.emit_window_state(hidden=True)` sebelum `self.window.hide()` secara non-blocking sehingga event terkirim selagi kontrol WebView2 masih aktif.
  4. *Reaping Child Processes pada `AppLifecycle.perform_exit()`:* Menambahkan metode `_cleanup_child_processes(self)` yang mencari dan mematikan seluruh proses anak yang di-spawn oleh PID saat ini menggunakan `psutil.Process(os.getpid()).children(recursive=True)` dengan timeout dan kill paksa sebelum `os._exit(0)`.
  5. *Pengujian Unit & Verifikasi:*
     - Menambahkan test di `tests/test_main.py` untuk `_cleanup_child_processes()` dan pemanggilan pada `perform_exit()`.
     - Memperbarui `test_setup_windows_performance_optimizations_sets_chromium_flags` untuk memastikan flag disable occlusion tidak lagi digunakan.
     - Menambahkan test di `tests/test_services/test_api.py` untuk memverifikasi `_safe_eval_js` mendispatch daemon thread pada window nyata.
     - Seluruh 804 tes pytest backend dan 930 tes vitest frontend lulus 100%. Build produksi TypeScript/Vite sukses tanpa error. Seluruh berkas mempertahankan format baris LF (`\n`).

### 84. AttributeError: 'Api' object has no attribute 'settings_manager' saat Window Maximize/Restore, dan Kemunculan Native Edge Context Menu di Seluruh Jendela Aplikasi
- **Lokasi:**
  - core/api.py
  - main.py
  - frontend/src/components/AppInterceptor.tsx
  - frontend/tests/components/AppInterceptor.test.tsx
  - tests/test_main.py
  - tests/test_services/test_api.py
- **Masalah:**
  1. *AttributeError 'settings_manager':* Ketika window dimaksimalkan atau dikembalikan ke ukuran normal, event listener on_window_maximized dan on_window_restored di main.py memanggil api.settings_manager.save_settings(...). Objek Api di core/api.py menyimpan instance sebagai self.settings, bukan self.settings_manager. Hal ini menyebabkan AttributeError: 'Api' object has no attribute 'settings_manager' tercetak ke stderr dan preferensi window maximized gagal tersimpan.
  2. *Kemunculan Menu Konteks Default Edge:* Pengguna dapat memicu klik kanan browser Edge WebView2 bawaan (berisi Refresh, Inspect element, Back, Forward, Print, dll.) di area kosong jendela aplikasi. Karena VyloServe telah menyediakan menu klik kanan kustom pada komponen yang membutuhkan (seperti copy selection pada AppInterceptor dan menu terminal di TerminalInstance), menu bawaan browser menjadi anomali visual dan melanggar prinsip desktop app UI/UX, serta memaparkan opsi inspect/refresh yang tidak diinginkan pada runtime.
- **Solusi:**
  1. *Property Alias di Api dan Perbaikan Pemanggilan di main.py:*
     - Di main.py, mengoreksi pemanggilan langsung menjadi api.settings.save_settings(...).
     - Di core/api.py, menambahkan property alias @property def settings_manager(self) (serta 
untimes dan git) yang merujuk ke instance terkait untuk mencegah regresi jika modul lain memanggil nama tersebut.
  2. *Supresi Native Context Menu Lintas Layer (Frontend DOM + Backend Engine):*
     - *Frontend Interception:* Pada frontend/src/components/AppInterceptor.tsx, memanggil e.preventDefault() di baris paling awal handleContextMenu. Hal ini secara universal mencegah kemunculan context menu browser default di seluruh DOM, sambil tetap mempertahankan custom copy context menu jika ada teks yang dipilih/area log, serta tidak mengganggu komponen yang menangani context menu sendiri via e.stopPropagation().
     - *Backend Engine Level Patch:* Pada main.py di dalam setup_windows_performance_optimizations(), mem-patch webview.platforms.edgechromium.EdgeChrome.on_webview_ready agar mengatur sender.CoreWebView2.Settings.AreDefaultContextMenusEnabled = False. Ini mematikan menu konteks bawaan Edge langsung di level engine WebView2 bahkan ketika pywebview berjalan dalam development mode (_state['debug'] = True).
  3. *Unit Testing & Verifikasi:*
     - Menambahkan unit test di frontend/tests/components/AppInterceptor.test.tsx untuk memastikan preventDefault selalu dipanggil pada setiap event contextmenu.
     - Menambahkan unit test di tests/test_main.py (test_setup_windows_performance_optimizations_disables_edge_default_context_menus) untuk memvalidasi patching WebView2 settings AreDefaultContextMenusEnabled = False.
     - Menambahkan unit test di tests/test_services/test_api.py untuk menguji alias settings_manager, 
untimes, dan git.
     - Seluruh 808 tes pytest backend dan 931 tes vitest frontend lulus 100%. Build produksi TypeScript/Vite sukses tanpa error.

### 85. Inkonsistensi Pembungkusan Teks Tombol 'Open in Browser' pada ProjectCard (PHP Card Wrapping ke 2 Baris)
- **Lokasi:**
  - `frontend/src/menu/projects/ProjectCard.tsx`
  - `frontend/tests/menu/projects/ProjectCard.test.tsx`
  - `frontend/src/menu/apache/Main.tsx`
  - `frontend/src/menu/database/Main.tsx`
  - `frontend/src/menu/php/Main.tsx`
  - `frontend/src/menu/runtimes/RuntimeEnginePanel.tsx`
  - `frontend/src/menu/dashboard/components/RecentProjectsSection.tsx`
  - `frontend/src/components/ServiceToggleButton.tsx`
- **Masalah:**
  Pada card projek PHP di menu Projects (`ProjectCard.tsx`), tombol "Buka di Peramban" (`apache.open_in_browser`) dan "Pengaturan" (`apache.setup`) tidak dibungkus dalam `<span className="truncate">`, menggunakan padding `px-4` (lebih lebar), dan gap `gap-2`, tanpa `min-w-0`. Akibatnya, pada breakpoint resolusi layar tertentu atau saat grid card menyempit (misalnya resolusi laptop dengan scaling DPI Windows 125%), teks string multi-kata yang memiliki spasi ("Buka di Peramban" / "Open in Browser") terpecah menjadi 2 baris (line wrap), menyebabkan tinggi tombol membesar secara vertikal (~54px dibanding normal ~38px). Sebaliknya, pada card projek non-PHP (Node.js, Python, Go, Java), tombol "Open in Browser" telah dibungkus dalam `<span className="truncate">` dengan padding `px-3` dan `gap-1.5`, sehingga teks terpotong rapi dengan ellipsis dan tombol mempertahankan ukuran tinggi 1 baris normal. Anomali serupa juga ditemukan di tombol aksi footer pada modul Apache, Database, PHP, Runtimes, dan Dashboard.
- **Solusi:**
  1. *Standardisasi Tombol Aksi di `ProjectCard.tsx`:*
     - Mengekstrak kelas tombol sekunder bersama `secondaryBtnClass` (`flex-1 min-w-0 bg-white dark:bg-slate-950 border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-900 text-sm font-medium py-2 px-3 rounded-lg transition-[transform,colors] active:scale-95 flex items-center justify-center gap-1.5 shadow-sm`).
     - Membungkus seluruh teks label tombol footer pada projek PHP maupun non-PHP di dalam `<span className="truncate">` dan menambahkan `shrink-0` pada ikon.
     - Menambahkan atribut `title` dan `aria-label` yang sesuai agar pengguna tetap dapat melihat teks lengkap saat terjadi truncation via tooltip native/screen reader.
  2. *Standardisasi Pencegahan Line-Wrap di Komponen Terkait:*
     - Menerapkan pola `min-w-0`, `px-3`, `gap-1.5`, `shrink-0` pada ikon, dan `<span className="truncate">` pada tombol footer di `apache/Main.tsx`, `database/Main.tsx`, `php/Main.tsx`, `runtimes/RuntimeEnginePanel.tsx`, `RecentProjectsSection.tsx`, dan `ServiceToggleButton.tsx`.
  3. *Unit Testing & Verifikasi:*
     - Membuat berkas unit test baru `frontend/tests/menu/projects/ProjectCard.test.tsx` (6 tes lulus) yang menguji kedua jenis card (PHP & Node) dalam kondisi stopped, starting, running, un-synced domain, dan memastikan keberadaan kelas `min-w-0` serta elemen `.truncate`.
     - Seluruh 937 tes unit Vitest frontend (93 file) dan seluruh tes pytest backend lulus 100%. Build produksi TypeScript/Vite sukses tanpa error.

### 86. Kemunculan Popup Konfirmasi Izin Edge WebView2 (Clipboard Paste) dan Dialog Skrip Browser Native
- **Lokasi:**
  - `main.py`
  - `tests/test_main.py`
- **Masalah:**
  Pada eksekusi aksi di antarmuka pengguna seperti tombol Paste (`navigator.clipboard.readText()`) di modul Base64, QR Generator, URL Encoder/Decoder, atau Terminal, Microsoft Edge WebView2 secara default menerapkan model keamanan peramban web dan menampilkan popup konfirmasi izin native: *"localhost wants to see text and images copied to the clipboard [Allow] [Block]"*. Selain itu, jika terdapat dialog skrip browser (`window.confirm`, `window.alert`, autofill), Edge memunculkan modal dialog bawaan peramban yang merusak pengalaman desktop app native.
- **Solusi:**
  1. *Hooking CoreWebView2.PermissionRequested (Auto-Accept Permissions):*
     - Di `main.py` pada hook `_clean_on_webview_ready`, mengikat event listener `sender.CoreWebView2.PermissionRequested`.
     - Handler secara otomatis menyetel `args.State = CoreWebView2PermissionState.Allow` (1), `args.Handled = True`, dan `args.SavesInProfile = True`. Hal ini mengizinkan seluruh permintaan izin webview (terutama pembacaan clipboard secara asinkron) secara otomatis tanpa pernah menampilkan popup izin browser ke pengguna.
  2. *Supresi Dialog Skrip Native Browser (`ScriptDialogOpening` & Settings):*
     - Mengatur `sender.CoreWebView2.Settings.AreDefaultScriptDialogsEnabled = False`, `IsGeneralAutofillEnabled = False`, dan `IsPasswordAutosaveEnabled = False`.
     - Mengikat listener `sender.CoreWebView2.ScriptDialogOpening` yang secara otomatis memanggil `args.Accept()`, mencegah dialog browser memblokir jalannya aplikasi.
     - Seluruh alur konfirmasi pengguna di VyloServe tetap aman dan terkontrol penuh melalui custom React modal dialog (`useAlert().confirm(...)` dan `Modal.tsx`).
  3. *Unit Testing & Verifikasi:*
     - Memperbarui pengujian unit di `tests/test_main.py` (`test_setup_windows_performance_optimizations_configures_edge_webview2`) untuk memverifikasi pengaturan settings, event listener `PermissionRequested` (Allow & SavesInProfile), dan auto-accept pada `ScriptDialogOpening`.
     - Seluruh 808 tes pytest backend dan 937 tes vitest frontend lulus 100%. Format baris terjaga strict LF (`\n`).

### 87. Inkonsistensi Penanganan Kondisi Offline (No Internet Connection) Lintas Modul & Anomali Fallback Apache/PHP
- **Lokasi:**
  - `core/utils/network_utils.py`, `core/api.py`
  - `core/services/apache.py`, `core/services/php.py`, `core/services/database.py`, `core/services/runtimes_manager.py`, `core/services/git_manager.py`, `core/services/tunnels.py`, `core/services/updater.py`
  - `frontend/src/context/NetworkContext.tsx`, `frontend/src/components/OfflineBanner.tsx`
  - `frontend/src/menu/apache/InstallWizard.tsx`, `ApacheInstallModal.tsx`
  - `frontend/src/menu/php/NewInstance.tsx`
  - `frontend/src/menu/database/NewInstance.tsx`, `DatabaseNewInstanceModal.tsx`
  - `frontend/src/menu/runtimes/RuntimeVersionSelect.tsx`, `RuntimeInstallModal.tsx`, `InstallNode.tsx`, `InstallPython.tsx`, `InstallJava.tsx`, `InstallGo.tsx`
  - `frontend/src/menu/tools/git/InstallGitModal.tsx`
  - `frontend/src/menu/tools/tunnels/InstallTunnel.tsx`, `TunnelsInstallModal.tsx`, `Main.tsx`, `TunnelsComponents.tsx`
  - `frontend/src/menu/projects/NewProject.tsx`
  - `frontend/src/menu/tools/ai-assistant/Main.tsx`, `components/AiFloatingWidget.tsx`, `components/AiChatInput.tsx`
  - `frontend/src/menu/tools/settings/SettingsModals.tsx`
  - `tests/test_utils/test_network_utils.py`, `frontend/tests/context/NetworkContext.test.tsx`
- **Masalah:**
  Ketika VyloServe dijalankan tanpa koneksi internet (offline), sejumlah modul mengalami anomali UI/UX dan pelanggaran prinsip HCI:
  1. *Apache Fake Success Fallback:* `ApacheManager.get_available_versions()` menangkap semua exception `urlopen` dan mengembalikan `"status": "success"` berisi versi hardcode `2.4.68`, sehingga pengguna tetap bisa menekan Install lalu gagal di tengah proses download.
  2. *PHP Misleading Placeholder:* `php/NewInstance.tsx` menampilkan placeholder `"All PHP versions are already installed!"` (`php.all_versions_installed`) saat `availableVersions.length === 0`, padahal daftar versi kosong karena gagal mengambil data dari internet.
  3. *Tidak Ada Barrier Proaktif (Error Prevention) & Recovery Terkontekstualisasi:* Modul Projects (`NewProject.tsx`), Tunnels (`Zrok` & `Cloudflare`), AI Assistant (Cloud Providers vs Local Ollama), dan Settings > Updates belum membedakan fitur yang 100% lokal dari fitur yang wajib internet, serta belum menyediakan aksi pemulihan 1-klik (`Retry`, `Use Raw Template (Offline)`, `Switch to Ollama (Local)`).
- **Solusi:**
  1. *Backend Network Probe & Klasifikasi Error (`core/utils/network_utils.py`):* Membuat helper `check_internet_connection()`, `is_network_error(exc)`, dan `build_offline_error_response()`, mengekspos `api.check_internet_connection()`, menghapus fallback palsu `2.4.68` saat `urlopen` melempar network error di `apache.py`, serta menyematkan flag `"is_offline": True` pada respons error jaringan di seluruh service terkait.
  2. *Frontend `<NetworkProvider>` & Komponen `<OfflineBanner>`:* Menggabungkan event browser `online`/`offline` dengan verifikasi backend `api.check_internet_connection()` dan membuat komponen `<OfflineBanner>` reusable dengan tombol Retry dan slot `actionButton` kontekstual.
  3. *Contextual Smart Barrier di 9 Modul:* Menerapkan barrier proaktif di seluruh modal instalasi, *Smart Partial Barrier* di `NewProject.tsx` (mengizinkan Link Existing & Raw Template saat offline + tombol 1-klik beralih ke Raw Template), membedakan Cloud AI vs Local Ollama di AI Assistant, serta menonaktifkan aksi jaringan di Tunnels dan App Updater saat offline.
  4. *Unit Testing & Verifikasi:* Menambahkan `tests/test_utils/test_network_utils.py` dan `frontend/tests/context/NetworkContext.test.tsx`. Seluruh unit test (`pytest` & `vitest`) dan build produksi (`npm run build`) lulus tanpa error dengan format baris strict LF (`\n`).

### 88. TypeError 'Cannot read properties of undefined' (`split` pada `compareVersions` dan `replaceAll` pada `GlobalControlPanel`) akibat Entri Database Kosong/Legacy
- **Lokasi:**
  - `core/services/database.py` (`_enrich_db_status`)
  - `frontend/src/utils/version.ts` (`compareVersions`)
  - `frontend/src/context/DatabaseContext.tsx` (`checkForUpdates`)
  - `frontend/src/menu/dashboard/components/GlobalControlPanel.tsx` (`DbChips`)
- **Masalah:**
  Ketika pengguna membuka aplikasi dengan file `data/databases.json` yang berisi entri sparse/legacy (misalnya hasil instalasi manual atau struktur lawas yang hanya menyimpan `id`, `engine`, dan `port` tanpa field `name`, `version`, atau `dataDir`), aplikasi mengalami crash frontend:
  1. `compareVersions` di `version.ts` langsung memanggil `.split('.')` pada kedua argumen tanpa guard `undefined`/`null`, menyebabkan `TypeError: Cannot read properties of undefined (reading 'split')` saat `DatabaseContext.tsx` membandingkan versi database terhadap rilis terbaru.
  2. `GlobalControlPanel.tsx` memanggil `db.name.replaceAll(...)` secara langsung tanpa memeriksa apakah `db.name` terdefinisi, sehingga melempar `Uncaught TypeError: Cannot read properties of undefined (reading 'replaceAll')`.
  3. `_enrich_db_status` di Python backend tidak menetapkan default yang lengkap untuk `name`, `version`, `dataDir`, dan sanitasi `port` saat entri database tidak memiliki atribut-atribut tersebut.
- **Solusi:**
  1. *Backend Normalization (`_enrich_db_status`):* Menjamin setiap entri database yang dikembalikan oleh `get_installed()` selalu memiliki nilai default aman: `engine` (lowercase string), `version` (string kosong jika tidak ada), `name` (fallback nama engine yang diformat rapi, mis. "PostgreSQL" / "MySQL" / "Redis"), `id` (string valid), `dataDir` (path default ke `bin/database/<id>`), dan `port` (integer valid dengan fallback port default per engine).
  2. *Defensive `compareVersions` (`version.ts`):* Menambahkan validasi `undefined`, `null`, dan string kosong pada `compareVersions` sehingga aman dipanggil dengan nilai falsy tanpa melempar exception (mengembalikan `0` jika keduanya kosong, `-1` jika `v1` kosong, `1` jika `v2` kosong).
  3. *Safe Update Check (`DatabaseContext.tsx`):* Menambahkan guard `Boolean(db.version)` pada filter `checkForUpdates` agar tidak memicu pengecekan update pada instance yang versinya tidak tercatat.
  4. *Defensive `DbChips` (`GlobalControlPanel.tsx`):* Menggunakan fallback `const dbName = String(db.name || db.engine || 'Database')` sebelum memanggil `.replaceAll()`, memastikan chip database di dashboard tidak pernah crash.
  5. *Unit Testing:* Menambahkan test regresi backend `test_db_get_installed_handles_sparse_legacy_entry_with_missing_name_and_version` di `tests/test_services/test_database.py` dan memperluas test case di `frontend/tests/utils/version.test.ts`. Seluruh 840 tes pytest dan seluruh tes vitest lulus 100%.

### 89. Pembatalan Instalasi & Pembaruan Asinkron Tanpa Mekanisme Rollback Bersih (`CancellationToken`)
- **Lokasi:**
  - `core/utils/cancellation.py`, `core/api.py`
  - `core/services/apache.py`, `core/services/php.py`, `core/services/database.py`, `core/services/runtimes_manager.py`, `core/services/git_manager.py`, `core/services/tunnels.py`
  - `frontend/src/components/BackgroundProgressWidget.tsx`, `frontend/src/menu/*`
  - `tests/test_utils/test_cancellation.py`
- **Masalah:**
  Ketika pengguna membatalkan proses instalasi atau pembaruan modul (Apache, PHP, Database, Runtimes, Git, Tunnels), thread latar belakang Python tetap berjalan sampai selesai, atau terputus secara tidak bersih dan meninggalkan file arsip setengah terunduh (`.zip.tmp`), folder ekstrak korup, serta entri setengah jadi di `data/*.json`. Hal ini membuat instalasi ulang gagal karena folder/file parsial sudah ada di disk.
- **Solusi:**
  1. *CancellationToken System (`core/utils/cancellation.py`):* Membuat class `CancellationToken` thread-safe dengan registry terpusat `cancellation_manager` dan mekanisme `register_rollback(callback)`.
  2. *API Endpoint (`core/api.py`):* Mengekspos method publik `cancel_installation(task_id)` untuk memicu pembatalan secara instan dari JavaScript frontend.
  3. *Cooperative Cancellation Loop:* Mengintegrasikan pengecekan `token.is_cancelled()` pada perulangan chunk unduh `download_file` (setiap 64KB) dan ekstraksi arsip `extract_archive`.
  4. *Automatic Atomic Rollback:* Jika pembatalan terjadi, eksekutor secara otomatis menghapus file temporer `.tmp`, membersihkan direktori ekstraksi target parsial, dan membatalkan penulisan konfigurasi ke file JSON.
  5. *UI Integration:* Menambahkan tombol batal ("Cancel") dengan status loading pembatalan pada `BackgroundProgressWidget` dan wizard instalasi di frontend.
  6. *Unit Testing:* Menambahkan suite test terdedikasi di `tests/test_utils/test_cancellation.py`.

### 90. Latensi Ekstrem (>30 Detik) Saat Memuat Daftar Versi MariaDB dari Mirror Archive (Caching TTL & Timeout)
- **Lokasi:**
  - `core/services/database.py` (`_fetch_mariadb_versions`)
  - `core/api.py` (`get_database_available_versions`)
  - `tests/test_services/test_database.py`
- **Masalah:**
  Membuka modal instalasi database MariaDB membutuhkan waktu lebih dari 30-45 detik karena aplikasi melakukan crawling HTML live dari mirror archive MariaDB (`archive.mariadb.org`) setiap kali modal dibuka. Jika koneksi lambat atau mirror mengalami rate limit, UI mengalami freeze atau modal New Instance tampil kosong dalam durasi yang tidak wajar.
- **Solusi:**
  1. *TTL Memory Cache:* Menerapkan caching memori berbatas waktu (*TTL Cache*, 24 jam) untuk daftar versi MariaDB di `DatabaseManager._mariadb_versions_cache`.
  2. *Network Timeout & Fallback:* Menambahkan batas waktu timeout 5 detik pada `urllib.request.urlopen` dengan fallback ke daftar versi stabil terkurasi yang tertanam (*embedded fallback*) jika server remote lambat atau offline.
  3. *Force Refresh Parameter:* Menambahkan parameter `force_refresh=False` pada `api.get_database_available_versions()` agar UI dapat memuat seketika dari cache saat dibuka kembali, dengan opsi refresh paksa saat pengguna menekan tombol refresh.
  4. *Unit Testing:* Menambahkan test case di `tests/test_services/test_database.py` yang mencakup skenario cold fetch, cached hit, remote timeout fallback, dan force refresh.

### 91. Integrasi Engine Database In-Memory Redis (Port 6379) & Database Schema Manager (MariaDB / PostgreSQL)
- **Lokasi:**
  - `core/services/database.py`
  - `core/api.py`
  - `frontend/src/menu/database/Main.tsx`, `DatabaseSchemaModal.tsx`, `NewInstance.tsx`
  - `tests/test_services/test_database.py`
- **Masalah:**
  1. Sebelumnya VyloServe hanya mendukung 2 engine database relasional (MariaDB & PostgreSQL). Pengembang web modern membutuhkan Redis in-memory cache/store lokal (port 6379) untuk caching sesi dan antrean job (misal Laravel / Node.js).
  2. Pengembang harus membuka terminal atau phpMyAdmin/DBeaver pihak ketiga hanya untuk melihat daftar skema/database, membuat skema baru, atau menghapus skema uji coba.
- **Solusi:**
  1. *Redis Integration:* Mengintegrasikan Redis sebagai database engine ke-3: download binary Windows native (`tporadowski/redis`), auto-generate konfigurasi `redis.windows.conf` (port 6379, maxmemory 256MB, appendonly yes), manajemen lifecycle start/stop silent subprocess, dan status monitor CLI `redis-cli ping`.
  2. *Database Schema Management System:* Menambahkan endpoint `api.list_database_schemas(instance_id)`, `api.create_database_schema(instance_id, schema_name, charset, collation)`, dan `api.drop_database_schema(instance_id, schema_name)`.
  3. *Secure CLI Runners (SRP):* Mengekstrak runner CLI deterministik `_run_mysql_cli` dan `_run_pg_cli` dengan passing kredensial aman via environment variable (`PGPASSWORD`) atau file temporer, mencegah kebocoran password di process list OS.
  4. *Frontend Modal & A11y:* Merancang komponen `DatabaseSchemaModal.tsx` di frontend dengan tabel skema, modal konfirmasi destruktif drop schema, form pembuatan skema dengan charset dropdown, dan translasi i18n lengkap.

### 92. Paritas Tampilan Peringatan Environment PATH Antara Versi Belum Terinstall vs Terinstall (Runtimes & Git) dan Isolasi File Konfigurasi Unit Test
- **Lokasi:**
  - `frontend/src/menu/runtimes/RuntimePathHub.tsx`
  - `frontend/src/menu/tools/git/Main.tsx`
  - `tests/test_services/test_runtimes_manager.py`, `tests/test_services/test_git_manager.py`
- **Masalah:**
  1. Terdapat inkonsistensi visual dan pesan peringatan: ketika runtime/git belum diinstal di VyloServe tetapi versi native OS terdeteksi, antarmuka menampilkan layout/peringatan berbeda secara drastis dibanding saat modul sudah diinstal via VyloServe namun belum dimasukkan ke PATH (sistem path binary vs binary path).
  2. Pada saat eksekusi unit test tertentu di `test_runtimes_manager.py`, mock cleanup atau eksekusi fungsi secara tidak sengaja memodifikasi/menghapus file `data/runtimes.json` fisik di direktori pengembangan, menyebabkan seluruh daftar runtime yang sudah diinstal pengembang hilang dari antarmuka setelah test dijalankan.
- **Solusi:**
  1. *Visual & Notification Parity:* Menstandarkan representasi visual warning card dan kolom info: menyelaraskan label "System Path Binary" dan "Managed Binary Path", serta menyatukan logika deteksi native vs managed environment di `RuntimePathHub.tsx` dan `git/Main.tsx`.
  2. *Test Data Isolation (Rule 36):* Mengisolasi seluruh operasi I/O file pada `test_runtimes_manager.py` dan `test_git_manager.py` ke fixture `tmp_path` Pytest dan mem-mock `file_utils.read_json`/`write_json` secara ketat agar file fisik di `data/*.json` dan `bin/` tidak pernah termutasi atau terhapus.
  3. *Regression Verification:* Memvalidasi integritas file konfigurasi lingkungan development tetap utuh 100% setelah seluruh suite pengujian selesai dijalankan.

### 93. Tabrakan Port Server Pengembangan Frontend Vite Default (`5173`) dengan Layanan & Dev Server Proyek Multi-Runtime
- **Lokasi:**
  - `main.py`
  - `frontend/vite.config.ts`
  - `docs/development_testing.md`, `docs/architecture_and_flow.md`
- **Masalah:**
  Vite secara default menggunakan port `5173`. Saat pengembang sedang mengerjakan proyek multi-runtime (seperti proyek Svelte/Vue/React yang dikelola di Projects Hub atau dev server lokal lain), seringkali terjadi tabrakan port (`EADDRINUSE: 5173`). Hal ini menyebabkan PyWebView gagal meload aplikasi desktop atau meload antarmuka proyek pengguna alih-alih UI VyloServe.
- **Solusi:**
  1. *Dedicated Isolated Port:* Mengubah port default Vite frontend ke port khusus terisolasi yang tidak umum digunakan: `VITE_PORT = 55173`.
  2. *Strict Port Setting:* Mengonfigurasi `frontend/vite.config.ts` dengan `server: { port: 55173, strictPort: true }`.
  3. *Entrypoint Alignment:* Memperbarui `main.py` sehingga saat `IS_PRODUCTION = False`, PyWebView mengarah ke `http://localhost:55173`.
  4. *Documentation Parity:* Mendokumentasikan port ini di panduan arsitektur dan pengujian agar pengembang dan asisten AI mengetahui port standar aplikasi.

### 94. Pelanggaran SonarQube Quality Gate: Kerentanan ReDoS Catastrophic Backtracking, Kompleksitas Kognitif Tinggi, dan Aksesibilitas Label Form
- **Lokasi:**
  - `core/services/database.py`, `core/services/php.py`
  - `frontend/src/menu/database/NewInstance.tsx`, `frontend/src/menu/projects/NewProject.tsx`, `frontend/src/menu/tools/qr-generator/Main.tsx`, dll.
- **Masalah:**
  1. *Catastrophic Backtracking ReDoS (`python:S8786` & `python:S6353`):* Regex parsing key-value pada file konfigurasi menggunakan nested quantifiers ambigu `r"^(\s*)(.*?)\s*=\s*(.*?)\s*$"` yang rentan terhadap eksploitasi ReDoS dengan konsumsi CPU 100%.
  2. *High Cognitive Complexity (`python:S3776` > 15):* Fungsi runner query database dan sinkronisasi virtual host memiliki tingkat percabangan bersarang yang melebihi batas toleransi SonarQube (mencapai kompleksitas 26-32).
  3. *Aksesibilitas Label Form (`typescript:S6847`):* Terdapat kontrol input form pada modal dan halaman tools yang me-render `<label>` tanpa atribut `htmlFor` dan `<input>` tanpa atribut `id`, melanggar standar aksesibilitas a11y.
- **Solusi:**
  1. *ReDoS Prevention:* Mengganti regex ambigu dengan metode string deterministik `str.partition("=")` dan `str.split("=", 1)` yang linear dan kebal ReDoS.
  2. *SRP Refactoring:* Memecah fungsi kompleks menjadi helper privat berprinsip Single Responsibility Principle (`_run_mysql_cli`, `_run_pg_cli`, `_execute_db_command`, `_extract_mariadb_version_tags`) sehingga seluruh fungsi memiliki Cognitive Complexity di bawah 15.
  3. *Accessible Form Controls:* Menghubungkan seluruh elemen `<label htmlFor="id_unik">` dengan `<input id="id_unik">` di seluruh komponen form frontend.
  4. *Quality Gate Pass:* Hasil scan SonarQube mencapai Quality Gate **🟢 PASSED** dengan 0 Bugs, 0 Vulnerabilities, 0 Security Hotspots, dan 0 Code Smells.

### 95. Kegagalan Kompilasi Build Produksi TypeScript (`tsc -b && vite build`) Akibat Prop Mismatch dan Tipe Overload `TFunction`
- **Lokasi:**
  - `frontend/src/menu/apache/ApacheInstallModal.tsx`
  - `frontend/src/menu/database/Main.tsx`
  - `frontend/src/menu/projects/ProjectCard.tsx`
  - `frontend/tests/menu/terminal_instance.test.tsx`
- **Masalah:**
  Meskipun unit test terisolasi vitest lulus, menjalankan `npm run build` (`tsc -b && vite build`) gagal dengan 16 galat kompilasi TypeScript:
  1. `TS2322`: Komponen `ApacheInstallModal.tsx` meneruskan prop `isApacheInstalled` ke `<ApacheInstallWizard>` yang tidak mendefinisikan prop tersebut di antarmukanya.
  2. `TS2345`: Fungsi helper `getConfigFileLabel` dan `getEngineLabel` di `database/Main.tsx` menerima argumen fungsi `t` dengan tipe `(k: string, d?: string) => string`, yang tidak kompatibel dengan signature overload `TFunction<"translation", undefined>` dari i18next modern.
  3. `TS2304`: Di `projects/ProjectCard.tsx`, tipe `project: Project` digunakan alih-alih `ProjectData` yang diekspor oleh modul.
  4. `TS2741`: Pada file test `terminal_instance.test.tsx`, mock object `TerminalSession` dan `ShellInfo` kehilangan properti wajib seperti `cwd`, `icon`, dan `is_default`.
- **Solusi:**
  1. Menghapus prop berlebih `isApacheInstalled` pada pemanggilan `<ApacheInstallWizard>`.
  2. Mengimpor tipe `TFunction` resmi dari `i18next` (`import type { TFunction } from 'i18next'`) dan menyelaraskan pengetikan helper function di `database/Main.tsx`.
  3. Memperbaiki tipe impor `ProjectData` di `ProjectCard.tsx`.
  4. Melengkapi seluruh properti wajib pada mock fixture di `terminal_instance.test.tsx`.
  5. Menetapkan aturan wajib Rule 38 di `AGENTS.md` dan verifikasi playbook agar `npm run build` selalu dijalankan sebelum serah terima fitur.

### 96. Crash / Auto-Logout OS User di Lingkungan Linux saat Eksekusi `stop_server()` Apache & Pengerasan Platform Abstraction Layer (PAL) — SELESAI
- **Lokasi:**
  - `core/services/apache.py` (`stop_server`)
  - `core/utils/system_utils.py` (`kill_process_tree`, `open_path_in_file_manager`, `acquire_single_instance_lock`, `get_ipc_endpoint`)
  - `tests/conftest.py` (`guard_process_termination` autouse fixture)
  - `docs/known_bugs.md`
- **Masalah:**
  1. *Fatal Logout / Desktop Session Crash via `pkill -`:* Pada modul `core/services/apache.py` method `stop_server()`, perintah shell untuk Linux/macOS awalnya tertulis `['pkill', '-', 'httpd']`. Tanda `-` yang berdiri sendiri tanpa flag valid membuat parser `pkill` di Linux menginterpretasikan argumen berikutnya sebagai sinyal atau target `-1` (seluruh proses yang dapat diakses oleh user session UID saat itu, termasuk desktop display manager Xorg/Wayland, GNOME Shell, dan session manager). Akibatnya, pemanggilan fungsi stop langsung membunuh seluruh proses sesi desktop pengguna, menyebabkan layar mati seketika, auto-logout, dan seluruh aplikasi yang sedang terbuka tertutup paksa.
  2. *Ketiadaan Sanitasi PID pada `kill_process_tree`:* Helper terminasi pohon proses `kill_process_tree(pid)` belum memverifikasi batas minimal PID. Jika dipanggil dengan PID `0`, `1` (systemd/init), PID negatif, atau PID dari proses itu sendiri (`os.getpid()`), fungsi berpotensi mematikan sistem OS atau dirinya sendiri secara destruktif.
  3. *Risiko Pengujian Unit terhadap Proses OS Nyata:* Mocking PID pada unit test terkadang menggunakan PID arbitrer (misal PID 1234 atau MagicMock) yang secara kebetulan dapat bertepatan dengan PID proses aktif lain di mesin pengembang, berisiko mengirim sinyal `terminate()` atau `kill()` yang tidak disengaja ke proses OS riil.
- **Solusi:**
  1. *Koreksi Flag `pkill -f`:* Mengubah pemanggilan `subprocess.Popen(['pkill', '-', 'httpd'])` menjadi `subprocess.Popen(['pkill', '-f', 'httpd'])` di `core/services/apache.py`. Flag `-f` (full command line pattern match) secara aman hanya mencocokkan proses biner httpd tanpa menyentuh grup proses lain.
  2. *Pengamanan Defensif PID:* Menambahkan pemeriksaan defensif ketat pada `kill_process_tree` di `core/utils/system_utils.py`: nilai `pid` dikonversi ke integer dengan aman, dan jika `int_pid <= 1 or int_pid == os.getpid()`, fungsi langsung mengembalikan `False` tanpa memproses sinyal apa pun.
  3. *Fixture Perlindungan Global `guard_process_termination`:* Menambahkan fixture `autouse=True` di `tests/conftest.py` yang mem-monkeypatch `psutil.Process.terminate`, `psutil.Process.kill`, dan `psutil.wait_procs` di seluruh suite pytest, menjamin bahwa eksekusi tes dengan PID tiruan tidak akan pernah menyentuh proses OS sebenarnya.
  4. *Verifikasi Hasil:* Seluruh 811 unit test pytest backend berjalan mulus dan lulus 100% di lingkungan Linux (Ubuntu 24.04/26.04) dan Windows tanpa efek samping crash sesi desktop.

### 97. False Positive Deteksi External / Native Runtimes di Linux Akibat Symlink User PATH (`~/.local/bin`) & Crash `winreg` pada Pergantian Versi Aktif — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/runtimes_manager.py` (`toggle_user_path`, `set_active_version`, `deactivate_active_version`, `_check_via_env`, `_toggle_linux_user_path`)
  - `core/utils/system_utils.py` (`_find_via_where_cmd`, `_lookup_external_executable`)
  - `core/services/php.py` (`_check_system_php`)
  - `core/services/apache.py` (`_check_system_apache`)
  - `core/services/git_manager.py` (`_find_via_which`, `_find_via_where`)
  - `tests/test_services/test_runtimes_manager.py`
  - `docs/known_bugs.md`
- **Masalah:**
  1. *False Positive Deteksi Native Runtimes:* Ketika fitur "Set to PATH" diaktifkan di Linux, VyloServe membuat symlink di direktori biner user standar POSIX (`~/.local/bin/go`, `~/.local/bin/java`, dll). Direktori ini berada di dalam `$PATH` lingkungan shell pengguna. Fungsi deteksi eksternal sebelumnya (`_check_via_env`, `find_external_executable`, dsb.) hanya memeriksa string pencarian literal biner pada PATH tanpa memecahkan symlink (`os.path.realpath`). Karena path `~/.local/bin` tidak diawali path direktori `bin/` root proyek VyloServe, symlink internal VyloServe salah dikenali sebagai instalasi *native* bawaan sistem operasi.
  2. *Dropdown Versi Mengunci & Muncul Kartu Native:* Ketika pengguna mengubah versi aktif dari dropdown (misal Java atau Go), false positive ini menyebabkan status UI menganggap versi biner eksternal ada, sehingga dropdown terkunci atau menampilkan badge native yang salah.
  3. *Crash `winreg` pada `set_active_version` di Linux:* Method `set_active_version` awalnya mengimpor `import winreg` secara *hardcoded* tanpa perlindungan OS guard `if sys.platform == 'win32':`. Pada Linux, ini memicu `ModuleNotFoundError: No module named 'winreg'`. Selain itu, symlink di `~/.local/bin` tidak diperbarui ke target direktori versi yang baru dipilih.
  4. *Symlink Menjadi Yatim (Orphan) saat Deaktivasi:* Pada `deactivate_active_version`, pemanggilan `self.toggle_user_path(engine, False)` awalnya dibungkus guard `if not ext.get("exists")`. Karena `ext["exists"]` bernilai `True` akibat false positive di atas, proses penghapusan symlink dilewati secara permanen.
- **Solusi:**
  1. *Resolusi Symlink Deterministik via `os.path.realpath`:* Seluruh fungsi deteksi eksternal (`_check_via_env`, `_lookup_external_executable`, `_check_system_php`, `_check_system_apache`, `_find_via_which`) kini menguji `real_target = os.path.realpath(cand_path)`. Jika target riil dari symlink mengarah ke dalam subfolder direktori `bin/` milik VyloServe (`target.startswith(vyloserve_bin)`), biner tersebut dilewati (*skip*), sehingga instalasi internal VyloServe tidak pernah dianggap sebagai biner native sistem OS.
  2. *Percabangan OS pada `set_active_version`:* Memisahkan logika manipulasi registry Windows (HKCU Environment) dengan guard `if sys.platform == 'win32':`, sementara pada Linux memanggil `_toggle_linux_user_path(engine, enable=True, version=version)` untuk mengarahkan ulang symlink di `~/.local/bin` ke folder biner versi yang baru dipilih secara instan dan aman.
  3. *Deaktivasi Bersih & Pasti:* Menghapus guard `if not ext.get("exists")` pada `deactivate_active_version` sehingga pemanggilan `toggle_user_path(engine, False)` selalu mengeksekusi penghapusan symlink internal di `~/.local/bin`.
  4. *Pengujian & Verifikasi Menyeluruh:*
     - Menambahkan unit test baru `test_check_via_env_ignores_symlinks_to_vyloserve` dan `test_set_active_version_switches_linux` di `tests/test_services/test_runtimes_manager.py`.
     - 835 tes backend pytest dan 924 tes frontend vitest lulus 100%.
     - Live smoke test pada lingkungan Linux mengonfirmasi bahwa symlink aktif di `~/.local/bin` dapat berpindah versi secara mulus tanpa memicu false positive deteksi native.

### 98. Clipping Bawah Sticky Card & Double Scrollbar pada Module Markdown Viewer Akibat Container Non-FillScreen — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/App.tsx` (`AppPagesView`, `isFillScreen`)
  - `frontend/src/menu/tools/markdown-viewer/Main.tsx`
  - `frontend/src/components/LogsPanel.tsx`
  - `frontend/tests/components/LogsPanel.test.tsx`
  - `frontend/tests/menu/tools/markdown-viewer/Main.test.tsx`
  - `AGENTS.md` (Rule 39)
  - `docs/frontend_ui.md` (§4.6)
- **Masalah:**
  1. *Clipping Viewport Awal & Kontrol Bawah Terkubur:* Pada module Markdown Viewer, card Treeview dan Doc AI Copilot awalnya menggunakan kalkulasi `calc(100vh - 240px)` (atau kalkulasi dinamis berbasis `--system-logs-height`) dengan CSS `position: sticky`. Namun, container induk `AppPagesView` pada saat itu bukan bertipe `isFillScreen` (berbeda dari AI Assistant dan Terminal), melainkan memiliki `overflow-y-auto` dengan padding `py-8` (32px) dan `PageHeader` (~70px) di atas grid workspace. Akibatnya, pada posisi scroll awal (`scrollTop = 0`), grid workspace dimulai pada `Y ~= 126px`. Card yang tingginya dihitung relatif terhadap `100vh` otomatis meluber ~126px melampaui batas bawah layar ke balik System Logs. Pengguna mendapati tombol composer input chat AI dan tombol bawah treeview terpotong dan tersembunyi.
  2. *Sindrom Double Scrollbar & Header Card Menghilang:* Ketika pengguna mencoba melakukan scroll ke bawah untuk melihat input chat yang terpotong, yang ter-scroll adalah container halaman luar (`AppPagesView`). Hal ini menyebabkan `PageHeader` dan header card (`AI Doc Copilot`) ikut ter-scroll ke atas dan menghilang keluar layar, sementara pembacaan isi dokumen di kolom tengah bertabrakan dengan scrollbar halaman luar.
- **Solusi:**
  1. *Promosi Markdown Viewer ke Fill-Screen Workspace (`App.tsx`):*
     Mengikutsertakan `'docs-reader'` ke dalam flag `isFillScreen` (`const isFillScreen = activeMenu === 'ai-assistant' || activeMenu === 'terminal' || activeMenu === 'docs-reader';`) dan membungkus `<DocsReaderMain />` dengan `flex-1 min-h-0 flex flex-col w-full h-full`, konsisten dengan arsitektur Terminal dan AI Assistant.
  2. *Arsitektur 3-Pane Internal Scrolling (`Main.tsx`):*
     - Menjadikan `DocsReaderMain` sebagai layout flexbox penuh (`flex-1 min-h-0 flex flex-col w-full h-full gap-4`) dengan `PageHeader` `shrink-0`.
     - Ketika mode workspace aktif (`rootPath`), grid menggunakan `flex-1 min-h-0 grid items-stretch`.
     - Ketiga panel (Treeview, Document Reader, dan Doc AI Copilot) menggunakan `h-full min-h-0 flex flex-col` dengan scrollbar internal masing-masing (`flex-1 min-h-0 overflow-y-auto`).
     - Composer input chat AI di kanan dan tombol header di tengah/kiri selalu *pinned* presisi di batas atas dan bawah kartu.
     - Scroll pada dokumen teks hanya menggerakkan isi dokumen tanpa pernah menggeser panel Treeview, tanpa menggeser panel AI Copilot, dan tanpa scrollbar ganda pada halaman luar.
     - Koordinasi dinamis variabel `--system-logs-height` dari `LogsPanel.tsx` tetap dipertahankan untuk penempatan `position: fixed` pada Peek Drawer dan Edge Arrow handle.
  3. *Verifikasi & Pengujian:*
     - 50 tes vitest Markdown Viewer lulus 100%.
     - 25 tes pytest backend dan tes paritas translation key lulus 100%.
     - Kompilasi build produksi `npm run build` berhasil tanpa galat TypeScript.

### 99. Asimetri Ikon Sidebar saat Collapsed (Off-Center) & Hilangnya Scrollbar serta Footer Terpotong pada Resolusi Vertikal Kecil — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/components/Sidebar.tsx` (`SidebarHeader`, `ServiceNavItem`, `PlainNavItem`, `SidebarFooter`, main nav JSX)
  - `frontend/src/index.css` (`.custom-scrollbar` utility)
  - `frontend/tests/components/Sidebar.test.tsx`
  - `docs/frontend_ui.md` (§4.4)
- **Masalah:**
  1. *Asimetri Ikon Off-Center pada Mode Rail 80px:* Ketika sidebar terlipat (`isDesktopCollapsed = true`), tombol menu navigasi mewarisi styling mode expanded: `w-full text-left flex items-center gap-3 px-3 py-2.5`. Hal ini menempatkan ikon selebar 20px berjarak 20px dari tepi kiri (X = 20px - 40px), sehingga titik tengah ikon berada pada X = 30px (bergeser ~10px ke kiri dari sumbu simetri rail 80px di X = 40px). Kondisi ini melanggar *Gestalt Law of Symmetry* dan memicu ketidaknyamanan visual (cognitive dissonance).
  2. *Hilangnya Scrollbar & Terpotongnya Menu Navigasi Bawah:* Container navigasi tengah sebelumnya memiliki kondisi `isDesktopCollapsed ? 'overflow-visible' : 'overflow-y-auto overflow-x-hidden'` (peninggalan artefak lawas saat mencoba membuat hover flyout). Akibatnya, pada mode collapsed, daftar menu (14 item) memanjang tak berbatas melebihi tinggi layar. Pada layar atau jendela berukuran vertikal kecil (mis. tinggi <= 768px), ikon menu di bagian bawah (seperti QR Generator, Base64, URL Encode) terpotong dan tidak dapat diakses sama sekali karena ketiadaan scrollbar.
  3. *Footer Mengapung ke Luar Layar & Tombol Settings Runtuh:* Akibat container navigasi `overflow-visible`, elemen `SidebarFooter` (`mt-auto`) terdorong keluar dari bagian bawah layar. Selain itu, header atas tidak memiliki `shrink-0` dan toggle button tidak terpusat di rail 80px.
- **Solusi:**
  1. *Presisi Ergonomi Squircle Terpusat & Anti-Shrink (Centering, Static Icons & Fitts's Law):*
     - Pada `ServiceNavItem`, `PlainNavItem`, dan `filteredMain`, tombol saat `isDesktopCollapsed` dirender dengan styling squircle terpusat: `w-11 h-11 shrink-0 mx-auto flex items-center justify-center rounded-xl cursor-pointer transition-colors`. Atribut `shrink-0` mencegah flexbox mengompresi / meresize tombol secara vertikal saat tinggi layar menyusut.
     - Ikon menu menggunakan ukuran statis `text-[24px] shrink-0` seragam di seluruh state (baik expanded maupun collapsed), menjamin ikon tidak pernah mengalami distorsi atau perubahan dimensi.
     - Ukuran 44x44px (`w-11 h-11`) memenuhi standar Fitts's Law dan pedoman WCAG touch target minimum (44x44px) dengan presisi simetri sempurna di tengah rail 80px (margin kiri-kanan masing-masing 18px).
     - Label teks tetap hadir di DOM sebagai `<span className="sr-only">{label}</span>` sehingga screen reader dan pengujian aksesibilitas tetap membaca nama menu dengan tepat.
     - Ditambahkan atribut `title` dan `aria-label` native tooltip di setiap item nav collapsed.
  2. *Ambient Running Status Indicator:*
     - Pada layanan aktif (`Apache`, `PHP`, `Database`) di `ServiceNavItem`, status running divisualisasikan dengan ambient emerald dot di sudut kanan atas squircle: `absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-emerald-500 ring-2 ring-white dark:ring-slate-900`.
     - Tooltip status informatif: `"Apache (Running)"` / `"Apache (Stopped)"`.
  3. *Divider Horizontal Halus Pengganti Section Headers:*
     - Teks judul seksi (`SERVICES`, `TOOLS`, `UTILITIES`) digantikan oleh garis divider tipis terpusat: `<div className="w-8 h-px bg-slate-200 dark:bg-slate-800 mx-auto my-1.5 shrink-0" role="separator" />`.
  4. *Stylized Scrollbar Seragam Tanpa Arrow (Slim 5px White Translucent):*
     - Mengubah container navigasi tengah menjadi seragam: `flex flex-col gap-1 py-2 px-2 flex-1 min-h-0 overflow-y-auto overflow-x-hidden custom-scrollbar`.
     - Menghapus deklarasi `scrollbar-width` dan `scrollbar-color` yang memicu browser Chromium/Edge WebView2 mengaktifkan scrollbar native Windows (yang memunculkan tombol panah arrow segitiga ▲/▼ dan ketebalan native yang mengganggu).
     - Menyelaraskan seluruh scrollbar (baik global maupun `.custom-scrollbar`) menggunakan WebKit styling murni dengan `width: 5px`, `::-webkit-scrollbar-button { display: none !important; width: 0; height: 0; }` (menjamin 0 simbol panah arrow), track transparan, dan thumb kapsul ramping `bg-slate-400/40 dark:bg-white/25 rounded-full hover:bg-slate-500/60 dark:hover:bg-white/45`. Tampilan scrollbar di Sidebar kini 100% identik dan seragam dengan modul-modul lainnya (putih tipis transparan, tidak tebal, dan bebas dari simbol panah arrow).
     - `SidebarFooter` dikunci dengan `shrink-0 mt-auto bg-surface dark:bg-slate-900 z-10`, menjamin ikon System Load (`memory` + CPU%) dan Notification Bell (`NotificationBell`) selalu ter-pin kokoh di bagian bawah layar tanpa pernah terpotong atau keluar dari viewport saat menu di-scroll.
     - `SidebarHeader` diberikan `shrink-0` dengan toggle button terpusat `justify-center w-full` saat collapsed.
- **Pengujian & Verifikasi:**
  - 29 unit test di `frontend/tests/components/Sidebar.test.tsx` lulus 100%, mencakup verifikasi centering classes (`w-11`, `h-11`, `mx-auto`, `justify-center`), scroll container classes (`overflow-y-auto`, `min-h-0`, `.custom-scrollbar`), running indicator dot (`bg-emerald-500`), role separator, dan persistensi footer pinning (`shrink-0`, `mt-auto`).
  - Seluruh rangkaian test terkait (`LogsPanel.test.tsx`, `i18n.test.ts`, `test_i18n_keys.py`) lulus 100%.
  - Kompilasi build produksi TypeScript & Vite (`npm run build`) sukses tanpa peringatan/error.

### 100. Gagal Autentikasi GitLab OAuth/PAT Karena Error Ekstraksi Profil & Missing Fallback ke REST API — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/gitlab_manager.py` (`authenticate()`, `_verify_gitlab_token_via_api()`)
  - `tests/test_services/test_gitlab_manager.py`
- **Masalah:**
  - Saat menghubungkan akun GitLab menggunakan mode OAuth atau token `glpat-`, pemanggilan `authenticate()` mengalami kegagalan dengan pesan kesalahan: `authentication failed for <host>. please check your token and host: {{e}}`.
  - Akar masalah pertama: `glab auth login` mengabaikan masukan token OAuth melalui argumen standar dan mencoba interaksi TTY interaktif jika stdin ditutup prematur.
  - Akar masalah kedua: Ekstraksi identitas akun hanya bergantung pada output regex CLI `glab`, bukan REST API resmi GitLab (`/api/v4/user`). Ketika CLI tidak terkonfigurasi atau host self-hosted memiliki pesan banner selamat datang kustom, parser gagal mendeteksi username pengguna.
- **Solusi:**
  - Menambahkan metode validasi langsung `_verify_gitlab_token_via_api(host, token, auth_type)` yang memanggil endpoint resmi GitLab `/api/v4/user` dengan header `PRIVATE-TOKEN` (untuk mode PAT/credentials) dan header `Authorization: Bearer <token>` (untuk mode OAuth).
  - Mengisolasi environment `GITLAB_TOKEN` dan `GITLAB_HOST` saat memanggil CLI subprocess `glab api user --hostname <host>` sebagai fallback andal jika panggilan HTTP langsung terhalang proxy/SSL lokal.
  - Mendukung input mode `credentials` (Username & Password / PAT) yang otomatis menyinkronkan token ke Git Credential Helper native Windows agar operasi push/pull repository tidak lagi meminta password manual.

### 101. Tailwind CSS v4 `@theme { --spacing-*: ... }` Membajak Utility Container Max-Width (`max-w-md`, `max-w-sm`) & Memicu Text Truncation — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/index.css` (`@theme`)
  - `frontend/src/components/HeaderMobile.tsx`
  - `frontend/src/components/EmptyState.tsx`
  - `frontend/src/menu/tools/git/GitComponents.tsx`
  - `frontend/src/menu/tools/git/GitLabIntegrationTab.tsx`
- **Masalah:**
  - Pada kartu akun Git dan GitLab (misalnya Empty State atau deskripsi kartu), teks panjang seperti `"Connect your GitLab account or add self-hosted instances..."` atau `"Add an account to manage push identity..."` tidak membentang secara horizontal ke samping, melainkan terpotong sempit dan memanjang ke bawah seperti tampilan mobile kecil di tengah desktop yang luas.
  - Investigasi akar masalah menemukan bahwa di `frontend/src/index.css`, blok `@theme` mendefinisikan custom spacing token: `--spacing-header-height: 4rem;` dan `--spacing-header-mobile-height: 3.5rem;`. Di Tailwind CSS v4, mendefinisikan namespace `--spacing-*` di dalam `@theme` tanpa ekstensi eksplisit dapat menimpa dan mengacaukan kalkulasi rentang lebar standar (`max-w-sm`, `max-w-md`, `max-w-lg`), menyebabkan utility `max-w-md` berkolaps menjadi sempit drastis.
- **Solusi:**
  - Menghapus deklarasi `--spacing-*` dari blok `@theme` di `index.css` dan mempertahankan variabel CSS custom murni di blok root (`--header-height: 4rem;` dan `--header-mobile-height: 3.5rem;`).
  - Mengubah penggunaan di `HeaderMobile.tsx` menjadi utility Tailwind standar `h-14` (3.5rem) dan `pt-14`.
  - Memperbarui seluruh kontainer deskripsi teks kartu Git, GitLab, dan Empty State dari pembatas sempit ke standar desktop `max-w-2xl mx-auto text-center`, sehingga teks dapat terbaca lega dan membentang proporsional ke samping.

### 102. Pembekuan Tak Berbatas Waktu (Infinite Hang) pada Git Credential Helper di Windows Tanpa Environment Non-Interaktif — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/git_manager.py` (`_store_git_credential()`, `_delete_git_credential()`)
  - `core/services/gitlab_manager.py` (`remove_gitlab_account()`, `authenticate()`)
  - `tests/test_services/test_git_manager.py`
  - `tests/test_services/test_gitlab_manager.py`
- **Masalah:**
  - Ketika menjalankan unit test (seperti `test_remove_gitlab_account` atau `test_save_git_account`), proses pengujian membeku (*hang*) tanpa henti selama lebih dari 12 menit.
  - Investigasi akar masalah menemukan bahwa pada instalasi Git for Windows (termasuk PortableGit), konfigurasi sistem bawaan mengaktifkan `credential.helper = helper-selector`. Ketika backend mengeksekusi `git credential approve` atau `git credential reject` melalui `subprocess.run()`, proses memunculkan dialog GUI interaktif Windows atau menunggu input konsol stdin yang tidak pernah datang pada background test runner, memicu deadlock permanen.
- **Solusi:**
  - Mengganti pemanggilan subprocess di `_store_git_credential` dan `_delete_git_credential` menggunakan `subprocess.Popen` dengan `stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL`.
  - Menyuntikkan environment non-interaktif eksplisit: `GIT_TERMINAL_PROMPT = "0"` dan `GCM_INTERACTIVE = "never"` untuk mematikan semua helper GUI interaktif di tingkat OS.
  - Menambahkan pembatas timeout ketat 2 detik (`proc.communicate(input=..., timeout=2)`) dengan fail-safe `proc.kill()` jika proses tidak selesai dalam waktu 2 detik.
  - Memastikan seluruh unit test meng-mock `_store_git_credential` dan `_delete_git_credential` secara presisi, memangkas durasi eksekusi test dari >12 menit menjadi hanya ~2.3 detik.

### 103. Bug Ikon Folder Rusak dengan Teks `"_GIT"` Meluber Keluar Kotak Akibat Ligature Tidak Valid (`folder_git`) pada Material Symbols — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/menu/tools/git/GitComponents.tsx` (`GitAssignedProjectsCard`)
  - `frontend/src/menu/tools/git/GitLabIntegrationTab.tsx` (`GitLabAssignedProjectsCard`)
- **Masalah:**
  - Pada daftar proyek GitLab dan kartu proyek di modul Git & GitLab, ikon folder muncul berbarengan dengan tulisan `"_GIT"` berukuran besar yang keluar dari batas kotak ikon `32x32px` (`w-8 h-8`).
  - Akar masalah: Kode merender string ligature `'folder_git'` (nama ikon dari *Lucide Icons* yang tidak ada di dalam font `@fontsource/material-symbols-outlined`). Karena font Material Symbols menggunakan mekanisme OpenType Ligature (`liga`), prefix `folder` dicocokkan sebagai gambar ikon Folder (📁), sedangkan sisa karakter `_git` yang tidak memiliki ligature dirender sebagai huruf teks mentah `"_GIT"` di sebelah ikon folder.
- **Solusi:**
  - Mengganti seluruh penggunaan `'folder_git'` menjadi ligature resmi Material Symbols Outlined yang valid (`'folder'` untuk proyek remote dan `'folder_open'` untuk proyek lokal / empty state).
  - Menambahkan `overflow-hidden select-none` pada kontainer kotak ikon (`w-8 h-8 rounded-lg ...`) sebagai pelindung visual.

### 104. Daftar Proyek GitHub Kosong Seusai Login Akibat Penolakan Password Biasa oleh GitHub API & Ketiadaan Fallback Publik — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/git_manager.py` (`save_git_account()`, `get_git_account_projects()`, `_verify_github_token_via_api()`)
  - `frontend/src/context/GitContext.tsx` (`handleSaveAccount()`, `handleSetDefaultAccount()`, `handleDeleteAccount()`)
  - `frontend/src/menu/tools/git/GitAccountModal.tsx`
  - `frontend/src/menu/tools/git/GitComponents.tsx` (`GitAssignedProjectsCard`)
- **Masalah:**
  - Ketika pengguna menambahkan akun GitHub menggunakan mode `credentials` (*Username & Password / PAT*) dan memasukkan password akun biasa (bukan Personal Access Token `ghp_...`), panggilan ke `https://api.github.com/user/repos` ditolak dengan `HTTP 401 Unauthorized` (karena GitHub telah menghentikan autentikasi password biasa sejak Agustus 2021).
  - Blok `except Exception: pass` menelan error 401 tanpa melakukan fallback ke endpoint publik `https://api.github.com/users/{username}/repos` dan tanpa mengirimkan peringatan ke UI.
  - Selain itu, `handleSaveAccount()` di `GitContext.tsx` tidak memanggil `fetchProjects()` seusai menyimpan akun baru.
- **Solusi:**
  - Menambahkan validasi token langsung ke `https://api.github.com/user` (`_verify_github_token_via_api`) saat menyimpan akun GitHub, serta mendukung login OAuth interaktif browser via `git-credential-manager.exe` untuk mode `gcm`.
  - Menambahkan fallback otomatis ke `https://api.github.com/users/{handle}/repos` dan flag `auth_warning: True` jika token tersimpan ditolak (HTTP 401/403), disertai banner `<InfoBox tone="warning">` dan tombol *Update Token* di UI.
  - Memastikan `handleSaveAccount`, `handleSetDefaultAccount`, dan `handleDeleteAccount` di `GitContext.tsx` serta `GitLabContext.tsx` langsung memanggil `await fetchProjects(...)`.

### 105. Potongan Karakter Kredensial Token Terekspos di UI & Update Action Hilang dari Dropdown CLI — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/git_manager.py` (`_mask_token()`)
  - `core/services/gitlab_manager.py` (`_mask_token()`)
  - `frontend/src/menu/tools/git/GitComponents.tsx` (`GitAccountsCard`)
  - `frontend/src/menu/tools/git/GitLabIntegrationTab.tsx` (`GitLabCoreSystemCard`, Connected Accounts)
  - `frontend/src/context/GitLabContext.tsx` (`handleUpdateClick()`, `fetchStatus()`)
- **Masalah:**
  - Card daftar akun Git dan GitLab menampilkan potongan token asli (`ghp_••••abcd` / `glpa••••1234`), melanggar prinsip *security in depth* dan membuat credential berisiko terekspos saat *screen sharing*.
  - Dropdown options pada kartu GitLab CLI tidak menyajikan opsi perbarui versi (*Update to vX.Y.Z*) saat sistem mendeteksi rilis versi yang lebih baru di server GitLab.
- **Solusi:**
  - Menghapus rendering potongan token dari komponen UI akun Git dan GitLab, serta mengubah backend `_mask_token()` agar mengembalikan konstanta `"••••••••"` statis tanpa melakukan *slicing* karakter token mentah.
  - Menambahkan aksi `"upgrade"` (`ui.update.update_to_target`) pada burger menu dropdown GitLab CLI ketika versi terbaru terdeteksi lebih tinggi dari versi terpasang, lengkap dengan dialog konfirmasi alert kustom dan progress tracking.

### 106. Pembekuan / Error Saat Akses Git/GitLab Host Internal Tanpa VPN & Deteksi Akun Warisan — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/git_manager.py` (`_discover_legacy_git_accounts()`, `save_git_account()`, `get_git_account_projects()`)
  - `core/services/gitlab_manager.py` (`_parse_glab_config_yml()`, `_migrate_legacy_glab_config()`, `authenticate()`, `get_account_projects()`, `get_recent_issues()`)
  - `core/services/terminal.py` (`_detect_git_entry()`, `_detect_gitlab_entry()`, `_apply_engine_env_vars()`)
  - `core/utils/network_utils.py` (`check_host_reachability()`)
  - `frontend/src/menu/tools/git/GitAccountModal.tsx` & `GitLabAccountModal.tsx`
  - `frontend/src/context/GitContext.tsx` & `GitLabContext.tsx`
  - `frontend/src/menu/tools/git/GitComponents.tsx` & `GitLabIntegrationTab.tsx`
- **Masalah:**
  - Saat membuka menu Git atau GitLab untuk akun internal organisasi (misal `git.neuron.id`) tanpa terhubung ke VPN, proses backend mencoba melakukan panggilan REST API atau CLI glab ke host remote. Karena jaringan tidak dapat dijangkau, proses membeku hingga 15-30 detik atau melemparkan error pop-up tak terduga.
  - Akun yang sudah terkonfigurasi di file bawaan glab (`%LOCALAPPDATA%\glab-cli\config.yml`) atau `~/.gitconfig` tidak terbaca di instalasi VyloServe.
  - Biner Git dan GitLab portabel yang diisolasi (tidak diregistrasikan ke system PATH OS) tidak dapat diakses di terminal saat pengguna memilih environment profile `VyloServe Stack`.
- **Solusi:**
  - Mengimplementasikan helper probe socket cepat `check_host_reachability(host, default_port=443, timeout=1.5)` non-blocking di `core/utils/network_utils.py`.
  - Menambahkan opsi `requires_vpn` pada modal Add/Edit Account Git dan GitLab. Jika flag aktif dan host tidak dapat dijangkau, pemanggilan API remote di-*short-circuit* (dilewati dengan cepat) dan UI menampilkan banner peringatan graceful *"VPN Connection Required"* dengan tombol *"Retry Connection"*, sementara repositori lokal di `www/` tetap dapat dipindai dan ditampilkan tanpa freeze.
  - Menambahkan migrasi otomatis akun warisan dari `~/.gitconfig`, Windows Credential Helper, dan `%LOCALAPPDATA%\glab-cli\config.yml` (khususnya host `git.neuron.id` dan user `galih`).
  - Menambahkan deteksi `git` dan `glab` portabel yang terisolasi ke dalam `get_runtimes_matrix()` di `core/services/terminal.py` dan menginjeksi direktori binernya (beserta `usr/bin`, `mingw64/bin` PortableGit) ke variabel PATH saat memilih environment `VyloServe Stack`.

### 107. Standardisasi Ekstensi Reusable `<Card>` (`headerActions`), Strict Typing `<InfoBox>` (`tone`/`icon`), dan `<FieldLabel>` — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/components/Card.tsx`
  - `frontend/src/menu/tools/port-manager/Main.tsx`
  - `frontend/src/menu/utilities/json-studio/Main.tsx`
  - `frontend/src/menu/utilities/jwt-debugger/Main.tsx`
  - `frontend/src/utils/jwtDebugger.ts`
- **Masalah:**
  - Komponen generik `<Card>` awalnya hanya memiliki slot `dropdownActions` (tombol burger `more_vert`) dan `footerActions`. Modul yang membutuhkan tombol aksi di kanan atas judul kartu (seperti tombol *Sample*, *Clear*, atau *Copy*) terpaksa menjejalkannya di dalam `children` atau menduplikasi header manual, yang merusak keseragaman layout.
  - Saat penulisan komponen baru, terjadi ketidakcocokan tipe terhadap kontrak primitif UI: `<InfoBox>` membutuhkan prop `tone` dan wajib memiliki `icon`, `<FieldLabel>` menggunakan `children` dan `visuallyHidden` (bukan prop `label`), serta `<StatusBadge>` membutuhkan prop `status` (bukan `label`).
  - Web Crypto API `subtle.verify()` menolak passing objek `Uint8Array` bertipe `Uint8Array<ArrayBufferLike>` pada TypeScript strict mode karena kompatibilitas `SharedArrayBuffer` vs `ArrayBuffer`.
- **Solusi:**
  - Menambahkan prop resmi `headerActions?: ReactNode` pada `Card.tsx` yang dirender di samping `dropdownActions` di pojok kanan atas kartu, serta mengatur `gridCols="grid-cols-1"` pada kartu utilitas single-column agar kontennya tidak terbelah menjadi 4 kolom CSS grid secara tak sengaja.
  - Memperbaiki seluruh pemanggilan komponen reusable ke kontrak aslinya (`<InfoBox tone="warning" icon="warning">`, `<FieldLabel htmlFor="..." visuallyHidden>{text}</FieldLabel>`, dll.).
  - Mengonversi buffer `subtle.verify()` secara eksplisit menggunakan `.buffer as ArrayBuffer` untuk menjamin keamanan tipe TypeScript DOM.

### 108. Popover Menu Settings di Sidebar Terpotong / Tidak Muncul Karena `overflow-hidden` pada `SidebarFooter` — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/components/Sidebar.tsx`
  - `frontend/tests/components/Sidebar.test.tsx`
- **Masalah:**
  - Saat pengguna menekan tombol gear (Settings) di footer Sidebar (mode normal/expanded), menu popover yang berisi opsi "Settings" dan "Quit" tidak muncul ke layar.
- **Penyebab (Root Cause):**
  - Pada pembaruan transisi zero-bleed sidebar sebelumnya, class `overflow-hidden` ditambahkan ke kontainer pembungkus `SidebarFooter` (`div.border-t.mt-auto`). Karena kontainer ini merupakan *relative containing block* untuk menu popover yang diposisikan secara absolut di atasnya (`absolute bottom-full mb-2`), aturan rendering CSS browser memotong (*clipping*) 100% elemen popover yang berada di luar area vertikal `SidebarFooter` (~56px). Tes jsdom lolos sebelumnya karena jsdom tidak menghitung *CSS bounding box clipping*.
- **Solusi:**
  - Menghapus `overflow-hidden` dari elemen `SidebarFooter` di `Sidebar.tsx`. Kontainer induk `<nav>` sendiri sudah memiliki `overflow-hidden` untuk membatasi transisi lebar sidebar, dan label `system_load` sudah memiliki isolasi `overflow-hidden truncate` sendiri, sehingga penghapusan ini aman tanpa risiko visual bleed.
  - Menambahkan atribut aksesibilitas lengkap pada tombol gear (`title`, `aria-label`, `aria-haspopup="true"`, `aria-expanded`) serta menambahkan listener keyboard `Escape` untuk menutup popover secara ergonomis.
  - Menambahkan regression unit test di `Sidebar.test.tsx` yang memvalidasi bahwa `SidebarFooter` tidak memiliki `overflow-hidden` dan bahwa penekanan tombol `Escape` atau klik di luar menutup menu dengan benar.

### 109. Warna Teks Input Port Menjadi Hitam di Tema Gelap & Standarisasi Komponen Reusable `<Input>` Serta Signifier Horizontal Scroll `<FilterChips>` — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/components/Input.tsx` (komponen baru)
  - `frontend/src/components/FilterChips.tsx`
  - `frontend/src/menu/tools/mail-sandbox/components/MailServerCard.tsx`
  - `frontend/src/menu/tools/mail-sandbox/components/MailInboxList.tsx`
  - `frontend/src/menu/tools/webhook-inspector/components/WebhookListenerCard.tsx`
  - `frontend/src/menu/tools/webhook-inspector/components/WebhookHistoryList.tsx`
  - `frontend/src/menu/tools/webhook-inspector/components/WebhookResponseConfigModal.tsx`
  - `frontend/src/menu/tools/webhook-inspector/components/ApiClientWorkspace.tsx`
  - `frontend/tests/components/Input.test.tsx`
  - `frontend/tests/components/FilterChips.test.tsx`
- **Masalah:**
  - Input port pada Mail Sandbox (`MailServerCard.tsx`) dan Webhook Inspector (`WebhookListenerCard.tsx`) menampilkan angka port berwarna hitam pekat di atas background gelap (`dark:bg-slate-800`), sehingga hampir tidak terbaca di seluruh tema gelap (kontras < 1.5:1, gagal WCAG 2.1 AA). Hal ini terjadi karena komponen input ditulis manual tanpa menyertakan class warna teks eksplisit (`text-slate-900 dark:text-slate-100`), sehingga browser menerapkan *user-agent stylesheet* default (`input { color: canvastext / #000000 }`).
  - Tidak adanya komponen primitif `<Input>` di `components/` menyebabkan duplikasi kode styling input di banyak file secara manual.
  - Pada `<FilterChips>` yang menggunakan `overflow-x-auto no-scrollbar`, ketika ruang horizontal menyempit (mis. di kolom split `lg:col-span-4` atau layar resolusi minimum `1024x768`), chip yang terpotong terlihat seperti bug layout terpotong (*hard-clip*) karena ketiadaan *Signifier* (penanda visual kontinuitas Gestalt). Selain itu, kursor mouse Windows desktop tidak dapat menggeser kontainer secara horizontal menggunakan roda mouse vertikal tanpa menekan tombol Shift.
- **Solusi:**
  - Membuat komponen primitif reusable `<Input>` (`frontend/src/components/Input.tsx`) dengan jaminan token warna theme-aware di ke-15 tema, dukungan `size` (`sm`/`md`), `mono`, `leftIcon`, `rightIcon`, tombol `onClear`, dan `forwardRef` native.
  - Memigrasikan seluruh input port, search bar, dan config input di Mail Sandbox dan Webhook Inspector ke komponen `<Input>`.
  - Meningkatkan `<FilterChips.tsx>` dengan deteksi overflow dinamis (`ResizeObserver` + `onScroll`), gradasi transisi lembut (*edge fade mask*) dan tombol panah mini (`‹` / `›`) yang hanya muncul saat konten meluber, konversi putaran roda mouse vertikal ke scroll horizontal (`onWheel`), serta auto-scroll chip terpilih ke area pandang (`scrollIntoView`).
  - Menambahkan key i18n sinkron `common.scroll_left` dan `common.scroll_right` pada kedua locale (`en` & `id`), serta menambahkan 18 unit tests baru di `Input.test.tsx` dan `FilterChips.test.tsx`.

### 110. Startup Module Health Check, Self-Healing Auto-Recovery, Safe Cleansing, & DBeaver-Style Bootstrapper Loading — SUDAH DIIMPLEMENTASIKAN
- **Lokasi:**
  - `core/services/health_manager.py` (layanan backend baru)
  - `core/api.py` (`emit_bootstrap_status()`, `run_startup_health_check()`)
  - `core/services/apache.py` (`restore_httpd_conf()`)
  - `core/services/php.py` (`ensure_php_config()`)
  - `core/services/database.py` (`ensure_instance_config()`)
  - `frontend/src/components/skeleton/AppSkeletonLayout.tsx` (DBeaver Bootstrapper Overlay)
  - `frontend/src/App.tsx` (alur pemanggilan health check dan Alert modal laporan)
  - `tests/test_services/test_health_manager.py` (11 unit tests baru)
  - `frontend/tests/components/skeleton/AppSkeletonLayout.test.tsx` & `frontend/tests/App.test.tsx`
- **Tantangan & Kebutuhan Desain:**
  - Saat file biner atau konfigurasi modul terhapus (mis. oleh antivirus atau edit manual yang salah), aplikasi mengalami kegagalan proses tanpa penanganan otomatis.
  - Namun, penghapusan naif saat recovery gagal berisiko fatal: jika pengguna sedang offline (tanpa internet), modul bisa terhapus sia-sia (*false purge*), dan pada database, penghapusan biner tidak boleh menghapus `dataDir` (tabel/data SQL berharga milik pengguna).
  - Selain itu, proses startup membutuhkan indikator status visual yang elegan tanpa lompatan tata letak (Zero CLS).
- **Solusi:**
  - Mengimplementasikan `HealthManager` dengan arsitektur 3-Tier Self-Healing:
    - **Tier 1 (Instant Local Config Recovery, < 150ms):** Meregenerasi `php.ini`, `httpd.conf`, `vhosts.conf`, `my.ini`, dan `redis.conf` secara lokal serta membersihkan file/folder orphan `temp_*`.
    - **Tier 2 (Online Binary Auto-Recovery):** Mengunduh ulang biner yang hilang dari mirror online jika tersedia dan koneksi internet aktif.
    - **Tier 3 (Safe Cleansing & Proteksi Data SQL):** Jika versi online sudah tidak tersedia, modul yang rusak dihapus dan konfigurasinya dicabut dari JSON/PATH, namun **`dataDir` database tetap diamankan** dan jalurnya dilaporkan kepada pengguna.
    - **Proteksi Mode Offline:** Modul yang rusak tidak dihapus saat pengguna sedang offline (*deferred offline*).
  - Menghadirkan **DBeaver-Style Bootstrapper Overlay** di atas `AppSkeletonLayout` dengan progress bar halus dan status verifikasi real-time yang langsung bertransisi tanpa kedip ke Dashboard.
  - Menambahkan laporan dialog Alert modal jika terdapat modul yang dibersihkan atau ditangguhkan secara offline.

### 111. Uncancelled Background `threading.Timer` Memanggil `os._exit(0)` Membunuh Test Suite Pytest — SUDAH DIPERBAIKI
- **Lokasi:**
  - `main.py` (`AppLifecycle.perform_exit()`)
  - `tests/test_main.py`
- **Masalah:**
  - `AppLifecycle.perform_exit()` menyalakan failsafe watchdog timer `threading.Timer(3.0, lambda: os._exit(0)).start()` tanpa menyimpan referensinya dan tanpa membatalkannya di blok `finally:`.
  - Ketika test runner `pytest` menjalankan `tests/test_main.py`, unit test untuk `perform_exit()` me-mock `os._exit` selama durasi pemanggilan fungsi (~10ms). Segera setelah test tersebut selesai, mock unpatch kembali ke `os._exit` asli bawaan OS.
  - Tepat 3.0 detik kemudian di tengah eksekusi test suite (saat pytest baru menjalankan ~1% dari total 1.158 test), thread timer tersebut memicu pemanggilan `os._exit(0)` asli OS. Proses pytest langsung terbunuh secara instan dengan exit code 0, menyebabkan kegagalan penulisan `coverage.xml` baru (file coverage menjadi basi/stale dan 7 modul backend baru terbaca 0% covered oleh SonarQube).
- **Solusi:**
  - Menyimpan instance timer ke variabel lokal `watchdog = threading.Timer(3.0, lambda: os._exit(0))`, menandainya sebagai daemon thread (`watchdog.daemon = True`), dan di dalam blok `finally:` memanggil `watchdog.cancel()` tepat sebelum `os._exit(0)`.
  - Memperbarui `tests/test_main.py` dengan assertion eksplisit untuk memverifikasi `watchdog.start()` dan `watchdog.cancel()` dipanggil secara konsisten.

### 112. Translasi Bootstrapper Hilang pada Mode Production (`sys.frozen`), False-Positive Corrupted Report pada GitLab CLI, dan Kelengkapan Dependensi PyInstaller `main.spec` — SUDAH DIPERBAIKI
- **Lokasi:**
  - `main.spec` (`datas`, `webview_datas`, `certifi_datas`)
  - `core/utils/splash_window.py` (`_load_locale()`)
  - `core/services/health_manager.py` (`_check_glab()`, `check_health()`)
  - `tests/test_utils/test_splash_window.py`
  - `tests/test_services/test_health_manager.py`
- **Masalah:**
  1. Saat aplikasi dikompilasi menggunakan PyInstaller (`main.spec`), direktori translasi `frontend/src/locales/` tidak disertakan di dalam array `datas`. Akibatnya, pada mode production (`sys.frozen = True`), bootstrapper native splash screen (`SplashWindow`) tidak menemukan berkas `translation.json` di dalam folder sementara `sys._MEIPASS`. Hal ini menyebabkan teks status inisialisasi pada splash screen kosong atau hanya menampilkan translation key mentah (seperti `backend.health.cleanup_orphans`) saat aplikasi baru dibuka.
  2. Fungsi `_load_locale()` di `splash_window.py` mengonstruksi path secara relatif dari direktori kerja, sehingga gagal membaca file locale saat dijalankan dari executable hasil packaging PyInstaller.
  3. Pada `HealthManager._check_glab()`, evaluasi integritas modul GitLab CLI menganggap modul berstatus "corrupted" jika biner `glab.exe` tidak ditemukan pada path yang ditentukan, padahal modul tersebut memang belum pernah diinstal oleh pengguna (status belum terpasang). Akibatnya, pada mode production selalu muncul laporan peringatan palsu (*false-positive*) "GitLab CLI module corrupted" setiap kali aplikasi dibuka pertama kali.
- **Solusi:**
  1. Memperbarui `main.spec` dengan menambahkan mapping `('frontend/src/locales', 'frontend/src/locales')` pada tuple `datas`, serta memastikan dependensi `webview_datas` dan `certifi_datas` diikutsertakan secara deklaratif.
  2. Memperbarui `core/utils/splash_window.py` dengan helper `get_resource_path()` yang secara transparan mencari berkas locale di `sys._MEIPASS` saat `sys.frozen` aktif, dengan fallback ke direktori proyek saat development.
  3. Memperbaiki logika `_check_glab()` di `core/services/health_manager.py`: membedakan kondisi "belum terpasang" (`installed = False` pada konfigurasi) dari kondisi "rusak" (tercatat terinstal namun biner `glab.exe` hilang secara fisik). Jika modul belum diinstal pengguna, health check menandainya sebagai non-fatal/skipped tanpa menaikkan error report ke layar.
  4. Menambahkan test suite komprehensif di `tests/test_utils/test_splash_window.py` dan `tests/test_services/test_health_manager.py` yang memverifikasi skenario `sys.frozen`, pemuatan translasi bilingual, dan penanganan status uninstalled glab.

### 113. Deadlock Kredensial Usang Windows Vault & Pesan Error Paradoksal pada Login GitHub Mode GCM — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/git_manager.py` (`_authenticate_via_gcm_interactive()`, `_verify_github_account_on_save()`, `_resolve_gcm_and_github_token()`, `_delete_git_credential()`, `_store_git_credential()`)
  - `frontend/src/menu/tools/git/GitAccountModal.tsx`
  - `frontend/src/locales/en/translation.json` & `frontend/src/locales/id/translation.json` (`tools.git.gcm_browser_hint`)
  - `tests/test_services/test_git_manager.py`
- **Masalah:**
  1. *Deadlock Kredensial Stale dari Windows Credential Vault:* Saat pengguna memilih mode autentikasi *Git Credential Manager (GCM)* untuk menghubungkan akun GitHub, VyloServe mengeksekusi `git-credential-manager.exe get`. Jika di Windows Credential Manager mesin host sudah ada entri kredensial lama/kedaluwarsa atau dummy sisa pengujian (misal target `git:https://github.com` dengan user `octocat`), perintah `get` GCM tidak memunculkan jendela browser melainkan langsung mengembalikan kredensial basi tersebut.
  2. *Pesan Error Paradoksal:* Ketika kredensial tersebut diverifikasi ke API GitHub (`https://api.github.com/user`), GitHub merespons HTTP 401 Unauthorized. Backend awalnya selalu mengembalikan error key generik `"backend.git.github_pat_required"` yang berbunyi *"Autentikasi gagal untuk github.com. GitHub tidak lagi menerima password akun biasa—silakan masukkan Personal Access Token yang valid (ghp_... dengan scope 'repo') atau gunakan Login Browser GCM"*. Pesan ini secara paradoksal menyuruh pengguna menggunakan "Login Browser GCM" padahal pengguna sedang berada di mode GCM.
  3. *Tidak Ada Pembersihan Otomatis:* Karena VyloServe tidak menghapus kredensial yang ditolak tersebut dari GCM helper, kredensial basi tetap mengendap di vault selamanya, membuat pengguna terjebak dalam kegagalan berulang tanpa pernah bisa memicu login browser interaktif.
- **Solusi:**
  1. *Self-Healing Credential Vault:* Memperbarui `_resolve_gcm_and_github_token()` sehingga jika token yang diperoleh dari GCM ditolak oleh GitHub API, backend secara otomatis memanggil `_delete_git_credential()` untuk mereject dan membersihkan entri invalid dari Git Credential Helper, lalu secara otomatis mencoba memicu pemanggilan `_authenticate_via_gcm_interactive()` sekali lagi dengan vault yang sudah bersih (sehingga browser OAuth interaktif benar-benar terbuka).
  2. *Spesifikasi Translation Key Mode GCM:* Memperbarui `_verify_github_account_on_save()` agar saat `auth_mode == 'gcm'`, error yang dikembalikan adalah `"backend.git.gcm_auth_failed"` (bukan `"backend.git.github_pat_required"`).
  3. *Pencocokan Preferred Username pada Payload GCM:* Mengirimkan parameter `username` pada payload stdin GCM jika pengguna telah memasukkannya di form modal, mencegah GCM memilih sembarang akun dari vault.
  4. *Panduan Visual UI:* Menambahkan komponen `InfoBox` informatif di `GitAccountModal.tsx` yang menerangkan cara kerja GCM dan alur penyegaran otomatis kredensial saat menekan Simpan Akun.
  5. *Unit Testing & Isolasi:* Menambahkan unit test `test_gcm_self_healing_cleans_stale_vault_and_retries` dan `test_gcm_auth_failed_returns_gcm_error_not_pat_required` di `tests/test_services/test_git_manager.py`.

### 114. Mismatch Signature API `get_gitlab_status` yang Menyebabkan Status GitLab CLI di UI Tetap 'Belum Terpasang' Setelah Instalasi Sukses — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/api.py` (`get_gitlab_status()`)
  - `core/services/gitlab_manager.py` (`get_glab_status()`)
  - `frontend/src/context/GitLabContext.tsx` (`fetchStatus()`)
  - `tests/test_services/test_api.py` (`test_gitlab_endpoints`)
- **Masalah:**
  1. *Ketidaksesuaian Jumlah Argumen (Arity Mismatch):* Di frontend React (`GitLabContext.tsx:220`), fungsi dipanggil sebagai `await api.get_gitlab_status(true)` (mengirimkan argumen boolean `silent`). Sementara di backend Python (`core/api.py:1114`), fungsi didefinisikan sebagai `def get_gitlab_status(self):` tanpa menerima argumen apa pun.
  2. *Exception Tertelan di Runtime Pywebview:* Di lingkungan desktop nyata, Pywebview meneruskan argumen dari JavaScript ke fungsi Python. Python melempar `TypeError: Api.get_gitlab_status() takes 1 positional argument but 2 were given`. Di `GitLabContext.tsx`, exception ini tertelan oleh blok `catch` kosong (`// Best effort fetch`).
  3. *Dampak UI:* Pemanggilan `setStatusData(res)` tidak pernah dieksekusi. Meskipun biner `glab.exe` telah berhasil diunduh dan diekstrak ke `bin/glab/` (ditandai dengan toast hijau "Instalasi berhasil"), state React tetap bernilai default `{ installed: false }`. Akibatnya, tab GitLab terus menampilkan *EmptyState* meminta instalasi dan tombol di header tetap bertuliskan "Pasang CLI".
- **Solusi:**
  1. Memperbarui signature `get_gitlab_status(self, silent: bool = False, *args, **kwargs)` di `core/api.py` dan `get_glab_status(self, silent: bool = False, *args, **kwargs)` di `core/services/gitlab_manager.py` agar kompatibel penuh dengan berbagai pola pemanggilan.
  2. Memperbarui `frontend/src/context/GitLabContext.tsx` agar memanggil `api.get_gitlab_status(silent)` dan menambahkan error logging `console.error('Failed to fetch GitLab status', error)` di blok `catch` agar tidak ada exception yang tertelan tanpa jejak di konsol devtools.
  3. Menambahkan unit test komprehensif di `tests/test_services/test_api.py` yang memvalidasi pemanggilan `api.get_gitlab_status()` tanpa argumen, dengan argumen boolean positional, dan dengan keyword arguments.

### 115. MD Viewer Doc AI Copilot Respon Hening / Macet dan Bubble Loading Tidak Muncul — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/menu/tools/markdown-viewer/DocAiDrawer.tsx`
  - `frontend/tests/menu/tools/markdown-viewer/DocAiCopilot.test.tsx`
- **Masalah:**
  1. *Pesan Error Hilang Saat Stream Gagal di Awal:* Di `handleQaChunk`, logika pengecekan error hanya memeriksa `if (last?.role === 'assistant')`. Jika backend menembakkan `detail.error` pada chunk pertama (sebelum ada teks chunk yang masuk), pesan terakhir di array riwayat adalah pesan pengguna (`role: 'user'`). Akibatnya blok penanganan error di-skip total, `isQaGenerating` dimatikan tanpa menambahkan bubble respon apa pun ke UI.
  2. *Ketiadaan Indikator Loading Nyata:* Berbeda dari AI Assistant utama yang menampilkan `<SkeletonChatMessage />`, tab Q&A Doc AI Copilot tidak menampilkan bubble loading apapun saat menunggu chunk pertama. Pengguna mengira proses chat macet atau tidak merespons.
  3. *Ketiadaan Failsafe Timeout:* Jika proses query AI di backend mengalami hang tanpa callback atau pemutusan koneksi, UI berada dalam status `isQaGenerating` selamanya.
- **Solusi:**
  1. Mengimpor dan mengintegrasikan `<SkeletonChatMessage />` di `DocQaTabView` saat `isQaGenerating` bernilai aktif dan belum ada balasan dari assistant.
  2. Mengupdate `handleQaChunk` sehingga bila `detail.error` hadir sebelum ada teks chunk assistant, pesan error otomatis di-append sebagai bubble balasan baru (`role: 'assistant'`) dengan pesan error yang diterjemahkan.
  3. Menambahkan failsafe timeout timer (45 detik) pada `handleSendQa` yang otomatis membatalkan proses dan memunculkan notifikasi timeout ramah jika stream tidak kunjung tiba.
  4. Menambahkan skeleton loading beranimasi pada `DocSummaryTabView` saat summary sedang digenerate dari kondisi kosong.

### 116. Transisi Kasar Saat Hover Treeview dalam Mode Lipat pada MD Viewer — SUDAH DIPERBAIKI
- **Lokasi:**
  - `frontend/src/menu/tools/markdown-viewer/Main.tsx`
  - `frontend/tests/menu/tools/markdown-viewer/Main.test.tsx`
- **Masalah:**
  1. *Unmount Instan Tanpa Exit Animation:* Peek drawer treeview di-mount/unmount secara instan menggunakan ekspresi kondisional `{isPeeking && isSidebarCollapsed && ...}`. Saat kursor mouse keluar, elemen langsung dicabut dari DOM sehingga animasi transisi penutupan tidak berjalan dan terasa kasar/patah-patah bagi pengguna.
- **Solusi:**
  1. Menerapkan transisi **Modern Floating Glass Peek**: Drawer dikendalikan oleh kombinasi state `isPeeking` (visibilitas & transformasi CSS) dan `isPeekMounted` (siklus hidup DOM dengan exit animation 300ms).
  2. Menggunakan transisi CSS halus: `transition-all duration-300 ease-[cubic-bezier(0.16,1,0.3,1)]` dengan perubahan `opacity-0 -translate-x-4 scale-[0.98] pointer-events-none` menuju `opacity-100 translate-x-0 scale-100 pointer-events-auto`, dilengkapi efek `backdrop-blur-md` dan material tema modern.
  3. Mengatur timer hover intent: 100ms mouse enter debounce dan 250ms mouse leave debounce untuk mencegah flickering.

### 117. Modul Database Fisik di Folder `bin/` Tidak Dikenali oleh Aplikasi Saat `databases.json` Tidak Sinkron — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/database.py` (`discover_orphan_databases()`, `_detect_db_engine_and_exe()`, `_extract_db_version_from_binary()`)
  - `core/services/health_manager.py` (`_check_and_heal_databases()`)
  - `core/api.py` (`discover_orphan_databases()`)
  - `frontend/src/locales/en/translation.json`, `frontend/src/locales/id/translation.json` (`backend.health.recovered_orphan_database`)
  - `tests/test_services/test_database.py`, `tests/test_services/test_health_manager.py`, `tests/test_services/test_api.py`
- **Masalah:**
  1. *Ketiadaan Pengecekan Folder Fisik Database:* Berbeda dari Apache, PHP, dan Runtimes yang memindai folder fisik di `bin/`, `HealthManager` dan `DatabaseManager` hanya memeriksa entri yang sudah tercatat di `data/databases.json`.
  2. *Modul Fisik Menjadi Yatim (Orphan):* Jika folder fisik database (seperti `bin/database/mysql_13_1_1` atau `bin/database/redis_5_0_14_1`) terpasang tetapi `databases.json` hilang, ter-reset, atau instalasi berasal dari migrasi direktori/legacy, aplikasi tidak mengenali database tersebut dan modul tidak pernah muncul di UI.
- **Solusi:**
  1. Mengimplementasikan `discover_orphan_databases()` pada `DatabaseManager` untuk memindai subfolder di `bin/database/` serta subfolder ber-prefix database di root `bin/` (`mysql*`, `mariadb*`, `redis*`, `postgres*`).
  2. Memvalidasi keberadaan berkas biner utama (`mysqld.exe`, `redis-server.exe`, `postgres.exe`), menjalankan flag `--version` secara silent untuk mendapatkan engine dan versi presisi, serta memverifikasi direktori data dan konfigurasi (`ensure_instance_config`).
  3. Mencegah konflik alokasi port dengan mencari port bebas berikutnya jika port default sudah terpakai oleh database lain.
  4. Mengintegrasikan penemuan orphan ini ke dalam tahap health check startup `HealthManager._check_and_heal_databases` dengan tipe pemulihan `"orphan_adopted"` dan pesan notifikasi translasi bilingual `backend.health.recovered_orphan_database`.
  5. Menambahkan rangkaian unit test backend komprehensif di `test_database.py`, `test_health_manager.py`, dan `test_api.py`.

### 118. Status Root CA Selalu "Not Trusted" di Modul Projects Karena Panggilan UAC Bersifat Asinkron (Fire-and-Forget) — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/ssl_manager.py` (`_trust_ca_in_system_store()`, `install_ca_cert()`)
  - `frontend/src/menu/projects/ProjectSslHostsModal.tsx` (`handleTrustCa()`)
  - `tests/test_services/test_ssl_manager.py`, `tests/test_services/test_ssl_hosts_overview.py`
- **Masalah:**
  1. *Eksekusi Asinkron ShellExecuteW:* Di `_trust_ca_in_system_store()`, instalasi sertifikat elevated menggunakan `ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", ...)`. Pemanggilan ini bersifat asinkron fire-and-forget; proses Python langsung mengembalikan status sukses sebelum `certutil -addstore` selesai dieksekusi oleh OS.
  2. *False Negative Status Pengecekan Frontend:* Frontend langsung memicu `fetchOverview()` sesaat setelah menerima response, sehingga `certutil -store root` mendeteksi sertifikat belum ada di root store. Status badge di UI tetap "Not Trusted" walau pengguna telah menyetujui prompt UAC.
- **Solusi:**
  1. Mengganti `ShellExecuteW` dengan eksekusi PowerShell tersinkronisasi menggunakan flag `-Wait`: `Start-Process certutil.exe -ArgumentList '-addstore', '-f', 'Root', '...' -Verb RunAs -Wait -WindowStyle Hidden` melalui `run_silent_command`.
  2. Memverifikasi secara langsung keberadaan sertifikat di root certificate store OS via `self.is_ca_installed()` sebelum mengembalikan status hasil operasi.
  3. Menambahkan short polling failsafe di frontend pada `handleTrustCa` untuk mengantisipasi potensi jeda sinkronisasi cache certutil OS.

### 119. Pemetaan Domain Hosts Projek Kosong dan Kurang Edukatif Bagi Pengguna — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/project.py` (`_extract_managed_hosts_domains()`, `_build_domain_host_entries()`, `get_ssl_hosts_overview()`)
  - `frontend/src/menu/projects/ProjectSslHostsModal.tsx` (Educational EmptyState & status file hosts)
  - `frontend/src/menu/projects/Main.tsx` (`onOpenNewProject` integration)
  - `frontend/tests/menu/projects/ProjectSslHostsModal.test.tsx`, `tests/test_services/test_ssl_hosts_overview.py`
- **Masalah:**
  1. *Empty State Pasif & Membingungkan:* Saat belum ada projek atau saat `projects.json` kosong, tabel pemetaan domain hanya menampilkan pesan statis tanpa arahan aksi, membuat pengguna ragu apakah fitur domain mapping ke hosts OS berjalan.
  2. *Domain Aktif di Hosts OS Tidak Terdeteksi Jika File Projek Kosong:* Entri hanya di-generate dari `self.get_projects()`. Jika file hosts sistem sudah memuat blok `# --- BEGIN VYLOSERVE HOSTS ---` dari konfigurasi sebelumnya, domain-domain aktif tersebut tidak dimunculkan di UI.
- **Solusi:**
  1. Mengimplementasikan `_extract_managed_hosts_domains()` pada `ProjectManager` untuk mengekstrak seluruh domain yang aktif dipetakan dalam blok managed hosts OS, sehingga domain tetap tampil di daftar hosts inspector sekalipun list projek lokal belum ter-load.
  2. Menghadirkan **Educational Empty State** lengkap dengan ikon `dns`, judul edukatif, panduan alur kerja pemetaan otomatis 127.0.0.1 + SSL, dan tombol aksi `[+ Tambah Projek Baru]` yang langsung terhubung ke modal pembuatan projek.
  3. Menampilkan status keterbacaan file hosts OS (`Terbaca` & info proteksi Administrator) secara transparan pada inspector.

### 120. Potensi Kehilangan Data Konfigurasi Projek & Riwayat MD Viewer Pasca-Update Aplikasi — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/utils/system_utils.py` (`get_backup_dir()`)
  - `core/services/updater.py` (`_create_pre_update_backup()`, `_prune_old_backups()`, `install_update()`)
  - `core/services/health_manager.py` (`_check_and_heal_data_retention()`, `run_startup_health_check()`)
  - `frontend/src/menu/tools/markdown-viewer/Main.tsx` (Dual-Persistence localStorage & backend settings)
  - `tests/test_utils/test_system_utils.py`, `tests/test_services/test_updater.py`, `tests/test_services/test_health_manager.py`, `frontend/tests/menu/tools/markdown-viewer/Main.test.tsx`
- **Masalah:**
  1. *Pemberian Data Default Saat Update:* Pada mode production, installer update menjalankan instalasi yang dapat menimpa isi direktori `data/` dengan template awal yang kosong, menyebabkan riwayat projek, database, dan webview storage hilang pasca-update.
  2. *Single Storage di MD Viewer:* Riwayat folder/dokumen MD Viewer sebelumnya hanya disimpan di `localStorage` webview browser. Ketika webview storage ter-flush atau ter-reset oleh update, riwayat last opened folder/file langsung musnah.
- **Solusi:**
  1. **Direktori Persisten Cadangan Mandiri:** Mengimplementasikan `get_backup_dir()` yang mengarahkan ke `%APPDATA%/VyloServe/backups/` (Windows) atau `~/.config/vyloserve/backups/` (Linux), terisolasi total dari folder instalasi aplikasi.
  2. **Pre-Update Safe Snapshot:** Pada `UpdaterManager.install_update()`, sebelum installer dieksekusi, dibuat snapshot arsip `.zip` dari seluruh direktori `data/` (termasuk konfigurasi JSON, ssl, dan webview storage) ke direktori backup persisten dengan rotasi otomatis 5 snapshot terbaru.
  3. **Startup Auto-Restoration:** Menambahkan tahap evaluasi retensi data pada `HealthManager.run_startup_health_check()`. Jika berkas data utama kosong pasca-update, sistem otomatis memulihkannya dari snapshot pre-update dengan proteksi path-traversal (anti Zip Slip) dan mencatatnya ke hasil health check.
  4. **Dual-Persistence MD Viewer:** Riwayat recent folders di MD Viewer disimpan ke `localStorage` DAN disinkronkan ke backend `data/settings.json` via `api.save_app_settings()`, serta di-hydrate secara mulus saat komponen dimuat.

### 121. Status SSL Root CA Menunjukkan "Not Trusted" Invalid & Kurangnya Diagnostik Rinci pada Tabel Local Hosts — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/ssl_manager.py` (`is_ca_installed()`, `_trust_ca_in_system_store()`, `_run_elevated_certutil_windows()`)
  - `core/services/project.py` (`_build_domain_host_entries()`, `get_ssl_hosts_overview()`)
  - `frontend/src/menu/projects/ProjectSslHostsModal.tsx`
  - `frontend/src/menu/projects/Main.tsx`
  - `frontend/src/locales/en/translation.json`, `frontend/src/locales/id/translation.json`
  - `tests/test_services/test_ssl_manager.py`, `tests/test_services/test_ssl_hosts_overview.py`, `frontend/tests/menu/projects/ProjectSslHostsModal.test.tsx`
- **Masalah:**
  1. *False Negative Root CA Status:* Pengecekan `is_ca_installed()` di Windows hanya menjalankan `certutil -store root ...` yang secara default hanya memeriksa store `LocalMachine\Root`. Jika Root CA dipasang atau diimpor di store `CurrentUser\Root` (atau dipercaya via trust chain lokal), browser dapat memverifikasi sertifikat HTTPS lokal tanpa warning, namun fungsi backend mengembalikan status "Not Trusted" yang salah (false negative).
  2. *Kegagalan Elevasi UAC di Background Process:* Pemanggilan `powershell.exe -Verb RunAs` dari proses Python yang dijalankan dengan flag `CREATE_NO_WINDOW` gagal dengan error `The request is not supported` saat mencoba meminta izin UAC admin untuk instalasi CA ke store mesin.
  3. *Tabel Localhost Domain Minim Informasi:* Modal localhost domain sebelumnya hanya menampilkan kolom dasar (nama projek, target IP, status pemetaan) yang informasinya redundan dengan kartu di halaman utama projek, serta menyertakan tombol aksi "Create New Project" yang tidak relevan untuk modal diagnostik/inspeksi teknis.
- **Solusi:**
  1. **Multi-Store & Chain Verification:** Mengupgrade `is_ca_installed()` untuk memeriksa store `LocalMachine\Root`, store `CurrentUser\Root`, serta memverifikasi rantai sertifikat menggunakan `certutil -verify "{self.ca_crt}"`. Jika salah satu store mengenali sertifikat atau verifikasi rantai berhasil (status 0), Root CA dinyatakan valid dan terpercaya.
  2. **Native Win32 ShellExecuteEx Elevasi:** Mengganti pemanggilan PowerShell dengan `ctypes.windll.shell32.ShellExecuteExW` ber-flag `SEE_MASK_NOCLOSEPROCESS` (0x00000040) dan `WaitForSingleObject` untuk eksekusi elevasi `certutil.exe` yang stabil, sinkron, dan andal langsung dari subsistem Windows OS.
  3. **Dual-Store CA Trust Registration:** Pada `_trust_ca_in_system_store()`, Root CA didaftarkan ke store `CurrentUser\Root` (tanpa butuh UAC) sekaligus dicoba ke `LocalMachine\Root` via elevated `certutil`, menjamin sertifikat dikenali oleh seluruh software dan browser pengguna.
  4. **Payload Diagnostik Teknis Projek:** `_build_domain_host_entries()` diperkaya dengan metadata `project_type`, `proxy_port`, `php_version`, `ssl_ready`, dan `cert_path`.
  5. **Transformasi UI Modal ke Diagnostics Dashboard:**
     - Menghapus tombol "Create New Project" dari empty state modal.
     - Mentransformasi tabel menjadi 4 kolom teknis: `Domain & Project` (dengan runtime chip & port binding), `Local DNS (Hosts)` (target IP & pill status), `SSL Certificate` (badge `HTTPS Ready`, `CA Untrusted`, `Cert Missing`), dan `Actions` (tombol launch browser HTTPS langsung & copy entri hosts file).
     - Menambahkan paritas bilingual 100% simetris untuk `en` dan `id`.

### 122. Data Konfigurasi Projek & Modul Ter-Flush Pasca Update Akibat InnoSetup Packaging `data/` dan Kerapuhan Backup Retention — SUDAH DIPERBAIKI
- **Lokasi:**
  - `D:\Projects\InnoSetup\Vyloserve.iss` (`[Files]`, `[Code]` Pascal Script `CurStepChanged`)
  - `main.spec` (Pre-build cleanup `dist/data`, `dist/bin`, `dist/temp`)
  - `core/services/updater.py` (`_create_pre_update_backup()`)
  - `core/services/health_manager.py` (`_check_and_heal_data_retention()`, `_is_config_file_empty()`, `_find_valid_backup_zip()`, `_heal_projects_fallback()`)
  - `tests/test_services/test_updater.py` (Mock `_create_pre_update_backup` / `get_backup_dir` isolasi total)
  - `tests/test_services/test_health_manager.py`
- **Masalah:**
  1. *Wildcard InnoSetup Tanpa Excludes:* Baris `Source: "..\Python\vyloserve\dist\*"` memaketkan folder `dist\data` yang dibuat otomatis saat `dist\main.exe` dites. Folder ini berisi file template kosong 2-byte (`projects.json` = `[]`, dll). Saat installer dijalankan ke `{app}`, InnoSetup menimpa seluruh file konfigurasi asli pengguna dengan file kosong 2-byte.
  2. *Update Manual Melewati Python Updater:* Jika installer dijalankan manual (di luar in-app updater), `_create_pre_update_backup` di Python tidak berjalan.
  3. *Test Runner Leaking Meracuni Backup Nyata:* Pada `test_updater.py`, pemanggilan `install_update()` tidak mem-mock `get_backup_dir()`, menulis zip kosong 22-byte ke `%APPDATA%\VyloServe\backups\latest_pre_update.zip`.
  4. *Short-Circuit & Kurang Granular di HealthManager:* `_check_and_heal_data_retention()` sebelumnya hanya memeriksa `projects.json` dan `databases.json`, mengabaikan 13 file konfigurasi lainnya jika file di disk sudah ada (meskipun berukuran 2 bytes kosong).
- **Solusi:**
  1. **Eksklusi Mutlak `data/` di InnoSetup:** Menambahkan `Excludes: "data,data\*,bin,bin\*,temp,temp\*,*.log"` pada `[Files]` di `Vyloserve.iss` sehingga installer tidak akan pernah memaketkan maupun menimpa folder data pengguna.
  2. **Pre-Install Backup di Pascal Script InnoSetup:** Menambahkan fungsi backup otomatis di `CurStepChanged(ssInstall)` yang menyalin `{app}\data` ke `%APPDATA%\VyloServe\backups\installer_pre_update_{timestamp}` sebelum proses ekstraksi dimulai.
  3. **Pembersihan Bersih di `main.spec`:** Memastikan direktori `dist` bersih dari residu `data/`, `bin/`, `temp/`.
  4. **Fortifikasi Backup di `updater.py` & Mock Pytest:** `_create_pre_update_backup()` menghapus zip jika 0 file (<= 22 bytes). Semua test di `test_updater.py` di-mock terisolasi total tanpa kebocoran ke `%APPDATA%`.
  5. **Granular Self-Healing 15 File Konfigurasi:** `HealthManager` memvalidasi zip yang benar-benar memiliki konten, dan mengecek ke-15 file JSON: jika file di disk kosong (`<= 4 bytes` atau `[]`/`{}`) dan di backup ada data, dipulihkan secara otomatis. Disertai fallback rekonsiliasi projek.

### 123. File Lock Kernel Windows & Zombie Process Saat Update Manual Ketika VyloServe Sedang Berjalan — SUDAH DIPERBAIKI
- **Lokasi:**
  - `main.py` (`send_ipc_command()`, `start_ipc_server()`, `main()`)
  - `D:\Projects\InnoSetup\Vyloserve.iss` (`[Setup]` Mutex flags, `[Code]` `CloseRunningVyloServe()`, `PrepareToInstall()`)
  - `tests/test_main.py` (`test_send_ipc_command_success`, `test_send_ipc_command_failure`, `test_start_ipc_server_dispatch_quit_command`, `test_main_cli_quit_flag_sends_ipc_quit_and_exits`, `test_main_cli_quit_flag_when_no_instance_running`)
- **Masalah:**
  1. *File Lock Kernel Windows (`ERROR_SHARING_VIOLATION`):* Ketika pengguna menjalankan update manual menggunakan file installer (`VyloServe_Setup.exe`) saat aplikasi VyloServe sedang terbuka, InnoSetup gagal menimpa `main.exe` karena Windows kernel mengunci executable yang sedang aktif di memori dengan hak akses eksklusif (`FILE_SHARE_READ` tanpa hak write/delete). Upaya instalasi memicu error dialog Windows `Error opening file for writing` atau `An error occurred while trying to replace the existing file`.
  2. *Zombie Processes & Port Conflict Menetap:* Jika pengguna membunuh aplikasi secara paksa lewat Task Manager tanpa melalui proses cleanup graceful `perform_exit()`, proses anak (`httpd.exe`, `mysqld.exe`, `postgres.exe`, `redis-server.exe`, `php-cgi.exe`) menjadi zombie processes yang tetap menahan port 80, 443, 3306, 5432, 6379, dan 9000. Pasca-update, VyloServe baru tidak dapat memulai web server atau database karena konflik port.
  3. *InnoSetup Tanpa Mutex Checking:* Skrip installer `Vyloserve.iss` sebelumnya tidak mendefinisikan direktif `AppMutex` dan tidak memiliki hook `PrepareToInstall`, sehingga wizard installer membiarkan pengguna melanjutkan sampai halaman "Installing" sebelum akhirnya crash/gagal di tengah proses penggantian file.
- **Solusi:**
  1. **IPC Signal 'QUIT' & Threaded Graceful Exit di `main.py`:**
     - Menambahkan fungsi publik `send_ipc_command(command, is_production)` berbasis Windows Named Pipe IPC (`\\.\pipe\VyloServe_IPC_v1`).
     - Memperluas worker IPC server di `start_ipc_server()` untuk mendengarkan pesan `'QUIT'`. Saat diterima, worker memicu pemanggilan `threading.Thread(target=lifecycle.perform_exit, daemon=True).start()` sehingga proses pematian service (`stop_server()`, `stop_all()`), cleanup child processes (`psutil`), penghapusan tray, dan penutupan window dieksekusi secara bersih dan tuntas.
  2. **Dukungan Flag CLI `--quit` / `--close` / `--exit` di `main.py`:**
     - Pada awal fungsi `main()`, jika terdeteksi argumen CLI penutupan, dicek apakah ada instance VyloServe yang sedang berjalan via `check_single_instance()`.
     - Jika ada, sinyal IPC `'QUIT'` dikirimkan ke instance utama, diikuti jeda singkat agar cleanup selesai, lalu keluar dengan kode `sys.exit(0)`.
  3. **Proteksi Mutex & Pre-Install Graceful Shutdown di InnoSetup (`Vyloserve.iss`):**
     - Menambahkan direktif `AppMutex=VyloServe_App_Mutex_v1`, `CloseApplications=yes`, dan `RestartApplications=no` pada bagian `[Setup]`.
     - Mengimplementasikan fungsi Pascal `CloseRunningVyloServe()` di hook `PrepareToInstall`:
       - Mendeteksi mutex `VyloServe_App_Mutex_v1`.
       - Jika terdeteksi, memanggil `{app}\main.exe --quit` dan melakukan polling pelepasan mutex selama hingga 5 detik.
       - Jika aplikasi belum tertutup (misal dialog konfirmasi tertahan), menampilkan dialog konfirmasi kepada pengguna dengan opsi menghentikan seluruh service secara otomatis atau membatalkan instalasi secara aman tanpa merusak instalasi lama.
  4. **Komprehensif Unit Tests:**
     - Menguji fungsi `send_ipc_command` pada kondisi sukses maupun kegagalan koneksi pipe.
     - Menguji pemrosesan dispatch sinyal `'QUIT'` pada server IPC.
     - Menguji penanganan CLI flag `--quit` dan `--close` baik ketika instance sedang berjalan maupun ketika tidak ada instance aktif.

### 124. Status SSL Root CA Menunjukkan "Not Trusted" & Tabel Local Hosts Kosong Akibat AttributeError Tipe Data Proyek dan Blocking Subprocess Dialog — SUDAH DIPERBAIKI
- **Lokasi:**
  - `core/services/project.py` (`get_ssl_hosts_overview()`, `_build_domain_host_entries()`)
  - `core/services/ssl_manager.py` (`_trust_ca_in_system_store()`, `is_ca_installed()`)
  - `frontend/src/menu/projects/ProjectSslHostsModal.tsx` (`fetchOverview()`)
  - `tests/test_services/test_ssl_hosts_overview.py`
  - `frontend/tests/menu/projects/ProjectSslHostsModal.test.tsx`
- **Masalah:**
  1. *Crash `AttributeError: 'str' object has no attribute 'get'` di Backend:* `ProjectManager.get_projects()` mengembalikan dictionary `{"status": "success", "data": [...]}`. Pada `get_ssl_hosts_overview()`, variabel `projects` dioper langsung ke `_build_domain_host_entries(projects)` tanpa mengekstrak key `"data"`. Perulangan `for p in projects` menghasilkan key string pertama (`p = 'status'`), dan pemanggilan `p.get('domain')` melempar `AttributeError`. Exception ini ditangkap oleh handler umum yang mengembalikan `{"status": "error"}`.
  2. *Status Badge "Not Trusted" & Tabel Kosong Permanen di UI:* Di `ProjectSslHostsModal.tsx`, frontend hanya meng-update state `overview` jika `res?.status === 'success'`. Karena endpoint selalu mengembalikan error, state `overview` selalu `null`. Evaluasi `isCaInstalled = Boolean(overview?.ca?.installed)` selalu bernilai `false` (badge "Not Trusted"), dan daftar entri selalu kosong (tabel menampilkan empty state).
  3. *Hanging Subprocess Modal pada `certutil -user -addstore`:* Windows CryptoAPI melarang injeksi root certificate ke `CurrentUser\Root` tanpa konfirmasi pengguna dan memunculkan dialog modal Win32 Security Warning. Ketika dijalankan via `run_silent_command` (`CREATE_NO_WINDOW`), dialog ini memblokir thread Python hingga timeout/hang.
  4. *False Negative Risk Windows Non-English:* `is_ca_installed()` sebelumnya memeriksa substring `'completed successfully'` pada output `certutil -verify`, yang dapat gagal di paket bahasa OS Windows non-Inggris.
- **Solusi:**
  1. **Unboxing Defensif Data Proyek di `project.py`:** Memperbarui `get_ssl_hosts_overview()` untuk mengekstrak list proyek dari dictionary `"data"`, list mentah, atau `_read_projects()` dengan verifikasi `isinstance(projects, list)`. Di `_build_domain_host_entries()`, ditambahkan proteksi `if not isinstance(p, dict): continue`.
  2. **Eliminasi Hanging Modal di `ssl_manager.py`:** Menghapus pemanggilan un-elevated `certutil -user -addstore` yang memicu hanging modal dialog, dan mengandalkan instalasi sinkron elevated ke `LocalMachine\Root` via UAC yang mencakup seluruh mesin, browser, dan service tanpa dialog CryptoAPI. Memperbaiki `certutil -verify` agar memeriksa `returncode == 0` tanpa ketergantungan teks bahasa Inggris.
  3. **Penanganan Error Responsif di `ProjectSslHostsModal.tsx`:** Menambahkan toast feedback error jika `get_ssl_hosts_overview` mengembalikan error, mencegah silent swallow.
  4. **Pengujian Komprehensif:** Menguji respon format dictionary produksi, format list, dan elemen data rusak pada unit test backend, serta verifikasi penanganan toast error pada vitest frontend.

