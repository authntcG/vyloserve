import os
import sys
import time

# Auto-detect dan re-exec menggunakan virtual environment jika dependensi tidak ada di interpreter saat ini
try:
    import webview
except ModuleNotFoundError:
    script_dir = os.path.dirname(os.path.abspath(__file__))
    venv_py = os.path.join(
        script_dir,
        '.venv',
        'Scripts' if sys.platform == 'win32' else 'bin',
        'python.exe' if sys.platform == 'win32' else 'python3'
    )
    if os.path.exists(venv_py) and os.path.realpath(sys.executable) != os.path.realpath(venv_py):
        os.execv(venv_py, [venv_py] + sys.argv)
    print("\n[VyloServe Error] Paket 'pywebview' tidak ditemukan di interpreter Python ini:", sys.executable)
    print("Silakan aktifkan virtual environment terlebih dahulu:")
    print("   source .venv/bin/activate (Linux/macOS) atau .venv\\Scripts\\activate (Windows)")
    print("   python main.py")
    print("Atau jalankan langsung:")
    print(f"   {venv_py} main.py\n")
    sys.exit(1)
import traceback
import threading
import pystray
import ctypes
from core.utils.system_utils import (
    get_project_root,
    get_data_dir,
    get_resource_path,
    get_theme_titlebar_palette,
    sync_theme_bootstrap_file,
    acquire_single_instance_lock,
    get_ipc_endpoint,
    kill_process_tree,
    is_test_mode,
)
from core.utils.file_utils import read_json
from PIL import Image
from pystray import MenuItem as item
import webview.window
from webview.errors import JavascriptException

# --- MONKEY PATCH PYWEBVIEW ---
PLATFORM_WINFORMS = 'webview.platforms.winforms'
PLATFORM_EDGECHROMIUM = 'webview.platforms.edgechromium'

# Mencegah exception pada thread internal pywebview saat frontend reload (hot-reload Vite)
# yang menyebabkan promise JS hilang tapi backend tetap mencoba me-resolve-nya.
_orig_evaluate_js = webview.window.Window.evaluate_js
def _safe_evaluate_js(*args, **kwargs):
    try:
        return _orig_evaluate_js(*args, **kwargs)
    except JavascriptException as e:
        if "Cannot read properties of undefined" in str(e):
            pass # Abaikan error JS promise hilang
        else:
            raise
webview.window.Window.evaluate_js = _safe_evaluate_js

def _setup_chromium_gpu_flags() -> None:
    try:
        existing_args = os.environ.get('WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS', '')
        perf_flags = (
            '--enable-gpu-rasterization '
            '--ignore-gpu-blocklist '
            '--enable-zero-copy'
        )
        if '--enable-gpu-rasterization' not in existing_args:
            os.environ['WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS'] = f"{existing_args} {perf_flags}".strip()
    except Exception:
        pass


def _patch_winforms_performance() -> None:
    try:
        wf = sys.modules.get(PLATFORM_WINFORMS)
        if wf is None:
            import webview.platforms.winforms as wf

        _orig_browser_form_init = getattr(wf.BrowserView.BrowserForm, '__init__', None)
        if _orig_browser_form_init and not getattr(wf.BrowserView.BrowserForm, '_vylo_perf_patched', False):
            def _optimized_browser_form_init(self, window, cache_dir):
                _orig_browser_form_init(self, window, cache_dir)
                try:
                    self.DoubleBuffered = False
                    if hasattr(self, 'SetStyle') and hasattr(wf, 'WinForms') and hasattr(wf.WinForms, 'ControlStyles'):
                        cs = wf.WinForms.ControlStyles
                        self.SetStyle(cs.AllPaintingInWmPaint, True)
                except Exception as e:
                    print(f"[WARNING] Gagal menerapkan optimasi performa WinForms: {e}")

            wf.BrowserView.BrowserForm.__init__ = _optimized_browser_form_init
            wf.BrowserView.BrowserForm._vylo_perf_patched = True
    except Exception as e:
        print(f"[WARNING] Gagal memuat modul winforms untuk optimasi performa: {e}")


