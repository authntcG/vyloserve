import re
import os
import sys
import json
import shutil
import urllib.request
import threading
import queue
import subprocess
import time
from dataclasses import dataclass
from typing import Optional, Dict, Any, Callable, Tuple

from core.services.base_service import BaseService
from core.utils.system_utils import (
    get_project_root,
    run_silent_command,
    get_silent_flags,
)
from core.utils.file_utils import extract_archive
from core.utils.network_utils import is_network_error
from core.utils.cancellation import InstallationManager, OperationCancelledError

MSG_UNEXPECTED_ERROR = "backend.error.unexpected"
ANSI_ESCAPE_REGEX = r'\x1b\[[0-9;]*m'
ANSI_ESCAPE_RE = re.compile(ANSI_ESCAPE_REGEX)

def _strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub('', text).strip() if text else ""

GITHUB_API_HEADERS = {'User-Agent': 'Mozilla/5.0'}
MSG_ZROK_EXTRACTING = "backend.zrok.extracting"
MSG_ZROK_INSTALL_SUCCESS = "backend.zrok.install_success"
MSG_ZROK_NOT_INSTALLED = "backend.zrok.not_installed"
# Berapa lama menunggu zrok.exe mencetak URL publik sebelum dianggap gagal. 15 detik
# (nilai lama) terbukti terlalu singkat di kondisi nyata -- handshake OpenZiti/koneksi
# jaringan lambat bisa butuh lebih dari itu. Lihat docs/known_bugs.md untuk root cause lengkap.
ZROK_SHARE_DETECT_TIMEOUT_SECONDS = 30
# SonarQube python:S1192 -- literal "localhost:" dipakai berulang untuk mendeteksi
# target custom (localhost:port) vs. project VyloServe terdaftar.
ZROK_LOCALHOST_PREFIX = "localhost:"
ZROK_EXE_NAME = "zrok.exe" if sys.platform == "win32" else "zrok"
CLOUDFLARED_EXE_NAME = "cloudflared.exe" if sys.platform == "win32" else "cloudflared"
MSG_ZROK_PROCESS_LOG = "backend.zrok.process_log"
MSG_PROJECT_NOT_FOUND = "backend.project.project_not_found"
MSG_CF_PROCESS_LOG = "backend.cloudflare.process_log"
MSG_CF_INSTALL_SUCCESS = "backend.cloudflare.install_success"
MSG_INSTALL_CANCELLED = "backend.tunnels.install_cancelled"


@dataclass(frozen=True)
class _TunnelInstallSpec:
    engine: str
    resolve_fn: Callable[[str], "tuple[Optional[str], str]"]
    download_fn: Callable[[str, str, Any, str], "tuple[str, Optional[dict]]"]
    finalize_fn: Callable[[str, str, Any], Optional[dict]]
    fetching_key: str
    not_found_key: str
    downloading_key: str
    success_key: str
    cancel_msg: str


@dataclass(frozen=True)
class _TunnelShareSpec:
    exe_path: str
    build_cmd_fn: Callable[[str], subprocess.Popen]
    share_prefix: str
    shares_map: Dict[str, Dict[str, Any]]
    wait_url_fn: Callable[["queue.Queue[Optional[str]]", float], "tuple[Optional[str], bool]"]
    start_consumer_fn: Callable[["queue.Queue[Optional[str]]", bool], None]
    not_installed_key: str
    start_log_key: str
    timeout_key: str
    url_not_found_key: str
    active_key: str


