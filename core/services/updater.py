import ctypes
import shutil
import urllib.error
import urllib.request
import json
import os
import sys
import subprocess
import re
import threading
from typing import Optional
from core.services.base_service import BaseService
from core.utils.file_utils import (
    is_path_within,
    validate_https_url,
    validate_safe_identifier,
)
from core.utils.system_utils import get_project_root, get_backup_dir, is_test_mode
from core.utils.network_utils import is_network_error
from core.utils.cancellation import InstallationManager, OperationCancelledError

MSG_DOWNLOADING = "backend.updater.downloading"
MSG_READY_TO_INSTALL = "backend.updater.ready_to_install"
MSG_DOWNLOAD_FAILED = "backend.updater.download_failed"
MSG_DOWNLOAD_CANCELLED = "backend.updater.download_cancelled"
VERSION_PREFIX_RE = re.compile(r'^v\.?')
ALLOWED_UPDATE_HOSTS = frozenset({
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})
ALLOWED_INSTALLER_EXTENSIONS = (".exe", ".msi", ".AppImage", ".deb", ".tar.gz")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Blocks HTTP 3xx redirects to non-HTTPS or untrusted hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not validate_https_url(newurl, ALLOWED_UPDATE_HOSTS):
            raise urllib.error.HTTPError(
                newurl,
                code,
                "Blocked redirect to untrusted URL",
                headers,
                fp,
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class UpdaterManager(BaseService):
    def __init__(self, api):
        super().__init__(api)
        self.base_dir = get_project_root()
        self.repo_url = "https://api.github.com/repos/authntcG/vyloserve/releases"
        self.downloaded_file: Optional[str] = None
        
        self.state = {
            "result": None,
            "is_downloading": False,
            "is_ready": False,
            "asset_name": None,
            "progress_percent": 0,
            "progress_text": MSG_DOWNLOADING,
            "progress_args": None
        }
        self._cleanup_temp()

    def _cleanup_temp(self):
        """Hapus file sisa installer saat startup sesuai rule 'wajib unduh ulang bila keluar aplikasi'"""
        temp_dir = os.path.join(self.base_dir, 'temp')
        if os.path.exists(temp_dir):
            for f in os.listdir(temp_dir):
                if f.endswith(('.exe', '.bat', '.tmp', '.AppImage', '.deb', '.tar.gz', '.sh', '.vbs')):
                    try:
                        os.remove(os.path.join(temp_dir, f))
                    except Exception:
                        # Sengaja diam, bukan sekadar lupa logging: _cleanup_temp() dipanggil
                        # dari __init__ sebelum window pywebview terpasang, jadi emit_log() di
                        # titik ini selalu no-op (lihat guard `if self._window` di Api.emit_log)
                        # -- menambah pemanggilan emit_log di sini tidak akan pernah benar-benar
                        # terlihat oleh user.
                        pass

    def _parse_version(self, version_str: str) -> tuple:
        clean = VERSION_PREFIX_RE.sub('', version_str.lower())
        parts = clean.split('-')
        main_part = parts[0]
        prerelease = parts[1] if len(parts) > 1 else 'z'
        
        nums = main_part.split('.')
        major = int(nums[0]) if len(nums) > 0 and nums[0].isdigit() else 0
        minor = int(nums[1]) if len(nums) > 1 and nums[1].isdigit() else 0
        patch = int(nums[2]) if len(nums) > 2 and nums[2].isdigit() else 0
        
        return (major, minor, patch, prerelease)

    def get_update_status(self):
        return self.state

    def _fetch_releases(self):
        req = urllib.request.Request(self.repo_url, headers={'User-Agent': 'VyloServe-Updater'})
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return json.loads(response.read().decode('utf-8'))
        except Exception as e:
            return e

    def _find_latest_update(self, releases, current_version_tuple, receive_prerelease):
        latest_release = None
        for release in releases:
            if release.get("draft"): continue
            
            release_ver_tuple = self._parse_version(release.get("tag_name", ""))
            
            # Deteksi prerelease dari boolean GitHub ATAU dari tuple nama tag-nya (tidak berakhiran 'z')
            is_prerelease = release.get("prerelease") or release_ver_tuple[3] != 'z'
            
            if not receive_prerelease and is_prerelease:
                continue
            
            if release_ver_tuple > current_version_tuple:
                if not latest_release or release_ver_tuple > self._parse_version(latest_release.get("tag_name", "")):
                    latest_release = release
        return latest_release

    @staticmethod
    def _find_windows_asset(assets: list) -> Optional[dict]:
        for asset in assets:
            name = asset.get("name", "")
            if "Setup" in name and name.endswith(".exe"):
                return asset
        for asset in assets:
            if asset.get("name", "").endswith(".exe"):
                return asset
        return None

    @classmethod
    def _find_linux_asset(cls, assets: list) -> Optional[dict]:
        for ext in (".AppImage", ".deb", ".tar.gz", ".rpm"):
            for asset in assets:
                if asset.get("name", "").endswith(ext):
                    return asset
        return cls._find_windows_asset(assets)

    def _find_installer_asset(self, latest_release):
        assets = latest_release.get("assets", [])
        if sys.platform == 'win32':
            return self._find_windows_asset(assets)
        return self._find_linux_asset(assets)

    def check_for_updates(self):
        if is_test_mode():
            res = {
                "status": "success",
                "is_update_available": False,
                "message": "backend.updater.already_latest",
                "test_mode": True,
            }
            self.state["result"] = res
            return res

        from main import APP_VERSION
        current_version_tuple = self._parse_version(APP_VERSION)
        
        settings_res = self.api.settings.get_settings()
        receive_prerelease = settings_res.get('data', {}).get('receive_prerelease_updates', False)

        releases = self._fetch_releases()
        if isinstance(releases, Exception):
            res = {"status": "error", "message": "backend.updater.network_error", "args": {"e": str(releases)}}
            if is_network_error(releases):
                res["is_offline"] = True
            self.state["result"] = res
            return res

        if not releases:
            res = {"status": "error", "message": "backend.updater.no_releases"}
            self.state["result"] = res
            return res

        latest_release = self._find_latest_update(releases, current_version_tuple, receive_prerelease)
        
        if not latest_release:
            res = {"status": "success", "is_update_available": False, "message": "backend.updater.already_latest"}
            self.state["result"] = res
            return res

        installer_asset = self._find_installer_asset(latest_release)

        if not installer_asset:
            res = {"status": "error", "message": "backend.updater.no_installer"}
            self.state["result"] = res
            return res

        res = {
            "status": "success",
            "is_update_available": True,
            "version": latest_release.get("tag_name"),
            "changelog": latest_release.get("body", ""),
            "asset_url": installer_asset.get("browser_download_url"),
            "asset_name": installer_asset.get("name")
        }
        self.state["result"] = res
        return res

    @staticmethod
    def _is_valid_asset_name(asset_name: str) -> bool:
        if not isinstance(asset_name, str) or not asset_name or asset_name.startswith("."):
            return False
        if asset_name != os.path.basename(asset_name):
            return False
        if not validate_safe_identifier(asset_name):
            return False
        return asset_name.endswith(ALLOWED_INSTALLER_EXTENSIONS)

    def _resolve_contained_installer_path(self, asset_name: str) -> Optional[str]:
        if not self._is_valid_asset_name(asset_name):
            return None
        temp_dir = os.path.join(self.base_dir, 'temp')
        dest_path = os.path.join(temp_dir, asset_name)
        if not is_path_within(dest_path, temp_dir):
            return None
        return dest_path

    def start_download_update(self, asset_url: str, asset_name: str):
        if self.state["is_downloading"]:
            return {"status": "error", "message": "backend.updater.already_downloading"}

        if not validate_https_url(asset_url, ALLOWED_UPDATE_HOSTS):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "asset_url"}}

        if not self._is_valid_asset_name(asset_name):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "asset_name"}}

        temp_dir = os.path.join(self.base_dir, 'temp')
        dest_path = os.path.join(temp_dir, asset_name)
        if not is_path_within(dest_path, temp_dir):
            return {"status": "error", "message": "backend.error.path_traversal"}

        self.downloaded_file = None
        self.state["is_downloading"] = True
        self.state["is_ready"] = False
        self.state["asset_name"] = asset_name
        self.state["progress_percent"] = 1
        self.state["progress_text"] = MSG_DOWNLOADING
        self.state["progress_args"] = {"file": asset_name}
        
        self.api.emit_progress(1, MSG_DOWNLOADING, {"file": asset_name})
        
        # Jalankan di background daemon thread
        threading.Thread(target=self._download_thread, args=(asset_url, asset_name), daemon=True).start()
        
        return {"status": "success", "message": "backend.updater.downloading", "args": {"file": asset_name}}

    def _download_stream_to_file(self, response, dest_path: str, asset_name: str, token):
        total_size = int(response.getheader('Content-Length', 0))
        downloaded = 0
        chunk_size = 1024 * 1024  # 1MB chunk

        with open(dest_path, 'wb') as f:
            while True:
                if token.is_cancelled():
                    raise OperationCancelledError("Update download cancelled")
                chunk = response.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                downloaded += len(chunk)
                if total_size > 0:
                    percent = max(1, min(99, int((downloaded / total_size) * 100)))
                    self.state["progress_percent"] = percent
                    self.api.emit_progress(percent, MSG_DOWNLOADING, {"file": asset_name})

    def _cleanup_cancelled_dest(self, dest_path: str):
        if os.path.exists(dest_path):
            try:
                os.remove(dest_path)
            except OSError:
                pass

    def _download_thread(self, asset_url: str, asset_name: str):
        temp_dir = os.path.join(self.base_dir, 'temp')
        dest_path = self._resolve_contained_installer_path(asset_name)
        invalid_detail = None
        if not validate_https_url(asset_url, ALLOWED_UPDATE_HOSTS):
            invalid_detail = "asset_url"
        elif not dest_path:
            invalid_detail = "asset_name"
        if invalid_detail:
            self.downloaded_file = None
            self.state["is_downloading"] = False
            self.state["progress_text"] = MSG_DOWNLOAD_FAILED
            self.state["progress_percent"] = 0
            self.api.emit_log("backend.error.invalid_input", "error", {"detail": invalid_detail})
            self.api.emit_progress(100, MSG_DOWNLOAD_FAILED, {})
            return

        os.makedirs(temp_dir, exist_ok=True)
        token = InstallationManager.get_token("updater")
        
        try:
            if token.is_cancelled():
                raise OperationCancelledError("Update download cancelled")
            req = urllib.request.Request(asset_url, headers={'User-Agent': 'VyloServe-Updater'})
            opener = urllib.request.build_opener(_SafeRedirectHandler())
            with opener.open(req, timeout=30) as response:
                self._download_stream_to_file(response, dest_path, asset_name, token)
                            
            self.downloaded_file = dest_path
            self.state["is_ready"] = True
            self.state["is_downloading"] = False
            self.state["progress_text"] = MSG_READY_TO_INSTALL
            self.state["progress_percent"] = 100

            # Emit final progress untuk menghilangkan widget loading di UI
            self.api.emit_progress(100, MSG_READY_TO_INSTALL, {})

            # Beri tahu UI bahwa update sudah siap di-install (pop modal)
            result_info = self.state.get("result")
            version = result_info.get("version", "") if isinstance(result_info, dict) else ""
            self.api.emit_update_ready(version)

        except OperationCancelledError:
            self.downloaded_file = None
            self.state["is_downloading"] = False
            self.state["progress_text"] = MSG_DOWNLOAD_CANCELLED
            self.state["progress_percent"] = 0
            self._cleanup_cancelled_dest(dest_path)
            self.api.emit_log(MSG_DOWNLOAD_CANCELLED, "warn")
            self.api.emit_progress(0, MSG_DOWNLOAD_CANCELLED, {})

        except Exception as e:
            self.downloaded_file = None
            self.state["is_downloading"] = False
            self.state["progress_text"] = MSG_DOWNLOAD_FAILED
            self.state["progress_percent"] = 0
            self.api.emit_log("backend.updater.download_error", "error", {"e": str(e)})
            # percent=100 dipakai di sini bukan sebagai "selesai sukses", melainkan sinyal
            # bagi frontend untuk auto-hide widget progress (kontrak percent>=100 di AGENTS.md);
            # status gagal sesungguhnya dibawa oleh progress_text/key, bukan oleh percent.
            self.api.emit_progress(100, MSG_DOWNLOAD_FAILED, {})
        finally:
            InstallationManager.reset("updater")

    @staticmethod
    def _prune_old_backups(backup_dir: str, max_keep: int = 5):
        try:
            files = [
                os.path.join(backup_dir, f)
                for f in os.listdir(backup_dir)
                if f.startswith("pre_update_backup_") and f.endswith(".zip")
            ]
            files.sort(key=os.path.getmtime, reverse=True)
            for old_file in files[max_keep:]:
                try:
                    os.remove(old_file)
                except OSError:
                    pass
        except Exception:
            pass

    def _create_pre_update_backup(self) -> Optional[str]:
        """
        Membuat snapshot arsip ZIP dari seluruh direktori data/ ke direktori persisten backup
        sebelum update diinstal.
        """
        import zipfile
        import datetime
        import shutil

        try:
            data_dir = os.path.join(self.base_dir, 'data')
            if not os.path.exists(data_dir):
                return None

            backup_root = get_backup_dir()
            os.makedirs(backup_root, exist_ok=True)
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = f"pre_update_backup_{timestamp}.zip"
            backup_filepath = os.path.join(backup_root, backup_filename)

            written_count = 0
            with zipfile.ZipFile(backup_filepath, 'w', compression=zipfile.ZIP_DEFLATED) as zipf:
                for root, dirs, files in os.walk(data_dir):
                    for file in files:
                        full_path = os.path.join(root, file)
                        rel_path = os.path.relpath(full_path, data_dir)
                        try:
                            zipf.write(full_path, arcname=rel_path)
                            written_count += 1
                        except (OSError, PermissionError):
                            pass

            # Batalkan jika tidak ada file yang berhasil dizip (mencegah zip kosong <= 22 bytes meracuni backup)
            if written_count == 0 or not os.path.exists(backup_filepath) or os.path.getsize(backup_filepath) <= 22:
                if os.path.exists(backup_filepath):
                    try:
                        os.remove(backup_filepath)
                    except OSError:
                        pass
                return None

            latest_path = os.path.join(backup_root, "latest_pre_update.zip")
            try:
                shutil.copy2(backup_filepath, latest_path)
            except Exception:
                pass
            self._prune_old_backups(backup_root, max_keep=5)

            self.api.emit_log("backend.updater.backup_created", "info", {"file": backup_filename})
            return backup_filepath
        except Exception as e:
            self.api.emit_log("backend.updater.backup_error", "warn", {"e": str(e)})
            return None

    @staticmethod
    def _launch_windows_installer(installer_path: str) -> None:
        from ctypes import wintypes

        class SHELLEXECUTEINFOW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("fMask", wintypes.ULONG),
                ("hwnd", wintypes.HWND),
                ("lpVerb", wintypes.LPCWSTR),
                ("lpFile", wintypes.LPCWSTR),
                ("lpParameters", wintypes.LPCWSTR),
                ("lpDirectory", wintypes.LPCWSTR),
                ("nShow", ctypes.c_int),
                ("hInstApp", wintypes.HINSTANCE),
                ("lpIDList", wintypes.LPVOID),
                ("lpClass", wintypes.LPCWSTR),
                ("hkeyClass", wintypes.HKEY),
                ("dwHotKey", wintypes.DWORD),
                ("hIconOrMonitor", wintypes.HANDLE),
                ("hProcess", wintypes.HANDLE),
            ]

        sei = SHELLEXECUTEINFOW()
        sei.cbSize = ctypes.sizeof(SHELLEXECUTEINFOW)
        sei.fMask = 0
        sei.hwnd = None
        sei.lpVerb = "runas"
        sei.lpFile = installer_path
        sei.lpParameters = "/SILENT /SUPPRESSMSGBOXES"
        sei.lpDirectory = None
        sei.nShow = 1  # SW_SHOWNORMAL

        if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(sei)):
            raise OSError("ShellExecuteExW failed to launch elevated installer")

    @staticmethod
    def _launch_posix_installer(installer_path: str) -> None:
        try:
            os.chmod(installer_path, os.stat(installer_path).st_mode | 0o700)
        except OSError:
            pass

        if getattr(sys, "frozen", False):
            python_exe = shutil.which("python3") or shutil.which("python")
        else:
            python_exe = sys.executable

        if python_exe:
            cmd = [
                python_exe,
                "-c",
                "import time,os,sys; time.sleep(2); os.execv(sys.argv[1], [sys.argv[1]])",
                installer_path,
            ]
        else:
            cmd = [installer_path]

        subprocess.Popen(
            cmd,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def install_update(self):
        if not self.state["is_ready"] or not self.state["asset_name"]:
            return {"status": "error", "message": "backend.updater.not_ready"}

        asset_name = self.state["asset_name"]
        if not self._is_valid_asset_name(asset_name):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "asset_name"}}

        temp_dir = os.path.join(self.base_dir, 'temp')
        installer_path = self.downloaded_file if self.downloaded_file else os.path.join(temp_dir, asset_name)

        if not is_path_within(installer_path, temp_dir) or not self._is_valid_asset_name(os.path.basename(installer_path)):
            return {"status": "error", "message": "backend.error.path_traversal"}

        if not os.path.exists(installer_path):
            return {"status": "error", "message": "backend.updater.not_ready"}

        # Amankan data konfigurasi & user sebelum installer dieksekusi
        self._create_pre_update_backup()

        try:
            if sys.platform == 'win32':
                self._launch_windows_installer(installer_path)
            else:
                self._launch_posix_installer(installer_path)

            # Matikan VyloServe setelah jeda kecil agar response ke frontend terkirim
            threading.Timer(0.5, self.api.close_app).start()

            return {"status": "success", "message": "backend.updater.restarting"}
        except Exception as e:
            return {"status": "error", "message": "backend.error.unexpected", "args": {"e": str(e)}}