def _disable_webview2_autofill_and_menus(settings) -> None:
    if not settings:
        return
    settings.AreDefaultContextMenusEnabled = False
    settings.AreDefaultScriptDialogsEnabled = False
    if hasattr(settings, 'IsGeneralAutofillEnabled'):
        settings.IsGeneralAutofillEnabled = False
    if hasattr(settings, 'IsPasswordAutosaveEnabled'):
        settings.IsPasswordAutosaveEnabled = False


def _hook_webview2_permission_and_dialog_events(core) -> None:
    try:
        from Microsoft.Web.WebView2.Core import CoreWebView2PermissionState
        allow_state = CoreWebView2PermissionState.Allow
    except Exception:
        allow_state = 1

    def _on_permission_requested(s, p_args):
        try:
            p_args.State = allow_state
            if hasattr(p_args, 'Handled'):
                p_args.Handled = True
            if hasattr(p_args, 'SavesInProfile'):
                p_args.SavesInProfile = True
        except Exception:
            pass

    def _on_script_dialog_opening(s, d_args):
        try:
            if hasattr(d_args, 'Accept'):
                d_args.Accept()
        except Exception:
            pass

    try:
        core.PermissionRequested += _on_permission_requested
    except Exception:
        pass

    try:
        core.ScriptDialogOpening += _on_script_dialog_opening
    except Exception:
        pass


def _configure_webview2_core_settings(core) -> None:
    _disable_webview2_autofill_and_menus(getattr(core, 'Settings', None))
    _hook_webview2_permission_and_dialog_events(core)


def _patch_edgechromium_dialogs_and_menus() -> None:
    try:
        ec = sys.modules.get(PLATFORM_EDGECHROMIUM)
        if ec is None:
            import webview.platforms.edgechromium as ec

        _orig_on_webview_ready = getattr(ec.EdgeChrome, 'on_webview_ready', None)
        if _orig_on_webview_ready and not getattr(ec.EdgeChrome, '_vylo_context_menu_patched', False):
            def _clean_on_webview_ready(self, sender, args):
                _orig_on_webview_ready(self, sender, args)
                try:
                    if args.IsSuccess and hasattr(sender, 'CoreWebView2') and sender.CoreWebView2:
                        _configure_webview2_core_settings(sender.CoreWebView2)
                except Exception as ex:
                    print(f"[WARNING] Gagal mengonfigurasi pengaturan WebView2: {ex}")

            ec.EdgeChrome.on_webview_ready = _clean_on_webview_ready
            ec.EdgeChrome._vylo_context_menu_patched = True
    except Exception as e:
        print(f"[WARNING] Gagal memuat modul edgechromium untuk mengonfigurasi WebView2: {e}")


def setup_windows_performance_optimizations() -> bool:
    """
    Mengoptimalkan performa rendering WebView2 dan Windows Forms saat window resize:
    1. Mengaktifkan akselerasi GPU & rasterisasi shader via WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS
       (--enable-gpu-rasterization --ignore-gpu-blocklist --enable-zero-copy).
       Kalkulasi oklusi native dibiarkan aktif secara default agar Chromium dapat mendeteksi
       penyembunyian/unmapping HWND jendela secara bersih tanpa memicu GPU swapchain crash.
    2. Mengonfigurasi WinForms BrowserForm:
       - Memastikan DoubleBuffered GDI+ CPU tetap False (mencegah alokasi bitmap CPU ganda).
       - Menyetel AllPaintingInWmPaint = True untuk mengurangi flicker tanpa mematikan UserPaint.
         UserPaint WAJIB tetap True (default WinForms) agar self.BackColor tema gelap langsung dilukis
         sejak frame 0 (mencegah Flash of White / glitch putih polos saat startup).
       - Membiarkan siklus render layout mengalir normal tanpa penangguhan (tidak memakai SuspendLayout)
         sehingga seluruh animasi CSS, spinner, dan transisi UI tetap hidup 100% saat window di-resize.
    """
    if sys.platform != 'win32':
        return False
    _setup_chromium_gpu_flags()
    _patch_winforms_performance()
    _patch_edgechromium_dialogs_and_menus()
    return True


# --- KONSTANTA WINDOWS API ---
SW_SHOW = 5
SW_RESTORE = 9
ERROR_ALREADY_EXISTS = 183

# --- SINGLE INSTANCE & WINDOW MANAGEMENT ---

