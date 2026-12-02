import webview
import sys
import os
import math
import time
import psutil
import json
import inspect
import threading
from typing import Dict, Any, Optional, List

# Import Modul-modul Manager
from core.services.php import PhpManager
from core.services.apache import ApacheManager
from core.services.project import ProjectManager
from core.services.ssl_manager import SslManager
from core.services.dashboard import DashboardManager
from core.services.database import DatabaseManager
from core.services.runtimes_manager import RuntimesManager
from core.services.git_manager import GitManager
from core.services.settings import SettingsManager
from core.services.updater import UpdaterManager
from core.services.tunnels import TunnelsManager, stop_active_tunnels
from core.services.markdown_viewer import MarkdownViewerManager
from core.services.ai_assistant import AIAssistantManager
from core.services.terminal import TerminalManager
from core.services.gitlab_manager import GitLabManager
from core.services.port_manager import PortManager
from core.services.crypto_tools import CryptoTools
from core.services.mail_sandbox import MailSandboxManager
from core.services.webhook_inspector import WebhookInspectorManager
from core.services.health_manager import HealthManager
from core.utils.network_utils import check_internet_connection as _check_internet_connection
from core.utils.system_utils import get_project_root, is_test_mode

BYTES_PER_GB = 1024 ** 3
BYTES_PER_MB = 1024 ** 2
MIN_CPU_SAMPLE_WINDOW = 0.5
MIN_DISK_IO_WINDOW = 0.25
PROJECT_NOT_LOADED_MSG = "backend.error.project_module_not_loaded"
UNEXPECTED_ERROR_MSG = "backend.error.unexpected"
FILTER_ALL_FILES = 'All files (*.*)'

NOTIFICATION_URGENCY_MAP = {
    "error": "critical",
    "warning": "normal",
}

NOTIFICATION_ICON_MAP = {
    "success": "notify-success.png",
    "error": "notify-error.png",
    "warning": "notify-warning.png",
    "info": "notify-info.png",
}

CANCELLING_MODULE_KEYS = {
    "apache": "backend.apache.cancelling",
    "php": "backend.php.cancelling",
    "database": "backend.database.cancelling",
    "runtimes": "backend.runtimes.cancelling",
    "git": "backend.git.cancelling",
    "tunnels": "backend.tunnels.cancelling",
    "updater": "backend.updater.cancelling",
    "project": "backend.project.cancelling",
}

