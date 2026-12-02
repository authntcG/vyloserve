import os
import time
from typing import Dict, Any, Optional

# ---> IMPORT UTILITIES DARI TAHAP 1 <---
from core.utils.system_utils import get_project_root
from core.utils.file_utils import read_json, write_json

VITAL_PORTS = frozenset({80, 443, 3306, 5432, 6379})
SSL_CACHE_TTL_SECONDS = 60.0


class DashboardManager:
    """
    Manager untuk menangani konfigurasi preferensi UI Dashboard.
    Berfungsi sebagai 'Source of Truth' untuk status seleksi (Apache, PHP, Database).
    """
    def __init__(self, api_ref):
        self.api = api_ref
        
        # 1. DRY: Menggunakan fungsi utilitas terpusat, bukan hardcode os.path berulang
        self.root_dir = get_project_root()
        self.data_dir = os.path.join(self.root_dir, 'data')
        self.config_path = os.path.join(self.data_dir, 'dashboard.json')
        self._ssl_cache_ts: float = 0.0
        self._ssl_ca_installed: Optional[bool] = None

    def get_config(self) -> Dict[str, Any]:
        """
        Membaca preferensi toggle Dashboard dari JSON.
        Menerapkan Auto-Merge dengan nilai Default untuk mencegah KeyError.
        """
        try:
            default_config = {
                "apache": True, 
                "php": True, 
                "database": False, 
                "selected_php": [], 
                "selected_database": []
            }
            
            # 2. DRY: Menggunakan utilitas JSON universal
            data = read_json(self.config_path, default_type=dict)
            
            if not data:
                return {"status": "success", "data": default_config}
                
            # Cerdas: Gabungkan data lama dengan default (agar key baru dari update tidak hilang)
            merged_data = {**default_config, **data}
            return {"status": "success", "data": merged_data}
            
        except Exception as e:
            if hasattr(self, 'api'):
                self.api.emit_log("backend.dashboard.read_failed", "error", {"e": str(e)})
            return {"status": "error", "message": "backend.dashboard.read_failed", "args": {"e": str(e)}}

    def save_config(self, data: dict) -> Dict[str, str]:
        """
        Menyimpan preferensi toggle Dashboard ke JSON.
        """
        try:
            # 3. DRY: write_json sudah otomatis menangani os.makedirs di dalamnya
            success = write_json(self.config_path, data)
            if success:
                return {"status": "success"}
            else:
                raise RuntimeError("Proses penulisan diblokir oleh OS.")
                
        except Exception as e:
            if hasattr(self, 'api'):
                self.api.emit_log("backend.dashboard.save_failed", "error", {"e": str(e)})
            return {"status": "error", "message": "backend.dashboard.save_failed", "args": {"e": str(e)}}

    @staticmethod
    def _extract_non_bool_int(payload: Any, key: str) -> int:
        if isinstance(payload, dict):
            val = payload.get(key)
            if isinstance(val, int) and not isinstance(val, bool):
                return val
        return 0

    @staticmethod
    def _read_active_shares_count(getter) -> int:
        try:
            status = getter()
            if isinstance(status, dict) and isinstance(status.get("active_shares"), list):
                return len(status["active_shares"])
        except Exception:
            return 0
        return 0

    def _collect_port_summary(self) -> Dict[str, Any]:
        """Mengumpulkan jumlah port listening dan konflik pada port vital non-VyloServe."""
        fallback = {"total_listening": 0, "conflicts": []}
        try:
            res = self.api.port_manager.get_listening_ports()
            if not isinstance(res, dict) or res.get("status") != "success":
                return fallback
            ports = res.get("data")
            if not isinstance(ports, list):
                return fallback
            conflicts = []
            seen = set()
            for item in ports:
                if not isinstance(item, dict):
                    continue
                port = item.get("port")
                if not isinstance(port, int) or isinstance(port, bool) or port not in VITAL_PORTS:
                    continue
                if item.get("is_vylo_managed"):
                    continue
                raw_name = item.get("process_name")
                process_name = str(raw_name) if raw_name is not None else ""
                key = (port, process_name)
                if key in seen:
                    continue
                seen.add(key)
                conflicts.append({"port": port, "process_name": process_name})
            return {"total_listening": len(ports), "conflicts": conflicts}
        except Exception:
            return fallback

    def _collect_ssl_summary(self) -> Dict[str, bool]:
        """Memeriksa status instalasi Root CA lokal dengan cache TTL 60 detik."""
        now = time.monotonic()
        if self._ssl_ca_installed is not None and (now - self._ssl_cache_ts) < SSL_CACHE_TTL_SECONDS:
            return {"ca_installed": self._ssl_ca_installed}
        try:
            installed = bool(self.api.ssl.is_ca_installed())
            self._ssl_ca_installed = installed
            self._ssl_cache_ts = now
            return {"ca_installed": installed}
        except Exception:
            return {"ca_installed": False}

    def _collect_projects_count(self) -> int:
        """Menghitung jumlah proyek terdaftar dengan degradasi aman."""
        try:
            res = self.api.project.get_projects()
            if isinstance(res, dict) and res.get("status") == "success" and isinstance(res.get("data"), list):
                return len(res["data"])
        except Exception:
            return 0
        return 0

    def _collect_tunnels_count(self) -> int:
        """Menghitung total tunnel aktif tanpa memicu subprocess bila helper tersedia."""
        try:
            tunnels = self.api.tunnels
            getter = getattr(tunnels, "get_active_tunnel_count", None)
            if callable(getter):
                count = getter()
                if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                    return count
            return (
                self._read_active_shares_count(tunnels.get_zrok_status)
                + self._read_active_shares_count(tunnels.get_cloudflare_status)
            )
        except Exception:
            return 0

    def _collect_mail_unread(self) -> int:
        """Mengambil jumlah email belum dibaca dari Mail Sandbox secara terisolasi."""
        try:
            return self._extract_non_bool_int(self.api.mail_sandbox.get_status(), "unread_count")
        except Exception:
            return 0

    def _collect_webhook_count(self) -> int:
        """Mengambil jumlah event tertangkap dari Webhook Inspector secara terisolasi."""
        try:
            return self._extract_non_bool_int(self.api.webhook_inspector.get_status(), "total_captured")
        except Exception:
            return 0

    def get_summary(self) -> Dict[str, Any]:
        """Mengagregasi ringkasan status lintas subsistem dengan degradasi aman per modul."""
        return {
            "status": "success",
            "data": {
                "ports": self._collect_port_summary(),
                "ssl": self._collect_ssl_summary(),
                "projects_count": self._collect_projects_count(),
                "tunnels": {"active_count": self._collect_tunnels_count()},
                "mail": {"unread_count": self._collect_mail_unread()},
                "webhooks": {"event_count": self._collect_webhook_count()},
            },
        }