def _read_saved_settings() -> dict:
    settings_path = os.path.join(get_data_dir(get_project_root()), 'settings.json')
    return read_json(settings_path, dict)

def get_saved_theme() -> str:
    theme = _read_saved_settings().get("theme")
    return theme if isinstance(theme, str) and theme.strip() else "vyloserve-dark"

def get_saved_window_maximized() -> bool:
    return bool(_read_saved_settings().get("window_maximized", False))

def get_theme_bg_color():
    theme = get_saved_theme()
    if theme == "xp-luna-light":
        return "#f4f2e8"
    return get_theme_titlebar_palette(theme)["bg"]

# --- KONFIGURASI ENVIRONMENT ---
# Auto-detect mode frozen (.exe) atau fallback ke False untuk Development
IS_PRODUCTION = getattr(sys, 'frozen', False) or False
APP_VERSION = "0.0.8-alpha"

def get_mutex_name(is_production: bool = IS_PRODUCTION) -> str:
    if is_test_mode():
        return "VyloServe_Test_App_Mutex_v1"
    return "VyloServe_App_Mutex_v1" if is_production else "VyloServe_Dev_App_Mutex_v1"

def get_ipc_pipe_name(is_production: bool = IS_PRODUCTION) -> str:
    if is_test_mode():
        return r'\\.\pipe\VyloServe_Test_IPC_v1'
    return r'\\.\pipe\VyloServe_IPC_v1' if is_production else r'\\.\pipe\VyloServe_Dev_IPC_v1'

def get_window_title(is_production: bool = IS_PRODUCTION) -> str:
    return "VyloServe" if is_production else "VyloServe (Development)"

def setup_app_user_model_id(is_production: bool = IS_PRODUCTION):
    if sys.platform == 'win32':
        try:
            app_id = "VyloServe.App.Production" if is_production else "VyloServe.App.Development"
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except Exception:
            pass

def send_ipc_command(command: str, is_production: bool = IS_PRODUCTION) -> bool:
    """
    Mengirimkan perintah IPC (mis. 'SHOW', 'QUIT') ke instance utama yang sedang berjalan.
    Mengembalikan True jika perintah berhasil terkirim, False jika gagal.
    """
    endpoint, family = get_ipc_endpoint(is_production)
    try:
        from multiprocessing.connection import Client
        client = Client(endpoint, family)
        client.send(command)
        client.close()
        print(f"[DEBUG] Sinyal IPC '{command}' berhasil dikirim ke instance utama.")
        return True
    except Exception as e:
        print(f"[DEBUG] Gagal mengirim sinyal IPC '{command}': {e}")
        return False

def bring_existing_instance_to_front(is_production: bool = IS_PRODUCTION):
    """ 
    Mencari window VyloServe yang sudah berjalan dan memaksanya ke depan (foreground). 
    Mengutamakan sinyal IPC agar UI loop internal merestore window secara bersih.
    Jika IPC gagal di Windows, fallback ke Windows API ShowWindow.
    """
    ipc_success = send_ipc_command('SHOW', is_production)

    if sys.platform == 'win32':
        window_title = get_window_title(is_production)
        hwnd = ctypes.windll.user32.FindWindowW(None, window_title)
        if hwnd:
            if not ipc_success:
                ctypes.windll.user32.ShowWindow(hwnd, SW_SHOW)
                ctypes.windll.user32.ShowWindow(hwnd, SW_RESTORE)
            ctypes.windll.user32.SetForegroundWindow(hwnd)

def check_single_instance(is_production: bool = IS_PRODUCTION):
    """
    Mengecek apakah VyloServe sudah berjalan menggunakan OS Mutex (Windows)
    atau fcntl flock (Linux/POSIX).
    Mengembalikan (True, lock_obj) jika ini adalah instance pertama.
    Mengembalikan (False, None) jika instance lain sudah berjalan.
    """
    if sys.platform != 'win32':
        lock_name = get_mutex_name(is_production)
        return acquire_single_instance_lock(lock_name)
    mutex_name = get_mutex_name(is_production)
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, mutex_name)
    last_error = ctypes.windll.kernel32.GetLastError()
    
    if last_error == ERROR_ALREADY_EXISTS:
        return False, None
    return True, mutex

