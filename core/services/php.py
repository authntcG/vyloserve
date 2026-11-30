import os
import sys
import re
import shutil
import time
import subprocess
import urllib.request
from typing import Optional, Tuple

# ---> IMPORT UTILITIES (DRY PRINCIPLE) <---
from core.services.base_service import BaseService
from core.utils.system_utils import (
    get_project_root,
    start_silent_process,
    run_silent_command,
    open_path_in_file_manager,
    kill_process_tree,
    find_external_executable,
    install_linux_system_package,
)
from core.utils.file_utils import (
    read_json, download_advanced, extract_archive, safe_rmtree,
    safe_join_contained, validate_safe_identifier,
)
from core.utils.network_utils import is_network_error
from core.utils.cancellation import InstallationManager, OperationCancelledError
PHP_INI = "php.ini"
MSG_UNEXPECTED_ERROR = "backend.error.unexpected"
MSG_INSTALL_CANCELLED = "backend.php.install_cancelled"
MSG_PHP_LINUX_INSTALLING = "backend.php.linux_installing"
MSG_PHP_AUTH_CANCELLED = "backend.php.auth_cancelled"
MSG_PHP_INSTALL_FAILED = "backend.php.install_failed"
MSG_PHP_LINUX_INSTALL_SUCCESS = "backend.php.linux_install_success"
MSG_PHP_FATAL_ERROR = "backend.php.fatal_error"
MSG_PHP_STOPPED = "backend.php.stopped"
PHP_WIN_PATTERN = re.compile(r'(php-(\d+\.\d+\.\d+)-Win32-[a-zA-Z0-9]+-x64\.zip)')
PHP_NIX_PATTERN = re.compile(r'(php-(\d+\.\d+\.\d+)\.tar\.gz)')

PHP_LINUX_PACKAGES = {
    "apt": ["php", "php-cli", "php-fpm", "php-common", "php-mbstring", "php-curl", "php-xml"],
    "dnf": ["php", "php-cli", "php-fpm", "php-common", "php-mbstring", "php-xml"],
    "yum": ["php", "php-cli", "php-fpm", "php-common", "php-mbstring", "php-xml"],
    "zypper": ["php8", "php8-cli", "php8-fpm", "php8-mbstring", "php8-curl", "php8-xmlreader"],
    "pacman": ["php", "php-fpm"],
}

