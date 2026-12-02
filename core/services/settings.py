import os
from typing import Dict, Any

from core.utils.system_utils import get_project_root, get_data_dir
from core.utils.file_utils import read_json, write_json

MSG_UNEXPECTED_ERROR = "backend.error.unexpected"

class SettingsManager:
    """
    Manager untuk menangani konfigurasi preferensi global aplikasi (seperti bahasa, tema, dsb).
    Berfungsi sebagai 'Source of Truth' untuk pengaturan UI di luar Dashboard.
    """
    def __init__(self, api_ref):
        self.api = api_ref
        
        self.root_dir = get_project_root()
        self.data_dir = get_data_dir(self.root_dir)
        self.config_path = os.path.join(self.data_dir, 'settings.json')

    @staticmethod
    def _normalize_sidebar_density(value: Any) -> str:
        return "compact" if value == "compact" else "normal"

    def get_settings(self) -> Dict[str, Any]:
        """
        Membaca pengaturan global aplikasi dari JSON.
        Menerapkan Auto-Merge dengan nilai Default untuk fleksibilitas di masa depan.
        """
        try:
            # Default settings. Mudah diextend di kemudian hari.
            default_config = {
                "language": "en", # 'en' atau 'id'
                "theme": "vyloserve-dark",
                "receive_prerelease_updates": False, # opsi untuk auto-updater
                "enable_desktop_notifications": True, # notifikasi native Windows saat window backgrounded
                "window_maximized": False, # mengingat state jendela terakhir (Maximized vs Normal)
                "default_apache_install_location": "", # lokasi folder terakhir dipakai di modal New Project
                # None = belum pernah dikustomisasi user -> tampilkan semua level/source.
                # SENGAJA bukan array kosong ([]) -- array kosong dipakai sebagai nilai TERSIMPAN
                # yang SAH kalau user secara eksplisit meng-uncheck semua checkbox (artinya "jangan
                # tampilkan apa pun"). Kalau None dan [] dianggap sama, "uncheck semua lalu Save"
                # tidak bisa dibedakan dari "belum pernah diatur", sehingga preferensi user seolah
                # tidak pernah tersimpan (lihat docs/known_bugs.md).
                "system_log_levels": None,
                "system_log_sources": None,
                "enable_ai_assistant": True,
                "enable_floating_ai": True,
                "ai_provider": "gemini",
                "ai_model": "gemini-3.5-flash-lite",
                "ai_doc_model": "",
                "ai_api_key": "",
                "ai_base_url": "http://localhost:11434/v1",
                "ai_auto_context": True,
                "ai_temperature": 0.5,
                "sidebar_density": "normal"
            }
            
            data = read_json(self.config_path, default_type=dict)
            
            if not data:
                return {"status": "success", "data": default_config}
                
            merged_data = {**default_config, **data}
            merged_data["sidebar_density"] = self._normalize_sidebar_density(merged_data.get("sidebar_density"))
            # Auto-migrate model Gemini yang sudah didegradasi/404 oleh Google
            deprecated_gemini = ("gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro", "gemini-2.5-flash")
            if merged_data.get("ai_provider") == "gemini":
                if merged_data.get("ai_model") in deprecated_gemini:
                    merged_data["ai_model"] = "gemini-3.5-flash-lite"
                if merged_data.get("ai_doc_model") in deprecated_gemini:
                    merged_data["ai_doc_model"] = "gemini-3.5-flash-lite"
            return {"status": "success", "data": merged_data}
            
        except Exception as e:
            if hasattr(self, 'api'):
                self.api.emit_log(MSG_UNEXPECTED_ERROR, "error", {"e": str(e)})
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def save_settings(self, data: dict) -> Dict[str, str]:
        """
        Menyimpan pengaturan global aplikasi ke JSON.
        Melakukan merge dengan data yang sudah ada agar setting lain tidak terhapus.
        """
        try:
            # Ambil data lama agar tidak menimpa setting yang tidak diupdate
            current_settings = self.get_settings().get("data", {})
            merged_settings = {**current_settings, **data}
            merged_settings["sidebar_density"] = self._normalize_sidebar_density(merged_settings.get("sidebar_density"))

            # Reset override model MD Viewer jika provider global berganti agar tidak kirim model ID lintas-provider
            prev_provider = str(current_settings.get("ai_provider", "gemini")).lower()
            next_provider = str(merged_settings.get("ai_provider", prev_provider)).lower()
            if "ai_provider" in data and next_provider != prev_provider and "ai_doc_model" not in data:
                merged_settings["ai_doc_model"] = ""

            success = write_json(self.config_path, merged_settings)
            if success:
                return {"status": "success"}
            else:
                raise RuntimeError("Proses penulisan pengaturan diblokir oleh OS.")
                
        except Exception as e:
            if hasattr(self, 'api'):
                self.api.emit_log(MSG_UNEXPECTED_ERROR, "error", {"e": str(e)})
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