# Independen dari IS_PRODUCTION secara sengaja -- IS_PRODUCTION JUGA mengontrol
# entrypoint (dist vs dev server Vite) dan flag devtools, jadi tidak bisa dipakai
# ulang untuk gating tray tanpa ikut mematikan hot-reload/devtools di dev mode.
# Tray diaktifkan secara default di Windows. Di Linux/macOS dinonaktifkan secara default
# karena GNOME shell modern tidak memiliki system tray bawaan dan backend appindicator
# berpotensi konflik event loop dengan GTK WebKit.
ENABLE_TRAY = sys.platform == 'win32'

# --- FUNGSI RESOLUSI PATH PYINSTALLER ---
def resource_path(relative_path):
    """ Mendapatkan path absolut ke resource, kompatibel untuk Dev dan PyInstaller """
    return get_resource_path(relative_path)

# Port server dev Vite untuk VyloServe. Port 55173 dipilih di rentang dynamic/private
# agar tidak bentrok dengan default framework user (seperti React-Vite di 5173, Next.js di 3000,
# Django di 8000, Flask di 5000, dsb).
DEV_SERVER_PORT = int(os.environ.get("VYLOSERVE_DEV_PORT", 55173))

# --- FUNGSI ENTRYPOINT ---
def get_entrypoint():
    if IS_PRODUCTION or is_test_mode():
        return resource_path(os.path.join('frontend', 'dist', 'index.html'))
    else:
        return f'http://localhost:{DEV_SERVER_PORT}'