class PhpManager(BaseService):
    """Manager untuk siklus hidup Engine FastCGI PHP"""
    def __init__(self, api_ref):
        super().__init__(api_ref)
        self.base_dir = os.path.join(get_project_root(), 'bin', 'php')
        os.makedirs(self.base_dir, exist_ok=True)
        self.processes = {}
        self._system_php_meta_cache: dict[str, tuple[str, str]] = {}

    _INI_STRING_KEYS = frozenset({
        'memory_limit',
        'max_execution_time',
        'upload_max_filesize',
        'post_max_size',
    })

    @staticmethod
    def _parse_ini_line(line: str) -> Optional[Tuple[str, str]]:
        stripped = line.strip()
        if not stripped:
            return None
        is_comment = stripped.startswith(';')
        body = stripped[1:].strip() if is_comment else stripped
        if '=' not in body:
            return None
        key, _, value = body.partition('=')
        clean_key = key.strip()
        clean_value = value.strip()
        if not clean_value:
            return None
        if is_comment and clean_key != 'vyloserve_port':
            return None
        return clean_key, clean_value

    @staticmethod
    def _parse_int_directive(value: str) -> Optional[int]:
        try:
            return int(value.strip())
        except (ValueError, TypeError):
            return None

    def _iter_ini_directives(self, php_ini_path: str):
        if not os.path.exists(php_ini_path):
            return
        with open(php_ini_path, 'r') as f:
            for line in f:
                parsed = self._parse_ini_line(line)
                if parsed:
                    yield parsed

    def _parse_php_ini_info(self, php_ini_path: str):
        port, memory_limit = 9000, "Unknown"
        for key, value in self._iter_ini_directives(php_ini_path):
            if key == 'memory_limit':
                memory_limit = value
            elif key == 'vyloserve_port':
                parsed_port = self._parse_int_directive(value)
                if parsed_port is not None:
                    port = parsed_port
        return port, memory_limit

    def _find_system_php_binary(self, clean_paths: list, vyloserve_bin: str) -> Optional[str]:
        extra_dirs = [d for d in ('/usr/bin', '/usr/local/bin', '/usr/sbin') if d in clean_paths] or ['/usr/bin', '/usr/local/bin', '/usr/sbin']
        for cand in ('php', 'php8.3', 'php8.2', 'php8.1', 'php8.0', 'php7.4'):
            found = find_external_executable(cand, vyloserve_bin=vyloserve_bin, extra_paths=extra_dirs)
            if found:
                return found
        return None

    def _probe_system_php_meta(self, found_path: str) -> tuple:
        if found_path in self._system_php_meta_cache:
            return self._system_php_meta_cache[found_path]
        version_str = "Unknown"
        memory_limit = "128M"
        cflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
        try:
            res = subprocess.run([found_path, '-v'], capture_output=True, text=True, creationflags=cflags, timeout=5)
            out = res.stdout.strip() or res.stderr.strip()
            match = re.search(r'PHP\s+(\d+\.\d+\.\d+)', out)
            if match:
                version_str = match.group(1)
            elif out:
                version_str = out.split('\n')[0].strip()
        except Exception:
            pass

        try:
            res_mem = subprocess.run([found_path, '-r', 'echo ini_get("memory_limit");'], capture_output=True, text=True, creationflags=cflags, timeout=5)
            out_mem = res_mem.stdout.strip()
            if out_mem:
                memory_limit = out_mem
        except Exception:
            pass
        self._system_php_meta_cache[found_path] = (version_str, memory_limit)
        return version_str, memory_limit

    def _is_system_php_fpm_running(self, vyloserve_bin: str) -> bool:
        vylo_lower = vyloserve_bin.lower()
        try:
            import psutil
            for proc in psutil.process_iter(['name', 'exe']):
                try:
                    pname = (proc.info.get('name') or '').lower()
                    pexe = (proc.info.get('exe') or '').lower()
                    if 'php-fpm' in pname and vylo_lower not in pexe:
                        return True
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
        except Exception:
            pass
        return False

    def _check_system_php(self) -> dict:
        """
        Mendeteksi instalasi PHP CLI / FPM bawaan OS (misalnya /usr/bin/php pada Linux).
        """
        if sys.platform == 'win32':
            return {"exists": False, "version": "", "path": "", "status": "stopped", "memory_limit": ""}

        vyloserve_bin = os.path.normpath(os.path.join(get_project_root(), 'bin'))
        vylo_lower = vyloserve_bin.lower()
        clean_paths = [p for p in os.environ.get('PATH', '').split(os.pathsep) if p and vylo_lower not in p.lower()]
        for std_dir in ['/usr/bin', '/usr/local/bin', '/usr/sbin']:
            if std_dir not in clean_paths and os.path.isdir(std_dir):
                clean_paths.append(std_dir)

        found_path = self._find_system_php_binary(clean_paths, vyloserve_bin)
        if not found_path:
            return {"exists": False, "version": "", "path": "", "status": "stopped", "memory_limit": ""}

        version_str, memory_limit = self._probe_system_php_meta(found_path)
        is_running = self._is_system_php_fpm_running(vyloserve_bin)

        return {
            "exists": True,
            "version": version_str,
            "path": found_path,
            "status": "running" if is_running else "stopped",
            "memory_limit": memory_limit
        }

    def get_installed_instances(self):
        instances = []
        if os.path.exists(self.base_dir):
            folders = sorted([f for f in os.listdir(self.base_dir) if os.path.isdir(os.path.join(self.base_dir, f))], 
                             key=lambda v: [int(x) if x.isdigit() else 0 for x in v.split('.')], reverse=True)
            
            for version in folders:
                target_dir = os.path.join(self.base_dir, version)
                port, memory_limit = self._parse_php_ini_info(os.path.join(target_dir, PHP_INI))
                
                status = "stopped"
                if version in self.processes:
                    if self.processes[version].poll() is None: status = "running"
                    else: self.processes.pop(version, None)

                instances.append({
                    "id": f"php_{version.replace('.', '_')}", "name": f"PHP {version}",
                    "version": version, "port": port, "status": status, 
                    "dir": target_dir, "memory_limit": memory_limit,
                    "is_system": False
                })

        system_php = self._check_system_php()
        if system_php.get("exists"):
            instances.append({
                "id": "php_system",
                "name": f"PHP {system_php['version']} (Native OS)",
                "version": system_php['version'],
                "port": 0,
                "status": system_php['status'],
                "dir": system_php['path'],
                "memory_limit": system_php['memory_limit'],
                "is_system": True
            })

        return instances
    
    @staticmethod
    def _update_single_posix_symlink(src: str, link_path: str, target_path: str, enable: bool):
        try:
            if enable:
                if os.path.exists(src):
                    if os.path.islink(link_path) or os.path.exists(link_path):
                        os.unlink(link_path)
                    os.symlink(src, link_path)
            else:
                if os.path.islink(link_path) and os.path.realpath(link_path).startswith(os.path.realpath(target_path)):
                    os.unlink(link_path)
        except Exception:
            pass

    def _toggle_posix_user_symlink(self, target_path: str, enable: bool):
        user_bin = os.path.expanduser('~/.local/bin')
        os.makedirs(user_bin, exist_ok=True)
        for bin_name in ['php', 'composer']:
            src = os.path.join(target_path, bin_name)
            link_path = os.path.join(user_bin, bin_name)
            self._update_single_posix_symlink(src, link_path, target_path, enable)

    def toggle_global_path(self, target_path: str, enable: bool):
        """ Mengatur PATH OS dinamis agar command 'php' dan 'composer' terhubung ke versi yang aktif """
        if sys.platform != 'win32':
            self._toggle_posix_user_symlink(target_path, enable)
            return
        try:
            from core.utils.system_utils import modify_user_path
            normalized_target = os.path.normpath(target_path)
            vyloserve_php_base = os.path.normpath(self.base_dir)
            modify_user_path(
                add_paths=[normalized_target] if enable else None,
                remove_prefix=vyloserve_php_base,
                auto_broadcast=True
            )
        except Exception: pass


    def _scrape_php_releases(self, urls: list, pattern) -> tuple:
        import urllib.request
        matches = []
        offline_detected = False
        for url in urls:
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                html = urllib.request.urlopen(req, timeout=10).read().decode('utf-8')
                matches.extend(pattern.findall(html))
            except Exception as e:
                if is_network_error(e):
                    offline_detected = True
                    break
        version_map = {
            ver: fname for filename, ver in matches
            if 'nts' not in filename.lower() and '-pack' not in filename.lower() and 'qa' not in filename.lower()
            for fname in [filename]
        }
        return version_map, offline_detected

    def _emit_linux_update_start(self):
        self._log(MSG_PHP_LINUX_INSTALLING, "info")
        self._progress(20, "backend.php.linux_updating_repo")

    def _install_php_linux(self) -> dict:
        try:
            pkg_res = install_linux_system_package(
                PHP_LINUX_PACKAGES,
                timeout=120,
                on_updating=self._emit_linux_update_start,
                on_before_install=lambda: self._progress(50, MSG_PHP_LINUX_INSTALLING),
                update_runner=run_silent_command,
                install_runner=subprocess.run,
            )
            status = pkg_res["status"]
            if status == "no_pkexec":
                return {"status": "error", "message": "backend.php.no_pkexec"}
            if status == "unsupported":
                return {"status": "error", "message": "backend.php.unsupported_linux_distro"}
            if status == "cancelled":
                self._progress(0, MSG_PHP_AUTH_CANCELLED)
                self._log(MSG_PHP_AUTH_CANCELLED, "warn")
                return {"status": "error", "message": MSG_PHP_AUTH_CANCELLED}
            if status != "success":
                err_msg = pkg_res.get("stderr") or "Installation failed"
                self._progress(0, MSG_PHP_INSTALL_FAILED, {"e": err_msg[:120]})
                return {"status": "error", "message": MSG_PHP_INSTALL_FAILED, "args": {"e": err_msg[:120]}}

            self._progress(100, MSG_PHP_LINUX_INSTALL_SUCCESS)
            self._log(MSG_PHP_LINUX_INSTALL_SUCCESS, "success")

            return {"status": "success", "message": MSG_PHP_LINUX_INSTALL_SUCCESS}
        except Exception as e:
            return {"status": "error", "message": MSG_PHP_INSTALL_FAILED, "args": {"e": str(e)}}

    def get_versions(self):
        try:
            if sys.platform.startswith('linux'):
                return {
                    "status": "success",
                    "data": [{
                        "version": "system",
                        "filename": "system",
                        "name": "PHP & PHP-FPM (Linux System Package)"
                    }],
                    "message": "backend.php.release_load_success"
                }

            if sys.platform != 'win32':
                return {"status": "success", "data": [], "message": "backend.php.no_linux_binaries"}

            urls = ["https://windows.php.net/downloads/releases/", "https://windows.php.net/downloads/releases/archives/"]
            pattern = PHP_WIN_PATTERN
            version_map, offline_detected = self._scrape_php_releases(urls, pattern)
            
            if not version_map:
                err_res = {"status": "error", "message": "backend.php.release_load_failed"}
                if offline_detected:
                    err_res["is_offline"] = True
                return err_res

            latest_minors = {}
            for v in sorted(version_map.keys(), key=lambda v: [int(x) for x in v.split('.')], reverse=True):
                mm = f"{v.split('.')[0]}.{v.split('.')[1]}"
                if mm not in latest_minors: latest_minors[mm] = v

            result = [{"version": v, "filename": version_map[v]} for v in latest_minors.values() if not os.path.exists(os.path.join(self.base_dir, v))]
            if not result: return {"status": "success", "data": [], "message": "backend.php.all_versions_installed"}

            self._log("backend.php.release_load_success", "success")
            return {"status": "success", "data": result}
        except Exception as e: return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
    
    def _install_composer(self, target_dir: str):
        self._progress(95, "backend.php.installing_composer")
        composer_url = "https://getcomposer.org/composer.phar"
        composer_phar = os.path.join(target_dir, 'composer.phar')
        req = urllib.request.Request(composer_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=30) as resp, open(composer_phar, 'wb') as out_f:
            shutil.copyfileobj(resp, out_f)
        
        composer_bat = os.path.join(target_dir, 'composer.bat')
        with open(composer_bat, 'w') as f:
            f.write('@ECHO OFF\nphp "%~dp0composer.phar" %*\n')

        composer_sh = os.path.join(target_dir, 'composer')
        with open(composer_sh, 'w', encoding='utf-8') as f:
            f.write('#!/bin/sh\nexec php "$(dirname "$0")/composer.phar" "$@"\n')
        try:
            os.chmod(composer_sh, os.stat(composer_sh).st_mode | 0o700)
        except OSError:
            pass

    def _process_ini_line(self, line: str, new_config: dict, ckeys: list, found_keys: set) -> Optional[str]:
        l = line.strip()
        if l.startswith('; vyloserve_port'): return f"; vyloserve_port = {new_config.get('port', 9000)}\n"
        if l.startswith(('extension=', ';extension=')): return None
        
        for key in ckeys:
            if l.startswith(key) and not l.startswith(';'):
                found_keys.add(key)
                return f"{key} = {new_config.get(key, '')}\n"
        return line

    def _update_ini_lines(self, lines: list, new_config: dict, active_extensions: list) -> list:
        new_lines, found_keys, ckeys = [], set(), ['memory_limit', 'max_execution_time', 'upload_max_filesize', 'post_max_size']
        
        for line in lines:
            processed = self._process_ini_line(line, new_config, ckeys, found_keys)
            if processed is not None: new_lines.append(processed)
                
        for key in ckeys:
            if key not in found_keys and key in new_config: new_lines.append(f"{key} = {new_config[key]}\n")
                
        if sys.platform == 'win32' and not any('extension_dir' in l for l in new_lines): new_lines.append('extension_dir = "ext"\n')
        new_lines.append("\n; --- VyloServe Managed Extensions ---\n")
        for ext in active_extensions: new_lines.append(f"extension={ext}\n")
        
        return new_lines

    def _download_php_archive(self, dl_url, filename, file_path, log_cb, prog_cb, cancel_check=None):
        try:
            download_advanced(dl_url, file_path, log_cb=log_cb, progress_cb=prog_cb, cancel_check=cancel_check)
        except OperationCancelledError:
            raise
        except Exception as http_err:
            if sys.platform == 'win32':
                self._log("backend.php.redirect_archives", "warn")
                download_advanced(f"https://windows.php.net/downloads/releases/archives/{filename}", file_path, log_cb=log_cb, progress_cb=prog_cb, cancel_check=cancel_check)
            else: raise http_err

    def _cleanup_failed_install(self, file_path: str, target_dir: str):
        if os.path.exists(file_path):
            try: os.remove(file_path)
            except Exception: pass
        if os.path.exists(target_dir):
            safe_rmtree(target_dir, force=True)

    def _write_default_php_ini(self, target_dir: str, version: str, port: int):
        self._progress(92, "backend.php.configuring")
        ini_content = (
            f"; VyloServe PHP {version} Configuration\n"
            f"; vyloserve_port = {port}\n"
            "memory_limit = 512M\n"
            "fastcgi.logging = 0\n"
            "cgi.force_redirect = 0\n"
            "cgi.fix_pathinfo = 1\n"
        )
        if sys.platform == 'win32':
            ini_content += 'extension_dir = "ext"\nextension=curl\nextension=mbstring\n'
        with open(os.path.join(target_dir, PHP_INI), 'w') as f:
            f.write(ini_content)

    def ensure_php_config(self, version: str, port: int = 9000) -> bool:
        """
        Memeriksa dan meregenerasi php.ini atau composer script jika hilang dari target_dir.
        """
        target_dir = os.path.join(self.base_dir, version)
        if not os.path.exists(target_dir):
            return False

        ini_path = os.path.join(target_dir, PHP_INI)
        repaired = False
        if not os.path.exists(ini_path):
            self._write_default_php_ini(target_dir, version, port)
            repaired = True

        composer_phar = os.path.join(target_dir, "composer.phar")
        composer_bat = os.path.join(target_dir, "composer.bat")
        if os.path.exists(composer_phar) and not os.path.exists(composer_bat):
            self._install_composer(target_dir)
            repaired = True

        return repaired

    def _resolve_version_dir(self, version: str, field_name: str = "version") -> tuple[Optional[str], Optional[dict]]:
        if not validate_safe_identifier(version):
            return None, {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": field_name}}
        target = safe_join_contained(self.base_dir, version)
        if not target:
            return None, {"status": "error", "message": "backend.error.path_traversal"}
        return target, None

    def install_version(self, version: str, filename: str, port: int, is_update: bool = False):
        if filename == "system" or version == "system":
            return self._install_php_linux()

        target_dir, err = self._resolve_version_dir(version)
        if err:
            return err
        if not validate_safe_identifier(filename):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "filename"}}
        file_path = safe_join_contained(self.base_dir, filename)
        if not file_path:
            return {"status": "error", "message": "backend.error.path_traversal"}

        token = InstallationManager.get_token("php")

        try:
            if os.path.exists(target_dir): return {"status": "error", "message": "backend.php.already_installed"}
            os.makedirs(target_dir)
            
            dl_url = f"https://windows.php.net/downloads/releases/{filename}" if sys.platform == 'win32' else f"https://www.php.net/distributions/{filename}"
            self._log("backend.php.download_start", "info", {"version": version})

            def log_cb(msg, lvl): 
                self._log(msg, lvl)
            def prog_cb(pct, msg, args=None):
                self._progress(pct, msg, args)

            self._download_php_archive(dl_url, filename, file_path, log_cb, prog_cb, cancel_check=token.is_cancelled)

            self._log("backend.php.extracting", "info")
            extract_archive(file_path, target_dir, progress_cb=prog_cb, cancel_check=token.is_cancelled)
            if os.path.exists(file_path): os.remove(file_path)
            
            self._write_default_php_ini(target_dir, version, port)
            self._install_composer(target_dir)
            
            self._log("backend.php.ready", "success", {"version": version, "port": port})
            if not is_update:
                self._progress(100, "backend.php.installation_complete")
            return {"status": "success", "message": "backend.php.install_success", "args": {"version": version}}
        
        except OperationCancelledError:
            self._log(MSG_INSTALL_CANCELLED, "warn")
            self._cleanup_failed_install(file_path, target_dir)
            self._progress(0, MSG_INSTALL_CANCELLED)
            return {"status": "cancelled", "message": MSG_INSTALL_CANCELLED}

        except Exception as e:
            self._log("backend.php.cancelling", "warn")
            self._cleanup_failed_install(file_path, target_dir)
            self._progress(0, "backend.php.failed")
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
        finally:
            if not is_update:
                InstallationManager.reset("php")

    def update_version(self, old_version: str, new_version: str, filename: str):
        old_dir, err = self._resolve_version_dir(old_version, "old_version")
        if err:
            return err
        new_dir, err = self._resolve_version_dir(new_version, "new_version")
        if err:
            return err
        if not validate_safe_identifier(filename):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "filename"}}
        if not safe_join_contained(self.base_dir, filename):
            return {"status": "error", "message": "backend.error.path_traversal"}

        ini_path = os.path.join(old_dir, PHP_INI)
        port = self._get_port_from_ini(ini_path)

        try:
            self.stop_php(old_version)

            ini_backup = None
            if os.path.exists(ini_path):
                with open(ini_path, 'r', encoding='utf-8', errors='ignore') as f:
                    ini_backup = f.read()

            res = self.install_version(new_version, filename, port, is_update=True)
            if res['status'] != 'success':
                return res

            new_ini_path = os.path.join(new_dir, PHP_INI)
            if ini_backup and os.path.exists(new_dir):
                with open(new_ini_path, 'w', encoding='utf-8') as f:
                    f.write(ini_backup)
                self._log("backend.php.config_migrated", "info")

            safe_rmtree(old_dir, force=True)

            try:
                if hasattr(self.api, 'project'): self.api.project.sync_apache_vhosts()
                if hasattr(self.api, 'apache') and self.api.apache.check_is_running(): self.api.apache.restart_server()
            except Exception: pass

            self._progress(100, "backend.php.update_success", {"version": new_version})
            return {"status": "success", "message": "backend.php.update_success", "args": {"old": old_version, "new": new_version}}
        finally:
            InstallationManager.reset("php")

    def _apply_config_directive(self, key: str, value: str, config: dict, active_exts: set):
        if key == 'vyloserve_port':
            parsed_port = self._parse_int_directive(value)
            if parsed_port is not None:
                config['port'] = parsed_port
            return
        if key in self._INI_STRING_KEYS:
            config[key] = value
            return
        if key == 'extension':
            ext_name = value.strip('"\'')
            if ext_name:
                active_exts.add(ext_name)

    def _parse_config_file(self, php_ini_path: str, config: dict, active_exts: set):
        for key, value in self._iter_ini_directives(php_ini_path):
            self._apply_config_directive(key, value, config, active_exts)

    def _get_available_exts(self, ext_dir: str, active_exts: set) -> list:
        if not os.path.exists(ext_dir): available_exts = []
        else: available_exts = [{"name": f[4:-4], "active": f[4:-4] in active_exts} for f in os.listdir(ext_dir) if f.startswith('php_') and f.endswith('.dll')]
        
        for ext in active_exts:
            if not any(e['name'] == ext for e in available_exts): available_exts.append({"name": ext, "active": True})
        return available_exts

    def get_config(self, version: str):
        target_dir, err = self._resolve_version_dir(version)
        if err:
            return err
        config = {"port": 9000, "memory_limit": "512M", "max_execution_time": "120", "upload_max_filesize": "64M", "post_max_size": "64M"}
        active_exts = set()

        self._parse_config_file(os.path.join(target_dir, PHP_INI), config, active_exts)
        available_exts = self._get_available_exts(os.path.join(target_dir, 'ext'), active_exts)
        
        return {"status": "success", "config": config, "extensions": sorted(available_exts, key=lambda x: x['name'])}

    def save_config(self, version: str, new_config: dict, active_extensions: list):
        target_dir, err = self._resolve_version_dir(version)
        if err:
            return err
        php_ini_path = os.path.join(target_dir, PHP_INI)
        if not os.path.exists(php_ini_path): return {"status": "error", "message": "backend.php.ini_not_found"}

        with open(php_ini_path, 'r') as f: lines = f.readlines()
        new_lines = self._update_ini_lines(lines, new_config, active_extensions)

        with open(php_ini_path, 'w') as f: f.writelines(new_lines)
            
        self._log("backend.php.config_updated", "success", {"version": version})
        try:
            if hasattr(self.api, 'project'): self.api.project.sync_apache_vhosts()
            if hasattr(self.api, 'apache') and self.api.apache.check_is_running(): self.api.apache.restart_server()
        except Exception: pass
        return {"status": "success", "message": "backend.php.saved"}
    
    def open_path(self, version: str, is_file: bool = False):
        target_dir, err = self._resolve_version_dir(version)
        if err:
            return err
        target = os.path.join(target_dir, PHP_INI) if is_file else target_dir
        if not os.path.exists(target): return {"status": "error", "message": "backend.php.not_found"}
        try:
            if open_path_in_file_manager(target):
                return {"status": "success", "message": "backend.php.opened"}
            return {"status": "error", "message": MSG_PHP_FATAL_ERROR}
        except Exception as e:
            self._log(MSG_PHP_FATAL_ERROR, "error", {"e": str(e)})
            return {"status": "error", "message": MSG_PHP_FATAL_ERROR, "args": {"e": str(e)}}

    # ---> FIX: Tambahkan Log Sukses <---
    def uninstall_version(self, version: str):
        target, err = self._resolve_version_dir(version)
        if err:
            return err
        if os.path.exists(target):
            safe_rmtree(target, force=True)
            try:
                if hasattr(self.api, 'project'): self.api.project.sync_apache_vhosts()
                if hasattr(self.api, 'apache') and self.api.apache.check_is_running(): self.api.apache.restart_server()
            except Exception: pass
            
            if hasattr(self.api, 'emit_log'):
                self._log("backend.php.uninstalled", "success", {"version": version})
            return {"status": "success", "message": "backend.php.uninstall_success"}
        return {"status": "error", "message": "backend.php.not_found"}

    # ==========================================
    # FASTCGI SUBPROCESS & MASTER CONTROLS
    # ==========================================
    def _verify_and_patch_ini(self, php_ini_path: str):
        if not os.path.exists(php_ini_path): return
        with open(php_ini_path, 'r') as f: lines = f.readlines()
        has_fr = any(l.strip().lower().startswith('cgi.force_redirect') and not l.strip().startswith(';') for l in lines)
        has_fp = any(l.strip().lower().startswith('cgi.fix_pathinfo') and not l.strip().startswith(';') for l in lines)

        mod, new_lines = False, []
        for l in lines:
            if l.strip().lower().startswith('cgi.force_redirect') and not l.strip().startswith(';'):
                new_lines.append("cgi.force_redirect = 0\n"); mod = True; continue
            new_lines.append(l)

        if not has_fr: new_lines.append("cgi.force_redirect = 0\n"); mod = True
        if not has_fp: new_lines.append("cgi.fix_pathinfo = 1\n"); mod = True
        if mod:
            with open(php_ini_path, 'w') as f: f.writelines(new_lines)

    def _get_port_from_ini(self, php_ini_path: str, default_port: int = 9000) -> int:
        for key, value in self._iter_ini_directives(php_ini_path):
            if key == 'vyloserve_port':
                parsed_port = self._parse_int_directive(value)
                if parsed_port is not None:
                    return parsed_port
        return default_port

    def _update_apache_proxy_silent(self, port: int):
        try:
            if hasattr(self, 'api') and hasattr(self.api, 'apache'):
                self.api.apache.update_global_php_proxy(port)
        except Exception: pass

    @staticmethod
    def _find_fpm_pool_dir(short_ver: str) -> Optional[str]:
        pool_dirs = []
        if short_ver:
            pool_dirs.append(f"/etc/php/{short_ver}/fpm/pool.d")
        pool_dirs.extend(["/etc/php-fpm.d", "/etc/php/fpm/pool.d"])
        for pd in pool_dirs:
            if os.path.isdir(pd):
                return pd
        return None

    @staticmethod
    def _is_fpm_pool_needed(conf_file: str, pool_content: str) -> bool:
        if not os.path.exists(conf_file):
            return True
        try:
            with open(conf_file, 'r', encoding='utf-8') as f:
                return pool_content.strip() != f.read().strip()
        except Exception:
            return True

    def _ensure_vyloserve_fpm_pool(self, php_version: str) -> Optional[str]:
        if sys.platform == 'win32':
            return None
        from core.utils.system_utils import get_current_username, get_current_user_group
        user = get_current_username()
        group = get_current_user_group() or user

        digits = re.findall(r'\d+', php_version)
        short_ver = '.'.join(digits[:2]) if digits else ''

        target_pool_dir = self._find_fpm_pool_dir(short_ver)
        if not target_pool_dir:
            return None

        conf_file = os.path.join(target_pool_dir, "vyloserve.conf")
        sock_name = f"php{short_ver}-fpm-vyloserve.sock" if short_ver else "php-fpm-vyloserve.sock"
        sock_path = f"/run/php/{sock_name}"

        pool_content = (
            f"; VyloServe 1-Ownership Worker Pool\n"
            f"[vyloserve]\n"
            f"user = {user}\n"
            f"group = {group}\n"
            f"listen = {sock_path}\n"
            f"listen.owner = www-data\n"
            f"listen.group = www-data\n"
            f"listen.mode = 0660\n"
            f"pm = ondemand\n"
            f"pm.max_children = 10\n"
            f"pm.process_idle_timeout = 10s\n"
        )

        pkexec = shutil.which("pkexec")
        if self._is_fpm_pool_needed(conf_file, pool_content) and pkexec:
            self._write_vyloserve_fpm_pool(conf_file, pool_content, pkexec, short_ver)

        return sock_path

    def _write_vyloserve_fpm_pool(self, conf_file: str, pool_content: str, pkexec: str, short_ver: str):
        import tempfile
        temp_pool = os.path.join(tempfile.gettempdir(), f"vyloserve_pool_{os.getpid()}.conf")
        try:
            with open(temp_pool, 'w', encoding='utf-8') as f:
                f.write(pool_content)
            res = subprocess.run([pkexec, "cp", temp_pool, conf_file], capture_output=True, timeout=15)
            if res.returncode == 0:
                subprocess.run([pkexec, "chmod", "644", conf_file], capture_output=True, timeout=15)
                systemctl = shutil.which("systemctl")
                svc_name = f"php{short_ver}-fpm" if short_ver else "php-fpm"
                if systemctl:
                    subprocess.run([pkexec, systemctl, "reload", svc_name], capture_output=True, timeout=15)
        except Exception:
            pass
        finally:
            if os.path.exists(temp_pool):
                try: os.remove(temp_pool)
                except OSError: pass

    @staticmethod
    def _run_systemctl_action(systemctl: Optional[str], pkexec: Optional[str], action: str, svc: str) -> bool:
        if systemctl:
            res = subprocess.run([systemctl, action, svc], capture_output=True, timeout=15)
            if res.returncode == 0:
                return True
            if pkexec:
                res_pk = subprocess.run([pkexec, systemctl, action, svc], capture_output=True, timeout=15)
                if res_pk.returncode == 0:
                    return True
        return False

    def _toggle_system_php_service(self, enable: bool) -> bool:
        if sys.platform == 'win32':
            return False
        services = ['php-fpm']
        system_php = self._check_system_php()
        ver = system_php.get("version", "")
        if ver:
            short_ver = '.'.join(ver.split('.')[:2])
            services.insert(0, f"php{short_ver}-fpm")
        
        if enable:
            try:
                self._ensure_vyloserve_fpm_pool(ver or "system")
            except Exception:
                pass

        systemctl = shutil.which("systemctl")
        pkexec = shutil.which("pkexec")
        action = "start" if enable else "stop"
        for svc in services:
            if self._run_systemctl_action(systemctl, pkexec, action, svc):
                return True
        if not enable:
            subprocess.run(['pkill', '-f', 'php-fpm'], capture_output=True, timeout=15)
            return True
        return False

    def _start_system_php(self, version: str) -> dict:
        if self._toggle_system_php_service(True):
            self._log("backend.php.started", "success", {"version": version})
            if hasattr(self, 'api') and hasattr(self.api, 'emit_service_status'):
                self.api.emit_service_status('php', True)
            return {"status": "success", "message": "backend.php.started", "args": {"version": version}}
        php_cgi = shutil.which("php-cgi")
        if php_cgi:
            try:
                self.processes[version] = start_silent_process([php_cgi, "-b", "127.0.0.1:9000"])
                time.sleep(0.5)
                if self.processes[version].poll() is None:
                    self._log("backend.php.fastcgi_started", "success", {"version": version, "port": 9000})
                    return {"status": "success", "message": "backend.php.fastcgi_success"}
            except Exception:
                pass
        return {"status": "error", "message": "backend.php.cgi_failed", "args": {"port": 9000}}

    def start_php(self, version: str):
        target_dir, err = self._resolve_version_dir(version)
        if err:
            return err
        if version in self.processes and self.processes[version].poll() is None:
            return {"status": "error", "message": "backend.php.already_running", "args": {"version": version}}

        if not os.path.exists(target_dir):
            system_php = self._check_system_php()
            if system_php.get("exists") and (version == system_php.get("version") or version == "system"):
                return self._start_system_php(version)
            return {"status": "error", "message": "backend.php.binary_not_found"}
        
        exe_path = os.path.join(target_dir, "php-cgi.exe" if sys.platform == 'win32' else "php-cgi")
        if not os.path.exists(exe_path): return {"status": "error", "message": "backend.php.binary_not_found"}
        
        self.toggle_global_path(target_dir, enable=True)
        
        php_ini_path = os.path.join(target_dir, PHP_INI)
        port = self._get_port_from_ini(php_ini_path)

        self._verify_and_patch_ini(php_ini_path)
        php_env = os.environ.copy()
        php_env['PHP_FCGI_MAX_REQUESTS'] = '0'     

        try:
            self.processes[version] = start_silent_process([exe_path, "-b", f"127.0.0.1:{port}", "-c", php_ini_path], cwd=target_dir, env=php_env)
            time.sleep(0.5)
            
            if self.processes[version].poll() is not None:
                 return {"status": "error", "message": "backend.php.cgi_failed", "args": {"port": port}}
            
            self._update_apache_proxy_silent(port)
            
            self._log("backend.php.fastcgi_started", "success", {"version": version, "port": port})
            if hasattr(self, 'api') and hasattr(self.api, 'emit_service_status'):
                self.api.emit_service_status('php', True)
            return {"status": "success", "message": "backend.php.fastcgi_success"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _stop_system_php_instance(self, version: str) -> dict:
        self._toggle_system_php_service(False)
        if version in self.processes:
            proc = self.processes.pop(version, None)
            if proc and proc.poll() is None:
                kill_process_tree(proc.pid)
        self._log(MSG_PHP_STOPPED, "success", {"version": version})
        return {"status": "success", "message": MSG_PHP_STOPPED, "args": {"version": version}}

    def stop_php(self, version: str):
        target_dir, err = self._resolve_version_dir(version)
        if err:
            return err
        if not os.path.exists(target_dir):
            system_php = self._check_system_php()
            if system_php.get("exists") and (version == system_php.get("version") or version == "system"):
                return self._stop_system_php_instance(version)

        if version in self.processes:
            proc = self.processes.pop(version, None)
            if proc and proc.poll() is None:
                kill_process_tree(proc.pid)
            self.toggle_global_path(target_dir, enable=False)

        if hasattr(self, 'api') and hasattr(self.api, 'emit_service_status'):
            self.api.emit_service_status('php', self.check_is_running())
        return {"status": "success", "message": MSG_PHP_STOPPED, "args": {"version": version}}

    def _has_portable_versions(self) -> bool:
        if not os.path.exists(self.base_dir): return False
        return any(os.path.isdir(os.path.join(self.base_dir, d)) for d in os.listdir(self.base_dir))

    def get_installed_versions(self):
        versions = [d for d in os.listdir(self.base_dir) if os.path.isdir(os.path.join(self.base_dir, d))] if os.path.exists(self.base_dir) else []
        if not versions and sys.platform != 'win32':
            system_php = self._check_system_php()
            if system_php.get("exists") and system_php.get("version"):
                versions.append(system_php["version"])
        return versions

    def check_is_running(self):
        for v in tuple(self.processes):
            if self.processes[v].poll() is not None: self.processes.pop(v, None)
        if len(self.processes) > 0:
            return True
        if not self._has_portable_versions() and sys.platform != 'win32':
            system_php = self._check_system_php()
            if system_php.get("status") == "running":
                return True
        return False

    def _get_preferred_versions(self):
        dashboard_json = os.path.join(get_project_root(), 'data', 'dashboard.json')
        installed = self.get_installed_versions()
        if not installed: return []

        dashboard_data = read_json(dashboard_json, dict)
        selected = dashboard_data.get('selected_php', []) if isinstance(dashboard_data, dict) else []
        valid = [v for v in selected if v in installed]
        if valid: return valid
            
        return [max(installed, key=lambda v: [int(x) for x in re.findall(r'\d+', v)] if re.findall(r'\d+', v) else [0])]

    def start_all(self):
        targets = self._get_preferred_versions()
        if not targets: return {"status": "error", "message": "backend.php.none_installed"}
        success = sum(1 for v in targets if (v not in self.processes or self.processes[v].poll() is not None) and self.start_php(v).get('status') == 'success')
        if success > 0:
            if hasattr(self, 'api') and hasattr(self.api, 'emit_service_status'):
                self.api.emit_service_status('php', True)
            return {"status": "success", "message": "backend.php.multi_started", "args": {"count": success}}
        return {"status": "success", "message": "backend.php.already_running"} if self.check_is_running() else {"status": "error", "message": "backend.php.failed"}

    def stop_all(self):
        stopped = sum(1 for v in tuple(self.processes) if self.stop_php(v).get('status') == 'success')
        if stopped == 0 and not self._has_portable_versions() and sys.platform != 'win32':
            system_php = self._check_system_php()
            if system_php.get("exists") and system_php.get("status") == "running":
                if self.stop_php(system_php.get("version") or "system").get('status') == 'success':
                    stopped += 1
        if hasattr(self, 'api') and hasattr(self.api, 'emit_service_status'):
            self.api.emit_service_status('php', False)
        return {"status": "success", "message": "backend.php.multi_stopped", "args": {"count": stopped}}