class TunnelsManager(BaseService):
    def __init__(self, api_ref):
        super().__init__(api_ref)
        self.base_dir = get_project_root()
        
        self.active_shares: Dict[str, Dict[str, Any]] = {}
        self.active_cloudflare_shares: Dict[str, Dict[str, Any]] = {}

    def _get_tunnel_parent_dir(self, tunnel: str) -> str:
        return os.path.join(self.base_dir, 'bin', 'tunnels', tunnel)

    def _get_tunnel_dir(self, tunnel: str) -> str:
        parent = self._get_tunnel_parent_dir(tunnel)
        if os.path.exists(parent):
            for item in os.listdir(parent):
                item_path = os.path.join(parent, item)
                if os.path.isdir(item_path): return item_path
        old_dir = os.path.join(self.base_dir, 'bin', tunnel)
        return old_dir if os.path.exists(old_dir) else os.path.join(parent, 'unknown')

    def _clear_engine(self, tunnel: str):
        paths_to_clear = [self._get_tunnel_parent_dir(tunnel), os.path.join(self.base_dir, 'bin', tunnel)]
        if tunnel == 'zrok':
            paths_to_clear.append(os.path.join(self.base_dir, 'bin', 'tunnels', 'zrok_extract'))
            
        for path in paths_to_clear:
            if os.path.exists(path):
                import shutil
                shutil.rmtree(path, ignore_errors=True)

    @property
    def zrok_dir(self):
        return self._get_tunnel_dir('zrok')

    @property
    def zrok_exe(self):
        return os.path.join(self.zrok_dir, ZROK_EXE_NAME)

    @property
    def cloudflared_dir(self):
        return self._get_tunnel_dir('cloudflared')

    @property
    def cloudflared_exe(self):
        return os.path.join(self.cloudflared_dir, CLOUDFLARED_EXE_NAME)

    def _unexpected_error_response(self, err: Exception) -> dict:
        self._log(MSG_UNEXPECTED_ERROR, "error", {"e": str(err)})
        res: Dict[str, Any] = {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(err)}}
        if is_network_error(err):
            res["is_offline"] = True
        return res

    @staticmethod
    def _list_active_provider_shares(shares_map: Dict[str, Dict[str, Any]]) -> list:
        active = []
        for sid, sdata in shares_map.items():
            proc = sdata.get('process')
            if proc and proc.poll() is None:
                active.append({
                    "id": sid,
                    "project_id": sdata.get('project_id'),
                    "url": sdata.get('url')
                })
        return active

    def get_active_tunnel_count(self) -> int:
        """Mengembalikan jumlah tunnel aktif tanpa memicu subprocess CLI eksternal."""
        zrok_shares = getattr(self, "active_shares", None)
        cf_shares = getattr(self, "active_cloudflare_shares", None)
        zrok_count = len(zrok_shares) if isinstance(zrok_shares, (dict, list, tuple, set)) else 0
        cf_count = len(cf_shares) if isinstance(cf_shares, (dict, list, tuple, set)) else 0
        return zrok_count + cf_count

    @staticmethod
    def _is_localhost_target(value: str) -> bool:
        """True jika `value` adalah target custom "localhost:port", bukan id project VyloServe."""
        return bool(value) and ":" in value and value.lower().startswith(ZROK_LOCALHOST_PREFIX)

    @staticmethod
    def _extract_zrok_public_url(line: str) -> Optional[str]:
        """
        Zrok CLI v2 mencetak log sebagai SATU OBJEK JSON per baris (gaya Go `log/slog`),
        BUKAN teks biasa berwarna ANSI seperti diasumsikan versi kode lama -- contoh output
        ASLI yang pernah diverifikasi langsung dari `zrok.exe share public ... --headless`:

            {"time":"...","level":"INFO",...,"msg":"access your zrok share at the
            following endpoints:\\n 1yiutxunuio0.shares.zrok.io"}

        Dua detail penting yang membuat regex lama ("access your zrok share:\\s+(https?://..)")
        SELALU gagal match, terlepas dari berapa lama ditunggu atau seberapa longgar pola
        URL-nya: (1) frasanya "...at the following endpoints:", bukan sekadar "...share:",
        dan (2) domainnya TIDAK pernah punya skema http(s) di depannya. Lihat
        docs/known_bugs.md untuk kronologi lengkap root cause ini.

        Fungsi ini mem-parsing JSON dulu (field 'msg'), fallback ke baris mentah kalau
        bukan JSON valid (jaga-jaga versi zrok lain yang masih pakai teks biasa), lalu
        mencari frasa endpoint zrok di dalamnya. Selalu mengembalikan URL LENGKAP dengan
        skema https:// (share publik zrok selalu HTTPS), atau None kalau tidak ditemukan.
        """
        stripped = re.sub(ANSI_ESCAPE_REGEX, '', line).strip()
        if not stripped:
            return None

        try:
            data = json.loads(stripped)
            msg = data.get("msg", "") if isinstance(data, dict) else stripped
        except ValueError:  # json.JSONDecodeError adalah subclass ValueError
            msg = stripped

        # Frasa resmi zrok v2 ("access your zrok share at the following endpoints:")
        # dibuat fleksibel di bagian tengah ([^:]*) supaya tetap cocok kalau frasa
        # persisnya berubah lagi di versi mendatang, selama pola dasarnya mirip.
        endpoint_match = re.search(
            r"access your zrok share[^:]*:\s*([a-z0-9][a-z0-9.-]*\.zrok\.io)",
            msg, re.IGNORECASE
        )
        if endpoint_match:
            host = endpoint_match.group(1)
            return host if re.match(r'https?://', host) else f"https://{host}"

        # Fallback: URL lengkap (dengan skema) di mana pun pada baris -- menjaga kompatibilitas
        # dengan format teks lama/versi zrok lain yang mungkin tetap mencetak skema penuh.
        url_match = re.search(r"(https?://[a-z0-9.-]*zrok\.io\S*)", msg, re.IGNORECASE)
        if url_match:
            return url_match.group(1)

        return None

    @staticmethod
    def _parse_zrok_log_line(line: str) -> "tuple[str, bool]":
        """
        Mengurai satu baris output zrok.exe jadi (pesan_bersih, apakah_bermasalah) yang
        enak dibaca di System Logs -- mem-parsing JSON (field 'msg'/'level') kalau
        formatnya JSON (zrok v2), supaya yang di-log adalah PESAN manusiawinya, bukan
        blob JSON mentah; fallback ke baris mentah + heuristik substring untuk format lain.
        """
        stripped = re.sub(ANSI_ESCAPE_REGEX, '', line).strip()
        msg = stripped
        is_problem = False
        try:
            data = json.loads(stripped)
            if isinstance(data, dict) and "msg" in data:
                msg = str(data.get("msg", "")).replace("\n", " ").strip()
                level = str(data.get("level", "")).lower()
                is_problem = level in ("error", "warn", "warning") or "error" in msg.lower() or "warn" in msg.lower()
                return msg, is_problem
        except ValueError:  # json.JSONDecodeError adalah subclass ValueError
            pass
        is_problem = "error" in msg.lower() or "warn" in msg.lower()
        return msg, is_problem

    def _log_zrok_line(self, line: str) -> None:
        """Log satu baris output zrok.exe ke System Logs dengan kategori yang sesuai."""
        msg, is_problem = self._parse_zrok_log_line(line)
        if not msg:
            return
        if is_problem:
            self._log("backend.zrok.process_error", "error", {"msg": msg})
        else:
            self._log(MSG_ZROK_PROCESS_LOG, "info", {"msg": msg})


    def _fetch_github_api(self, url: str) -> list:
        req = urllib.request.Request(url, headers=GITHUB_API_HEADERS)
        with urllib.request.urlopen(req, timeout=10) as response:
            return json.loads(response.read().decode())

    def _fetch_release_versions(
        self,
        repo_slug: str,
        asset_keyword: str,
        fetch_log_key: str,
        success_log_key: str
    ) -> dict:
        try:
            self._log(fetch_log_key, "info")
            versions = []
            try:
                data = self._fetch_github_api(f'https://api.github.com/repos/{repo_slug}/releases')
                for release in data:
                    has_asset = any(asset_keyword in asset.get('name', '') for asset in release.get('assets', []))
                    if has_asset:
                        versions.append({"id": release['tag_name'], "value": release['tag_name'], "label": release['name']})
            except Exception as e:
                import urllib.error
                if isinstance(e, urllib.error.HTTPError) and e.code == 403:
                    self._log("backend.tunnels.github_rate_limit_fallback", "warn")
                    versions = [{"id": "latest", "value": "latest", "label": "Latest Release (Fallback)"}]
                else:
                    raise e
            self._log(success_log_key, "info", {"count": len(versions)})
            return {"status": "success", "data": versions}
        except Exception as e:
            return self._unexpected_error_response(e)

    def get_available_zrok_versions(self) -> dict:
        target_token = "windows_amd64" if sys.platform == "win32" else "linux_amd64"
        return self._fetch_release_versions(
            "openziti/zrok",
            target_token,
            "backend.zrok.fetching_versions",
            "backend.zrok.versions_fetched"
        )


    def _read_zrok_version(self) -> Optional[str]:
        res_ver = run_silent_command([self.zrok_exe, "version"])
        if res_ver.returncode != 0:
            return None
        lines = res_ver.stdout.strip().split("\n")
        for line in reversed(lines):
            if line.strip().startswith("v"):
                return line.strip().split()[0]
        return None

    def _list_active_shares(self) -> list:
        return self._list_active_provider_shares(self.active_shares)

    def get_zrok_status(self) -> dict:
        is_installed = os.path.exists(self.zrok_exe)
        is_enabled = False
        zrok_env = None
        version = None

        if is_installed:
            version = self._read_zrok_version()

            # Check if environment is enabled (zrok status)
            res = run_silent_command([self.zrok_exe, "status"])
            clean_stdout = re.sub(ANSI_ESCAPE_REGEX, '', res.stdout).strip()
            
            # Zrok outputs Config table regardless. We must check for 'Environment:' to confirm it is actually enabled.
            if "Environment:" in clean_stdout:
                is_enabled = True
                zrok_env = clean_stdout

        return {
            "installed": is_installed,
            "enabled": is_enabled,
            "version": version,
            "env_status": zrok_env,
            "active_shares": self._list_active_shares()
        }

    def _resolve_zrok_download_url(self, version: str) -> "tuple[Optional[str], str]":
        """Cari URL aset platform saat ini dari GitHub Releases untuk versi zrok yang diminta, mengembalikan (url, actual_version)."""
        actual_version = version
        target_token = "windows_amd64" if sys.platform == "win32" else "linux_amd64"
        if version == "latest":
            try:
                req_latest = urllib.request.Request("https://github.com/openziti/zrok/releases/latest", headers=GITHUB_API_HEADERS)
                res = urllib.request.urlopen(req_latest, timeout=10)
                actual_version = res.url.split("/")[-1]
            except Exception:
                actual_version = "v0.4.42"
                
        clean_version = actual_version.lstrip('v')
        guessed_url = f"https://github.com/openziti/zrok/releases/download/{actual_version}/zrok_{clean_version}_{target_token}.tar.gz"
        
        url = f'https://api.github.com/repos/openziti/zrok/releases/tags/{actual_version}'
        try:
            req = urllib.request.Request(url, headers=GITHUB_API_HEADERS)
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode())
                for asset in data.get('assets', []):
                    if f'{target_token}.tar.gz' in asset['name'] or f'{target_token}.zip' in asset['name']:
                        return asset['browser_download_url'], actual_version
        except Exception:
            try:
                req_head = urllib.request.Request(guessed_url, headers=GITHUB_API_HEADERS, method='HEAD')
                urllib.request.urlopen(req_head, timeout=10)
                return guessed_url, actual_version
            except Exception:
                return None, actual_version
        return None, actual_version

    def _download_binary_stream(
        self,
        download_url: str,
        dest_path: str,
        progress_key: str,
        cancel_check=None,
        progress_range: Tuple[int, int] = (0, 80),
        cancel_msg: str = "Download cancelled",
    ) -> None:
        base_pct, span_pct = progress_range
        req = urllib.request.Request(download_url, headers=GITHUB_API_HEADERS)
        with urllib.request.urlopen(req, timeout=15) as response, open(dest_path, 'wb') as out_file:
            total_size = int(response.info().get('Content-Length', 0))
            downloaded = 0
            block_size = 8192
            while True:
                if cancel_check and cancel_check():
                    raise OperationCancelledError(cancel_msg)
                buffer = response.read(block_size)
                if not buffer:
                    break
                out_file.write(buffer)
                downloaded += len(buffer)
                if total_size > 0:
                    percent = base_pct + int((downloaded / total_size) * span_pct)
                    self._progress(percent, progress_key, {"url": download_url})

    def _download_zrok_archive(self, download_url: str, archive_path: str, cancel_check=None) -> None:
        """Unduh arsip zrok sambil melaporkan progress 0-80%."""
        self._download_binary_stream(
            download_url,
            archive_path,
            "backend.zrok.downloading",
            cancel_check=cancel_check,
            progress_range=(0, 80),
            cancel_msg="Zrok download cancelled",
        )

    def _cleanup_cancelled_install(self, target_file: Optional[str], target_dir: Optional[str]) -> None:
        if target_file and os.path.exists(target_file):
            try:
                os.remove(target_file)
            except OSError:
                pass
        if target_dir and os.path.exists(target_dir):
            shutil.rmtree(target_dir, ignore_errors=True)

    @staticmethod
    def _try_rename_exe_with_retries(src_exe: str, target_exe: str) -> bool:
        for _ in range(10):
            try:
                if os.path.exists(target_exe):
                    os.remove(target_exe)
                os.rename(src_exe, target_exe)
                if sys.platform != "win32":
                    try:
                        os.chmod(target_exe, 0o700)
                    except OSError:
                        pass
                return True
            except Exception:
                time.sleep(0.5)
        return False

    def _normalize_zrok_exe_name(self, target_dir: str) -> None:
        """Rilis zrok terbaru kadang menamai binari 'zrok2.exe' dsb; samakan jadi zrok.exe atau zrok."""
        target_exe = os.path.join(target_dir, ZROK_EXE_NAME)
        if os.path.exists(target_exe):
            if sys.platform != "win32":
                try:
                    os.chmod(target_exe, 0o700)
                except OSError:
                    pass
            return
        import glob
        pattern = os.path.join(target_dir, "zrok*.exe" if sys.platform == "win32" else "zrok*")
        exe_files = [f for f in glob.glob(pattern) if not os.path.isdir(f) and not f.endswith(('.tar.gz', '.zip'))]
        if not exe_files:
            return

        if not self._try_rename_exe_with_retries(exe_files[0], target_exe):
            self._log("backend.tunnels.rename_failed", "error", {"src": exe_files[0], "dest": target_exe})

    def _run_provider_install(self, spec: _TunnelInstallSpec, version: str) -> dict:
        token = InstallationManager.get_token("tunnels")
        target_file = None
        target_dir = None
        try:
            self._log(spec.fetching_key, "info")
            self._progress(10, spec.fetching_key)

            download_url, actual_version = spec.resolve_fn(version)
            if not download_url:
                self._log(spec.not_found_key, "error")
                return {"status": "error", "message": spec.not_found_key}

            if token.is_cancelled():
                raise OperationCancelledError(spec.cancel_msg)

            self._clear_engine(spec.engine)
            target_dir = os.path.join(self._get_tunnel_parent_dir(spec.engine), actual_version)
            os.makedirs(target_dir, exist_ok=True)

            target_file, err_res = spec.download_fn(download_url, target_dir, token, spec.downloading_key)
            if err_res:
                return err_res

            err_res = spec.finalize_fn(target_dir, target_file, token)
            if err_res:
                return err_res

            self._progress(100, spec.success_key)
            self._log(spec.success_key, "success")
            return {"status": "success", "message": spec.success_key}
        except OperationCancelledError:
            self._cleanup_cancelled_install(target_file, target_dir)
            self._progress(0, MSG_INSTALL_CANCELLED)
            self._log(MSG_INSTALL_CANCELLED, "warn")
            return {"status": "cancelled", "message": MSG_INSTALL_CANCELLED}
        except Exception as e:
            self._progress(100, MSG_UNEXPECTED_ERROR)
            self._log(MSG_UNEXPECTED_ERROR, "error", {"e": str(e)})
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
        finally:
            InstallationManager.reset("tunnels")

    def install_zrok(self, version: str = "latest") -> dict:
        def _download(download_url: str, target_dir: str, token, downloading_key: str):
            archive_path = os.path.join(target_dir, download_url.split('/')[-1])
            self._log(downloading_key, "info", {"url": download_url})
            self._download_zrok_archive(download_url, archive_path, cancel_check=token.is_cancelled)
            return archive_path, None

        def _finalize(target_dir: str, archive_path: str, token):
            self._log(MSG_ZROK_EXTRACTING, "info")
            self._progress(80, MSG_ZROK_EXTRACTING)

            def ext_cb(p, msg, args=None):
                self._progress(80 + int(p * 0.19), MSG_ZROK_EXTRACTING)

            extract_archive(archive_path, target_dir, ext_cb, cancel_check=token.is_cancelled)
            os.remove(archive_path)
            self._normalize_zrok_exe_name(target_dir)
            if not os.path.exists(os.path.join(target_dir, ZROK_EXE_NAME)):
                self._log("backend.zrok.extract_failed", "error")
                return {"status": "error", "message": "backend.zrok.extract_failed"}
            return None

        spec = _TunnelInstallSpec(
            engine="zrok",
            resolve_fn=self._resolve_zrok_download_url,
            download_fn=_download,
            finalize_fn=_finalize,
            fetching_key="backend.zrok.fetching_latest",
            not_found_key="backend.zrok.release_not_found",
            downloading_key="backend.zrok.downloading",
            success_key=MSG_ZROK_INSTALL_SUCCESS,
            cancel_msg="Zrok download cancelled",
        )
        return self._run_provider_install(spec, version)

    def enable_zrok(self, token: str) -> dict:
        try:
            if not os.path.exists(self.zrok_exe):
                self._log(MSG_ZROK_NOT_INSTALLED, "warn")
                return {"status": "error", "message": MSG_ZROK_NOT_INSTALLED}

            self._log("backend.zrok.enabling", "info")
            res = run_silent_command([self.zrok_exe, "enable", token])

            import re
            if res.stdout and res.stdout.strip():
                self._log(MSG_ZROK_PROCESS_LOG, "info", {"msg": re.sub(ANSI_ESCAPE_REGEX, '', res.stdout).strip()})
            if res.returncode == 0:
                self._log("backend.zrok.enable_success", "success")
                return {"status": "success", "message": "backend.zrok.enable_success"}
            else:
                clean_err = ""
                if res.stderr:
                    clean_err = re.sub(ANSI_ESCAPE_REGEX, '', res.stderr).strip()
                self._log("backend.zrok.enable_failed", "error", {"err": clean_err})
                return {"status": "error", "message": "backend.zrok.enable_failed", "args": {"err": clean_err}}
        except Exception as e:
            return self._unexpected_error_response(e)

    def disable_zrok(self) -> dict:
        try:
            if not os.path.exists(self.zrok_exe):
                self._log(MSG_ZROK_NOT_INSTALLED, "warn")
                return {"status": "error", "message": MSG_ZROK_NOT_INSTALLED}

            self._log("backend.zrok.disabling", "info")
            res = run_silent_command([self.zrok_exe, "disable"])

            # Regresi: sebelumnya SELALU return sukses tanpa cek returncode sama sekali --
            # kalau disable gagal (mis. environment sudah disable duluan lewat jalur lain),
            # user tidak pernah tahu. Lihat docs/known_bugs.md.
            if res.returncode == 0:
                self._log("backend.zrok.disable_success", "success")
                return {"status": "success", "message": "backend.zrok.disable_success"}

            clean_err = re.sub(ANSI_ESCAPE_REGEX, '', res.stderr).strip() if res.stderr else ""
            self._log("backend.zrok.disable_failed", "error", {"err": clean_err})
            return {"status": "error", "message": "backend.zrok.disable_failed", "args": {"err": clean_err}}
        except Exception as e:
            return self._unexpected_error_response(e)

    def _uninstall_provider(
        self,
        engine: str,
        uninstalling_key: str,
        uninstalled_key: str,
        shares_map: Dict[str, Dict[str, Any]],
        stop_method_name: str,
    ) -> dict:
        try:
            self._log(uninstalling_key, "info")
            # Snapshot keys via list() karena stop_* men-delete key dari shares_map saat iterasi.
            for share_id in list(shares_map):  # NOSONAR (python:S7504)
                getattr(self, stop_method_name)(share_id)

            self._clear_engine(engine)

            self._log(uninstalled_key, "warn")
            return {"status": "success", "message": uninstalled_key}
        except Exception as e:
            return self._unexpected_error_response(e)

    def uninstall_zrok(self) -> dict:
        """Menghentikan semua share aktif, lalu menghapus binari Zrok yang terunduh."""
        return self._uninstall_provider(
            engine="zrok",
            uninstalling_key="backend.zrok.uninstalling",
            uninstalled_key="backend.zrok.uninstalled",
            shares_map=self.active_shares,
            stop_method_name="stop_zrok_share",
        )

    @staticmethod
    def _spawn_tunnel_process(cmd: list) -> subprocess.Popen:
        return subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.PIPE,
            creationflags=get_silent_flags(),
            text=True,
            bufsize=1,
        )

    def _spawn_zrok_process(self, zrok_target: str) -> subprocess.Popen:
        return self._spawn_tunnel_process([self.zrok_exe, "share", "public", zrok_target, "--headless"])

    @staticmethod
    def _start_stdout_reader(proc: subprocess.Popen, line_queue: "queue.Queue[Optional[str]]") -> None:
        def reader():
            try:
                for raw_line in proc.stdout:
                    line_queue.put(raw_line)
            finally:
                line_queue.put(None)
        threading.Thread(target=reader, daemon=True).start()

    @staticmethod
    def _drain_stdout_queue(line_queue: "queue.Queue[Optional[str]]", stdout_closed: bool, line_handler) -> None:
        if stdout_closed:
            return
        while True:
            line = line_queue.get()
            if line is None:
                break
            if line.strip():
                line_handler(line)

    def _start_stdout_consumer(self, line_queue: "queue.Queue[Optional[str]]", stdout_closed: bool) -> None:
        def consume_stdout():
            self._drain_stdout_queue(line_queue, stdout_closed, self._log_zrok_line)
        threading.Thread(target=consume_stdout, daemon=True).start()

    def _sync_apache_alias_for_share(self, target: str, public_url: str) -> None:
        # INJECT SERVER ALIAS TO APACHE (only if it's a VyloServe project)
        if not self._is_localhost_target(target) and hasattr(self.api, 'project'):
            self._log("backend.zrok.syncing_vhost", "info", {"url": public_url})
            self.api.project.update_project({"id": target, "tunnel_url": public_url})
            # update_project already calls sync_apache_vhosts and reloads Apache if needed!

    def _clear_apache_alias_for_share(self, project_id: Optional[str]) -> None:
        if project_id and not self._is_localhost_target(project_id) and hasattr(self.api, 'project'):
            projects = self.api.project._read_projects()
            project = next((p for p in projects if p['id'] == project_id), None)
            if project and 'tunnel_url' in project:
                del project['tunnel_url']
                self.api.project._save_projects(projects)
                if hasattr(self.api.project, 'sync_apache_vhosts'):
                    self.api.project.sync_apache_vhosts()

    def _start_provider_share(self, spec: _TunnelShareSpec, target: str) -> dict:
        try:
            if not os.path.exists(spec.exe_path):
                self._log(spec.not_installed_key, "warn")
                return {"status": "error", "message": spec.not_installed_key}

            resolved_target = self._resolve_share_target(target)
            if not resolved_target:
                self._log(MSG_PROJECT_NOT_FOUND, "error")
                return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

            self._log(spec.start_log_key, "info", {"target": resolved_target})

            proc = spec.build_cmd_fn(resolved_target)
            share_id = f"{spec.share_prefix}_{int(time.time())}"
            line_queue: "queue.Queue[Optional[str]]" = queue.Queue()

            self._start_stdout_reader(proc, line_queue)
            start_time = time.time()
            public_url, stdout_closed = spec.wait_url_fn(line_queue, start_time)

            if not public_url:
                elapsed = round(time.time() - start_time, 1)
                self._log(spec.timeout_key, "error", {"seconds": elapsed})
                proc.kill()
                return {"status": "error", "message": spec.url_not_found_key}

            spec.start_consumer_fn(line_queue, stdout_closed)

            spec.shares_map[share_id] = {
                "process": proc,
                "project_id": target,
                "url": public_url,
            }

            self._log(spec.active_key, "success", {"url": public_url})
            self._sync_apache_alias_for_share(target, public_url)

            return {
                "status": "success",
                "message": spec.active_key,
                "args": {"url": public_url},
                "share_id": share_id,
                "url": public_url,
            }
        except Exception as e:
            return self._unexpected_error_response(e)

    def _stop_provider_share(
        self,
        share_id: str,
        shares_map: Dict[str, Dict[str, Any]],
        not_found_key: str,
        stopped_key: str,
    ) -> dict:
        try:
            if share_id not in shares_map:
                self._log(not_found_key, "warn")
                return {"status": "error", "message": not_found_key}

            share_data = shares_map[share_id]
            proc = share_data.get("process")
            project_id = share_data.get("project_id")

            if proc and proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)

            del shares_map[share_id]
            self._log(stopped_key, "info")
            self._clear_apache_alias_for_share(project_id)

            return {"status": "success", "message": stopped_key}
        except Exception as e:
            return self._unexpected_error_response(e)

    def start_zrok_share(self, target: str) -> dict:
        spec = _TunnelShareSpec(
            exe_path=self.zrok_exe,
            build_cmd_fn=self._spawn_zrok_process,
            share_prefix="zrok",
            shares_map=self.active_shares,
            wait_url_fn=self._wait_for_zrok_url,
            start_consumer_fn=self._start_stdout_consumer,
            not_installed_key=MSG_ZROK_NOT_INSTALLED,
            start_log_key="backend.zrok.resolved_target",
            timeout_key="backend.zrok.detect_timeout",
            url_not_found_key="backend.zrok.url_not_found",
            active_key="backend.zrok.share_active",
        )
        return self._start_provider_share(spec, target)

    def stop_zrok_share(self, share_id: str) -> dict:
        return self._stop_provider_share(
            share_id=share_id,
            shares_map=self.active_shares,
            not_found_key="backend.zrok.share_not_found",
            stopped_key="backend.zrok.share_stopped",
        )

    def _resolve_share_target(self, target: str) -> str:
        if not self._is_localhost_target(target):
            projects = self.api.project._read_projects() if hasattr(self.api, 'project') else []
            project = next((p for p in projects if p['id'] == target), None)
            if not project:
                return ""
            self._log("backend.zrok.starting_share", "info", {"project": project.get('name')})
            apache_port = self.api.apache.get_http_port() if hasattr(self.api, 'apache') else 80
            return f"http://127.0.0.1:{apache_port}"
        else:
            self._log("backend.zrok.starting_share", "info", {"project": target})
            return target

    def _wait_for_tunnel_url(
        self,
        line_queue: "queue.Queue[Optional[str]]",
        start_time: float,
        on_line_fn,
        extract_url_fn,
    ) -> tuple[Optional[str], bool]:
        public_url = None
        stdout_closed = False
        while time.time() - start_time < ZROK_SHARE_DETECT_TIMEOUT_SECONDS:
            remaining = max(0.1, ZROK_SHARE_DETECT_TIMEOUT_SECONDS - (time.time() - start_time))
            try:
                line = line_queue.get(timeout=remaining)
            except queue.Empty:
                break
            if line is None:
                stdout_closed = True
                break
            if not line.strip():
                continue

            extracted = on_line_fn(line)
            found = extract_url_fn(extracted if extracted is not None else line)
            if found:
                public_url = found
                break
        return public_url, stdout_closed

    def _wait_for_zrok_url(self, line_queue: "queue.Queue[Optional[str]]", start_time: float) -> tuple[Optional[str], bool]:
        def _on_line(raw_line: str):
            self._log_zrok_line(raw_line)
            return raw_line
        return self._wait_for_tunnel_url(line_queue, start_time, _on_line, self._extract_zrok_public_url)

    # ------------------------------------------------------------------------
    # CLOUDFLARE TUNNEL (TryCloudflare)
    # ------------------------------------------------------------------------

    def get_available_cloudflare_versions(self) -> dict:
        target_asset = "cloudflared-windows-amd64.exe" if sys.platform == "win32" else "cloudflared-linux-amd64"
        return self._fetch_release_versions(
            "cloudflare/cloudflared",
            target_asset,
            "backend.cloudflare.fetching_versions",
            "backend.cloudflare.versions_fetched"
        )


    def _read_cloudflare_version(self) -> Optional[str]:
        res_ver = run_silent_command([self.cloudflared_exe, "version"])
        if res_ver.returncode != 0:
            return None
        match = re.search(r"version\s+([0-9a-zA-Z.-]+)", res_ver.stdout)
        if match:
            return match.group(1)
        return None

    def _list_active_cloudflare_shares(self) -> list:
        return self._list_active_provider_shares(self.active_cloudflare_shares)

    def get_cloudflare_status(self) -> dict:
        is_installed = os.path.exists(self.cloudflared_exe)
        version = None
        if is_installed:
            version = self._read_cloudflare_version()
        return {
            "installed": is_installed,
            "version": version,
            "active_shares": self._list_active_cloudflare_shares()
        }

    def _resolve_cloudflare_download_url(self, version: str) -> "tuple[Optional[str], str]":
        asset_name = "cloudflared-windows-amd64.exe" if sys.platform == "win32" else "cloudflared-linux-amd64"
        actual_version = version
        if version == "latest":
            try:
                req_latest = urllib.request.Request("https://api.github.com/repos/cloudflare/cloudflared/releases/latest", headers=GITHUB_API_HEADERS)
                with urllib.request.urlopen(req_latest, timeout=10) as response:
                    data = json.loads(response.read().decode())
                    actual_version = data.get('tag_name', 'latest')
            except Exception:
                actual_version = "latest"
            return f"https://github.com/cloudflare/cloudflared/releases/latest/download/{asset_name}", actual_version
            
        url = f'https://api.github.com/repos/cloudflare/cloudflared/releases/tags/{actual_version}'
        try:
            req = urllib.request.Request(url, headers=GITHUB_API_HEADERS)
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode())
                for asset in data.get('assets', []):
                    if asset_name in asset['name']:
                        return asset['browser_download_url'], actual_version
        except Exception:
            return None, actual_version
        return None, actual_version

    def _download_cf_archive(self, download_url: str, target_exe: str, token) -> None:
        self._download_binary_stream(
            download_url,
            target_exe,
            "backend.cloudflare.downloading",
            cancel_check=token.is_cancelled,
            progress_range=(10, 80),
            cancel_msg="Cloudflare download cancelled",
        )

    def install_cloudflare(self, version: str = "latest") -> dict:
        def _download(download_url: str, target_dir: str, token, downloading_key: str):
            target_exe = os.path.join(target_dir, CLOUDFLARED_EXE_NAME)
            self._log(downloading_key, "info", {"url": download_url})
            self._download_cf_archive(download_url, target_exe, token)
            return target_exe, None

        def _finalize(_target_dir: str, target_exe: str, _token):
            if sys.platform != 'win32':
                try:
                    os.chmod(target_exe, 0o700)
                except OSError:
                    pass
            return None

        spec = _TunnelInstallSpec(
            engine="cloudflared",
            resolve_fn=self._resolve_cloudflare_download_url,
            download_fn=_download,
            finalize_fn=_finalize,
            fetching_key="backend.cloudflare.fetching_latest",
            not_found_key="backend.cloudflare.release_not_found",
            downloading_key="backend.cloudflare.downloading",
            success_key=MSG_CF_INSTALL_SUCCESS,
            cancel_msg="Cloudflare download cancelled",
        )
        return self._run_provider_install(spec, version)

    def uninstall_cloudflare(self) -> dict:
        return self._uninstall_provider(
            engine="cloudflared",
            uninstalling_key="backend.cloudflare.uninstalling",
            uninstalled_key="backend.cloudflare.uninstalled",
            shares_map=self.active_cloudflare_shares,
            stop_method_name="stop_cloudflare_share",
        )

    def _extract_cloudflare_public_url(self, line: str) -> Optional[str]:
        url_match = re.search(r"(https?://[a-z0-9.-]+\.trycloudflare\.com)", line, re.IGNORECASE)
        if url_match:
            return url_match.group(1)
        return None

    def _wait_for_cloudflare_url(self, line_queue: "queue.Queue[Optional[str]]", start_time: float) -> tuple[Optional[str], bool]:
        def _on_line(raw_line: str):
            clean_line = _strip_ansi(raw_line)
            if clean_line:
                self._log(MSG_CF_PROCESS_LOG, "info", {"msg": clean_line})
            return clean_line
        return self._wait_for_tunnel_url(line_queue, start_time, _on_line, self._extract_cloudflare_public_url)

    def _log_cloudflare_line(self, line: str) -> None:
        clean = _strip_ansi(line)
        if not clean:
            return
        is_problem = "error" in clean.lower() or "err" in clean.lower()[:10]
        if is_problem:
            self._log("backend.cloudflare.process_error", "error", {"msg": clean})
        else:
            self._log(MSG_CF_PROCESS_LOG, "info", {"msg": clean})

    def _consume_cloudflare_stdout(self, line_queue: "queue.Queue[Optional[str]]", stdout_closed: bool):
        self._drain_stdout_queue(line_queue, stdout_closed, self._log_cloudflare_line)

    def start_cloudflare_share(self, target: str) -> dict:
        spec = _TunnelShareSpec(
            exe_path=self.cloudflared_exe,
            build_cmd_fn=lambda resolved: self._spawn_tunnel_process([self.cloudflared_exe, "tunnel", "--url", resolved]),
            share_prefix="cloudflare",
            shares_map=self.active_cloudflare_shares,
            wait_url_fn=self._wait_for_cloudflare_url,
            start_consumer_fn=lambda q, closed: threading.Thread(
                target=self._consume_cloudflare_stdout, args=(q, closed), daemon=True
            ).start(),
            not_installed_key="backend.cloudflare.not_installed",
            start_log_key="backend.cloudflare.starting_share",
            timeout_key="backend.cloudflare.detect_timeout",
            url_not_found_key="backend.cloudflare.url_not_found",
            active_key="backend.cloudflare.share_active",
        )
        return self._start_provider_share(spec, target)

    def stop_cloudflare_share(self, share_id: str) -> dict:
        return self._stop_provider_share(
            share_id=share_id,
            shares_map=self.active_cloudflare_shares,
            not_found_key="backend.cloudflare.share_not_found",
            stopped_key="backend.cloudflare.share_stopped",
        )


def stop_active_tunnels(tunnels: Any) -> None:
    """Menghentikan seluruh tunnel aktif (zrok dan cloudflare) pada instance TunnelsManager."""
    if not tunnels:
        return
    for attr_name, stop_method in (
        ("active_shares", "stop_zrok_share"),
        ("active_cloudflare_shares", "stop_cloudflare_share"),
    ):
        for share_id in list(getattr(tunnels, attr_name, None) or ()):
            try:
                getattr(tunnels, stop_method)(share_id)
            except Exception:
                pass