class AppLifecycle:
    """
    Mengelola siklus hidup jendela utama: exit bersih (mematikan semua engine
    Apache/PHP/Database agar tidak ada zombie process tertinggal), hide-to-tray
    saat tray aktif (`enable_tray`), dan penutupan System Tray.

    `is_production` dan `enable_tray` SENGAJA dipisah (bukan satu flag) --
    hide-to-tray sekarang bisa aktif di dev mode juga, sementara is_production
    tetap murni mengontrol hal lain (entrypoint, devtools) lewat IS_PRODUCTION
    di main(). Lihat ENABLE_TRAY di atas.

    Diekstrak menjadi class (bukan closure di dalam `if __name__ == '__main__'`)
    agar bisa diuji lewat unit test tanpa perlu benar-benar menjalankan
    pywebview/webview.start(). Sebelumnya struktur closure ini membuat main.py
    mustahil di-import untuk ditest (lihat docs/known_bugs.md).
    """
    def __init__(self, api, is_production: bool, enable_tray: bool = False):
        self.api = api
        self.is_production = is_production
        self.enable_tray = enable_tray
        self.window = None
        self.tray_icon = None
        self.ipc_listener = None
        self.is_real_exit = False
        self._exit_in_progress = False
        self._console_handler_ref = None

    def set_window(self, window):
        self.window = window

    def set_tray_icon(self, tray_icon):
        self.tray_icon = tray_icon

    def set_ipc_listener(self, ipc_listener):
        self.ipc_listener = ipc_listener

    def show_and_bring_to_front(self):
        """
        Mengembalikan window dari tray/minimized ke foreground secara bersih dari UI thread.
        Memicu show(), restore(), emit_window_state, dan pembaruan tema titlebar DWM.
        """
        if self.window:
            try:
                self.window.show()
                self.window.restore()
                self.api.emit_window_state(hidden=False, minimized=False)
                self.api.apply_titlebar_theme()
            except Exception as e:
                print(f"[ERROR] Gagal memulihkan jendela: {e}")

    def _cleanup_tray(self):
        if not self.tray_icon:
            return
        try:
            self.tray_icon.visible = False
        except Exception:
            pass
        try:
            self.tray_icon.stop()
        except Exception:
            pass
        self.tray_icon = None

    def _cleanup_ipc(self):
        if not self.ipc_listener:
            return
        try:
            self.ipc_listener.close()
        except Exception:
            pass
        if sys.platform != 'win32':
            try:
                endpoint, family = get_ipc_endpoint(self.is_production)
                if family == 'AF_UNIX' and os.path.exists(endpoint):
                    os.remove(endpoint)
            except Exception:
                pass
        self.ipc_listener = None

    def _stop_tunnels(self):
        from core.services.tunnels import stop_active_tunnels
        stop_active_tunnels(getattr(self.api, 'tunnels', None))

    def _stop_all_services(self):
        for stop_func in (
            lambda: self.api.stop_log_watcher(),
            lambda: self.api.apache.stop_server(),
            lambda: self.api.php.stop_all(),
            lambda: self.api.database.stop_all(),
            lambda: getattr(self.api, 'terminal', None) and self.api.terminal.cleanup_all(),
            lambda: getattr(self.api, 'project', None) and self.api.project.stop_all_project_servers(),
            lambda: getattr(self.api, 'mail_sandbox', None) and self.api.mail_sandbox.stop_server(),
            lambda: getattr(self.api, 'webhook_inspector', None) and self.api.webhook_inspector.stop_listener(),
            self._stop_tunnels,
        ):
            try:
                stop_func()
            except Exception:
                pass

    def _cleanup_window(self):
        if not self.window:
            return
        try:
            self.window.destroy()
        except Exception:
            pass
        self.window = None

    def _cleanup_child_processes(self):
        """
        Memastikan seluruh child process yang di-spawn oleh proses aplikasi saat ini
        (misalnya subprocess runtime, child helper WebView2, dll.) diterminasi secara
        bersih sebelum proses keluar, mencegah timbulnya zombie processes.
        """
        kill_process_tree(os.getpid(), timeout=0.5, include_parent=False)

    def perform_exit(self):
        """
        Mematikan semua engine (Apache/PHP/Database) sebelum benar-benar keluar,
        mencegah zombie process (httpd.exe/php-cgi.exe/mysqld.exe) tertinggal
        setelah aplikasi ditutup. Lihat docs/known_bugs.md #6.
        """
        if getattr(self, '_exit_in_progress', False):
            return
        self._exit_in_progress = True
        self.is_real_exit = True

        # Failsafe watchdog timer: pastikan proses benar-benar keluar maksimal dalam 3 detik
        # meskipun terjadi pemblokiran tak terduga pada library GTK/OS shutdown.
        # Timer disimpan dan dibatalkan di blok finally agar tidak menjadi time-bomb
        # yang membunuh proses test runner (pytest) beberapa detik setelah perform_exit dipanggil.
        # Lihat docs/known_bugs.md #66.
        watchdog = threading.Timer(3.0, lambda: os._exit(0))
        watchdog.daemon = True
        watchdog.start()

        try:
            # 1. Nonaktifkan emit event UI agar proses shutdown tidak pernah terblokir oleh IPC webview
            if hasattr(self.api, 'set_shutting_down'):
                self.api.set_shutting_down()

            # 2. Hentikan System Tray terlebih dahulu agar ikon langsung hilang dari taskbar OS
            self._cleanup_tray()

            # 3. Tutup IPC listener agar instance lain tidak mencoba berkomunikasi saat shutdown
            self._cleanup_ipc()

            # 4 & 5. Hentikan log watcher dan seluruh engine server (Apache/PHP/Database)
            self._stop_all_services()

            # 6. Hancurkan jendela GUI jika masih ada
            self._cleanup_window()

            # 7. Bersihkan semua child processes yang tersisa untuk mencegah zombie process
            self._cleanup_child_processes()
        finally:
            try:
                watchdog.cancel()
            except Exception:
                pass
            os._exit(0)

    def on_closing(self):
        """
        Handler untuk event window.events.closing.
        Return True mengizinkan window benar-benar destroy, False membatalkannya.
        """
        # Jika PyWebView mendeteksi sinyal interrupt (Ctrl+C), lakukan exit bersih
        try:
            wf = sys.modules.get(PLATFORM_WINFORMS)
            if wf is None and sys.platform == 'win32':
                import webview.platforms.winforms as wf
            if wf and getattr(wf, '_sigint_received', False):
                self.perform_exit()
                return True
        except Exception:
            pass

        # Tanpa tray aktif, hide-to-tray tidak berguna (tidak ada cara untuk
        # memunculkan window kembali) -- langsung tutup dan hancurkan aplikasi,
        # apa pun IS_PRODUCTION-nya.
        if not self.enable_tray:
            print("[DEBUG] Tray nonaktif: Menutup aplikasi sepenuhnya...")
            self.is_real_exit = True
            return True  # Mengizinkan window.destroy() berjalan

        # Tray aktif: sembunyikan ke background alih-alih benar-benar menutup.
        if not self.is_real_exit:
            self.api.emit_window_state(hidden=True)
            self.window.hide()  # Sembunyikan jendela saja
            return False  # Return False berarti membatalkan proses destroy

        return True  # Jika is_real_exit True, biarkan aplikasi mati