class Api:
    """
    API Router (Façade) yang menjembatani Frontend (React) dengan Backend (Python).
    Meneruskan secara buta (pass-through) semua request UI ke spesifik Manager Module (SRP).
    """
    def __init__(self):
        self._window: Optional[webview.Window] = None
        self._notification_icon_path: Optional[str] = None
        self.php = PhpManager(self)
        self.apache = ApacheManager(self)
        self.project = ProjectManager(self)
        self.ssl = SslManager(self)
        self.dashboard = DashboardManager(self)
        self.database = DatabaseManager(self)
        self.runtimes_manager = RuntimesManager(self)
        self.git_manager = GitManager(self)
        self.settings = SettingsManager(self)
        self.updater = UpdaterManager(self)
        self.tunnels = TunnelsManager(self)
        self.markdown = MarkdownViewerManager(self)
        self.ai = AIAssistantManager(self)
        self.terminal = TerminalManager(self)
        self.gitlab_manager = GitLabManager(self)
        self.port_manager = PortManager(self)
        self.crypto_tools = CryptoTools(self)
        self.mail_sandbox = MailSandboxManager(self)
        self.webhook_inspector = WebhookInspectorManager(self)
        self.health = HealthManager(self)
        self._startup_health_report: Optional[Dict[str, Any]] = None
        self._bootstrap_listener = None
        self._log_watcher_thread: Optional[threading.Thread] = None
        self._log_watcher_stop = threading.Event()
        self._is_shutting_down = False
        self._last_cpu_ts: float = 0.0
        self._last_cpu_load: int = 0
        self._last_disk_io: Optional[tuple[float, int, int]] = None
        self._last_disk_io_mbps: tuple[float, float] = (0.0, 0.0)
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            pass
        try:
            counters = psutil.disk_io_counters()
            read_b = getattr(counters, "read_bytes", None)
            write_b = getattr(counters, "write_bytes", None)
            if (
                isinstance(read_b, int)
                and not isinstance(read_b, bool)
                and isinstance(write_b, int)
                and not isinstance(write_b, bool)
            ):
                self._last_disk_io = (time.monotonic(), read_b, write_b)
        except Exception:
            pass

    @property
    def settings_manager(self) -> SettingsManager:
        """Alias kompatibilitas untuk self.settings"""
        return self.settings

    @property
    def runtimes(self) -> RuntimesManager:
        """Alias kompatibilitas untuk self.runtimes_manager"""
        return self.runtimes_manager

    @property
    def git(self) -> GitManager:
        """Alias kompatibilitas untuk self.git_manager"""
        return self.git_manager

    @property
    def gitlab(self) -> GitLabManager:
        """Alias kompatibilitas untuk self.gitlab_manager"""
        return self.gitlab_manager

    @property
    def port(self) -> PortManager:
        """Alias kompatibilitas untuk self.port_manager"""
        return self.port_manager

    @property
    def crypto(self) -> CryptoTools:
        """Alias kompatibilitas untuk self.crypto_tools"""
        return self.crypto_tools

    @property
    def mail(self) -> MailSandboxManager:
        """Alias kompatibilitas untuk self.mail_sandbox"""
        return self.mail_sandbox

    @property
    def webhook(self) -> WebhookInspectorManager:
        """Alias kompatibilitas untuk self.webhook_inspector"""
        return self.webhook_inspector

    @property
    def health_manager(self) -> HealthManager:
        """Alias kompatibilitas untuk self.health"""
        return self.health

    def set_window(self, window: webview.Window):
        self._window = window

    def set_shutting_down(self):
        """Menandai bahwa aplikasi sedang shutdown agar emit event UI tidak dieksekusi."""
        self._is_shutting_down = True

    def set_notification_icon(self, icon_path: str):
        """ Path PNG ikon aplikasi untuk notifikasi native Windows -- lihat show_native_notification(). """
        self._notification_icon_path = icon_path

    def set_bootstrap_listener(self, listener):
        """Mendaftarkan callback listener untuk Native OS Splash Screen."""
        self._bootstrap_listener = listener

    # ==========================================
    # LOG WATCHER (Apache error_log/access_log & Database db_startup.log/*.err -> System Logs)
    # ==========================================
    def start_log_watcher(self, interval: float = 2.0):
        """
        Menjalankan thread background yang secara berkala memanggil
        ApacheManager/DatabaseManager.tail_new_logs() untuk menyalurkan baris
        baru di file log persisten ke System Logs (event 'vylo_log') secara
        otomatis, tanpa perlu user membuka modal log-file manual. Lihat
        docs/backend_services.md Ã‚Â§11.2 dan docs/known_bugs.md.

        Dipanggil sekali dari main.py setelah window terpasang (emit_log()
        butuh self._window untuk bisa mengirim event ke frontend).
        """
        if self._log_watcher_thread and self._log_watcher_thread.is_alive():
            return
        self._log_watcher_stop.clear()

        def _loop():
            while not self._log_watcher_stop.is_set():
                # Sengaja diam (tanpa emit_log) -- loop ini jalan setiap `interval` detik
                # selamanya, jadi melaporkan tiap kegagalan lewat System Logs akan membanjiri
                # panel user kalau errornya persisten (mis. file log terkunci terus-menerus).
                # tail_new_logs() di masing-masing manager sudah punya try/except sendiri untuk
                # kegagalan baca-file yang wajar; except di sini murni jaring pengaman terakhir.
                try:
                    self.apache.tail_new_logs()
                except Exception:
                    pass
                try:
                    self.database.tail_new_logs()
                except Exception:
                    pass
                self._log_watcher_stop.wait(interval)

        self._log_watcher_thread = threading.Thread(target=_loop, daemon=True)
        self._log_watcher_thread.start()

    def stop_log_watcher(self):
        """Menghentikan thread log watcher dengan bersih -- dipanggil saat AppLifecycle.perform_exit()."""
        self._log_watcher_stop.set()

    # ==========================================
    # EVENT EMITTERS (UI SYNC)
    # ==========================================
    def _resolve_event_source(self) -> Optional[str]:
        """
        Deteksi otomatis nama class Manager yang memanggil emit_log/emit_progress
        (mis. "ApacheManager", "PhpManager"), tanpa perlu mengubah setiap call site.
        Dipakai frontend untuk memfilter event 'vylo_progress'/'vylo_log' agar tidak
        "bocor" ke halaman modul lain yang kebetulan sedang ter-mount bersamaan
        (lihat docs/known_bugs.md #7).
        """
        frame = inspect.currentframe()
        try:
            # frame -> _resolve_event_source, f_back -> emit_log/emit_progress, f_back.f_back -> pemanggil asli
            caller_frame = frame.f_back.f_back
            caller_self = caller_frame.f_locals.get('self') if caller_frame else None
            return caller_self.__class__.__name__ if caller_self is not None else None
        except Exception:
            return None
        finally:
            del frame

    def _safe_eval_js(self, script: str):
        """
        Mengevaluasi script JavaScript pada window pywebview secara aman.
        Pada runtime nyata (bukan mock), eksekusi selalu di-dispatch ke daemon thread
        terpisah agar pemanggilan 'evaluate_js()' (yang memicu 'semaphore.acquire()')
        tidak pernah memblokir thread pemanggil -- khususnya WinForms UI thread (.NET STA thread
        yang di-wrap Python sebagai dummy thread) yang akan menyebabkan window mengalami UI freeze / Not Responding.
        Di lingkungan unit test (mock window), eksekusi dijalankan langsung secara sinkron.
        """
        if self._is_shutting_down or not self._window:
            return

        def _execute():
            try:
                if not self._is_shutting_down and self._window:
                    self._window.evaluate_js(script)
            except Exception:
                pass

        # Periksa apakah window adalah mock objek di test suite
        is_mock = type(self._window).__name__ in ('MagicMock', 'Mock') or hasattr(self._window, '_mock_return_value')

        if is_mock:
            _execute()
        else:
            threading.Thread(target=_execute, daemon=True).start()

    def _emit_custom_event(self, event_name: str, detail: Optional[Dict[str, Any]] = None):
        """Menembakkan CustomEvent ke window UI melalui _safe_eval_js dengan sanitasi JSON."""
        if self._is_shutting_down or not self._window:
            return
        safe_event = json.dumps(event_name)
        safe_detail = json.dumps(detail if detail is not None else {})
        script = f"window.dispatchEvent(new CustomEvent({safe_event}, {{detail: {safe_detail}}}));"
        self._safe_eval_js(script)

    def emit_mail_received(self, mail_dict: Dict[str, Any]):
        """Menembakkan event real-time saat Mail Sandbox menangkap email baru."""
        self._emit_custom_event("vylo_mail_received", mail_dict)

    def emit_webhook_received(self, entry_dict: Dict[str, Any]):
        """Menembakkan event real-time saat Webhook Inspector menangkap request baru."""
        self._emit_custom_event("vylo_webhook_received", entry_dict)

    def emit_update_ready(self, version: str = ""):
        """Menembakkan event real-time saat installer update selesai diunduh dan siap dipasang."""
        self._emit_custom_event("vylo_update_ready", {"version": version})

    def emit_log(self, message: str, level: str = "info", args: dict = None, source_override: Optional[str] = None):
        """
        Menembakkan log real-time ke LogsPanel React. `source_override` dipakai
        pemanggil yang perlu label kategori BERBEDA dari nama class-nya sendiri
        secara auto-detect -- mis. ApacheManager.tail_new_logs() memakai
        'ApacheFileLog' (bukan 'ApacheManager') supaya baris dari file
        error_log/access_log bisa difilter terpisah dari pesan sistem Apache
        biasa di modal "System Logs" (lihat docs/known_bugs.md).
        """
        if self._is_shutting_down:
            return
        if self._window:
            source = source_override if source_override is not None else self._resolve_event_source()
            detail = json.dumps({"message": message, "level": level, "args": args or {}, "source": source})
            script = f"window.dispatchEvent(new CustomEvent('vylo_log', {{detail: {detail} }}));"
            self._safe_eval_js(script)

    def emit_progress(self, percent: int, text: str = "", args: dict = None):
        """ Menembakkan progress bar real-time ke Modal Instalasi React """
        if self._is_shutting_down:
            return
        if self._window:
            source = self._resolve_event_source()
            detail = json.dumps({"percent": percent, "text": text, "args": args or {}, "source": source})
            script = f"window.dispatchEvent(new CustomEvent('vylo_progress', {{detail: {detail} }}));"
            self._safe_eval_js(script)

    def emit_bootstrap_status(self, percent: int, stage_key: str, args: Optional[dict] = None, is_recovering: bool = False):
        """
        Menembakkan status proses bootstrap / health check awal aplikasi ke Native Splash
        dan UI jendela (jika tersedia).
        """
        if self._is_shutting_down:
            return
        if getattr(self, '_bootstrap_listener', None):
            try:
                self._bootstrap_listener(percent, stage_key, args or {}, is_recovering)
            except Exception:
                pass
        if self._window:
            detail = json.dumps({
                "percent": percent,
                "stage": stage_key,
                "args": args or {},
                "is_recovering": is_recovering
            })
            script = f"window.dispatchEvent(new CustomEvent('vylo_bootstrap_status', {{detail: {detail} }}));"
            self._safe_eval_js(script)

    def emit_cli_output(self, data: str):
        if self._is_shutting_down or not self._window:
            return
        detail = json.dumps({"data": data})
        script = f"window.dispatchEvent(new CustomEvent('vylo_cli_output', {{detail: {detail} }}));"
        self._safe_eval_js(script)

    def emit_terminal_output(self, session_id: str, data: str):
        if self._is_shutting_down or not self._window:
            return
        detail = json.dumps({"sessionId": session_id, "data": data})
        script = f"window.dispatchEvent(new CustomEvent('vylo_terminal_output', {{detail: {detail} }}));"
        self._safe_eval_js(script)

    def emit_terminal_exit(self, session_id: str, exit_code: int = 0):
        if self._is_shutting_down or not self._window:
            return
        detail = json.dumps({"sessionId": session_id, "exitCode": exit_code})
        script = f"window.dispatchEvent(new CustomEvent('vylo_terminal_exit', {{detail: {detail} }}));"
        self._safe_eval_js(script)

    def emit_service_status(self, service: str, running: Optional[bool] = None):
        if self._is_shutting_down or not self._window:
            return
        detail = json.dumps({"service": service, "running": running})
        script = f"window.dispatchEvent(new CustomEvent('service_status_changed', {{detail: {detail}}}));"
        self._safe_eval_js(script)

    def emit_cli_state(self, waiting_input: bool, prompt_text: str = "", cancelled: bool = False):
        if self._is_shutting_down or not self._window:
            return
        detail = json.dumps({"waiting_input": waiting_input, "prompt_text": prompt_text, "cancelled": cancelled})
        script = f"window.dispatchEvent(new CustomEvent('vylo_cli_state', {{detail: {detail} }}));"
        self._safe_eval_js(script)

    def emit_project_server_state(self, detail: dict):
        if self._is_shutting_down or not self._window:
            return
        safe_detail = json.dumps(detail)
        script = f"window.dispatchEvent(new CustomEvent('vylo_project_server_changed', {{detail: {safe_detail} }}));"
        self._safe_eval_js(script)

    def emit_window_state(self, minimized: Optional[bool] = None, hidden: Optional[bool] = None):
        """
        Menembakkan perubahan state window (minimized / hidden-ke-tray) ke
        frontend (useWindowPresence.ts) -- dipakai untuk menentukan kapan toast
        perlu diteruskan sebagai notifikasi native Windows (lihat main.py
        AppLifecycle.on_closing/setup_systray dan window.events.minimized/
        restored). Hanya field yang di-set (bukan None) yang dikirim, supaya
        listener frontend bisa membedakan "tidak berubah" dari "eksplisit false".
        """
        if self._is_shutting_down:
            return
        if self._window:
            detail: Dict[str, Any] = {}
            if minimized is not None:
                detail["minimized"] = minimized
            if hidden is not None:
                detail["hidden"] = hidden
            if not detail:
                return
            script = f"window.dispatchEvent(new CustomEvent('vylo_window_state', {{detail: {json.dumps(detail)} }}));"
            self._safe_eval_js(script)

    def emit_ai_chunk(
        self,
        chunk: str = "",
        is_done: bool = False,
        error: str = "",
        message_id: str = "",
        sources: Optional[List[Dict[str, Any]]] = None,
        usage: Optional[Dict[str, Any]] = None
    ):
        """ Menembakkan chunk respon teks streaming dari AI Assistant ke frontend """
        if self._is_shutting_down:
            return
        if self._window:
            payload: Dict[str, Any] = {
                "chunk": chunk,
                "is_done": is_done,
                "error": error,
                "message_id": message_id
            }
            if sources is not None:
                payload["sources"] = sources
            if usage is not None:
                payload["usage"] = usage
            detail = json.dumps(payload)
            script = f"window.dispatchEvent(new CustomEvent('vylo_ai_chunk', {{detail: {detail} }}));"
            self._safe_eval_js(script)

    def emit_doc_ai_chunk(
        self,
        chunk: str = "",
        is_done: bool = False,
        error: str = "",
        message_id: str = ""
    ):
        """ Menembakkan chunk respon teks streaming dari Document Copilot ke frontend """
        if self._is_shutting_down:
            return
        if self._window:
            payload: Dict[str, Any] = {
                "chunk": chunk,
                "is_done": is_done,
                "error": error,
                "message_id": message_id
            }
            detail = json.dumps(payload)
            script = f"window.dispatchEvent(new CustomEvent('vylo_doc_ai_chunk', {{detail: {detail} }}));"
            self._safe_eval_js(script)

    def _resolve_notification_icon(self, notif_type: str) -> Optional[str]:
        import os
        from core.utils.system_utils import get_resource_path
        icon_filename = NOTIFICATION_ICON_MAP.get(notif_type)
        if icon_filename:
            icon_path = get_resource_path(os.path.join('frontend', 'src', 'assets', icon_filename))
            if os.path.exists(icon_path):
                return icon_path
        return self._notification_icon_path

    def _send_windows_toast_notification(self, message: str, notif_type: str, icon_path: Optional[str]):
        from win11toast import toast
        duration = "long" if notif_type in ("error", "warning") else "short"
        toast(
            "VyloServe",
            message,
            icon=icon_path,
            duration=duration,
            app_id="VyloServe",
            on_click=self._restore_window_from_notification,
        )

    def _send_linux_desktop_notification(self, message: str, notif_type: str, icon_path: Optional[str]):
        import os
        import shutil
        import subprocess
        notify_send = shutil.which("notify-send")
        if not notify_send:
            return
        urgency = NOTIFICATION_URGENCY_MAP.get(notif_type, "low")
        cmd = [notify_send, "-u", urgency, "-a", "VyloServe", "VyloServe", message]
        if icon_path and os.path.exists(icon_path):
            cmd.extend(["-i", icon_path])
        subprocess.Popen(cmd)

    def show_native_notification(self, message: str, type: str = "info") -> Dict[str, str]:
        """
        Menampilkan notifikasi native Windows (win11toast) -- dipanggil frontend
        (ToastContext.tsx) saat sebuah toast terjadi ketika window backgrounded
        (tidak fokus / minimized / hidden ke tray) DAN setting
        enable_desktop_notifications aktif. Dijalankan di thread terpisah
        (konsisten pola daemon thread pystray di main.py) karena win11toast
        butuh event loop asyncio sendiri yang tidak boleh memblokir UI thread
        pywebview.
        """
        def _run():
            try:
                icon_path = self._resolve_notification_icon(type)
                is_win_or_mock = (sys.platform == 'win32')
                try:
                    import win11toast
                    from unittest.mock import MagicMock
                    if isinstance(getattr(win11toast, 'toast', None), MagicMock):
                        is_win_or_mock = True
                except Exception:
                    pass

                if is_win_or_mock:
                    self._send_windows_toast_notification(message, type, icon_path)
                else:
                    self._send_linux_desktop_notification(message, type, icon_path)
            except Exception as e:
                self.emit_log(UNEXPECTED_ERROR_MSG, "error", {"e": str(e)})

        threading.Thread(target=_run, daemon=True).start()
        return {"status": "success"}

    def _restore_window_from_notification(self, args=None):
        """ on_click callback win11toast -- restore + focus window saat notifikasi native diklik. """
        if self._window:
            self._window.show()
            self._window.restore()
            self.emit_window_state(hidden=False, minimized=False)
            self.apply_titlebar_theme()

    def test_connection(self, data: str) -> Dict[str, str]:
        self.emit_log("backend.api.ping_received", "info", {"data": data})
        return {"status": "success", "message": "backend.api.connection_success"}

    def check_internet_connection(self) -> Dict[str, Any]:
        """Memeriksa ketersediaan koneksi internet dari sisi OS/Backend."""
        online = _check_internet_connection()
        return {"status": "success", "online": online}

    def run_startup_health_check(self) -> Dict[str, Any]:
        """
        Menjalankan health check modul, auto-recovery konfigurasi/biner, dan safe cleansing
        saat aplikasi baru dibuka.
        """
        if is_test_mode():
            report = {"status": "success", "test_mode": True, "healed": [], "issues": []}
            self._startup_health_report = report
            return report
        report = self.health.run_startup_health_check()
        self._startup_health_report = report
        return report

    def get_startup_health_report(self) -> Dict[str, Any]:
        """
        Mengambil hasil laporan startup health check yang telah dijalankan saat fase Native Splash.
        Jika belum pernah dijalankan, akan mengeksekusinya secara langsung.
        """
        if self._startup_health_report is not None:
            return self._startup_health_report
        return self.run_startup_health_check()

    # ==========================================
    # SIDEBAR & GLOBAL CONTROLLER SECTIONS
    # ==========================================
    def start_service(self, service_id: str) -> Dict[str, str]:
        res = {"status": "error"}
        if service_id == 'apache':
            self.emit_log("backend.apache.starting_service", "info")
            res = self.apache.start_server()
        elif service_id == 'php':
            self.emit_log("backend.php.starting_service", "info")
            res = self.php.start_all()
        elif service_id == 'database':
            self.emit_log("backend.database.starting_service", "info")
            res = self.database.start_all()
        if isinstance(res, dict) and res.get("status") == "success":
            self.emit_service_status(service_id, True)
        return res

    def stop_service(self, service_id: str) -> Dict[str, str]:
        res = {"status": "error"}
        if service_id == 'apache':
            self.emit_log("backend.apache.stopping_service", "warn")
            res = self.apache.stop_server()
        elif service_id == 'php':
            self.emit_log("backend.php.stopping_service", "warn")
            res = self.php.stop_all()
        elif service_id == 'database':
            self.emit_log("backend.database.stopping_service", "warn")
            res = self.database.stop_all()
        if isinstance(res, dict) and res.get("status") == "success":
            self.emit_service_status(service_id, False)
        return res
    
    @staticmethod
    def _clamp_percent(value: Any) -> float:
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            return max(0.0, min(100.0, float(value)))
        return 0.0

    @staticmethod
    def _bytes_to_gb(value: Any) -> float:
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            return round(value / BYTES_PER_GB, 1)
        return 0.0

    @staticmethod
    def _collect_disk_metrics() -> tuple[float, float, float]:
        try:
            disk = psutil.disk_usage(get_project_root())
            disk_usage = Api._clamp_percent(getattr(disk, "percent", None))
            return (
                disk_usage,
                Api._bytes_to_gb(getattr(disk, "free", None)),
                Api._bytes_to_gb(getattr(disk, "total", None)),
            )
        except Exception:
            return 0.0, 0.0, 0.0

    def _collect_cpu_load(self) -> int:
        now = time.monotonic()
        last_ts = getattr(self, "_last_cpu_ts", 0.0)
        if last_ts > 0.0 and (now - last_ts) < MIN_CPU_SAMPLE_WINDOW:
            return getattr(self, "_last_cpu_load", 0)
        try:
            raw_cpu = psutil.cpu_percent(interval=None)
            if (
                last_ts == 0.0
                and isinstance(raw_cpu, (int, float))
                and not isinstance(raw_cpu, bool)
                and raw_cpu <= 0.0
            ):
                raw_cpu = psutil.cpu_percent(interval=0.05)
        except Exception:
            raw_cpu = 0.0
        cpu_load = round(self._clamp_percent(raw_cpu))
        self._last_cpu_ts = now
        self._last_cpu_load = cpu_load
        return cpu_load

    def _collect_disk_io_mbps(self) -> tuple[float, float]:
        try:
            counters = psutil.disk_io_counters()
        except Exception:
            return 0.0, 0.0
        read_b = getattr(counters, "read_bytes", None)
        write_b = getattr(counters, "write_bytes", None)
        if (
            not isinstance(read_b, int)
            or isinstance(read_b, bool)
            or not isinstance(write_b, int)
            or isinstance(write_b, bool)
        ):
            return 0.0, 0.0
        now = time.monotonic()
        prev = getattr(self, "_last_disk_io", None)
        if prev is None:
            self._last_disk_io = (now, read_b, write_b)
            self._last_disk_io_mbps = (0.0, 0.0)
            return 0.0, 0.0
        prev_ts, prev_read, prev_write = prev
        elapsed = now - prev_ts
        if elapsed < MIN_DISK_IO_WINDOW:
            return getattr(self, "_last_disk_io_mbps", (0.0, 0.0))
        read_mbps = round(max(0, read_b - prev_read) / elapsed / BYTES_PER_MB, 2)
        write_mbps = round(max(0, write_b - prev_write) / elapsed / BYTES_PER_MB, 2)
        self._last_disk_io = (now, read_b, write_b)
        self._last_disk_io_mbps = (read_mbps, write_mbps)
        return read_mbps, write_mbps

    def get_all_services_status(self) -> Dict[str, Any]:
        """ Mengambil metrik hardware dan status seluruh engine """
        cpu_load = self._collect_cpu_load()

        try:
            vm = psutil.virtual_memory()
        except Exception:
            vm = None

        disk_usage, disk_free_gb, disk_total_gb = self._collect_disk_metrics()
        disk_read_mbps, disk_write_mbps = self._collect_disk_io_mbps()

        return {
            "apache": self.apache.check_is_running(),
            "php": self.php.check_is_running(),
            "database": self.database.check_is_running(),
            "cpu_load": cpu_load,
            "ram_usage": self._clamp_percent(getattr(vm, "percent", None)),
            "ram_used_gb": self._bytes_to_gb(getattr(vm, "used", None)),
            "ram_total_gb": self._bytes_to_gb(getattr(vm, "total", None)),
            "disk_usage": disk_usage,
            "disk_free_gb": disk_free_gb,
            "disk_total_gb": disk_total_gb,
            "disk_read_mbps": disk_read_mbps,
            "disk_write_mbps": disk_write_mbps,
        }

    # ==========================================
    # PHP SECTIONS
    # ==========================================
    def get_php_versions(self):
        self.emit_log("backend.php.fetching_versions", "info")
        return self.php.get_versions()

    def install_php(self, version: str, filename: str, port: int):
        return self.php.install_version(version, filename, int(port))
    
    def update_php(self, old_version: str, new_version: str, filename: str):
        return self.php.update_version(old_version, new_version, filename)

    def get_installed_php(self):
        return self.php.get_installed_instances()
    
    def get_php_config(self, version: str):
        return self.php.get_config(version)

    def save_php_config(self, version: str, config: dict, extensions: list):
        return self.php.save_config(version, config, extensions)
    
    def open_php_ini(self, version: str):
        return self.php.open_path(version, is_file=True)

    def open_php_dir(self, version: str):
        return self.php.open_path(version, is_file=False)

    def uninstall_php(self, version: str):
        return self.php.uninstall_version(version)
    
    def start_php(self, version: str):
        return self.php.start_php(version)

    def stop_php(self, version: str):
        return self.php.stop_php(version)
    
    # ==========================================
    # APACHE SECTIONS
    # ==========================================
    def get_available_apache(self):
        return self.apache.get_available_versions()

    def install_apache(self, version: str, url: str, http_port: int):
        return self.apache.install_version(version, url, http_port)
    
    def get_apache_status(self):
        return self.apache.get_status()

    def uninstall_apache(self):
        return self.apache.uninstall()

    def open_apache_directory(self):
        return self.apache.open_directory()
        
    def open_apache_htdocs(self):
        return self.apache.open_htdocs()

    def open_apache_conf_dir(self):
        return self.apache.open_conf_dir()

    def open_apache_logs_dir(self):
        return self.apache.open_logs_dir()

    def get_apache_ports_status(self):
        return self.apache.get_ports_status()

    def open_apache_config(self):
        return self.apache.open_config()
    
    def get_apache_installed_versions(self):
        return self.apache.get_installed_versions()
        
    def set_apache_active_version(self, version: str):
        return self.apache.set_active_version(version)
        
    def open_apache_file(self, file_type: str):
        return self.apache.open_apache_file(file_type)

    def get_apache_log_content(self, log_type: str):
        return self.apache.get_log_content(log_type)

    def start_apache_server(self):
        return self.apache.start_server()

    def stop_apache_server(self):
        return self.apache.stop_server()

    def restart_apache_server(self):
        return self.apache.restart_server()

    def reload_apache_server(self):
        return self.apache.reload_server()
    
    # ==========================================
    # FILE / DIRECTORY DIALOG
    # ==========================================
    def save_base64_file(self, filename: str, base64_data: str, file_types: tuple = (FILTER_ALL_FILES,)):
        if not self._window: return {"status": "error", "message": "backend.api.no_window"}
        result = self._window.create_file_dialog(
            webview.SAVE_DIALOG, 
            save_filename=filename,
            file_types=file_types
        )
        if result and len(result) > 0:
            filepath = result[0]
            try:
                import base64
                with open(filepath, 'wb') as f:
                    f.write(base64.b64decode(base64_data))
                return {"status": "success", "message": "backend.common.file_saved", "args": {"path": filepath}}
            except Exception as e:
                return {"status": "error", "message": UNEXPECTED_ERROR_MSG, "args": {"e": str(e)}}
        return {"status": "cancelled", "message": ""}

    def browse_directory(self) -> Optional[str]:
        if self._window:
            result = self._window.create_file_dialog(webview.FOLDER_DIALOG)
            if result and len(result) > 0:
                return result[0].replace('\\', '/')
        return None

    def browse_open_file(self, file_types: tuple = ('SQL files (*.sql)', FILTER_ALL_FILES)) -> Optional[str]:
        if self._window:
            result = self._window.create_file_dialog(webview.OPEN_DIALOG, file_types=file_types)
            if result and len(result) > 0:
                return result[0].replace('\\', '/')
        return None

    def browse_save_file(self, default_name: str = "", file_types: tuple = ('SQL files (*.sql)', FILTER_ALL_FILES)) -> Optional[str]:
        if self._window:
            result = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename=default_name, file_types=file_types)
            if result and len(result) > 0:
                return result[0].replace('\\', '/')
        return None
    
    def open_browser(self, url: str):
        import webbrowser
        clean_url = (url or "").strip()
        allowed_schemes = ("https://", "http://")  # NOSONAR python:S5332
        if not clean_url.startswith(allowed_schemes):
            return {"status": "error", "message": "backend.api.invalid_url"}
        try:
            webbrowser.open(clean_url)
            return {"status": "success"}
        except Exception as e:
            return {"status": "error", "message": "backend.api.browser_failed", "args": {"e": str(e)}}

    def close_app(self):
        """ Menutup aplikasi sepenuhnya lewat request frontend """
        self.emit_log("backend.api.closing_app", "warn")
        for stop_fn in (
            lambda: getattr(self, 'mail_sandbox', None) and self.mail_sandbox.stop_server(),
            lambda: getattr(self, 'webhook_inspector', None) and self.webhook_inspector.stop_listener(),
            lambda: stop_active_tunnels(getattr(self, 'tunnels', None)),
        ):
            try:
                stop_fn()
            except Exception:
                pass
        target_fn = self.quit_callback if hasattr(self, 'quit_callback') and self.quit_callback else (lambda: os._exit(0))
        threading.Thread(target=target_fn, daemon=True).start()
        return {"status": "success"}

    def detect_framework(self, directory: str):
        return self.project.detect_framework(directory)

    def get_project_runtimes_info(self):
        if hasattr(self, 'project') and self.project:
            return self.project.get_project_runtimes_info()
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def get_framework_versions(self, engine: str, framework: str, runtime_version: str = ""):
        if hasattr(self, 'project') and self.project:
            return self.project.get_framework_versions(engine, framework, runtime_version)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def create_project(self, payload: dict):
        self.emit_log("backend.project.starting_setup", "info", {"domain": payload.get('domain')})
        return self.project.create_project(payload)
    
    def get_projects(self):
        if hasattr(self, 'project') and self.project:
            return self.project.get_projects()
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def delete_project(self, project_id: str, delete_files: bool = False):
        if hasattr(self, 'project') and self.project:
            return self.project.delete_project(project_id, delete_files)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def fix_project_permissions(self, project_id: str):
        if hasattr(self, 'project') and self.project:
            return self.project.fix_project_permissions(project_id)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def retry_sync_host(self, project_id: str):
        if hasattr(self, 'project') and self.project:
            return self.project.retry_sync_host(project_id)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def open_in_explorer(self, path: str):
        if hasattr(self, 'project') and self.project:
            return self.project.open_in_explorer(path)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
    
    def update_project(self, payload: dict):
        if hasattr(self, 'project') and self.project:
            return self.project.update_project(payload)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def send_project_cli_input(self, data: str):
        if hasattr(self, 'project') and self.project:
            return self.project.send_project_cli_input(data)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def resize_project_cli(self, cols: int, rows: int):
        if hasattr(self, 'project') and self.project:
            return self.project.resize_project_cli(cols, rows)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def cancel_project_install(self):
        if hasattr(self, 'project') and self.project:
            return self.project.cancel_project_install()
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def cancel_installation(self, module: str) -> dict:
        """
        Membatalkan proses instalasi atau update yang sedang aktif pada modul yang diminta.
        Validasi batas input (Rule 11) memeriksa bahwa modul termasuk dalam daftar yang diizinkan.
        """
        if not isinstance(module, str) or module not in CANCELLING_MODULE_KEYS:
            return {"status": "error", "message": "backend.error.invalid_input"}
        
        if module == "project":
            return self.cancel_project_install()
        
        from core.utils.cancellation import InstallationManager
        cancelled = InstallationManager.cancel(module)
        if cancelled:
            return {"status": "success", "message": CANCELLING_MODULE_KEYS[module]}
        return {"status": "error", "message": "backend.common.no_active_installation"}

    def start_project_server(self, project_id: str):
        if hasattr(self, 'project') and self.project:
            return self.project.start_project_server(project_id)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def stop_project_server(self, project_id: str):
        if hasattr(self, 'project') and self.project:
            return self.project.stop_project_server(project_id)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    def get_project_server_status(self, project_id: str):
        if hasattr(self, 'project') and self.project:
            return self.project.get_project_server_status(project_id)
        return {"running": False, "port": None, "pid": None}

    def get_all_running_project_servers(self):
        if hasattr(self, 'project') and self.project:
            return self.project.get_all_running_project_servers()
        return {}

    def get_project_server_logs(self, project_id: str):
        if hasattr(self, 'project') and self.project:
            return self.project.get_project_server_logs(project_id)
        return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}

    # ==========================================
    # DEDICATED DEVELOPER TERMINAL SECTIONS
    # ==========================================
    def get_terminal_shells(self):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.get_available_shells()
        return []

    def get_terminal_runtimes_matrix(self):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.get_runtimes_matrix()
        return {}

    def create_terminal_session(self, shell_id: Optional[str] = None, cwd: str = "", title: str = "", env_overrides: dict = None, env_profile: dict = None):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.create_session(shell_id, cwd, title, env_overrides, env_profile)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def send_terminal_input(self, session_id: str, data: str, line_context: str = ""):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.send_input(session_id, data, line_context)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def resize_terminal(self, session_id: str, cols: int, rows: int):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.resize(session_id, cols, rows)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def close_terminal_session(self, session_id: str):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.close_session(session_id)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def list_terminal_sessions(self):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.list_sessions()
        return {"status": "success", "sessions": []}

    def get_terminal_config(self):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.get_terminal_config()
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def save_terminal_default_profile(self, profile: dict):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.save_terminal_default_profile(profile)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def get_terminal_saved_sessions(self):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.get_saved_sessions()
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def save_terminal_preset(self, preset: dict):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.save_preset(preset)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def delete_terminal_preset(self, preset_id: str):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.delete_preset(preset_id)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def save_terminal_workspace(self, workspace: dict):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.save_workspace(workspace)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def delete_terminal_workspace(self, workspace_id: str):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.delete_workspace(workspace_id)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def get_terminal_session_cwd(self, session_id: str):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.get_session_cwd(session_id)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}

    def save_terminal_settings(self, settings: dict):
        if hasattr(self, 'terminal') and self.terminal:
            return self.terminal.save_terminal_settings(settings)
        return {"status": "error", "message": UNEXPECTED_ERROR_MSG}
    
    # ==========================================
    # DASHBOARD SECTIONS
    # ==========================================
    def get_dashboard_config(self):
        return self.dashboard.get_config()
        
    def save_dashboard_config(self, data: dict):
        return self.dashboard.save_config(data)

    def get_dashboard_summary(self) -> Dict[str, Any]:
        return self.dashboard.get_summary()

    def get_app_settings(self):
        return self.settings.get_settings()

    def save_app_settings(self, data: dict):
        res = self.settings.save_settings(data)
        if isinstance(res, dict) and res.get("status") == "success" and "theme" in data:
            theme_name = data.get("theme")
            self.apply_titlebar_theme(theme_name)
            from core.utils.system_utils import sync_theme_bootstrap_file
            sync_theme_bootstrap_file(theme_name)
        return res

    def apply_titlebar_theme(self, theme_name: Optional[str] = None) -> bool:
        """
        Menerapkan pewarnaan titlebar native Windows via DWM sesuai preferensi tema.
        Dipanggil saat startup dan saat pengaturan tema diubah di UI.
        """
        if not self._window:
            return False
        if not theme_name:
            settings_res = self.get_app_settings()
            theme_name = settings_res.get("data", {}).get("theme", "vyloserve-dark")
        from core.utils.system_utils import apply_window_titlebar_theme
        return apply_window_titlebar_theme(self._window, theme_name)
    
    # ==========================================
    # DATABASE SECTIONS
    # ==========================================
    def get_installed_databases(self):
        return self.database.get_installed()

    def discover_orphan_databases(self):
        return {"status": "success", "data": self.database.discover_orphan_databases()}
        
    def check_port_in_use(self, port: int):
        return self.database.is_port_in_use(port)
    
    def get_available_databases(self, engine: str):
        return self.database.get_available_versions(engine)

    def install_database(self, engine: str, version: str, url: str, port: int, root_pass: str):
        return self.database.install_database(engine, version, url, port, root_pass)
    
    def update_database(self, db_id: str, new_version: str, url: str, backup_data: bool = False):
        return self.database.update_database(db_id, new_version, url, backup_data)

    def uninstall_database(self, db_id: str, delete_data: bool = False):
        return self.database.uninstall_database(db_id, delete_data)
    
    def open_db_config_file(self, db_id: str):
        return self.database.open_path(db_id, is_file=True)

    def open_db_dir(self, db_id: str):
        return self.database.open_path(db_id, is_file=False)

    def get_database_log_content(self, db_id: str, log_type: str = 'startup'):
        return self.database.get_log_content(db_id, log_type)

    def get_db_config(self, db_id: str):
        return self.database.get_db_config(db_id)

    def save_db_config(self, db_id: str, new_config: dict):
        return self.database.save_db_config(db_id, new_config)
    
    def start_database(self, db_id: str):
        return self.database.start_database(db_id)

    def stop_database(self, db_id: str):
        return self.database.stop_database(db_id)
    
    def change_db_credentials(self, db_id: str, username: str, old_pass: str, new_pass: str):
        return self.database.change_db_credentials(db_id, username, old_pass, new_pass)

    def list_database_schemas(self, db_id: str, password: str = ""):
        return self.database.list_schemas(db_id, password)

    def create_database_schema(self, db_id: str, schema_name: str, password: str = ""):
        return self.database.create_schema(db_id, schema_name, password)

    def drop_database_schema(self, db_id: str, schema_name: str, password: str = ""):
        return self.database.drop_schema(db_id, schema_name, password)

    def export_database_schema(self, db_id: str, schema_name: str, target_path: str = "", password: str = ""):
        return self.database.export_schema(db_id, schema_name, target_path, password)

    def import_database_schema(self, db_id: str, schema_name: str, source_path: str, password: str = ""):
        return self.database.import_schema(db_id, schema_name, source_path, password)

    def get_redis_stats(self, db_id: str):
        return self.database.get_redis_stats(db_id)

    def flush_redis_db(self, db_id: str, async_flush: bool = True):
        return self.database.flush_redis_db(db_id, async_flush)

    # ==========================================
    # RUNTIMES API ENDPOINTS
    # ==========================================
    
    # --- Node.js ---
    def get_node_status(self, silent: bool = False):
        return self.runtimes_manager.get_node_status(silent=silent)

    def install_node(self, version_mode, enable_corepack, set_as_active: bool = True):
        return self.runtimes_manager.install_node(version_mode, enable_corepack, set_as_active=set_as_active)

    def uninstall_node(self):
        return self.runtimes_manager.uninstall_node()

    def get_available_node_versions(self):
        return self.runtimes_manager.get_available_node_versions()

    # --- Python ---
    def get_python_status(self, silent: bool = False):
        return self.runtimes_manager.get_python_status(silent=silent)
        
    def install_python(self, minor_version, install_pip, set_as_active: bool = True):
        return self.runtimes_manager.install_python(minor_version, install_pip, set_as_active=set_as_active)
        
    def uninstall_python(self):
        return self.runtimes_manager.uninstall_python()
    
    def get_available_python_versions(self):
        return self.runtimes_manager.get_available_python_versions()

    # --- Java (JDK) ---
    def get_java_status(self, silent: bool = False):
        return self.runtimes_manager.get_java_status(silent=silent)
        
    def install_java(self, version, set_as_active: bool = True):
        return self.runtimes_manager.install_java(version, set_as_active=set_as_active)
        
    def uninstall_java(self):
        return self.runtimes_manager.uninstall_java()
    
    def get_available_java_versions(self):
        return self.runtimes_manager.get_available_java_versions()

    # --- Go Compiler ---
    def get_go_status(self, silent: bool = False):
        return self.runtimes_manager.get_go_status(silent=silent)

    def get_available_go_versions(self):
        return self.runtimes_manager.get_available_go_versions()
        
    def install_go(self, version, set_as_active: bool = True):
        return self.runtimes_manager.install_go(version, set_as_active=set_as_active)
        
    def uninstall_go(self):
        return self.runtimes_manager.uninstall_go()

    # --- Universal Config & Multi-Version Operations ---
    def toggle_global_path(self, engine, enable):
        return self.runtimes_manager.toggle_user_path(engine, enable)

    def open_runtime_dir(self, engine: str, version: str = None):
        return self.runtimes_manager.open_runtime_directory(engine, version=version)

    def get_engine_versions(self, engine: str):
        return self.runtimes_manager.get_engine_versions(engine)

    def set_active_runtime_version(self, engine: str, version: str):
        return self.runtimes_manager.set_active_version(engine, version)

    def deactivate_runtime_version(self, engine: str):
        return self.runtimes_manager.deactivate_active_version(engine)

    def uninstall_runtime_version(self, engine: str, version: str):
        return self.runtimes_manager.uninstall_engine_version(engine, version)

    # ==========================================
    # TOOLS API ENDPOINTS (GIT)
    # ==========================================
    def get_git_status(self, silent: bool = False):
        return self.git_manager.get_git_status(silent=silent)

    def get_available_git_versions(self):
        return self.git_manager.get_available_git_versions()

    def install_git(self, download_url, filename, version_text):
        return self.git_manager.install_git(download_url, filename, version_text)

    def uninstall_git(self):
        return self.git_manager.uninstall_git()

    def toggle_git_path(self, enable):
        return self.git_manager.toggle_user_path(enable)
    
    def get_git_config(self):
        return self.git_manager.get_git_config()

    def set_git_config(self, name, email):
        return self.git_manager.set_git_config(name, email)

    def list_local_git_repos(self):
        return self.git_manager.list_local_git_repos()

    def get_repo_git_config(self, repo_path: str):
        return self.git_manager.get_repo_git_config(repo_path)

    def set_repo_git_config(self, repo_path: str, name: str, email: str):
        return self.git_manager.set_repo_git_config(repo_path, name, email)

    def reset_repo_git_config(self, repo_path: str):
        return self.git_manager.reset_repo_git_config(repo_path)

    def add_custom_git_repo(self, repo_path: str):
        return self.git_manager.add_custom_git_repo(repo_path)

    def remove_custom_git_repo(self, repo_path: str):
        return self.git_manager.remove_custom_git_repo(repo_path)

    def get_git_accounts(self):
        return self.git_manager.get_git_accounts()

    def save_git_account(self, account_data: dict):
        return self.git_manager.save_git_account(account_data)

    def delete_git_account(self, account_id: str):
        return self.git_manager.delete_git_account(account_id)

    def set_default_git_account(self, account_id: str):
        return self.git_manager.set_default_git_account(account_id)

    def get_ssh_keys(self):
        return self.git_manager.get_ssh_keys()

    def get_git_account_projects(self, account_id: str = ""):
        return self.git_manager.get_git_account_projects(account_id)

    # ==========================================
    # GITLAB CLI MANAGER (glab)
    # ==========================================
    def get_gitlab_status(self, silent: bool = False, *args, **kwargs):
        return self.gitlab_manager.get_glab_status(silent=silent)

    def get_available_gitlab_versions(self):
        return self.gitlab_manager.get_available_gitlab_versions()

    def install_gitlab_cli(self, version: Optional[str] = None):
        return self.gitlab_manager.install_glab(version=version)

    def cancel_gitlab_install(self):
        return self.gitlab_manager.cancel_glab_install()

    def uninstall_gitlab_cli(self):
        return self.gitlab_manager.uninstall_glab()

    def toggle_gitlab_path(self, enable: bool):
        return self.gitlab_manager.toggle_user_path(enable)

    def authenticate_gitlab(
        self,
        host: str,
        token: str = "",
        auth_type: str = "pat",
        git_protocol: str = "https",
        git_name: str = "",
        git_email: str = "",
        ssh_key_path: str = "",
        sync_git_config: bool = False,
        username: str = "",
        requires_vpn: bool = False,
    ):
        return self.gitlab_manager.authenticate(
            host=host,
            token=token,
            auth_type=auth_type,
            git_protocol=git_protocol,
            git_name=git_name,
            git_email=git_email,
            ssh_key_path=ssh_key_path,
            sync_git_config=sync_git_config,
            username=username,
            requires_vpn=requires_vpn,
        )

    def get_gitlab_accounts(self):
        return self.gitlab_manager.get_gitlab_accounts()

    def set_default_gitlab_account(self, account_id: str, sync_git_config: bool = True):
        return self.gitlab_manager.set_default_gitlab_account(account_id, sync_git_config=sync_git_config)

    def remove_gitlab_account(self, account_id: str):
        return self.gitlab_manager.remove_gitlab_account(account_id)

    def logout_gitlab(self, host: Optional[str] = None):
        return self.gitlab_manager.logout(host=host)

    def get_gitlab_recent_issues(self, repo: Optional[str] = None, limit: int = 5):
        return self.gitlab_manager.get_recent_issues(repo=repo, limit=limit)

    def get_gitlab_account_projects(self, account_id: str = ""):
        return self.gitlab_manager.get_account_projects(account_id)

    def get_gitlab_issue_context(self, repo: str, issue_id: str):
        return self.gitlab_manager.get_issue_context(repo=repo, issue_id=issue_id)

    def execute_gitlab_action(self, action: str, repo: str, target: str, params: Optional[dict] = None):
        return self.gitlab_manager.execute_action(action=action, repo=repo, target=target, params=params or {})

    def detect_project_gitlab_remote(self, project_dir: str):
        return self.gitlab_manager.detect_project_gitlab_remote(project_dir=project_dir)
    # ==========================================
    # UPDATER MANAGER (VyloServe Auto-Update)
    # ==========================================
    def get_app_version(self):
        from main import APP_VERSION
        return APP_VERSION

    def check_for_updates(self):
        return self.updater.check_for_updates()

    def get_update_status(self):
        return self.updater.get_update_status()

    def start_download_update(self, asset_url, asset_name):
        return self.updater.start_download_update(asset_url, asset_name)

    def install_update(self):
        return self.updater.install_update()

    # --- TUNNELS MANAGER ---
    def get_available_zrok_versions(self):
        return self.tunnels.get_available_zrok_versions()

    def get_zrok_status(self): return self.tunnels.get_zrok_status()
    def install_zrok(self, version: str = "latest"): return self.tunnels.install_zrok(version)
    def uninstall_zrok(self): return self.tunnels.uninstall_zrok()
    def enable_zrok(self, token: str): return self.tunnels.enable_zrok(token)
    def disable_zrok(self): return self.tunnels.disable_zrok()
    def start_zrok_share(self, project_id: str): return self.tunnels.start_zrok_share(project_id)
    def stop_zrok_share(self, share_id: str): return self.tunnels.stop_zrok_share(share_id)



    def get_available_cloudflare_versions(self): return self.tunnels.get_available_cloudflare_versions()
    def get_cloudflare_status(self): return self.tunnels.get_cloudflare_status()
    def install_cloudflare(self, version: str = "latest"): return self.tunnels.install_cloudflare(version)
    def uninstall_cloudflare(self): return self.tunnels.uninstall_cloudflare()
    def start_cloudflare_share(self, project_id: str): return self.tunnels.start_cloudflare_share(project_id)
    def stop_cloudflare_share(self, share_id: str): return self.tunnels.stop_cloudflare_share(share_id)

    # ==========================================
    # MARKDOWN VIEWER
    # ==========================================
    def md_select_directory(self): return self.markdown.select_directory()
    def md_get_tree(self, root_path: str): return self.markdown.get_markdown_tree(root_path)
    def md_get_multi_tree(self, root_paths: list): return self.markdown.get_multi_markdown_tree(root_paths)
    def md_register_roots(self, roots: list): return self.markdown.register_workspace_roots(roots)
    def md_read_file(self, file_path: str): return self.markdown.read_markdown_file(file_path)
    def md_get_media(self, file_path: str): return self.markdown.get_local_media_base64(file_path)

    # ==========================================
    # AI ASSISTANT (SERVER COPILOT & DOC COPILOT)
    # ==========================================
    def ai_send_message(self, prompt: str, context: str = "", model_override: str = "", provider_override: str = ""):
        return self.ai.send_message(prompt, context, model_override, provider_override)

    def ai_doc_query(
        self,
        prompt: str,
        doc_content: str,
        query_type: str = "qa",
        model_override: str = "",
        provider_override: str = "",
        doc_path: str = "",
        folder_path: str = ""
    ):
        str_args = (prompt, doc_content, query_type, model_override, provider_override, doc_path, folder_path)
        if not all(isinstance(arg, str) for arg in str_args):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "ai_doc_query"}}
        return self.ai.doc_query(
            prompt,
            doc_content,
            query_type,
            model_override,
            provider_override,
            doc_path=doc_path,
            folder_path=folder_path
        )

    def ai_abort_doc_generation(self):
        return self.ai.abort_doc_generation()

    def ai_get_doc_provider_info(self):
        return self.ai.get_doc_ai_info()

    def ai_abort_generation(self):
        return self.ai.abort_generation()

    def ai_test_connection(self, provider: str, api_key: str, model: str, base_url: str = ""):
        return self.ai.test_connection(provider, api_key, model, base_url)

    def ai_get_chat_history(self):
        return self.ai.get_chat_history()

    def ai_save_chat_history(self, messages: list):
        return self.ai.save_chat_history(messages)

    def ai_clear_chat_history(self):
        return self.ai.clear_chat_history()

    def ai_get_server_context(self, active_screen: str = "", include_logs: bool = True):
        return self.ai.get_server_context(active_screen, include_logs)

    def ai_get_available_models(self, provider: str = "gemini", api_key: str = "", base_url: str = "", tier: str = ""):
        return self.ai.get_available_models(provider, api_key, base_url, tier)

    def ai_detect_account_tier(self, provider: str = "gemini", api_key: str = "", base_url: str = ""):
        return self.ai.detect_account_tier(provider, api_key, base_url)

    def ai_get_action_states(self):
        return self.ai.get_action_states()

    def ai_save_action_states(self, states: dict):
        return self.ai.save_action_states(states)

    def ai_get_usage_stats(self, provider: str = ""):
        return self.ai.get_usage_stats(provider)

    def ai_reset_usage_stats(self):
        return self.ai.reset_usage_stats()

    # ==========================================
    # PORT MANAGER METHODS
    # ==========================================
    def get_listening_ports(self) -> dict:
        return self.port_manager.get_listening_ports()

    def kill_process_by_pid(self, pid: int, force: bool = False) -> dict:
        if not isinstance(pid, int) or pid <= 0:
            return {"status": "error", "message": "backend.port_manager.invalid_pid", "args": {"pid": str(pid)}}
        return self.port_manager.kill_process(pid, force)

    # ==========================================
    # CRYPTO & IDENTIFIER TOOLS
    # ==========================================
    def generate_bcrypt_hash(self, plain_text: str, rounds: int = 10, prefix: str = "2y") -> dict:
        return self.crypto_tools.generate_bcrypt_hash(plain_text, rounds, prefix)

    def verify_bcrypt_hash(self, plain_text: str, hashed: str) -> dict:
        return self.crypto_tools.verify_bcrypt_hash(plain_text, hashed)

    def generate_crypto_ids(self, kind: str = "uuid4", count: int = 1) -> dict:
        return self.crypto_tools.generate_ids(kind, count)

    def generate_text_hashes(self, plain_text: str) -> dict:
        return self.crypto_tools.generate_text_hashes(plain_text)

    # ==========================================
    # PROJECT .ENV INSPECTOR & VAULT
    # ==========================================
    def get_project_env_details(self, project_identifier: str) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.get_project_env_details(project_identifier)

    def save_project_env(self, project_identifier: str, content: str, create_snapshot: bool = True) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.save_project_env(project_identifier, content, create_snapshot)

    def list_project_env_snapshots(self, project_identifier: str) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.list_project_env_snapshots(project_identifier)

    def restore_project_env_snapshot(self, project_identifier: str, snapshot_id: str) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.restore_project_env_snapshot(project_identifier, snapshot_id)

    def sync_project_env_example_keys(self, project_identifier: str, keys_to_sync: list = None) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.sync_project_env_example_keys(project_identifier, keys_to_sync)

    # ==========================================
    # PROJECT APPLICATION LOG TAILER
    # ==========================================
    def list_project_log_files(self, project_identifier: str) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.list_project_log_files(project_identifier)

    def get_project_app_logs(self, project_identifier: str, relative_log_path: str, offset: int = None, lines: int = 100) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.get_project_app_logs(project_identifier, relative_log_path, offset, lines)

    def clear_project_app_log(self, project_identifier: str, relative_log_path: str) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.clear_project_app_log(project_identifier, relative_log_path)

    # ==========================================
    # SSL & HOSTS INSPECTOR
    # ==========================================
    def get_ssl_hosts_overview(self) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.get_ssl_hosts_overview()

    def reinstall_root_ca(self) -> dict:
        if not hasattr(self, 'ssl') or not self.ssl:
            return {"status": "error", "message": "backend.ssl.manager_unavailable"}
        return self.ssl.install_ca_cert()

    def sync_all_hosts(self) -> dict:
        if not self.project:
            return {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
        return self.project.sync_all_hosts()

    # ==========================================
    # MAIL SANDBOX (LOCAL SMTP SERVER)
    # ==========================================
    def get_mail_sandbox_status(self) -> dict:
        return self.mail_sandbox.get_status()

    def start_mail_sandbox(self, port: int = 1025) -> dict:
        return self.mail_sandbox.start_server(port)

    def stop_mail_sandbox(self) -> dict:
        return self.mail_sandbox.stop_server()

    def get_mail_sandbox_messages(self) -> dict:
        return self.mail_sandbox.get_messages()

    def get_mail_sandbox_message_detail(self, msg_id: str) -> dict:
        return self.mail_sandbox.get_message_detail(msg_id)

    def delete_mail_sandbox_message(self, msg_id: str) -> dict:
        return self.mail_sandbox.delete_message(msg_id)

    def clear_mail_sandbox_messages(self) -> dict:
        return self.mail_sandbox.clear_messages()

    def send_test_mail(self) -> dict:
        return self.mail_sandbox.send_test_email()

    # ==========================================
    # WEBHOOK INSPECTOR & HTTP API CLIENT
    # ==========================================
    def get_webhook_inspector_status(self) -> dict:
        return self.webhook_inspector.get_status()

    def start_webhook_listener(self, port: int = 8787) -> dict:
        return self.webhook_inspector.start_listener(port)

    def stop_webhook_listener(self) -> dict:
        return self.webhook_inspector.stop_listener()

    def start_webhook_public_tunnel(self) -> dict:
        return self.webhook_inspector.start_public_tunnel()

    def stop_webhook_public_tunnel(self) -> dict:
        return self.webhook_inspector.stop_public_tunnel()

    def get_webhook_history(self) -> dict:
        return self.webhook_inspector.get_history()

    def get_webhook_detail(self, webhook_id: str) -> dict:
        return self.webhook_inspector.get_webhook_detail(webhook_id)

    def clear_webhook_history(self) -> dict:
        return self.webhook_inspector.clear_history()

    def set_webhook_response_config(self, status_code: int = 200, content_type: str = "application/json", body: str = '{"status": "ok"}') -> dict:
        return self.webhook_inspector.set_response_config(status_code, content_type, body)

    def get_webhook_response_config(self) -> dict:
        return self.webhook_inspector.get_response_config()

    def send_sample_webhook(self) -> dict:
        return self.webhook_inspector.send_sample_webhook()

    def send_http_request(self, method: str, url: str, headers: dict = None, body: str = "", timeout: float = 15.0) -> dict:
        return self.webhook_inspector.send_http_request(method, url, headers, body, int(timeout))