# --- FUNGSI IPC SERVER (SINGLE INSTANCE RESTORE) ---
def start_ipc_server(lifecycle: AppLifecycle, is_production: bool = IS_PRODUCTION):
    """
    Menjalankan background IPC listener via Named Pipe (Windows) atau Unix Domain Socket (Linux/macOS).
    Memungkinkan instance baru untuk meminta instance ini kembali ke foreground
    melalui UI thread internal (lifecycle.show_and_bring_to_front).
    """
    try:
        from multiprocessing.connection import Listener
        endpoint, family = get_ipc_endpoint(is_production)
        if family == 'AF_UNIX' and os.path.exists(endpoint):
            try:
                os.remove(endpoint)
            except Exception:
                pass
        listener = Listener(endpoint, family)
        lifecycle.set_ipc_listener(listener)

        def ipc_worker():
            while not lifecycle.is_real_exit:
                try:
                    conn = listener.accept()
                    msg = conn.recv()
                    if msg == 'SHOW':
                        lifecycle.show_and_bring_to_front()
                    elif msg == 'QUIT':
                        print("[INFO] Menerima sinyal IPC 'QUIT'. Menutup aplikasi dan seluruh engine server...")
                        threading.Thread(target=lifecycle.perform_exit, daemon=True).start()
                    conn.close()
                except Exception:
                    break

        threading.Thread(target=ipc_worker, daemon=True).start()
        print(f"[DEBUG] IPC Server berhasil berjalan di {endpoint} ({family})")
        return listener
    except Exception as e:
        print(f"[WARNING] Gagal membuat IPC listener: {e}")
        return None


# --- FUNGSI SYSTEM TRAY (TASKBAR) ---
def setup_systray(lifecycle: AppLifecycle, icon_path: str):
    try:
        print(f"[DEBUG] Mencoba memuat ikon dari: {icon_path}")

        # 1. Fallback Image System (Jika ikon gagal dimuat)
        if os.path.exists(icon_path):
            with Image.open(icon_path) as img:
                image = img.copy()
        else:
            print("[WARNING] File ikon tidak ditemukan! Menggunakan ikon darurat (Kotak Biru)...")
            image = Image.new('RGB', (64, 64), color=(59, 130, 246))

        # 2. Aksi: Tampilkan Window
        def on_show_clicked(icon, menu_item):
            lifecycle.show_and_bring_to_front()

        # 3. Aksi: Exit Aplikasi
        # Memakai lifecycle.perform_exit() yang sama dengan tombol Quit di UI,
        # agar engine Apache/PHP/Database tetap dimatikan dengan benar.
        # Dijalankan di thread daemon agar tidak memblokir message pump pystray.
        def on_exit_clicked(icon, menu_item):
            threading.Thread(target=lifecycle.perform_exit, daemon=True).start()

        # 4. Buat Menu
        menu = pystray.Menu(
            item('Show VyloServe', on_show_clicked, default=True),
            item('Exit Engine', on_exit_clicked)
        )

        # 5. Eksekusi Pystray
        tray_name = "VyloServe" if lifecycle.is_production else "VyloServe-Dev"
        tray_title = "VyloServe Background Engine" if lifecycle.is_production else "VyloServe Dev Background Engine"
        tray_icon = pystray.Icon(tray_name, image, tray_title, menu)
        lifecycle.set_tray_icon(tray_icon)

        def run_tray():
            try:
                tray_icon.run()
            except Exception as e:
                print(f"[FATAL TRAY ERROR] Gagal menjalankan icon loop: {e}")

        # Jalankan di thread terpisah
        threading.Thread(target=run_tray, daemon=True).start()
        print("[DEBUG] System Tray berhasil diregistrasi!")

    except Exception as e:
        print(f"[FATAL TRAY ERROR] Gagal menginisialisasi System Tray: {e}")


def _setup_posix_signals(clean_exit_fn):
    import signal
    for sig_name in ('SIGINT', 'SIGTERM', 'SIGBREAK'):
        if hasattr(signal, sig_name):
            try:
                signal.signal(getattr(signal, sig_name), clean_exit_fn)
            except Exception:
                pass

def _setup_windows_console_ctrl_handler(lifecycle: AppLifecycle, clean_exit_fn):
    if sys.platform != 'win32':
        return
    try:
        handler_type = getattr(ctypes, 'WINFUNCTYPE', ctypes.CFUNCTYPE)(ctypes.c_bool, ctypes.c_ulong)
        def _console_ctrl_handler(ctrl_type: int) -> bool:
            clean_exit_fn()
            return True

        _handler_ref = handler_type(_console_ctrl_handler)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(_handler_ref, True)
        lifecycle._console_handler_ref = _handler_ref
    except Exception:
        pass

def _hook_winforms_sigint(clean_exit_fn):
    try:
        wf = sys.modules.get(PLATFORM_WINFORMS)
        if wf is None and sys.platform == 'win32':
            import webview.platforms.winforms as wf
        if wf is not None:
            _orig_wf_sigint = getattr(wf, '_sigint_handler', None)
            def _hooked_wf_sigint(signum, frame):
                if _orig_wf_sigint:
                    try:
                        _orig_wf_sigint(signum, frame)
                    except Exception:
                        pass
                clean_exit_fn()
            wf._sigint_handler = _hooked_wf_sigint
    except Exception:
        pass

# --- SIGNAL & CONSOLE CONTROL HANDLER (CLEAN EXIT ON CTRL+C) ---
def setup_signal_handlers(lifecycle: AppLifecycle):
    """
    Menangani Ctrl+C (SIGINT), SIGTERM, dan event konsol Windows (CTRL_C_EVENT,
    CTRL_CLOSE_EVENT, dll.) agar ketika user menekan Ctrl+C di terminal/CMD
    atau menutup jendela terminal, aplikasi mematikan seluruh engine dan
    membersihkan ikon tray secara bersih sebelum proses keluar.
    """
    def _clean_exit(*_):
        lifecycle.perform_exit()

    _setup_posix_signals(_clean_exit)
    _setup_windows_console_ctrl_handler(lifecycle, _clean_exit)
    _hook_winforms_sigint(_clean_exit)


def _run_bootstrap_splash(api, app_version: str):
    """Menjalankan Native OS Frameless Splash Bootstrapper & Health Check sebelum jendela utama dibuat."""
    try:
        from core.utils.splash_window import run_startup_bootstrapper
        run_startup_bootstrapper(api, app_version=app_version)
    except Exception as e:
        print(f"[WARNING] Gagal menjalankan splash bootstrapper ({e}), melanjutkan pembuatan jendela...")


def _resolve_app_icons():
    """Mengembalikan tuple (icon_path, notification_icon_path) sesuai platform."""
    icon_filename = 'icons-nobg.ico' if sys.platform == 'win32' else 'icons-nobg.png'
    icon_path = resource_path(os.path.join('frontend', 'src', 'assets', icon_filename))
    # Notifikasi toast WinRT (win11toast) butuh PNG -- .ico (dipakai window/tray) tidak
    # reliable dirender WIC image pipeline milik toast XML <image>. Aset PNG yang sama
    # persis sudah ada di folder yang sama (lihat frontend/src/assets).
    notification_icon_path = resource_path(os.path.join('frontend', 'src', 'assets', 'icons-nobg.png'))
    return icon_path, notification_icon_path


def _bind_window_events(window, api, lifecycle: AppLifecycle):
    """Menghubungkan event lifecycle, status window OS, dan tema titlebar native DWM."""
    window.events.closing += lifecycle.on_closing

    def on_window_maximized():
        api.emit_window_state(minimized=False)
        api.settings.save_settings({"window_maximized": True})

    def on_window_restored():
        api.emit_window_state(minimized=False)
        api.settings.save_settings({"window_maximized": False})

    window.events.minimized += lambda: api.emit_window_state(minimized=True)
    window.events.maximized += on_window_maximized
    window.events.restored += on_window_restored
    window.events.shown += lambda: api.apply_titlebar_theme()


def _create_main_window(api, lifecycle: AppLifecycle, notification_icon_path: str, is_production: bool):
    """Membuat jendela WebView utama dan mengaitkan referensi API serta lifecycle."""
    is_maximized = get_saved_window_maximized()
    print("[DEBUG] Membangun jendela UI (Window)...")
    window = webview.create_window(
        title=get_window_title(is_production),
        url=get_entrypoint(),
        js_api=api,
        width=1200,
        height=800,
        min_size=(1024, 768),
        background_color=get_theme_bg_color(),
        maximized=is_maximized
    )
    api.set_window(window)
    api.set_notification_icon(notification_icon_path)
    lifecycle.set_window(window)
    api.start_log_watcher()
    api.quit_callback = lifecycle.perform_exit
    return window


def _launch_webview(icon_path: str, is_production: bool):
    """Menyiapkan direktori storage persisten WebView lalu memulai event loop GUI."""
    print("[DEBUG] Menjalankan WebView (Aplikasi mulai render)...")
    webview_storage_path = os.path.join(get_data_dir(get_project_root()), 'webview')
    os.makedirs(webview_storage_path, exist_ok=True)
    gui_engine = 'edgechromium' if sys.platform == 'win32' else 'gtk'
    webview.start(
        debug=not is_production,
        gui=gui_engine,
        icon=icon_path,
        private_mode=False,
        storage_path=webview_storage_path
    )


_app_instance_lock = None

def main():
    global _app_instance_lock

    # 0. Penanganan Perintah CLI Khusus (--quit / --close / --exit)
    if any(arg in sys.argv for arg in ('--quit', '--close', '--exit')):
        print("[INFO] Menerima perintah CLI untuk menutup instance VyloServe...")
        is_first, _ = check_single_instance(IS_PRODUCTION)
        if not is_first:
            send_ipc_command('QUIT', IS_PRODUCTION)
            time.sleep(1.0)
        sys.exit(0)
        return

    setup_app_user_model_id(IS_PRODUCTION)
    setup_windows_performance_optimizations()

    # 1. Cek apakah VyloServe sudah berjalan
    is_first_instance, _app_instance_lock = check_single_instance(IS_PRODUCTION)
    if not is_first_instance:
        print("[INFO] VyloServe sudah berjalan. Menampilkan window yang ada...")
        bring_existing_instance_to_front(IS_PRODUCTION)
        sys.exit(0)
        return

    lifecycle = None
    try:
        test_mode = is_test_mode()
        enable_tray = False if test_mode else ENABLE_TRAY

        print("[DEBUG] Membuat instance API...")
        from core.api import Api
        api = Api()
        lifecycle = AppLifecycle(api, IS_PRODUCTION, enable_tray=enable_tray)

        if not test_mode:
            _run_bootstrap_splash(api, APP_VERSION)
        icon_path, notification_icon_path = _resolve_app_icons()
        if not test_mode:
            sync_theme_bootstrap_file(get_saved_theme())

        window = _create_main_window(api, lifecycle, notification_icon_path, IS_PRODUCTION)
        start_ipc_server(lifecycle, IS_PRODUCTION)
        setup_signal_handlers(lifecycle)
        _bind_window_events(window, api, lifecycle)

        if enable_tray:
            setup_systray(lifecycle, icon_path)
        else:
            print("[DEBUG] System Tray dinonaktifkan (ENABLE_TRAY=False).")

        _launch_webview(icon_path, IS_PRODUCTION)
        print("[DEBUG] Aplikasi ditutup dengan normal.")
        lifecycle.perform_exit()

    except KeyboardInterrupt:
        print("\n[INFO] KeyboardInterrupt (Ctrl+C) diterima. Menutup VyloServe...")
        if lifecycle is not None:
            lifecycle.perform_exit()
    except Exception:
        print("[FATAL ERROR] Terjadi kesalahan saat menjalankan aplikasi:")
        traceback.print_exc()
        if lifecycle is not None:
            lifecycle.perform_exit()


if __name__ == '__main__':
    main()
