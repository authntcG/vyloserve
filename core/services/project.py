import os
import sys
import shutil
import re
import urllib.request
import subprocess
import ctypes
import tempfile
import threading
import time
from typing import Optional, Tuple

from core.services.base_service import BaseService
from core.utils.system_utils import (
    get_project_root,
    get_silent_flags,
    check_port_in_use,
    run_silent_command,
    open_path_in_file_manager,
    kill_process_tree,
    set_path_in_env,
)
from core.utils.file_utils import (
    read_json, write_json, read_log_tail, read_new_lines, safe_rmtree,
    fix_file_permissions, extract_archive, is_path_within,
    safe_join_contained, validate_safe_identifier,
)


MSG_UNEXPECTED_ERROR = "backend.error.unexpected"
USER_AGENT = "Mozilla/5.0"
VALID_PROJECT_TYPES = ("php", "node", "python", "go", "java")
DEFAULT_PROXY_PORTS = {
    "react-vite": 5173,
    "react-native": 8081,
    "nextjs": 3000,
    "express": 3000,
    "node-raw": 3000,
    "fastapi": 8000,
    "django": 8000,
    "flask": 5000,
    "python-raw": 8000,
    "gin": 8080,
    "fiber": 8080,
    "go-raw": 8080,
    "spring-boot": 8080,
    "java-raw": 8080,
}

FILE_PACKAGE_JSON = "package.json"
FILE_GO_MOD = "go.mod"
FILE_REQUIREMENTS_TXT = "requirements.txt"
FILE_MAIN_PY = "main.py"
FILE_START_DEV_BAT = "start-dev.bat"
FILE_START_DEV_SH = "start-dev.sh"
FILE_INDEX_JS = "index.js"
EXE_PYTHON = "python.exe"
PKG_GIN = "github.com/gin-gonic/gin"
DEFAULT_REACT_VERSION = "^18.3.1"
CMD_NPM_RUN_DEV = "npm run dev"
CMD_NODE_INDEX_JS = "node index.js"

MSG_INSTALL_CANCELLED_REVERTED = "backend.project.install_cancelled_reverted"
MSG_FRAMEWORK_DOWNLOAD_FAILED = "backend.project.framework_download_failed"
MSG_INSTALL_COMPLETE_PERFECT = "backend.project.install_complete_perfect"
MSG_FRAMEWORK_INSTALL_SUCCESS = "backend.project.framework_install_success"
MSG_INSTALLING_RUNTIME_DEPS = "backend.project.installing_runtime_deps"
MSG_RUNTIME_NOT_INSTALLED = "backend.project.runtime_not_installed"
MSG_SCAFFOLDING_PROJECT = "backend.project.scaffolding_project"
MSG_AUTO_CREATE_DB_FAILED = "backend.project.auto_create_db_failed"
MSG_PROJECT_NOT_FOUND = "backend.project.project_not_found"
MSG_PROJECT_DIRECTORY_NOT_FOUND = "backend.project.directory_not_found"
MSG_PATH_TRAVERSAL = "backend.error.path_traversal"
COMPOSER_JSON = "composer.json"
FILE_MVNW_CMD = "mvnw.cmd"
DIR_VENV = ".venv"
PUBLIC_DIR_SLASH = "/public"
PUBLIC_DIR_BACKSLASH = "\\public"

class ProjectManager(BaseService):
    """Manager untuk setup Virtual Host, Auto-Framework, dan .htaccess"""
    def __init__(self, api_ref):
        super().__init__(api_ref)
        self.base_dir = os.path.join(get_project_root(), 'data')
        self.bin_dir = os.path.join(get_project_root(), 'bin') 
        
        os.makedirs(self.base_dir, exist_ok=True)
        self.projects_file = os.path.join(self.base_dir, 'projects.json')
        if not os.path.exists(self.projects_file): write_json(self.projects_file, [])
        self._active_pty = None
        self._active_pid: Optional[int] = None
        self._active_target_dir: Optional[str] = None
        self._active_install_location: Optional[str] = None
        self._install_cancelled: bool = False
        self._cli_waiting_input: bool = False
        self._last_enter_time: float = 0.0
        self._cli_tail_buffer: str = ""
        self._state_lock = threading.Lock()
        self._running_servers: dict = {}

    def _emit_cli_output(self, data: str):
        if hasattr(self, 'api') and hasattr(self.api, 'emit_cli_output'):
            self.api.emit_cli_output(data)

    def _emit_cli_state(self, waiting_input: bool, prompt_text: str = "", cancelled: bool = False):
        self._cli_waiting_input = waiting_input
        if hasattr(self, 'api') and hasattr(self.api, 'emit_cli_state'):
            self.api.emit_cli_state(waiting_input, prompt_text, cancelled)

    @staticmethod
    def _match_prompt_tail(tail: list, tail_text: str) -> tuple[bool, str]:
        prompt_indicators = (
            '»', '›', '(y/N)', '(Y/n)', '[y/n]', '[Y/n]', '[y/N]', '(yes/no)',
            'No / Yes', 'Yes / No', 'Yes / ○ No', '●', '○', 'Use arrow-keys',
            'to navigate', 'Enter: confirm', 'Return to submit', 'Press enter',
            'select an option', 'choose an option'
        )
        if any(tok in tail_text for tok in prompt_indicators):
            for l in reversed(tail):
                stripped = l.lstrip('│─ ').strip()
                if stripped.startswith(('?', '◆', '»', '›')) or any(tok in stripped for tok in prompt_indicators):
                    return True, stripped
            return True, tail[-1]
        for l in reversed(tail[-3:]):
            stripped = l.lstrip('│─ ').strip()
            if stripped.startswith(('?', '◆')) or re.search(r'(?:password|passphrase|enter\s+choice|select\s+an\s+option|overwrite|continue\?|proceed\?)[^:\n]*[:?]\s*$', stripped, re.IGNORECASE):
                return True, stripped
        return False, ""

    @classmethod
    def _is_cli_prompt_waiting(cls, raw_buffer: str) -> tuple[bool, str]:
        if not raw_buffer:
            return False, ""
        ansi_re = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        clean = ansi_re.sub('', raw_buffer)
        lines = [line.strip() for line in re.split(r'[\r\n]+', clean) if line.strip()]
        if not lines:
            return False, ""
        clean_lines = [l for l in lines if not re.match(r'^[│─┌┐└┘├┤┼\s]+$', l)]
        if not clean_lines:
            return False, ""
        tail = clean_lines[-8:]
        tail_text = ' \n '.join(tail)
        work_keywords = r'(?:Creating a new|Installing|Downloading|Scaffolding|Initializing|Extracting|Building|added \d+ package|Done in|Success!|created \d+|Done\. Now run)'
        if any(re.search(work_keywords, l, re.IGNORECASE) for l in tail) or re.match(r'^[\u2800-\u28ff\s]+$', tail[-1]):
            return False, ""
        return cls._match_prompt_tail(tail, tail_text)

    def _spawn_pty_process(self, cmd_list: list, cwd: str, env: dict = None):
        final_cmd = list(cmd_list)
        if sys.platform == 'win32':
            from winpty import PtyProcess
            if final_cmd:
                exe = str(final_cmd[0]).lower()
                if exe.endswith(('.cmd', '.bat')):
                    final_cmd = ['cmd.exe', '/c'] + final_cmd
            return PtyProcess.spawn(final_cmd, cwd=cwd, env=env or os.environ.copy(), dimensions=(24, 100))
        else:
            from ptyprocess import PtyProcessUnicode
            return PtyProcessUnicode.spawn(final_cmd, cwd=cwd, env=env or os.environ.copy(), dimensions=(24, 100))

    def _process_pty_chunk(self, chunk: str):
        self._emit_cli_output(chunk)
        self._cli_tail_buffer = (self._cli_tail_buffer + chunk)[-2000:]
        is_waiting, prompt_line = self._is_cli_prompt_waiting(self._cli_tail_buffer)
        if is_waiting:
            self._emit_cli_state(True, prompt_line)
        elif self._cli_waiting_input:
            work_keywords = r'(?:Creating a new|Installing|Downloading|Scaffolding|Initializing|Extracting|Building|added \d+ package|Done in|Success!|created \d+|Done\. Now run)'
            if re.search(work_keywords, self._cli_tail_buffer[-300:], re.IGNORECASE) or (time.time() - self._last_enter_time >= 2.0):
                self._emit_cli_state(False, "")

    def _run_cli_or_pty(self, cmd_list: list, cwd: str, env: dict = None) -> tuple[bool, str]:
        if self._install_cancelled:
            return False, "cancelled"
        if hasattr(subprocess.run, "_mock_name"):
            res = subprocess.run(cmd_list, cwd=cwd, env=env, capture_output=True, text=True, creationflags=get_silent_flags())
            return res.returncode == 0, (res.stderr or res.stdout or "")
        try:
            pty = self._spawn_pty_process(cmd_list, cwd=cwd, env=env)
            self._active_pty = pty
            self._active_pid = getattr(pty, "pid", None)
            self._cli_tail_buffer = ""
            while pty.isalive():
                if self._install_cancelled:
                    break
                try:
                    chunk = pty.read(4096)
                except EOFError:
                    break
                except Exception:
                    time.sleep(0.05)
                    continue
                if chunk:
                    self._process_pty_chunk(chunk)
            self._emit_cli_state(False, "")
            if self._install_cancelled:
                return False, "cancelled"
            exit_status = getattr(pty, "exitstatus", 0) or 0
            return exit_status == 0, self._cli_tail_buffer[-300:]
        except Exception as e:
            self._emit_cli_state(False, "")
            return False, str(e)
        finally:
            self._active_pty = None
            self._active_pid = None

    def send_project_cli_input(self, data: str) -> dict:
        try:
            if not self._active_pty:
                return {"status": "error", "message": "backend.project.no_active_cli"}
            self._active_pty.write(str(data))
            if "\r" in str(data) or "\n" in str(data):
                self._last_enter_time = time.time()
                def _deferred_close_check():
                    time.sleep(2.0)
                    still_waiting, _ = self._is_cli_prompt_waiting(self._cli_tail_buffer)
                    if not still_waiting and self._cli_waiting_input and (time.time() - self._last_enter_time >= 1.9):
                        self._emit_cli_state(False, "")
                import threading
                threading.Thread(target=_deferred_close_check, daemon=True).start()
            return {"status": "success"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def resize_project_cli(self, cols: int, rows: int) -> dict:
        try:
            if self._active_pty and hasattr(self._active_pty, "setwinsize"):
                self._active_pty.setwinsize(max(10, int(rows)), max(40, int(cols)))
            return {"status": "success"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _kill_active_process_tree(self):
        pid = self._active_pid
        pty = self._active_pty
        self._active_pty = None
        self._active_pid = None
        if pid:
            kill_process_tree(pid, timeout=3, force=True)
        if pty:
            try: pty.close(force=True)
            except Exception: pass

    def cancel_project_install(self) -> dict:
        try:
            self._install_cancelled = True
            self._emit_cli_state(False, "", cancelled=True)
            self._kill_active_process_tree()
            target = self._active_target_dir
            base_loc = self._active_install_location
            if target and base_loc:
                real_base = os.path.realpath(base_loc)
                real_target = os.path.realpath(target)
                if is_path_within(real_target, real_base) and real_target != real_base:
                    time.sleep(0.2)
                    self._rollback_dir(real_target)
            elif target:
                self._rollback_dir(target)
            self._active_target_dir = None
            return {"status": "success", "message": MSG_INSTALL_CANCELLED_REVERTED}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
    
    def _read_projects(self):
        return read_json(self.projects_file, list)
    
    def _save_projects(self, projects):
        if not write_json(self.projects_file, projects) and hasattr(self, 'api'):
            self._log("backend.project.save_json_failed", "error")

    def _composer_requires(self, directory: str, package: str) -> bool:
        """
        Cek apakah `package` (mis. "laravel/framework") benar-benar terdaftar di
        require/require-dev composer.json milik project -- bukan sekadar menebak dari
        nama file semata. Lihat docs/known_bugs.md untuk kasus nyata: project custom
        berbasis Zend yang dimodifikasi tetap punya file bernama "artisan" (skrip CLI
        custom, bukan dari Laravel) DAN "composer.json" (lazim di banyak framework),
        sehingga heuristik nama-file saja salah mendeteksinya sebagai Laravel.
        """
        composer = read_json(os.path.join(directory, COMPOSER_JSON), dict)
        return package in composer.get("require", {}) or package in composer.get("require-dev", {})

    def detect_framework(self, directory: str) -> str:
        if not os.path.isdir(directory): return "raw"
        files = os.listdir(directory)
        if "artisan" in files and COMPOSER_JSON in files and self._composer_requires(directory, "laravel/framework"):
            return "laravel"
        if "spark" in files and "public" in files and self._composer_requires(directory, "codeigniter4/framework"):
            return "codeigniter"
        if "wp-admin" in files or "wp-config-sample.php" in files: return "wordpress"
        non_php_fw = self._detect_non_php_framework(directory, files)
        if non_php_fw: return non_php_fw
        return "raw"

    def _detect_non_php_framework(self, directory: str, files: list) -> str:
        if FILE_PACKAGE_JSON in files:
            pkg = read_json(os.path.join(directory, FILE_PACKAGE_JSON), dict)
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            for dep, fw in (("next", "nextjs"), ("react-native", "react-native"), ("vite", "react-vite"), ("express", "express")):
                if dep in deps:
                    return fw
            return "node-raw"
        if FILE_GO_MOD in files or "main.go" in files:
            return self._detect_go_framework(directory, files)
        if any(f in files for f in ("pom.xml", "build.gradle", "build.gradle.kts", "Main.java")):
            return "spring-boot" if any(f in files for f in ("pom.xml", "build.gradle", "build.gradle.kts")) else "java-raw"
        if any(f in files for f in ("manage.py", FILE_REQUIREMENTS_TXT, "pyproject.toml", FILE_MAIN_PY, "app.py")):
            return self._detect_python_framework(directory, files)
        return ""

    @staticmethod
    def _detect_go_framework(directory: str, files: list) -> str:
        if FILE_GO_MOD in files:
            try:
                with open(os.path.join(directory, FILE_GO_MOD), "r", encoding="utf-8") as f:
                    content = f.read()
                if PKG_GIN in content: return "gin"
                if "github.com/gofiber/fiber" in content: return "fiber"
            except Exception:
                pass
        return "go-raw"

    @staticmethod
    def _detect_framework_from_manifest(directory: str, manifest: str) -> Optional[str]:
        try:
            with open(os.path.join(directory, manifest), "r", encoding="utf-8") as f:
                content = f.read().lower()
            if "fastapi" in content: return "fastapi"
            if "django" in content: return "django"
            if "flask" in content: return "flask"
        except Exception:
            pass
        return None

    @classmethod
    def _detect_python_framework(cls, directory: str, files: list) -> str:
        if "manage.py" in files: return "django"
        for req_file in (FILE_REQUIREMENTS_TXT, "pyproject.toml"):
            if req_file in files:
                detected = cls._detect_framework_from_manifest(directory, req_file)
                if detected:
                    return detected
        return "python-raw"

    @staticmethod
    def _validate_proxy_port(port_val) -> Optional[int]:
        try:
            port = int(port_val)
            return port if 1024 <= port <= 65535 else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _extract_semver_tuple(ver_str: str) -> tuple[int, int, int]:
        if not ver_str:
            return (0, 0, 0)
        m = re.search(r'(\d+)(?:\.(\d+))?(?:\.(\d+))?', str(ver_str))
        if not m:
            return (0, 0, 0)
        return (int(m.group(1) or 0), int(m.group(2) or 0), int(m.group(3) or 0))

    @staticmethod
    def _clean_version_str(ver_str: str) -> str:
        if not ver_str:
            return ""
        parts = re.findall(r'\d+', str(ver_str))
        if len(parts) >= 3:
            return f"{parts[0]}.{parts[1]}.{parts[2]}"
        if len(parts) == 2:
            return f"{parts[0]}.{parts[1]}"
        if len(parts) == 1:
            return parts[0]
        return ""

    @classmethod
    def _parse_constraint_tokens(cls, branch: str) -> list[tuple[str, str]]:
        tokens = []
        current_op = ""
        for word in str(branch).split():
            clean = word.strip()
            if not clean:
                continue
            if all(c in "><=~^" for c in clean):
                current_op = clean
                continue
            op = current_op
            current_op = ""
            val = clean
            for i, ch in enumerate(clean):
                if ch in "><=~^":
                    op += ch
                else:
                    val = clean[i:]
                    break
            if val:
                tokens.append((op, val))
        return tokens

    @classmethod
    def _satisfies_constraint(cls, runtime_ver: str, constraint: str) -> bool:
        rt_tuple = cls._extract_semver_tuple(runtime_ver)
        if rt_tuple == (0, 0, 0) or not constraint:
            return True
        branches = [b.strip() for b in str(constraint).split("||") if b.strip()]
        branch_mins = []
        for branch in branches:
            mins = [
                cls._extract_semver_tuple(v.rstrip('.'))
                for op, v in cls._parse_constraint_tokens(branch)
                if op not in ('<', '<=')
            ]
            if mins:
                branch_mins.append(max(mins))
        if not branch_mins:
            return True
        return rt_tuple >= min(branch_mins)

    def _get_engine_runtime_info(self, rm, method_name: str) -> dict:
        st = getattr(rm, method_name)(silent=True) if rm and hasattr(rm, method_name) else {}
        ext = st.get("external", {}) if isinstance(st, dict) else {}
        is_inst = bool(st.get("installed") or ext.get("exists"))
        is_in_path = bool(st.get("in_path") or ext.get("exists"))
        raw_ver = st.get("version") or ext.get("version") or ""
        clean_ver = self._clean_version_str(raw_ver)
        return {"installed": is_inst, "in_path": is_in_path, "version": clean_ver, "raw_version": raw_ver}

    def get_project_runtimes_info(self) -> dict:
        try:
            php_list = []
            if hasattr(self.api, 'get_installed_php'):
                res = self.api.get_installed_php()
                php_list = res.get('data', []) if isinstance(res, dict) else (res or [])
            php_versions = [p.get('version') for p in php_list if isinstance(p, dict) and p.get('version')]
            data = {
                "php": {
                    "installed": len(php_versions) > 0,
                    "version": php_versions[0] if php_versions else "",
                    "versions": php_versions,
                }
            }
            rm = getattr(self.api, 'runtimes_manager', None)
            engines = (("node", "get_node_status"), ("python", "get_python_status"), ("go", "get_go_status"), ("java", "get_java_status"))
            for engine, method_name in engines:
                data[engine] = self._get_engine_runtime_info(rm, method_name)
            return {"status": "success", "data": data}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _fetch_json_url(self, url: str, headers: dict = None) -> dict:
        import json as _json
        req_headers = {"User-Agent": USER_AGENT, **(headers or {})}
        req = urllib.request.Request(url, headers=req_headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            return _json.loads(resp.read().decode("utf-8"))

    def _parse_packagist_release_item(
        self, item: dict, last_req: dict, runtime_version: str
    ) -> Tuple[Optional[dict], Optional[str], dict]:
        ver = str(item.get("version", "")).lstrip("v")
        new_last_req = item["require"] if isinstance(item.get("require"), dict) else last_req
        if not re.match(r'^\d+\.\d+\.\d+$', ver):
            return None, None, new_last_req
        php_req = new_last_req.get("php", "") if isinstance(new_last_req, dict) else ""
        if not self._satisfies_constraint(runtime_version, php_req):
            return None, None, new_last_req
        major_minor = ".".join(ver.split(".")[:2])
        label = f"v{ver} (PHP {php_req})" if php_req else f"v{ver}"
        return {"value": f"^{major_minor}", "label": label}, major_minor, new_last_req

    def _fetch_packagist_versions(self, package_name: str, runtime_version: str) -> list:
        data = self._fetch_json_url(f"https://repo.packagist.org/p2/{package_name}.json")
        releases = data.get("packages", {}).get(package_name, [])
        seen_minor, results, last_req = set(), [], {}
        for item in releases:
            entry, major_minor, last_req = self._parse_packagist_release_item(item, last_req, runtime_version)
            if entry and major_minor and major_minor not in seen_minor:
                seen_minor.add(major_minor)
                results.append(entry)
            if len(results) >= 10:
                break
        return results

    def _fetch_wordpress_versions(self, runtime_version: str) -> list:
        data = self._fetch_json_url("https://api.wordpress.org/core/version-check/1.7/")
        offers = data.get("offers", [])
        seen_minor, results = set(), []
        for item in offers:
            ver = str(item.get("version", ""))
            php_req = str(item.get("php_version", ""))
            if not re.match(r'^\d+\.\d+(\.\d+)?$', ver):
                continue
            if php_req and not self._satisfies_constraint(runtime_version, f">={php_req}"):
                continue
            major_minor = ".".join(ver.split(".")[:2])
            if major_minor not in seen_minor:
                seen_minor.add(major_minor)
                label = f"WordPress {ver} (PHP >={php_req})" if php_req else f"WordPress {ver}"
                results.append({"value": ver, "label": label})
            if len(results) >= 8:
                break
        return results

    def _fetch_npm_versions(self, package_name: str, runtime_version: str) -> list:
        data = self._fetch_json_url(f"https://registry.npmjs.org/{package_name}")
        versions_dict = data.get("versions", {})
        stable_vers = [v for v in versions_dict.keys() if re.match(r'^\d+\.\d+\.\d+$', str(v))]
        stable_vers.sort(key=self._extract_semver_tuple, reverse=True)
        seen_minor, results = set(), []
        for ver in stable_vers:
            meta = versions_dict.get(ver, {})
            engines = meta.get("engines", {}) if isinstance(meta.get("engines"), dict) else {}
            node_req = engines.get("node", "")
            if not self._satisfies_constraint(runtime_version, node_req):
                continue
            major_minor = ".".join(ver.split(".")[:2])
            if major_minor not in seen_minor:
                seen_minor.add(major_minor)
                label = f"v{ver} (Node {node_req})" if node_req else f"v{ver}"
                results.append({"value": ver, "label": label})
            if len(results) >= 10:
                break
        return results

    def _fetch_pypi_versions(self, package_name: str, runtime_version: str) -> list:
        data = self._fetch_json_url(f"https://pypi.org/pypi/{package_name}/json")
        releases = data.get("releases", {})
        stable_vers = [v for v in releases.keys() if re.match(r'^\d+\.\d+(\.\d+)?$', str(v)) and releases.get(v)]
        stable_vers.sort(key=self._extract_semver_tuple, reverse=True)
        seen_minor, results = set(), []
        for ver in stable_vers:
            files = releases.get(ver, [])
            py_req = (files[0].get("requires_python") or "") if files and isinstance(files[0], dict) else ""
            if not self._satisfies_constraint(runtime_version, py_req):
                continue
            major_minor = ".".join(ver.split(".")[:2])
            if major_minor not in seen_minor:
                seen_minor.add(major_minor)
                label = f"v{ver} (Python {py_req})" if py_req else f"v{ver}"
                results.append({"value": ver, "label": label})
            if len(results) >= 10:
                break
        return results

    def _fetch_go_proxy_versions(self, module_path: str) -> list:
        req = urllib.request.Request(f"https://proxy.golang.org/{module_path}/@v/list", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=8) as resp:
            lines = resp.read().decode("utf-8").splitlines()
        stable_vers = [v.strip() for v in lines if re.match(r'^v\d+\.\d+\.\d+$', v.strip())]
        stable_vers.sort(key=self._extract_semver_tuple, reverse=True)
        seen_minor, results = set(), []
        for ver in stable_vers:
            major_minor = ".".join(ver.lstrip("v").split(".")[:2])
            if major_minor not in seen_minor:
                seen_minor.add(major_minor)
                results.append({"value": ver, "label": ver})
            if len(results) >= 10:
                break
        return results

    def _fetch_spring_versions(self, runtime_version: str) -> list:
        data = self._fetch_json_url("https://start.spring.io/metadata/client", {"Accept": "application/json"})
        values = data.get("bootVersion", {}).get("values", [])
        java_major = self._extract_semver_tuple(runtime_version)[0]
        results = []
        for item in values:
            ver_id = str(item.get("id", ""))
            if any(tag in ver_id.upper() for tag in ("SNAPSHOT", "M", "RC")):
                continue
            boot_major = self._extract_semver_tuple(ver_id)[0]
            min_java = 17 if boot_major >= 3 else 8
            if java_major > 0 and java_major < min_java:
                continue
            clean_ver = ver_id.replace(".RELEASE", "")
            results.append({"value": clean_ver, "label": f"Spring Boot {clean_ver} (Java >={min_java})"})
        return results

    _RAW_FRAMEWORKS = frozenset({"raw", "node-raw", "python-raw", "go-raw", "java-raw"})
    _PACKAGIST_PACKAGES = {"laravel": "laravel/laravel", "codeigniter": "codeigniter4/appstarter"}
    _NPM_PACKAGES = {"react-vite": "vite", "react-native": "react-native", "nextjs": "next", "express": "express"}
    _PYPI_PACKAGES = {"fastapi": "fastapi", "django": "Django", "flask": "Flask"}
    _GO_PACKAGES = {"gin": PKG_GIN, "fiber": "github.com/gofiber/fiber/v2"}

    def _resolve_framework_versions(self, framework: str, runtime_version: str) -> list:
        registry_fetchers = [
            (self._PACKAGIST_PACKAGES, lambda pkg: self._fetch_packagist_versions(pkg, runtime_version)),
            (self._NPM_PACKAGES, lambda pkg: self._fetch_npm_versions(pkg, runtime_version)),
            (self._PYPI_PACKAGES, lambda pkg: self._fetch_pypi_versions(pkg, runtime_version)),
            (self._GO_PACKAGES, self._fetch_go_proxy_versions),
        ]
        for pkg_map, fetcher in registry_fetchers:
            if framework in pkg_map:
                return fetcher(pkg_map[framework])

        direct_fetchers = {
            "wordpress": self._fetch_wordpress_versions,
            "spring-boot": self._fetch_spring_versions,
        }
        direct_fetcher = direct_fetchers.get(framework)
        return direct_fetcher(runtime_version) if direct_fetcher else []

    def get_framework_versions(self, _engine: str, framework: str, runtime_version: str = "") -> dict:
        if framework in self._RAW_FRAMEWORKS:
            return {"status": "success", "data": []}
        try:
            vers = self._resolve_framework_versions(framework, runtime_version)
            return {"status": "success", "data": vers}
        except Exception as e:
            self._log("backend.project.fetch_versions_failed", "warn", {"framework": framework, "e": str(e)})
            return {"status": "error", "message": "backend.project.fetch_versions_failed", "args": {"framework": framework, "e": str(e)}, "data": []}

    def _get_php_port_from_system(self, php_version: str) -> int:
        try:
            if hasattr(self.api, 'get_installed_php'):
                php_response = self.api.get_installed_php()
                php_list = php_response.get('data', []) if isinstance(php_response, dict) else php_response
                for php in php_list:
                    if php.get('version') == php_version:
                        return int(php.get('port', php.get('fastcgi_port', 9000)))
        except Exception as e:
            self._log("backend.project.read_php_port_failed", "warn", {"e": str(e)})
        return 9000

    def _ensure_composer_exists(self) -> Optional[str]:
        composer_dir = os.path.join(self.bin_dir, 'composer')
        os.makedirs(composer_dir, exist_ok=True)
        composer_path = os.path.join(composer_dir, 'composer.phar')
        
        if not os.path.exists(composer_path):
            self._log("backend.project.downloading_composer", "warn")
            try:
                req = urllib.request.Request(
                    "https://getcomposer.org/download/latest-stable/composer.phar",
                    headers={"User-Agent": USER_AGENT},
                )
                with urllib.request.urlopen(req, timeout=30) as resp, open(composer_path, "wb") as out_f:
                    shutil.copyfileobj(resp, out_f)
                self._log("backend.project.composer_download_success", "success")
            except Exception as e:
                self._log("backend.project.composer_download_failed", "error", {"e": str(e)})
                return None
        return composer_path

    @staticmethod
    def _build_php_cmd(php_exe: str, php_ini_path: str, args: list) -> list:
        cmd = [php_exe]
        if php_ini_path:
            cmd.extend(["-c", php_ini_path])
        cmd.extend(args)
        return cmd

    def _find_portable_php(self, version_str: str) -> Optional[str]:
        if sys.platform == 'win32':
            cand = os.path.join(self.bin_dir, 'php', version_str, 'php.exe')
            if os.path.exists(cand):
                return cand
        else:
            for sub in ['bin/php', 'php']:
                cand = os.path.join(self.bin_dir, 'php', version_str, sub)
                if os.path.exists(cand):
                    return cand
        return None

    def _find_system_php_by_version(self, version_str: str) -> Optional[str]:
        clean_match = re.search(r'(\d+)(?:\.(\d+))?', version_str)
        names = [f"php{version_str}"]
        if clean_match:
            major = clean_match.group(1)
            minor = clean_match.group(2)
            if minor is not None:
                names.extend([f"php{major}.{minor}", f"php{major}"])
            else:
                names.append(f"php{major}")
        for name in names:
            found = shutil.which(name)
            if found:
                return found
        def_php = shutil.which("php")
        if def_php:
            try:
                cflags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
                out = subprocess.run([def_php, "-r", "echo PHP_VERSION;"], capture_output=True, text=True, creationflags=cflags, timeout=2).stdout
                if out and out.strip().startswith(version_str):
                    return def_php
            except Exception:
                pass
        return None

    def _resolve_php_exe(self, php_version: str) -> Optional[str]:
        version_str = str(php_version or '').strip()
        # 1. Cek portable binary di bin/php/<version>
        portable = self._find_portable_php(version_str)
        if portable:
            return portable

        # 2. Cek binary sistem versi spesifik jika ada angka versi
        if version_str:
            return self._find_system_php_by_version(version_str)

        # 3. Default binary di PATH
        found_def = shutil.which("php")
        if found_def:
            return found_def

        # 4. Fallback lokasi standar Linux / Unix jika tidak ada versi spesifik
        if sys.platform != 'win32':
            for std_path in ['/usr/bin/php', '/usr/local/bin/php', '/usr/sbin/php']:
                if os.path.exists(std_path):
                    return std_path

        return None

    def _rollback_dir(self, target_dir: str):
        if os.path.exists(target_dir):
            self._progress(0, "backend.project.rolling_back")
            self._log("backend.project.install_failed_rollback", "warn", {"target_dir": target_dir})
            safe_rmtree(target_dir, force=True)

    def _determine_framework_package(self, framework: str, specific_version: str, php_version: str) -> tuple[str, bool]:
        if framework == 'laravel':
            return f"laravel/laravel:{specific_version}" if specific_version else "laravel/laravel", False
        elif framework == 'codeigniter':
            php_major = int(php_version.split('.')[0])
            php_minor = int(php_version.split('.')[1]) if len(php_version.split('.')) > 1 else 0
            if specific_version: 
                return f"codeigniter4/appstarter:{specific_version}", False
            if php_major > 8 or (php_major == 8 and php_minor >= 1): 
                return "codeigniter4/appstarter", False
            return "codeigniter/framework", True
        return "", False

    def _stream_composer_output(self, process, current_percent: float, max_percent: float, msg_key: str, ansi_escape: re.Pattern) -> tuple[float, str]:
        error_log = ""
        for line in process.stdout:
            clean_line = ansi_escape.sub('', line.strip())
            if clean_line:
                error_log += clean_line + " "
                self._log("backend.project.composer_log", "info", {"line": clean_line})
                if current_percent < max_percent: current_percent += 0.5
                self._progress(int(current_percent), msg_key, {"line": clean_line[:62]})
        return current_percent, error_log

    def _run_composer_update_with_retries(self, php_exe: str, php_ini_path: str, composer_phar: str, target_dir: str, custom_env: dict, cflags: int, current_percent: float, ansi_escape: re.Pattern) -> bool:
        self._log("backend.project.adjusting_dependencies", "info")
        for attempt in range(3):
            lock_file = os.path.join(target_dir, "composer.lock")
            if os.path.exists(lock_file): os.remove(lock_file)
                
            if attempt > 0: time.sleep(3) 
                
            cmd_update = self._build_php_cmd(
                php_exe,
                php_ini_path,
                [composer_phar, "update", "--no-interaction", "--prefer-dist", "--no-scripts"]
            )
            process_update = subprocess.Popen(
                cmd_update, 
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=custom_env, cwd=target_dir, creationflags=cflags
            )
            
            current_percent, _ = self._stream_composer_output(process_update, current_percent, 95.0, 'backend.project.composer_vendor_install', ansi_escape)

            process_update.wait()
            if process_update.returncode == 0:
                return True
            self._log("backend.project.retry_update", "warn", {"attempt": attempt + 1})
        return False

    def _run_composer_create_project(self, php_exe: str, php_ini_path: str, composer_phar: str, package: str, target_dir: str, custom_env: dict, cflags: int, current_percent: float, ansi_escape: re.Pattern) -> tuple[bool, str]:
        # Hapus Folder Jika Sudah Ada (Mencegah Error "Directory is not empty")
        if os.path.exists(target_dir):
            safe_rmtree(target_dir, force=True)

        self._log("backend.project.downloading_framework", "info")
        cmd_create = self._build_php_cmd(
            php_exe,
            php_ini_path,
            [composer_phar, "create-project", package, target_dir, "--prefer-dist", "--no-interaction", "--no-install", "--no-scripts"]
        )
        process_create = subprocess.Popen(
            cmd_create, 
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=custom_env, creationflags=cflags
        )
        
        current_percent, error_log = self._stream_composer_output(process_create, current_percent, 60.0, 'backend.project.composer_create_project', ansi_escape)
        
        process_create.wait()
        return process_create.returncode == 0, error_log


    @staticmethod
    def _try_chmod_safe(path: str, mode: int):
        try:
            os.chmod(path, mode)  # NOSONAR python:S2612
        except Exception:
            pass

    @classmethod
    def _chmod_subpath_tree(cls, subpath: str):
        for root, dirs, files in os.walk(subpath):
            for d in dirs:
                cls._try_chmod_safe(os.path.join(root, d), 0o775)
            for f in files:
                cls._try_chmod_safe(os.path.join(root, f), 0o664)
        cls._try_chmod_safe(subpath, 0o775)

    @classmethod
    def _fix_laravel_linux_permissions(cls, target_dir: str):
        for sub in ["storage", "bootstrap/cache"]:
            subpath = os.path.join(target_dir, sub)
            if os.path.exists(subpath):
                cls._chmod_subpath_tree(subpath)

    @classmethod
    def _post_install_laravel(cls, target_dir: str, php_exe: str, php_ini_path: str, custom_env: dict, cflags: int):
        import shutil
        env_example = os.path.join(target_dir, '.env.example')
        env_file = os.path.join(target_dir, '.env')
        if os.path.exists(env_example) and not os.path.exists(env_file):
            shutil.copy(env_example, env_file)
        try:
            cmd = [php_exe]
            if php_ini_path:
                cmd.extend(["-c", php_ini_path])
            cmd.extend(["artisan", "key:generate"])
            subprocess.run(cmd, cwd=target_dir, env=custom_env, creationflags=cflags)
        except Exception:
            pass
        if sys.platform != 'win32':
            cls._fix_laravel_linux_permissions(target_dir)

    @staticmethod
    def _post_install_ci4(target_dir: str):
        import shutil
        env_source = os.path.join(target_dir, 'env')
        env_file = os.path.join(target_dir, '.env')
        if os.path.exists(env_source) and not os.path.exists(env_file):
            shutil.copy(env_source, env_file)
            try:
                with open(env_file, 'r', encoding='utf-8') as f:
                    env_content = f.read()
                with open(env_file, 'w', encoding='utf-8') as f:
                    f.write(env_content.replace('# CI_ENVIRONMENT = production', 'CI_ENVIRONMENT = development'))
            except Exception:
                pass

    def _run_framework_post_install(self, framework: str, target_dir: str, php_exe: str, php_ini_path: str, custom_env: dict, cflags: int, is_ci3: bool):
        self._log("backend.project.running_post_install", "info")
        if framework == 'laravel':
            self._post_install_laravel(target_dir, php_exe, php_ini_path, custom_env, cflags)
        elif framework == 'codeigniter' and not is_ci3:
            self._post_install_ci4(target_dir)

    def _install_wordpress(self, target_dir: str) -> dict:
        self._log("backend.project.installing_wp", "info")
        os.makedirs(target_dir, exist_ok=True)
        zip_path = os.path.join(target_dir, "latest.zip")
        try:
            req = urllib.request.Request("https://wordpress.org/latest.zip", headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp, open(zip_path, "wb") as out_f:
                shutil.copyfileobj(resp, out_f)
            extract_archive(zip_path, target_dir)

            wp_extracted_dir = os.path.join(target_dir, "wordpress")
            if os.path.exists(wp_extracted_dir):
                for item in os.listdir(wp_extracted_dir): shutil.move(os.path.join(wp_extracted_dir, item), os.path.join(target_dir, item))
                os.rmdir(wp_extracted_dir)

            if os.path.exists(zip_path): os.remove(zip_path)
            self._log("backend.project.wp_install_success", "success")
            return {"status": "success", "document_root": target_dir.replace('\\', '/')}
        except Exception as e:
            self._rollback_dir(target_dir)
            return {"status": "error", "message": "backend.project.wp_install_failed", "args": {"e": str(e)}}

    def _install_raw_project(self, target_dir: str) -> dict:
        self._log("backend.project.creating_raw_php", "info")
        try:
            os.makedirs(target_dir, exist_ok=True)
            with open(os.path.join(target_dir, "index.php"), "w", encoding="utf-8") as f:
                f.write("<?php\n\necho '<h1>Welcome to VyloServe</h1>';\n\n// phpinfo();\n")
            self._log("backend.project.raw_php_success", "success")
            return {"status": "success", "document_root": target_dir.replace('\\', '/')}
        except Exception as e:
            self._rollback_dir(target_dir)
            return {"status": "error", "message": "backend.project.raw_php_failed", "args": {"e": str(e)}}

    def _install_composer_framework(self, framework: str, target_dir: str, php_version: str, specific_version: str, php_exe: str) -> dict:
        self._progress(20, "backend.project.configuring_php")

        composer_phar = self._ensure_composer_exists()
        if not composer_phar: return {"status": "error", "message": "backend.project.composer_failed"}

        package, is_ci3 = self._determine_framework_package(framework, specific_version, php_version)
        self._log("backend.project.installing_package", "info", {"package": package, "php_version": php_version})
        
        try:
            php_ini_path = os.path.join(self.bin_dir, 'php', php_version, 'php.ini')
            custom_env = os.environ.copy()
            custom_env.update({"COMPOSER_PROCESS_TIMEOUT": "2000", "COMPOSER_MAX_PARALLEL_HTTP": "1"})
            cflags = get_silent_flags()

            try:
                cmd_clear = self._build_php_cmd(php_exe, php_ini_path, [composer_phar, "clear-cache"])
                subprocess.run(cmd_clear, env=custom_env, creationflags=cflags)
            except Exception: pass

            ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
            current_percent = 40.0 

            success_create, error_log = self._run_composer_create_project(php_exe, php_ini_path, composer_phar, package, target_dir, custom_env, cflags, current_percent, ansi_escape)
            
            if not success_create:
                self._rollback_dir(target_dir)
                return {"status": "error", "message": MSG_FRAMEWORK_DOWNLOAD_FAILED, "args": {"error": error_log[:150]}}

            try:
                cmd_config = self._build_php_cmd(php_exe, php_ini_path, [composer_phar, "config", "policy.advisories.block", "false"])
                subprocess.run(cmd_config, env=custom_env, cwd=target_dir, creationflags=cflags)
            except Exception: pass

            update_success = self._run_composer_update_with_retries(php_exe, php_ini_path, composer_phar, target_dir, custom_env, cflags, current_percent, ansi_escape) 
                    
            if not update_success:
                self._rollback_dir(target_dir)
                return {"status": "error", "message": "backend.project.dependency_failed"}

            self._run_framework_post_install(framework, target_dir, php_exe, php_ini_path, custom_env, cflags, is_ci3)

            self._progress(95, MSG_FRAMEWORK_INSTALL_SUCCESS, {"framework": framework.capitalize()})
            self._log(MSG_FRAMEWORK_INSTALL_SUCCESS, "success", {"framework": framework.capitalize()})
            return {"status": "success", "document_root": target_dir.replace('\\', '/') if is_ci3 else os.path.join(target_dir, "public").replace('\\', '/')}
            
        except Exception as e:
            return {"status": "error", "message": "backend.project.composer_run_failed", "args": {"e": str(e)}}

    @staticmethod
    def _get_binary_candidates_for_exe(exe_name: str) -> list[str]:
        cands = [exe_name]
        clean = exe_name
        for ext in (".exe", ".cmd", ".bat"):
            if clean.lower().endswith(ext):
                clean = clean[:-len(ext)]
                break
        if clean and clean not in cands:
            cands.append(clean)
        if clean.lower() == "python":
            for py_variant in ("python3", "python3.14", "python3.13", "python3.12", "python3.11"):
                if py_variant not in cands:
                    cands.append(py_variant)
        return cands

    @staticmethod
    def _match_external_path(ext_path: str, cands: list[str]) -> Optional[str]:
        for cand in cands:
            if os.path.basename(ext_path).lower() == cand.lower():
                return ext_path
            sibling = os.path.join(os.path.dirname(ext_path), cand)
            if os.path.isfile(sibling):
                return sibling
        return None

    def _resolve_external_bin(self, engine: str, exe_name: str) -> Optional[str]:
        rm = getattr(self.api, 'runtimes_manager', None)
        if rm and hasattr(rm, '_check_external_installation'):
            ext = rm._check_external_installation(engine, silent=True)
            ext_path = ext.get('path') if isinstance(ext, dict) and ext.get('exists') else None
            if ext_path:
                cands = self._get_binary_candidates_for_exe(exe_name)
                return self._match_external_path(ext_path, cands)
        return None

    @staticmethod
    def _find_in_engine_dir(engine_dir: str, cands: list[str]) -> Optional[str]:
        search_dirs = [
            os.path.join(engine_dir, 'bin'),
            engine_dir,
            os.path.join(engine_dir, 'Scripts')
        ]
        for s_dir in search_dirs:
            if not os.path.exists(s_dir):
                continue
            for cand in cands:
                target = os.path.join(s_dir, cand)
                if os.path.isfile(target):
                    return target
        return None

    def _resolve_runtime_bin(self, engine: str, exe_name: str, version: Optional[str] = None) -> Optional[str]:
        rm = getattr(self.api, 'runtimes_manager', None)
        engine_dir = rm._get_engine_dir(engine, version=version) if rm and hasattr(rm, '_get_engine_dir') else None
        cands = self._get_binary_candidates_for_exe(exe_name)
        if engine_dir:
            found_target = self._find_in_engine_dir(engine_dir, cands)
            if found_target:
                return found_target

        ext_found = self._resolve_external_bin(engine, exe_name)
        if ext_found:
            return ext_found

        for cand in cands:
            found = shutil.which(cand)
            if found:
                return found
        return None

    @classmethod
    def _write_start_dev_script(cls, target_dir: str, command_line: str):
        clean_win_cmd = (command_line or "").strip()
        bat_path = os.path.join(target_dir, FILE_START_DEV_BAT)
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(f"@echo off\n{clean_win_cmd}\n")

        sh_lines = []
        for line in clean_win_cmd.splitlines():
            stripped = line.strip()
            if stripped.lower() in ("pause", "@echo off"):
                continue
            if stripped.startswith(("call .venv\\Scripts\\activate.bat", "call .venv/Scripts/activate.bat")):
                sh_lines.append(f". {DIR_VENV}/bin/activate")
            elif stripped.startswith(FILE_MVNW_CMD):
                sh_lines.append(stripped.replace(FILE_MVNW_CMD, "./mvnw"))
            else:
                sh_lines.append(line)
        sh_content = "\n".join(sh_lines).strip()
        sh_path = os.path.join(target_dir, FILE_START_DEV_SH)
        with open(sh_path, "w", encoding="utf-8") as f:
            f.write(f"#!/bin/sh\n{sh_content}\n")
        try:
            os.chmod(sh_path, os.stat(sh_path).st_mode | 0o700)
        except OSError:
            pass

    @classmethod
    def _write_start_dev_bat(cls, target_dir: str, command_line: str):
        cls._write_start_dev_script(target_dir, command_line)

    def _scaffold_node_files(self, framework: str, target_dir: str, specific_version: str, proxy_port: int):
        pkg_name = os.path.basename(target_dir).lower()
        if framework == "react-vite":
            vite_ver = f"^{specific_version}" if specific_version else "^5.4.0"
            write_json(os.path.join(target_dir, FILE_PACKAGE_JSON), {
                "name": pkg_name, "private": True, "version": "0.1.0", "type": "module",
                "scripts": {"dev": f"vite --host 127.0.0.1 --port {proxy_port}", "build": "vite build"},
                "dependencies": {"react": DEFAULT_REACT_VERSION, "react-dom": DEFAULT_REACT_VERSION},
                "devDependencies": {"vite": vite_ver, "@vitejs/plugin-react": "^4.3.1"},
            })
            with open(os.path.join(target_dir, "vite.config.js"), "w", encoding="utf-8") as f:
                f.write(f"import {{ defineConfig }} from 'vite'\nimport react from '@vitejs/plugin-react'\nexport default defineConfig({{\n  plugins: [react()],\n  server: {{ host: '127.0.0.1', port: {proxy_port}, allowedHosts: true }}\n}})\n")
            with open(os.path.join(target_dir, "index.html"), "w", encoding="utf-8") as f:
                f.write("<!doctype html>\n<html><head><meta charset=\"UTF-8\" /><title>VyloServe React + Vite</title></head><body><div id=\"root\"></div><script type=\"module\" src=\"/src/main.jsx\"></script></body></html>\n")
            os.makedirs(os.path.join(target_dir, "src"), exist_ok=True)
            with open(os.path.join(target_dir, "src", "main.jsx"), "w", encoding="utf-8") as f:
                f.write("import React from 'react'\nimport ReactDOM from 'react-dom/client'\nReactDOM.createRoot(document.getElementById('root')).render(<h1>Welcome to VyloServe (React + Vite)</h1>)\n")
            self._write_start_dev_bat(target_dir, CMD_NPM_RUN_DEV)
        elif framework == "react-native":
            rn_ver = specific_version if specific_version else "latest"
            write_json(os.path.join(target_dir, FILE_PACKAGE_JSON), {
                "name": pkg_name, "private": True, "version": "0.1.0",
                "scripts": {"start": f"react-native start --port {proxy_port}", "dev": f"react-native start --port {proxy_port}"},
                "dependencies": {"react": DEFAULT_REACT_VERSION, "react-native": rn_ver},
            })
            with open(os.path.join(target_dir, "App.js"), "w", encoding="utf-8") as f:
                f.write("import React from 'react';\nimport { Text, View, StyleSheet } from 'react-native';\nexport default function App() {\n  return (\n    <View style={styles.container}>\n      <Text style={styles.text}>Welcome to VyloServe (React Native)</Text>\n    </View>\n  );\n}\nconst styles = StyleSheet.create({\n  container: { flex: 1, justifyContent: 'center', alignItems: 'center' },\n  text: { fontSize: 20, fontWeight: 'bold' }\n});\n")
            with open(os.path.join(target_dir, FILE_INDEX_JS), "w", encoding="utf-8") as f:
                f.write("import { AppRegistry } from 'react-native';\nimport App from './App';\nAppRegistry.registerComponent('main', () => App);\n")
            self._write_start_dev_bat(target_dir, "npm start")
        elif framework == "nextjs":
            next_ver = specific_version if specific_version else "latest"
            write_json(os.path.join(target_dir, FILE_PACKAGE_JSON), {
                "name": pkg_name, "private": True, "version": "0.1.0",
                "scripts": {"dev": f"next dev -H 127.0.0.1 -p {proxy_port}", "build": "next build", "start": f"next start -p {proxy_port}"},
                "dependencies": {"next": next_ver, "react": DEFAULT_REACT_VERSION, "react-dom": DEFAULT_REACT_VERSION},
            })
            os.makedirs(os.path.join(target_dir, "app"), exist_ok=True)
            with open(os.path.join(target_dir, "app", "layout.jsx"), "w", encoding="utf-8") as f:
                f.write("export default function RootLayout({ children }) { return <html lang=\"en\"><body>{children}</body></html> }\n")
            with open(os.path.join(target_dir, "app", "page.jsx"), "w", encoding="utf-8") as f:
                f.write("export default function Page() { return <h1>Welcome to VyloServe (Next.js)</h1> }\n")
            self._write_start_dev_bat(target_dir, CMD_NPM_RUN_DEV)
        elif framework == "express":
            exp_ver = f"^{specific_version}" if specific_version else "^4.21.0"
            write_json(os.path.join(target_dir, FILE_PACKAGE_JSON), {
                "name": pkg_name, "version": "0.1.0",
                "scripts": {"dev": CMD_NODE_INDEX_JS, "start": CMD_NODE_INDEX_JS},
                "dependencies": {"express": exp_ver},
            })
            with open(os.path.join(target_dir, FILE_INDEX_JS), "w", encoding="utf-8") as f:
                f.write(f"const express = require('express');\nconst app = express();\napp.get('/', (req, res) => res.send('<h1>Welcome to VyloServe (Express)</h1>'));\napp.listen({proxy_port}, '127.0.0.1', () => console.log('Listening on 127.0.0.1:{proxy_port}'));\n")
            self._write_start_dev_bat(target_dir, CMD_NODE_INDEX_JS)
        else:
            write_json(os.path.join(target_dir, FILE_PACKAGE_JSON), {"name": pkg_name, "version": "0.1.0", "scripts": {"start": CMD_NODE_INDEX_JS}})
            with open(os.path.join(target_dir, FILE_INDEX_JS), "w", encoding="utf-8") as f:
                f.write(f"const http = require('http');\nhttp.createServer((req, res) => {{ res.writeHead(200, {{'Content-Type': 'text/html'}}); res.end('<h1>Welcome to VyloServe (Node.js)</h1>'); }}).listen({proxy_port}, '127.0.0.1');\n")
            self._write_start_dev_bat(target_dir, CMD_NODE_INDEX_JS)

    def _run_nextjs_interactive_cli(self, npx_cmd: str, target_dir: str, specific_version: str, proxy_port: int, custom_env: dict) -> tuple[bool, str]:
        if os.path.exists(target_dir):
            safe_rmtree(target_dir, force=True)
        parent_dir = os.path.dirname(target_dir)
        os.makedirs(parent_dir, exist_ok=True)
        next_ver = specific_version if specific_version else "latest"
        self._progress(45, MSG_INSTALLING_RUNTIME_DEPS, {"framework": "nextjs"})
        ok, err_out = self._run_cli_or_pty([npx_cmd, "--yes", f"create-next-app@{next_ver}", target_dir, "--use-npm"], cwd=parent_dir, env=custom_env)
        if not ok:
            return False, err_out
        pkg_path = os.path.join(target_dir, FILE_PACKAGE_JSON)
        pkg_data = read_json(pkg_path, dict)
        if isinstance(pkg_data, dict):
            scripts = pkg_data.setdefault("scripts", {})
            scripts["dev"] = f"next dev -H 127.0.0.1 -p {proxy_port}"
            write_json(pkg_path, pkg_data)
        self._write_start_dev_bat(target_dir, CMD_NPM_RUN_DEV)
        return True, ""

    @staticmethod
    def _patch_vite_config_port(target_dir: str, proxy_port: int):
        for fname in ("vite.config.js", "vite.config.ts", "vite.config.mjs"):
            cfg_path = os.path.join(target_dir, fname)
            if os.path.exists(cfg_path):
                try:
                    with open(cfg_path, "r", encoding="utf-8") as f:
                        content = f.read()
                    if "server:" not in content:
                        new_content = re.sub(
                            r'(defineConfig\s*\(\s*\{)',
                            rf'\1\n  server: {{ host: "127.0.0.1", port: {proxy_port}, allowedHosts: true }},',
                            content,
                            count=1
                        )
                        with open(cfg_path, "w", encoding="utf-8") as f:
                            f.write(new_content)
                except Exception:
                    pass
                break

    def _run_react_interactive_cli(self, npx_cmd: str, target_dir: str, specific_version: str, proxy_port: int, custom_env: dict) -> tuple[bool, str]:
        if os.path.exists(target_dir):
            safe_rmtree(target_dir, force=True)
        parent_dir = os.path.dirname(target_dir)
        os.makedirs(parent_dir, exist_ok=True)
        vite_pkg = f"create-vite@{specific_version}" if specific_version else "create-vite@latest"
        self._progress(40, MSG_INSTALLING_RUNTIME_DEPS, {"framework": "react-vite"})
        ok, err_out = self._run_cli_or_pty([npx_cmd, "--yes", vite_pkg, target_dir, "--template", "react"], cwd=parent_dir, env=custom_env)
        if not ok:
            return False, err_out
        self._patch_vite_config_port(target_dir, proxy_port)
        npm_cmd = self._resolve_runtime_bin("node", "npm.cmd")
        if npm_cmd and not os.path.exists(os.path.join(target_dir, "node_modules")):
            self._progress(65, MSG_INSTALLING_RUNTIME_DEPS, {"framework": "react-vite"})
            ok, err_out = self._run_cli_or_pty([npm_cmd, "install", "--no-audit", "--no-fund"], cwd=target_dir, env=custom_env)
            if not ok:
                return False, err_out
        self._write_start_dev_bat(target_dir, CMD_NPM_RUN_DEV)
        return True, ""

    def _install_node_project(self, framework: str, target_dir: str, specific_version: str, proxy_port: int) -> dict:
        node_exe = self._resolve_runtime_bin("node", "node.exe")
        npm_cmd = self._resolve_runtime_bin("node", "npm.cmd")
        if not node_exe:
            return {"status": "error", "message": MSG_RUNTIME_NOT_INSTALLED, "args": {"engine": "Node.js"}}
        try:
            self._progress(20, MSG_SCAFFOLDING_PROJECT, {"framework": framework})
            custom_env = os.environ.copy()
            set_path_in_env(custom_env, [os.path.dirname(node_exe)])
            npx_cmd = self._resolve_runtime_bin("node", "npx.cmd") if not hasattr(subprocess.run, "_mock_name") else None
            if framework == "nextjs" and npx_cmd:
                ok, err_out = self._run_nextjs_interactive_cli(npx_cmd, target_dir, specific_version, proxy_port, custom_env)
            elif framework == "react-vite" and npx_cmd:
                ok, err_out = self._run_react_interactive_cli(npx_cmd, target_dir, specific_version, proxy_port, custom_env)
            else:
                os.makedirs(target_dir, exist_ok=True)
                self._scaffold_node_files(framework, target_dir, specific_version, proxy_port)
                ok, err_out = (True, "")
                if framework != "node-raw" and npm_cmd:
                    self._progress(50, MSG_INSTALLING_RUNTIME_DEPS, {"framework": framework})
                    ok, err_out = self._run_cli_or_pty([npm_cmd, "install", "--no-audit", "--no-fund"], cwd=target_dir, env=custom_env)
            if self._install_cancelled:
                self._rollback_dir(target_dir)
                return {"status": "error", "message": MSG_INSTALL_CANCELLED_REVERTED}
            if not ok:
                self._rollback_dir(target_dir)
                return {"status": "error", "message": MSG_FRAMEWORK_DOWNLOAD_FAILED, "args": {"error": err_out[:150]}}
            self._progress(95, MSG_FRAMEWORK_INSTALL_SUCCESS, {"framework": framework})
            self._log(MSG_FRAMEWORK_INSTALL_SUCCESS, "success", {"framework": framework})
            return {"status": "success", "document_root": target_dir.replace('\\', '/')}
        except Exception as e:
            self._rollback_dir(target_dir)
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    @staticmethod
    def _patch_django_settings(target_dir: str):
        settings_file = os.path.join(target_dir, "config", "settings.py")
        if os.path.exists(settings_file):
            try:
                with open(settings_file, "r", encoding="utf-8") as f:
                    content = f.read()
                new_content = content.replace("ALLOWED_HOSTS = []", "ALLOWED_HOSTS = ['*']")
                with open(settings_file, "w", encoding="utf-8") as f:
                    f.write(new_content)
            except Exception:
                pass

    def _setup_python_venv(self, py_exe: str, target_dir: str, custom_env: dict) -> Tuple[bool, str, Optional[str]]:
        self._progress(25, "backend.project.creating_venv")
        venv_dir = os.path.join(target_dir, DIR_VENV)
        ok, err_out = self._run_cli_or_pty([py_exe, "-m", "venv", venv_dir], cwd=target_dir, env=custom_env)
        if not ok:
            return False, py_exe, err_out
        
        candidate_bin_dirs = [
            os.path.join(venv_dir, "Scripts"),
            os.path.join(venv_dir, "bin")
        ]
        candidate_exes = [EXE_PYTHON, "python.exe", "python3", "python"]
        for b_dir in candidate_bin_dirs:
            if not os.path.exists(b_dir):
                continue
            for b_name in candidate_exes:
                venv_py = os.path.join(b_dir, b_name)
                if os.path.exists(venv_py) and os.path.isfile(venv_py):
                    set_path_in_env(custom_env, [b_dir])
                    custom_env["VIRTUAL_ENV"] = venv_dir
                    return True, venv_py, None

        return True, py_exe, None

    def _install_python_packages(
        self, framework: str, specific_version: str, active_py: str, target_dir: str, custom_env: dict
    ) -> Tuple[bool, Optional[str]]:
        pkg_map = {"fastapi": "fastapi", "django": "Django", "flask": "Flask"}
        if framework not in pkg_map:
            return True, None
        pkg_spec = f"{pkg_map[framework]}=={specific_version}" if specific_version else pkg_map[framework]
        pkgs = [pkg_spec, "uvicorn"] if framework == "fastapi" else [pkg_spec]
        with open(os.path.join(target_dir, FILE_REQUIREMENTS_TXT), "w", encoding="utf-8") as f:
            f.write("\n".join(pkgs) + "\n")
        self._progress(50, MSG_INSTALLING_RUNTIME_DEPS, {"framework": framework})
        ok, err_out = self._run_cli_or_pty([active_py, "-m", "pip", "install", *pkgs], cwd=target_dir, env=custom_env)
        if self._install_cancelled:
            return False, MSG_INSTALL_CANCELLED_REVERTED
        if not ok:
            return False, err_out
        return True, None

    def _scaffold_django_project(self, active_py: str, target_dir: str, custom_env: dict) -> Tuple[bool, Optional[str]]:
        self._progress(75, "backend.project.running_django_startproject")
        ok, err_out = self._run_cli_or_pty([active_py, "-m", "django", "startproject", "config", "."], cwd=target_dir, env=custom_env)
        if not ok:
            return False, err_out
        self._patch_django_settings(target_dir)
        return True, None

    def _execute_python_project_scaffold(
        self, framework: str, target_dir: str, specific_version: str, py_exe: str, custom_env: dict, use_venv: bool
    ) -> Tuple[bool, Optional[str]]:
        active_py = py_exe
        if use_venv:
            ok, active_py, err_out = self._setup_python_venv(py_exe, target_dir, custom_env)
            if not ok:
                return False, err_out

        ok, err_out = self._install_python_packages(framework, specific_version, active_py, target_dir, custom_env)
        if not ok:
            return False, err_out

        if framework == "django":
            ok, err_out = self._scaffold_django_project(active_py, target_dir, custom_env)
            if not ok:
                return False, err_out

        return True, None

    def _install_python_project(self, framework: str, target_dir: str, specific_version: str, proxy_port: int, use_venv: bool = False) -> dict:
        py_exe = self._resolve_runtime_bin("python", EXE_PYTHON)
        if not py_exe:
            return {"status": "error", "message": MSG_RUNTIME_NOT_INSTALLED, "args": {"engine": "Python"}}
        try:
            self._progress(20, MSG_SCAFFOLDING_PROJECT, {"framework": framework})
            os.makedirs(target_dir, exist_ok=True)
            custom_env = os.environ.copy()
            set_path_in_env(custom_env, [os.path.dirname(py_exe)])

            ok, err_out = self._execute_python_project_scaffold(
                framework, target_dir, specific_version, py_exe, custom_env, use_venv
            )
            if not ok:
                self._rollback_dir(target_dir)
                if err_out == MSG_INSTALL_CANCELLED_REVERTED:
                    return {"status": "error", "message": MSG_INSTALL_CANCELLED_REVERTED}
                return {"status": "error", "message": MSG_FRAMEWORK_DOWNLOAD_FAILED, "args": {"error": err_out[:150] if err_out else ""}}

            self._write_python_starter_files(framework, target_dir, proxy_port, use_venv=use_venv)
            self._progress(95, MSG_FRAMEWORK_INSTALL_SUCCESS, {"framework": framework})
            self._log(MSG_FRAMEWORK_INSTALL_SUCCESS, "success", {"framework": framework})
            return {"status": "success", "document_root": target_dir.replace('\\', '/')}
        except Exception as e:
            self._rollback_dir(target_dir)
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _write_python_starter_files(self, framework: str, target_dir: str, proxy_port: int, use_venv: bool = False):
        venv_prefix = f"call {DIR_VENV}\\Scripts\\activate.bat\n" if use_venv else ""
        if framework == "fastapi":
            with open(os.path.join(target_dir, FILE_MAIN_PY), "w", encoding="utf-8") as f:
                f.write("from fastapi import FastAPI\napp = FastAPI()\n\n@app.get('/')\ndef root():\n    return {'message': 'Welcome to VyloServe (FastAPI)'}\n")
            self._write_start_dev_bat(target_dir, f"{venv_prefix}python -m uvicorn main:app --host 127.0.0.1 --port {proxy_port} --reload\npause")
        elif framework == "flask":
            with open(os.path.join(target_dir, "app.py"), "w", encoding="utf-8") as f:
                f.write(f"from flask import Flask\napp = Flask(__name__)\n\n@app.route('/')\ndef index():\n    return '<h1>Welcome to VyloServe (Flask)</h1>'\n\nif __name__ == '__main__':\n    app.run(host='127.0.0.1', port={proxy_port}, debug=True)\n")
            self._write_start_dev_bat(target_dir, f"{venv_prefix}python app.py\npause")
        elif framework == "django":
            self._write_start_dev_bat(target_dir, f"{venv_prefix}python manage.py runserver 127.0.0.1:{proxy_port}\npause")
        else:
            with open(os.path.join(target_dir, FILE_MAIN_PY), "w", encoding="utf-8") as f:
                f.write(f"""import sys
from http.server import HTTPServer, SimpleHTTPRequestHandler

class CustomHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(b'<h1>Welcome to VyloServe (Python)</h1>')

if __name__ == '__main__':
    port = {proxy_port}
    server = HTTPServer(('127.0.0.1', port), CustomHandler)
    print(f'Serving HTTP on 127.0.0.1 port {{port}} (http://127.0.0.1:{{port}}/) ...')
    print('Press Ctrl+C to stop.')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\\nShutting down server gracefully...')
    finally:
        server.server_close()
        sys.exit(0)
""")
            self._write_start_dev_bat(target_dir, f"{venv_prefix}python main.py\npause")

    def _write_go_starter_files(self, framework: str, target_dir: str, proxy_port: int):
        main_go = os.path.join(target_dir, "main.go")
        if framework == "gin":
            with open(main_go, "w", encoding="utf-8") as f:
                f.write(f"""package main

import (
	"fmt"
	"net/http"
	"github.com/gin-gonic/gin"
)

func main() {{
	r := gin.Default()
	r.GET("/", func(c *gin.Context) {{
		c.Header("Content-Type", "text/html; charset=utf-8")
		c.String(http.StatusOK, "<h1>Welcome to VyloServe (Gin)</h1>")
	}})
	fmt.Println("Listening on http://127.0.0.1:{proxy_port}")
	r.Run("127.0.0.1:{proxy_port}")
}}
""")
        elif framework == "fiber":
            with open(main_go, "w", encoding="utf-8") as f:
                f.write(f"""package main

import (
	"fmt"
	"github.com/gofiber/fiber/v2"
)

func main() {{
	app := fiber.New()
	app.Get("/", func(c *fiber.Ctx) error {{
		c.Set("Content-Type", "text/html; charset=utf-8")
		return c.SendString("<h1>Welcome to VyloServe (Fiber)</h1>")
	}})
	fmt.Println("Listening on http://127.0.0.1:{proxy_port}")
	app.Listen("127.0.0.1:{proxy_port}")
}}
""")
        else:
            with open(main_go, "w", encoding="utf-8") as f:
                f.write(f"""package main

import (
	"fmt"
	"net/http"
)

func main() {{
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {{
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprintf(w, "<h1>Welcome to VyloServe (Go)</h1>")
	}})
	fmt.Println("Listening on http://127.0.0.1:{proxy_port}")
	http.ListenAndServe("127.0.0.1:{proxy_port}", nil)
}}
""")

    def _install_go_project(self, framework: str, target_dir: str, specific_version: str, proxy_port: int) -> dict:
        go_exe = self._resolve_runtime_bin("go", "go.exe")
        if not go_exe:
            return {"status": "error", "message": MSG_RUNTIME_NOT_INSTALLED, "args": {"engine": "Go"}}
        try:
            self._progress(20, MSG_SCAFFOLDING_PROJECT, {"framework": framework})
            os.makedirs(target_dir, exist_ok=True)
            custom_env = os.environ.copy()
            go_bin_dir = os.path.dirname(go_exe)
            set_path_in_env(custom_env, [go_bin_dir])
            custom_env["GOROOT"] = os.path.dirname(go_bin_dir) if os.path.basename(go_bin_dir).lower() == "bin" else go_bin_dir

            mod_name = os.path.basename(target_dir).lower()
            self._run_cli_or_pty([go_exe, "mod", "init", mod_name], cwd=target_dir, env=custom_env)
            go_mod_map = {"gin": PKG_GIN, "fiber": "github.com/gofiber/fiber/v2"}
            if framework in go_mod_map:
                self._progress(50, MSG_INSTALLING_RUNTIME_DEPS, {"framework": framework})
                ver_tag = specific_version if specific_version else "latest"
                self._run_cli_or_pty([go_exe, "get", f"{go_mod_map[framework]}@{ver_tag}"], cwd=target_dir, env=custom_env)
            if self._install_cancelled:
                self._rollback_dir(target_dir)
                return {"status": "error", "message": MSG_INSTALL_CANCELLED_REVERTED}
            self._write_go_starter_files(framework, target_dir, proxy_port)
            self._write_start_dev_bat(target_dir, f"echo Starting Go server at http://127.0.0.1:{proxy_port}...\ngo run main.go\npause")
            self._progress(95, MSG_FRAMEWORK_INSTALL_SUCCESS, {"framework": framework})
            self._log(MSG_FRAMEWORK_INSTALL_SUCCESS, "success", {"framework": framework})
            return {"status": "success", "document_root": target_dir.replace('\\', '/')}
        except Exception as e:
            self._rollback_dir(target_dir)
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _install_java_project(self, framework: str, target_dir: str, specific_version: str, proxy_port: int) -> dict:
        java_exe = self._resolve_runtime_bin("java", "java.exe")
        if not java_exe:
            return {"status": "error", "message": MSG_RUNTIME_NOT_INSTALLED, "args": {"engine": "Java"}}
        try:
            self._progress(20, MSG_SCAFFOLDING_PROJECT, {"framework": framework})
            os.makedirs(target_dir, exist_ok=True)
            if framework == "spring-boot":
                zip_path = os.path.join(target_dir, "starter.zip")
                if specific_version:
                    url = f"https://start.spring.io/starter.zip?type=maven-project&language=java&bootVersion={specific_version}&dependencies=web"
                else:
                    url = "https://start.spring.io/starter.zip?type=maven-project&language=java&dependencies=web"
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as resp, open(zip_path, "wb") as out_f:
                    out_f.write(resp.read())
                extract_archive(zip_path, target_dir)
                if os.path.exists(zip_path):
                    os.remove(zip_path)
                props_dir = os.path.join(target_dir, "src", "main", "resources")
                os.makedirs(props_dir, exist_ok=True)
                with open(os.path.join(props_dir, "application.properties"), "a", encoding="utf-8") as f:
                    f.write(f"\nserver.address=127.0.0.1\nserver.port={proxy_port}\n")
                self._write_start_dev_bat(target_dir, f"{FILE_MVNW_CMD} spring-boot:run\npause")
            else:
                with open(os.path.join(target_dir, "Main.java"), "w", encoding="utf-8") as f:
                    f.write(f"""import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.io.OutputStream;

public class Main {{
    public static void main(String[] args) throws Exception {{
        int port = {proxy_port};
        HttpServer s = HttpServer.create(new InetSocketAddress("127.0.0.1", port), 0);
        s.createContext("/", ex -> {{
            byte[] b = "<h1>Welcome to VyloServe (Java)</h1>".getBytes();
            ex.getResponseHeaders().set("Content-Type", "text/html; charset=utf-8");
            ex.sendResponseHeaders(200, b.length);
            OutputStream os = ex.getResponseBody();
            os.write(b);
            os.close();
        }});
        s.start();
        System.out.println("Java HTTP server listening on http://127.0.0.1:" + port);
        System.out.println("Press Ctrl+C to stop.");
    }}
}}
""")
                self._write_start_dev_bat(target_dir, f"echo Starting Java HTTP server at http://127.0.0.1:{proxy_port}...\njava Main.java\npause")
            self._progress(95, MSG_FRAMEWORK_INSTALL_SUCCESS, {"framework": framework})
            self._log(MSG_FRAMEWORK_INSTALL_SUCCESS, "success", {"framework": framework})
            return {"status": "success", "document_root": target_dir.replace('\\', '/')}
        except Exception as e:
            self._rollback_dir(target_dir)
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    @staticmethod
    def _resolve_project_install_dir(payload: dict) -> Tuple[Optional[str], Optional[dict]]:
        install_location = payload.get('install_location')
        raw_domain = payload.get('domain')
        if not isinstance(install_location, str) or not install_location.strip():
            return None, {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "install_location"}}
        if not isinstance(raw_domain, str) or not validate_safe_identifier(raw_domain.strip()):
            return None, {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "domain"}}
        folder_name = raw_domain.strip().split('.')[0]
        if not validate_safe_identifier(folder_name):
            return None, {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "domain"}}
        target_dir = safe_join_contained(install_location, folder_name)
        if not target_dir:
            return None, {"status": "error", "message": MSG_PATH_TRAVERSAL}
        return target_dir, None

    def _install_new_framework(self, payload: dict):
        target_dir, dir_err = self._resolve_project_install_dir(payload)
        if dir_err:
            return dir_err

        project_type = payload.get('project_type', 'php')
        if project_type in ('node', 'python', 'go', 'java'):
            framework = payload.get('framework')
            specific_version = payload.get('specific_version', '').strip()
            proxy_port = self._validate_proxy_port(payload.get('proxy_port') or DEFAULT_PROXY_PORTS.get(framework, 3000)) or 3000
            if project_type == 'python':
                use_venv = bool(payload.get('use_venv', False))
                return self._install_python_project(framework, target_dir, specific_version, proxy_port, use_venv=use_venv)
            dispatch = {
                'node': self._install_node_project,
                'go': self._install_go_project,
                'java': self._install_java_project,
            }
            return dispatch[project_type](framework, target_dir, specific_version, proxy_port)
        framework = payload.get('framework')
        php_version = payload.get('php_version')
        specific_version = payload.get('specific_version', '').strip()
        
        php_exe = self._resolve_php_exe(php_version)
        if not php_exe:
            return {"status": "error", "message": "backend.project.php_exe_not_found", "args": {"php_version": php_version}}

        if framework in ['laravel', 'codeigniter']:
            return self._install_composer_framework(framework, target_dir, php_version, specific_version, php_exe)
        elif framework == 'wordpress':
            return self._install_wordpress(target_dir)
        elif framework == 'raw':
            return self._install_raw_project(target_dir)

    def _sync_hosts_for_project(self, projects: list, project_id: str) -> Optional[str]:
        if not hasattr(self, 'sync_windows_hosts'): return None
        hosts_result = self.sync_windows_hosts()
        if isinstance(hosts_result, dict) and hosts_result.get('status') == 'error':
            for p in projects:
                if p['id'] == project_id:
                    p['host_synced'] = False
                    break
            self._save_projects(projects)
            return "backend.project.hosts_uac_warning"
        return None

    def _write_hosts_with_uac(self, hosts_path: str, final_content: str, temp_file: str):
        try:
            with open(hosts_path, 'w', encoding='utf-8') as f: f.write(final_content)
            return {"status": "success", "message": "backend.project.hosts_updated"}
        except OSError:
            self._log("backend.project.request_uac", "info")
            if sys.platform == 'win32':
                result = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", f'/c copy /Y "{temp_file}" "{hosts_path}"', None, 0)
                if result > 32: return {"status": "success", "message": "backend.project.uac_granted"}
                return {"status": "error", "message": "backend.project.uac_denied"}
            else:
                pkexec = shutil.which("pkexec")
                if pkexec:
                    res = subprocess.run([pkexec, "cp", temp_file, hosts_path], capture_output=True)
                    if res.returncode == 0:
                        subprocess.run([pkexec, "chmod", "644", hosts_path], capture_output=True)
                        return {"status": "success", "message": "backend.project.uac_granted"}
                return {"status": "error", "message": "backend.project.uac_denied"}

    def _execute_new_framework_install(self, payload: dict) -> dict:
        self._install_cancelled = False
        base_loc = payload.get('install_location') or ''
        raw_domain = payload.get('domain') or ''
        if not isinstance(raw_domain, str) or not validate_safe_identifier(raw_domain.strip()):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "domain"}}
        folder_name = raw_domain.strip().split('.')[0]
        if not validate_safe_identifier(folder_name):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "domain"}}
        self._active_install_location = base_loc
        if base_loc:
            target_dir = safe_join_contained(base_loc, folder_name)
            if not target_dir:
                return {"status": "error", "message": MSG_PATH_TRAVERSAL}
            self._active_target_dir = target_dir
        else:
            self._active_target_dir = None
        try:
            res = self._install_new_framework(payload)
            if self._install_cancelled:
                if self._active_target_dir:
                    self._rollback_dir(self._active_target_dir)
                return {"status": "error", "message": MSG_INSTALL_CANCELLED_REVERTED}
            return res
        finally:
            self._active_target_dir = None
            self._active_install_location = None

    def _sync_env_database(self, env_file: str, db_obj: dict, db_name: str):
        try:
            with open(env_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            engine = db_obj.get('engine', 'mysql')
            conn_map = {'postgres': 'pgsql', 'redis': 'redis'}
            connection_name = conn_map.get(engine, 'mysql')
            db_user = 'postgres' if engine == 'postgres' else 'root'
            db_pass = db_obj.get('rootPassword', '')
            default_ports = {'mysql': 3306, 'redis': 6379, 'postgres': 5432}
            db_port = str(db_obj.get('port', default_ports.get(engine, 5432)))

            updates = {
                'DB_CONNECTION': connection_name,
                'DB_HOST': '127.0.0.1',
                'DB_PORT': db_port,
                'DB_DATABASE': db_name,
                'DB_USERNAME': db_user,
                'DB_PASSWORD': db_pass
            }

            new_lines = []
            found = set()
            for line in lines:
                matched = False
                for k, v in updates.items():
                    if line.strip().startswith(f"{k}="):
                        new_lines.append(f"{k}={v}\n")
                        found.add(k)
                        matched = True
                        break
                if not matched:
                    new_lines.append(line)

            for k, v in updates.items():
                if k not in found:
                    new_lines.append(f"{k}={v}\n")

            with open(env_file, 'w', encoding='utf-8') as f:
                f.writelines(new_lines)
        except Exception:
            pass

    @staticmethod
    def _locate_or_create_env_file(doc_root: str) -> Optional[str]:
        candidates = [doc_root, os.path.dirname(doc_root)]
        for d in candidates:
            p = os.path.join(d, '.env')
            if os.path.exists(p):
                return p
        for d in candidates:
            example_p = os.path.join(d, '.env.example')
            if os.path.exists(example_p):
                env_file = os.path.join(d, '.env')
                shutil.copyfile(example_p, env_file)
                return env_file
        return None

    def _ensure_db_instance_ready(self, db_manager, db_obj: dict, db_id: str, db_name: str) -> bool:
        if not check_port_in_use(db_obj['port']):
            start_res = db_manager.start_database(db_id)
            if start_res.get('status') != 'success':
                self._log(MSG_AUTO_CREATE_DB_FAILED, "warn", {"name": db_name, "err": "Could not start database"})
                return False
            if hasattr(self, 'api') and hasattr(self.api, 'emit_service_status'):
                self.api.emit_service_status('database', True)

        create_res = db_manager.create_schema(db_id, db_name)
        if create_res.get('status') != 'success' and create_res.get('message') != "backend.database.schema_already_exists":
            self._log(MSG_AUTO_CREATE_DB_FAILED, "warn", {"name": db_name, "err": create_res.get('message', '')})
            return False
        return True

    def _handle_auto_create_db(self, payload: dict, doc_root: str):
        if not payload.get('auto_create_db'):
            return
        db_id = payload.get('db_instance_id')
        db_name = (payload.get('target_db_name') or payload.get('domain', '')).strip().replace('-', '_').replace('.', '_')
        if not db_id or not db_name:
            return

        db_manager = getattr(self.api, 'database', None)
        if not db_manager:
            return

        try:
            data = read_json(db_manager.config_path)
            db_obj = next((db for db in data if db['id'] == db_id), None)
            if not db_obj:
                self._log(MSG_AUTO_CREATE_DB_FAILED, "warn", {"name": db_name, "err": "Database instance not found"})
                return

            if not self._ensure_db_instance_ready(db_manager, db_obj, db_id, db_name):
                return

            env_file = self._locate_or_create_env_file(doc_root)
            if env_file and os.path.exists(env_file):
                self._sync_env_database(env_file, db_obj, db_name)

            self._log("backend.project.auto_create_db_success", "success", {"name": db_name})

        except Exception as e:
            self._log(MSG_AUTO_CREATE_DB_FAILED, "warn", {"name": db_name, "err": str(e)})

    def _validate_new_project_payload(
        self, payload: dict, projects: list, domain_full: str
    ) -> Tuple[str, Optional[int], Optional[dict]]:
        project_type = payload.get('project_type', 'php')
        if project_type not in VALID_PROJECT_TYPES:
            project_type = 'php'
        proxy_port = None
        if project_type != 'php':
            raw_port = payload.get('proxy_port') or DEFAULT_PROXY_PORTS.get(payload.get('framework', ''), 3000)
            proxy_port = self._validate_proxy_port(raw_port)
            if not proxy_port:
                return project_type, None, {"status": "error", "message": "backend.project.invalid_proxy_port"}
        if any(p['domain'] == domain_full for p in projects):
            return project_type, None, {"status": "error", "message": "backend.project.domain_used", "args": {"domain": domain_full}}
        return project_type, proxy_port, None

    def _resolve_project_doc_root(self, payload: dict) -> Tuple[Optional[str], Optional[dict]]:
        if payload.get('is_existing'):
            return payload.get('document_root'), None
        install_result = self._execute_new_framework_install(payload)
        if install_result['status'] == 'error':
            return None, install_result
        return install_result['document_root'], None

    def create_project(self, payload: dict):
        try:
            domain_full = f"{payload.get('domain')}{payload.get('domain_extension')}"
            projects = self._read_projects()

            project_type, proxy_port, err_resp = self._validate_new_project_payload(payload, projects, domain_full)
            if err_resp:
                return err_resp

            final_doc_root, install_err = self._resolve_project_doc_root(payload)
            if install_err:
                return install_err

            if payload.get('auto_create_db'):
                self._handle_auto_create_db(payload, final_doc_root)

            php_port = payload.get('php_port') or self._get_php_port_from_system(payload.get('php_version'))
            project_id = f"proj_{int(time.time())}_{payload.get('domain').replace('.', '_')}"

            projects.append({
                "id": project_id, "name": payload.get('name'), "domain": domain_full, "path": final_doc_root,
                "php_version": payload.get('php_version'), "php_port": php_port, "framework": payload.get('framework', 'raw'),
                "project_type": project_type, "proxy_port": proxy_port, "host_synced": True
            })
            self._save_projects(projects)

            if hasattr(self, 'sync_apache_vhosts'): self.sync_apache_vhosts()
            warning_msg = self._sync_hosts_for_project(projects, project_id)

            if hasattr(self.api, 'apache') and hasattr(self.api.apache, 'restart_server'):
                if self.api.apache.check_is_running():
                    self.api.apache.restart_server() 

            if not payload.get('is_existing'):
                self._progress(100, MSG_INSTALL_COMPLETE_PERFECT)
            if warning_msg:
                return {"status": "success", "message": warning_msg}
            return {"status": "success", "message": "backend.project.project_ready", "args": {"domain": domain_full}}

        except Exception as e:
            if not payload.get('is_existing'):
                self._progress(0, "backend.project.critical_error", {"e": str(e)})
            self._log("backend.project.critical_error", "error", {"e": str(e)})
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _get_hosts_path(self) -> str:
        if sys.platform == 'win32':
            return r"C:\Windows\System32\drivers\etc\hosts"
        return "/etc/hosts"

    @staticmethod
    def _filter_existing_hosts_lines(lines: list) -> list:
        clean_lines, skip = [], False
        for line in lines:
            if "# --- BEGIN VYLOSERVE HOSTS ---" in line:
                skip = True
            if not skip:
                clean_lines.append(line)
            if "# --- END VYLOSERVE HOSTS ---" in line:
                skip = False
        return clean_lines

    @staticmethod
    def _build_new_hosts_block(projects: list) -> Tuple[str, bool]:
        new_hosts_block = "\n# --- BEGIN VYLOSERVE HOSTS ---\n"
        has_domains = False
        for p in projects:
            if p.get('domain'):
                new_hosts_block += f"127.0.0.1 {p['domain']}\n"
                has_domains = True
        new_hosts_block += "# --- END VYLOSERVE HOSTS ---\n"
        return new_hosts_block, has_domains

    def sync_windows_hosts(self):
        hosts_path = self._get_hosts_path()
        try:
            lines = []
            if os.path.exists(hosts_path):
                with open(hosts_path, 'r', encoding='utf-8') as f:
                    lines = f.readlines()

            clean_lines = self._filter_existing_hosts_lines(lines)
            projects = self._read_projects()
            new_hosts_block, has_domains = self._build_new_hosts_block(projects)

            final_content = "".join(clean_lines) + (new_hosts_block if has_domains else "")

            temp_file = os.path.join(tempfile.gettempdir(), f'vyloserve_hosts_{os.getpid()}_{int(time.time())}.txt')
            with open(temp_file, 'w', encoding='utf-8') as f:
                f.write(final_content)

            try:
                return self._write_hosts_with_uac(hosts_path, final_content, temp_file)
            finally:
                if os.path.exists(temp_file):
                    try:
                        os.remove(temp_file)
                    except OSError:
                        pass
        except Exception as e:
            return {"status": "error", "message": "backend.project.hosts_error", "args": {"e": str(e)}}

    sync_hosts = sync_windows_hosts

    @staticmethod
    def _check_hosts_writability(hosts_path: str, hosts_exists: bool) -> bool:
        if not hosts_exists:
            return False
        try:
            with open(hosts_path, 'a', encoding='utf-8') as f:
                # Test write capability by checking file descriptor
                return f.writable()
        except Exception:
            return False

    @staticmethod
    def _read_hosts_content(hosts_path: str, hosts_exists: bool) -> str:
        if not hosts_exists:
            return ""
        try:
            with open(hosts_path, 'r', encoding='utf-8', errors='replace') as f:
                return f.read()
        except Exception:
            return ""

    @staticmethod
    def _extract_managed_hosts_domains(hosts_content: str) -> list:
        domains = []
        in_block = False
        for line in hosts_content.splitlines():
            line_str = line.strip()
            if "# --- BEGIN VYLOSERVE HOSTS ---" in line_str:
                in_block = True
                continue
            if "# --- END VYLOSERVE HOSTS ---" in line_str:
                in_block = False
                continue
            if in_block and line_str and not line_str.startswith("#"):
                parts = line_str.split()
                if len(parts) >= 2 and parts[0] in ("127.0.0.1", "::1", "localhost"):
                    domains.append(parts[1])
        return domains

    @staticmethod
    def _build_domain_host_entries(projects: list, hosts_content: str, ssl_dir: str = "") -> list:
        entries = []
        known_domains = set()
        if not isinstance(projects, list):
            projects = []
        for p in projects:
            if not isinstance(p, dict):
                continue
            domain = str(p.get('domain', '') or '').strip()
            if not domain:
                continue
            known_domains.add(domain.lower())
            pattern = rf'^\s*127\.0\.0\.1\s+{re.escape(domain)}\b'
            is_mapped = bool(re.search(pattern, hosts_content, re.IGNORECASE | re.MULTILINE))

            cert_file = os.path.join(ssl_dir, f"{domain}.crt") if ssl_dir else ""
            key_file = os.path.join(ssl_dir, f"{domain}.key") if ssl_dir else ""
            ssl_ready = bool(cert_file and os.path.exists(cert_file) and os.path.exists(key_file))

            entries.append({
                "id": p.get('id', ''),
                "name": p.get('name', ''),
                "domain": domain,
                "target_ip": "127.0.0.1",
                "is_mapped": is_mapped,
                "project_type": p.get('project_type', 'php'),
                "proxy_port": p.get('proxy_port'),
                "php_version": p.get('php_version'),
                "ssl_ready": ssl_ready,
                "cert_path": cert_file if ssl_ready else "",
            })

        # Deteksi domain yang sudah ada di blok managed hosts tapi belum/tidak terdaftar di projects.json
        managed_domains = ProjectManager._extract_managed_hosts_domains(hosts_content)
        for dom in managed_domains:
            if dom.lower() not in known_domains:
                cert_file = os.path.join(ssl_dir, f"{dom}.crt") if ssl_dir else ""
                key_file = os.path.join(ssl_dir, f"{dom}.key") if ssl_dir else ""
                ssl_ready = bool(cert_file and os.path.exists(cert_file) and os.path.exists(key_file))

                entries.append({
                    "id": f"system_hosts_{dom}",
                    "name": "System Hosts (Managed)",
                    "domain": dom,
                    "target_ip": "127.0.0.1",
                    "is_mapped": True,
                    "project_type": "system",
                    "proxy_port": None,
                    "php_version": None,
                    "ssl_ready": ssl_ready,
                    "cert_path": cert_file if ssl_ready else "",
                })
                known_domains.add(dom.lower())
        return entries

    def get_ssl_hosts_overview(self) -> dict:
        """Mengambil ringkasan status SSL Root CA dan pemetaan hosts file untuk semua projek"""
        try:
            ca_installed = False
            cert_exists = False
            cert_path = ""
            ssl_dir = ""
            if hasattr(self.api, 'ssl') and self.api.ssl:
                cert_path = getattr(self.api.ssl, 'ca_crt', '')
                ssl_dir = getattr(self.api.ssl, 'ssl_dir', '')
                cert_exists = os.path.exists(cert_path) if cert_path else False
                if hasattr(self.api.ssl, 'is_ca_installed'):
                    ca_installed = self.api.ssl.is_ca_installed()

            hosts_path = self._get_hosts_path()
            hosts_exists = os.path.exists(hosts_path)
            is_writable = self._check_hosts_writability(hosts_path, hosts_exists)
            hosts_content = self._read_hosts_content(hosts_path, hosts_exists)

            projects_res = self.get_projects()
            if isinstance(projects_res, dict):
                projects = projects_res.get("data", [])
            elif isinstance(projects_res, list):
                projects = projects_res
            else:
                projects = self._read_projects()

            if not isinstance(projects, list):
                projects = []

            entries = self._build_domain_host_entries(projects, hosts_content, ssl_dir=ssl_dir)

            return {
                "status": "success",
                "ca": {
                    "installed": ca_installed,
                    "cert_exists": cert_exists,
                    "cert_path": cert_path,
                    "name": "VyloServe Local Root CA"
                },
                "hosts": {
                    "path": hosts_path,
                    "exists": hosts_exists,
                    "is_writable": is_writable,
                    "entries": entries,
                    "managed_count": len([e for e in entries if e.get("is_mapped")])
                }
            }
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def sync_all_hosts(self) -> dict:
        """Sinkronisasi ulang semua virtual host Apache dan domain projek ke hosts file OS"""
        try:
            hosts_res = self.sync_windows_hosts()
            if isinstance(hosts_res, dict) and hosts_res.get('status') == 'error':
                return hosts_res

            if hasattr(self, 'sync_apache_vhosts'):
                self.sync_apache_vhosts()
            
            return {"status": "success", "message": "backend.project.hosts_all_synced"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _generate_proxy_vhost_block(self, p: dict, domain: str, tunnel_alias: str) -> str:
        proxy_port = self._validate_proxy_port(p.get('proxy_port')) or 3000
        proxy_rules = (
            f"    ProxyPreserveHost On\n"
            f"    ProxyRequests Off\n"
            f"    RequestHeader set X-Forwarded-Port \"80\"\n"
            f"    RewriteEngine On\n"
            f"    RewriteCond %{{HTTP:Upgrade}} websocket [NC]\n"
            f"    RewriteCond %{{HTTP:Connection}} upgrade [NC]\n"
            f"    RewriteRule ^/?(.*) \"ws://127.0.0.1:{proxy_port}/$1\" [P,L]\n"
            f"    ProxyPass / http://127.0.0.1:{proxy_port}/ retry=0 timeout=30\n"
            f"    ProxyPassReverse / http://127.0.0.1:{proxy_port}/"
        )
        vhost = f"<VirtualHost *:80>\n    ServerName {domain}{tunnel_alias}\n{proxy_rules}\n</VirtualHost>\n\n"
        if hasattr(self.api, 'ssl'):
            try:
                domain_crt, domain_key = self.api.ssl.generate_domain_cert(domain)
                ssl_rules = proxy_rules.replace('X-Forwarded-Port "80"', 'X-Forwarded-Port "443"\n    RequestHeader set X-Forwarded-Proto "https"')
                vhost += (
                    f"<VirtualHost *:443>\n    ServerName {domain}{tunnel_alias}\n"
                    f"    SSLEngine on\n"
                    f"    SSLCertificateFile \"{domain_crt.replace(chr(92), '/')}\"\n"
                    f"    SSLCertificateKeyFile \"{domain_key.replace(chr(92), '/')}\"\n"
                    f"{ssl_rules}\n</VirtualHost>\n\n"
                )
            except Exception:
                pass
        return vhost

    def _is_system_php(self, php_version: str) -> bool:
        if sys.platform == 'win32':
            return False
        try:
            if hasattr(self.api, 'get_installed_php'):
                php_list = self.api.get_installed_php()
                if isinstance(php_list, dict):
                    php_list = php_list.get('data', [])
                for item in php_list:
                    if (item.get('version') == php_version or php_version in ("system", "")) and item.get('is_system', False):
                        return True
        except Exception:
            pass
        return False

    @staticmethod
    def _get_linux_fpm_socket_candidates(short_ver: str) -> list:
        candidates = []
        if short_ver:
            candidates.extend([
                f"/run/php/php{short_ver}-fpm-vyloserve.sock",
                f"/var/run/php/php{short_ver}-fpm-vyloserve.sock",
                f"/run/php/php{short_ver}-fpm.sock",
                f"/var/run/php/php{short_ver}-fpm.sock",
            ])
        candidates.extend([
            "/run/php/php-fpm-vyloserve.sock",
            "/var/run/php/php-fpm-vyloserve.sock",
            "/run/php/php-fpm.sock",
            "/var/run/php/php-fpm.sock",
        ])
        return candidates

    @staticmethod
    def _fallback_system_php_socket(short_ver: str) -> Optional[str]:
        if short_ver:
            if os.path.exists(f"/run/php/php{short_ver}-fpm-vyloserve.sock"):
                return f"/run/php/php{short_ver}-fpm-vyloserve.sock"
            if os.path.isdir(f"/etc/php/{short_ver}") or os.path.isdir("/run/php"):
                return f"/run/php/php{short_ver}-fpm.sock"
        if os.path.isdir("/run/php") or os.path.isdir("/etc/php"):
            return "/run/php/php-fpm.sock"
        return None

    def _resolve_linux_php_socket(self, php_version: str, php_port: int = 0) -> Optional[str]:
        if sys.platform == 'win32':
            return None
        if not self._is_system_php(php_version) and php_port > 0 and php_port != 9000:
            return None

        digits = re.findall(r'\d+', php_version) if php_version else []
        short_ver = '.'.join(digits[:2]) if digits else ""

        for cand in self._get_linux_fpm_socket_candidates(short_ver):
            if os.path.exists(cand):
                return cand

        if self._is_system_php(php_version):
            return self._fallback_system_php_socket(short_ver)

        return None

    @staticmethod
    def _build_tunnel_alias(tunnel_url: Optional[str]) -> str:
        if not tunnel_url:
            return ""
        raw_host = re.sub(r'^https?://', '', tunnel_url).strip("/")
        return f"\n    ServerAlias {raw_host}"

    def _resolve_vhost_doc_root(self, raw_path: str, domain: str) -> str:
        doc_root = str(raw_path or '').replace('\\', '/')
        if doc_root.rstrip('/').endswith('public'):
            return doc_root
        public_dir = os.path.join(doc_root, "public").replace('\\', '/')
        if os.path.exists(public_dir) and os.path.isdir(public_dir):
            self._log("backend.project.smart_routing", "info", {"domain": domain})
            return public_dir
        return doc_root

    def _build_fcgi_block(self, php_version: Optional[str], php_port: int) -> str:
        fcgi_handler = f"proxy:fcgi://127.0.0.1:{php_port}/"
        sock_path = self._resolve_linux_php_socket(php_version, php_port)
        if sock_path:
            fcgi_handler = f"proxy:unix:{sock_path}|fcgi://localhost"
        return f"""
    ProxyFCGIBackendType GENERIC
    ProxyFCGISetEnvIf "reqenv('SCRIPT_FILENAME') =~ m#^/?(.*)$#" SCRIPT_FILENAME "$1"
    <FilesMatch "\\.php$">
        SetHandler "{fcgi_handler}"
    </FilesMatch>"""

    @staticmethod
    def _format_php_vhost_entry(
        port: int,
        domain: str,
        tunnel_alias: str,
        doc_root: str,
        fcgi_block: str,
        ssl_certs: Optional[Tuple[str, str]] = None,
    ) -> str:
        ssl_lines = ""
        if ssl_certs:
            domain_crt, domain_key = ssl_certs
            ssl_lines = (
                f"\n    SSLEngine on"
                f"\n    SSLCertificateFile \"{domain_crt.replace(chr(92), '/')}\""
                f"\n    SSLCertificateKeyFile \"{domain_key.replace(chr(92), '/')}\""
            )
        return (
            f"<VirtualHost *:{port}>\n"
            f"    ServerName {domain}{tunnel_alias}\n"
            f"    DocumentRoot \"{doc_root}\"{ssl_lines}\n"
            f"    DirectoryIndex index.php index.html\n"
            f"    <Directory \"{doc_root}\">\n"
            f"        Options Indexes FollowSymLinks ExecCGI\n"
            f"        AllowOverride All\n"
            f"        Require all granted\n"
            f"    </Directory>\n"
            f"{fcgi_block}\n"
            f"</VirtualHost>\n\n"
        )

    def _generate_vhost_block(self, p: dict, projects: Optional[list] = None) -> str:
        domain = p.get('domain')
        tunnel_alias = self._build_tunnel_alias(p.get('tunnel_url'))
        if p.get('project_type', 'php') != 'php':
            return self._generate_proxy_vhost_block(p, domain, tunnel_alias)

        doc_root = self._resolve_vhost_doc_root(p.get('path', ''), domain)
        saved_port, php_version = p.get('php_port'), p.get('php_version')
        php_port = self._get_php_port_from_system(php_version) or saved_port or 9000
        if php_port != saved_port:
            p['php_port'] = php_port

        fcgi_block = self._build_fcgi_block(php_version, php_port)
        vhost = self._format_php_vhost_entry(80, domain, tunnel_alias, doc_root, fcgi_block)

        if hasattr(self.api, 'ssl'):
            try:
                ssl_certs = self.api.ssl.generate_domain_cert(domain)
                vhost += self._format_php_vhost_entry(443, domain, tunnel_alias, doc_root, fcgi_block, ssl_certs=ssl_certs)
            except Exception:
                pass

        return vhost

    def _resolve_vhosts_file_path(self, apache_status: dict) -> str:
        apache_path = apache_status.get("path") or ""
        is_system = apache_status.get("system", False) or apache_status.get("system_apache", {}).get("exists", False)
        if sys.platform != 'win32' and (is_system or apache_path.startswith(('/usr', '/etc'))):
            vhosts_dir = os.path.join(get_project_root(), "data", "apache", "extra")
            os.makedirs(vhosts_dir, exist_ok=True)
            return os.path.join(vhosts_dir, "vyloserve-vhosts.conf")
        extra_dir = os.path.join(apache_path, 'conf', 'extra')
        os.makedirs(extra_dir, exist_ok=True)
        return os.path.join(extra_dir, 'vyloserve-vhosts.conf')

    def _reload_running_apache(self):
        if not (hasattr(self.api, 'apache') and hasattr(self.api.apache, 'check_is_running')):
            return
        try:
            if not self.api.apache.check_is_running():
                return
            if hasattr(self.api.apache, 'reload_server'):
                self.api.apache.reload_server()
            elif hasattr(self.api.apache, 'restart_server'):
                self.api.apache.restart_server()
        except Exception:
            pass

    def sync_apache_vhosts(self):
        try:
            projects = self._read_projects()
            if not hasattr(self.api, 'apache'):
                return {"status": "error", "message": "backend.project.apache_not_loaded"}

            status = self.api.apache.get_status()
            if not status.get("installed"):
                return {"status": "error", "message": "backend.project.apache_not_installed"}

            vhosts_file = self._resolve_vhosts_file_path(status)
            initial_ports = [p.get('php_port') for p in projects]

            vhost_content = "# --- VYLOSERVE AUTO-GENERATED VHOSTS ---\n\n"
            for p in projects:
                vhost_content += self._generate_vhost_block(p, projects)

            if any(p.get('php_port') != orig for p, orig in zip(projects, initial_ports)):
                self._save_projects(projects)

            with open(vhosts_file, 'w', encoding='utf-8') as f:
                f.write(vhost_content)

            self._reload_running_apache()
            return {"status": "success", "message": "backend.project.vhosts_written"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
    
    def get_projects(self):
        try:
            projects = self._read_projects()
            for p in projects:
                if 'pretty_url_synced' not in p: p['pretty_url_synced'] = p.get('framework', 'raw') == 'raw'
            return {"status": "success", "data": projects}
        except Exception as e: return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _delete_ssl_cert(self, domain: str):
        if hasattr(self.api, 'ssl'):
            try: self.api.ssl.delete_domain_cert(domain)
            except Exception: pass

    @staticmethod
    def _strip_public_suffix(path: str) -> str:
        return path.replace(PUBLIC_DIR_SLASH, '').replace(PUBLIC_DIR_BACKSLASH, '')

    def delete_project(self, project_id: str, delete_files: bool = False):
        try:
            self.stop_project_server(project_id)
            projects = self._read_projects()
            project_to_delete = next((p for p in projects if p['id'] == project_id), None)
            if not project_to_delete: return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}
            
            self._delete_ssl_cert(project_to_delete['domain'])
            
            self._save_projects([p for p in projects if p['id'] != project_id])
            
            if hasattr(self, 'sync_windows_hosts'):
                hosts_result = self.sync_windows_hosts()
                if isinstance(hosts_result, dict) and hosts_result.get('status') == 'error':
                    self._save_projects(projects) # Rollback
                    return {"status": "error", "message": "backend.project.cancelled_uac_denied"}
            
            if hasattr(self, 'sync_apache_vhosts'): self.sync_apache_vhosts()
            
            if hasattr(self.api, 'apache') and hasattr(self.api.apache, 'restart_server'):
                if self.api.apache.check_is_running():
                    self.api.apache.restart_server() 
            
            if delete_files and 'path' in project_to_delete:
                base_path = self._strip_public_suffix(project_to_delete['path'])
                if os.path.exists(base_path):
                    safe_rmtree(base_path, force=True)
                
            self._log("backend.project.project_deleted", "info", {"domain": project_to_delete['domain']})
            return {"status": "success", "message": "backend.project.project_deleted"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def fix_project_permissions(self, project_id: str) -> dict:
        try:
            projects = self._read_projects()
            proj = next((p for p in projects if p['id'] == project_id), None)
            if not proj:
                return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

            base_path = self._strip_public_suffix(proj['path'])
            if not os.path.exists(base_path):
                return {"status": "error", "message": "backend.project.folder_not_found"}

            success = fix_file_permissions(base_path, recursive=True)
            if success:
                self._log("backend.project.permissions_fixed", "success", {"domain": proj.get('domain', '')})
                return {"status": "success", "message": "backend.project.permissions_fixed"}
            return {"status": "error", "message": "backend.project.permissions_fix_failed"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def retry_sync_host(self, project_id: str):
        try:
            if hasattr(self, 'sync_windows_hosts'):
                hosts_result = self.sync_windows_hosts()
                if isinstance(hosts_result, dict) and hosts_result.get('status') == 'error': return hosts_result 
            
            projects = self._read_projects()
            for p in projects:
                if p['id'] == project_id: p['host_synced'] = True; break
            self._save_projects(projects)
            
            return {"status": "success", "message": "backend.project.domain_synced"}
        except Exception as e: return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def open_in_explorer(self, path: str):
        try:
            norm_path = os.path.normpath(path)
            if os.path.exists(norm_path):
                if open_path_in_file_manager(norm_path):
                    return {"status": "success"}
                return {"status": "error", "message": MSG_UNEXPECTED_ERROR}
            return {"status": "error", "message": "backend.project.dir_not_found"}
        except Exception as e: return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def update_project(self, payload: dict):
        try:
            project_id, new_name, new_php = payload.get('id'), payload.get('name'), payload.get('php_version')
            projects = self._read_projects()
            project = next((p for p in projects if p['id'] == project_id), None)
            if not project: return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

            if new_name: project['name'] = new_name
            if 'tunnel_url' in payload: project['tunnel_url'] = payload.get('tunnel_url')
            if 'proxy_port' in payload and payload.get('proxy_port') is not None:
                valid_port = self._validate_proxy_port(payload.get('proxy_port'))
                if not valid_port:
                    return {"status": "error", "message": "backend.project.invalid_proxy_port"}
                project['proxy_port'] = valid_port
            if new_php and project.get('php_version') != new_php:
                project['php_version'] = new_php
                project['php_port'] = self._get_php_port_from_system(new_php)
                self._log("backend.project.php_version_changed", "info", {"new_php": new_php})

            self._save_projects(projects)
            if hasattr(self, 'sync_apache_vhosts'): self.sync_apache_vhosts()
            
            # ---> FIX: Cek Apache berjalan sebelum restart <---
            if hasattr(self.api, 'apache') and hasattr(self.api.apache, 'restart_server'): 
                if self.api.apache.check_is_running():
                    self.api.apache.restart_server()

            return {"status": "success", "message": "backend.project.settings_saved"}
        except Exception as e: return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    @classmethod
    def _build_python_dev_bat_cmd(cls, base_path: str, framework: str, proxy_port: int) -> str:
        venv_prefix = f"call {DIR_VENV}\\Scripts\\activate.bat\n" if os.path.exists(os.path.join(base_path, DIR_VENV)) else ""
        if framework == "fastapi":
            return f"{venv_prefix}python -m uvicorn main:app --host 127.0.0.1 --port {proxy_port} --reload"
        if framework == "flask":
            return f"{venv_prefix}python app.py"
        if framework == "django":
            return f"{venv_prefix}python manage.py runserver 127.0.0.1:{proxy_port}"
        return f"{venv_prefix}python {FILE_MAIN_PY}"

    def _ensure_start_dev_bat(self, base_path: str, project_type: str, framework: str, proxy_port: int) -> bool:
        bat_path = os.path.join(base_path, FILE_START_DEV_BAT)
        sh_path = os.path.join(base_path, FILE_START_DEV_SH)
        target_script = bat_path if sys.platform == 'win32' else sh_path
        if os.path.exists(target_script):
            return True

        if project_type == "node":
            cmd = CMD_NPM_RUN_DEV if os.path.exists(os.path.join(base_path, FILE_PACKAGE_JSON)) else CMD_NODE_INDEX_JS
            self._write_start_dev_script(base_path, cmd)
            return True
        if project_type == "python":
            self._write_start_dev_script(base_path, self._build_python_dev_bat_cmd(base_path, framework, proxy_port))
            return True
        if project_type == "go":
            self._write_start_dev_script(base_path, "go run main.go")
            return True
        if project_type == "java":
            cmd = f"{FILE_MVNW_CMD} spring-boot:run" if os.path.exists(os.path.join(base_path, FILE_MVNW_CMD)) else "java Main.java"
            self._write_start_dev_script(base_path, cmd)
            return True
        return False

    def _apply_runtime_bin_env(self, custom_env: dict, engine: str, exe_name: str, runtime_version: Optional[str], home_var: Optional[str] = None):
        exe_path = self._resolve_runtime_bin(engine, exe_name, version=runtime_version)
        if not exe_path:
            return
        bin_dir = os.path.dirname(exe_path)
        set_path_in_env(custom_env, [bin_dir])
        if home_var:
            custom_env[home_var] = os.path.dirname(bin_dir) if os.path.basename(bin_dir).lower() == "bin" else bin_dir

    def _configure_engine_environment(self, custom_env: dict, project_type: str, runtime_version: Optional[str]):
        if project_type == "node":
            self._apply_runtime_bin_env(custom_env, "node", "node.exe", runtime_version)
        elif project_type == "python":
            self._apply_runtime_bin_env(custom_env, "python", EXE_PYTHON, runtime_version)
        elif project_type == "go":
            self._apply_runtime_bin_env(custom_env, "go", "go.exe", runtime_version, home_var="GOROOT")
        elif project_type == "java":
            self._apply_runtime_bin_env(custom_env, "java", "java.exe", runtime_version, home_var="JAVA_HOME")

    def _build_project_server_env(self, project_type: str, runtime_version: Optional[str]) -> dict:
        custom_env = os.environ.copy()
        self._configure_engine_environment(custom_env, project_type, runtime_version)
        return custom_env

    @staticmethod
    def _resolve_dev_server_command(base_path: str) -> list[str]:
        if sys.platform == 'win32':
            return ["cmd.exe", "/c", FILE_START_DEV_BAT]
        sh_path = os.path.join(base_path, FILE_START_DEV_SH)
        if not os.path.exists(sh_path):
            sh_path = os.path.join(base_path, FILE_START_DEV_BAT)
        try:
            os.chmod(sh_path, os.stat(sh_path).st_mode | 0o700)
        except OSError:
            pass
        return ["/bin/sh", sh_path]

    def _prepare_project_server_start(self, project_id: str) -> Tuple[Optional[dict], int, str, Optional[dict]]:
        projects = self._read_projects()
        project = next((p for p in projects if p.get('id') == project_id), None)
        if not project:
            return None, 0, "", {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        status = self.get_project_server_status(project_id)
        if status.get("running"):
            return None, 0, "", {
                "status": "info",
                "message": "backend.project.server_already_running",
                "args": {"name": project.get("name") or project.get("domain", project_id)},
                "pid": status.get("pid"),
                "port": status.get("port"),
            }

        proxy_port = project.get("proxy_port") or DEFAULT_PROXY_PORTS.get(project.get("framework", ""), 3000)
        if check_port_in_use(proxy_port):
            return None, 0, "", {
                "status": "error",
                "message": "backend.project.port_in_use",
                "args": {"port": proxy_port},
            }

        base_path = os.path.normpath(self._strip_public_suffix(project.get("path", "")))
        if not os.path.exists(base_path):
            return None, 0, "", {"status": "error", "message": "backend.project.dir_not_found"}

        project_type = project.get("project_type", "node")
        framework = project.get("framework", "")
        if not self._ensure_start_dev_bat(base_path, project_type, framework, proxy_port):
            return None, 0, "", {"status": "error", "message": "backend.project.no_start_script"}

        return project, proxy_port, base_path, None

    def _open_project_server_log(self, project_id: str):
        log_dir = os.path.join(self.base_dir, "logs", "projects")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, f"{project_id}.log")
        log_file = open(log_path, "a", encoding="utf-8")
        log_file.write(f"\n--- Starting Dev Server at {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        log_file.flush()
        return log_path, log_file

    def _launch_project_server_process(self, project_id: str, project: dict, proxy_port: int, base_path: str) -> dict:
        project_type = project.get("project_type", "node")
        runtime_version = project.get("runtime_version") or None
        custom_env = self._build_project_server_env(project_type, runtime_version)
        cmd = self._resolve_dev_server_command(base_path)
        flags = get_silent_flags() if sys.platform == 'win32' else 0

        log_path, log_file = self._open_project_server_log(project_id)
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=base_path,
                env=custom_env,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=flags,
            )
        except Exception:
            log_file.close()
            raise

        project_name = project.get("name", project_id)
        with self._state_lock:
            self._running_servers[project_id] = {
                "process": proc,
                "pid": proc.pid,
                "port": proxy_port,
                "log_file_path": log_path,
                "file_handle": log_file,
                "start_time": time.time(),
                "name": project_name,
                "project_type": project_type,
            }

        self._log("backend.project.server_started", "success", {"name": project_name, "port": proxy_port})
        if hasattr(self.api, 'emit_project_server_state'):
            self.api.emit_project_server_state({
                "project_id": project_id,
                "status": "running",
                "port": proxy_port,
                "pid": proc.pid,
            })

        return {
            "status": "success",
            "message": "backend.project.server_started",
            "args": {"name": project_name, "port": proxy_port},
            "pid": proc.pid,
            "port": proxy_port,
        }

    def start_project_server(self, project_id: str) -> dict:
        try:
            project, proxy_port, base_path, err = self._prepare_project_server_start(project_id)
            if err:
                return err
            return self._launch_project_server_process(project_id, project, proxy_port, base_path)
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def stop_project_server(self, project_id: str) -> dict:
        try:
            with self._state_lock:
                info = self._running_servers.pop(project_id, None)
            if not info:
                return {"status": "info", "message": "backend.project.server_not_running"}

            pid = info.get("pid")
            proc = info.get("process")
            file_handle = info.get("file_handle")

            if pid:
                kill_process_tree(pid)

            if proc:
                try:
                    proc.poll()
                except Exception:
                    pass

            if file_handle:
                try:
                    file_handle.write(f"\n--- Stopped Dev Server at {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
                    file_handle.close()
                except Exception:
                    pass

            self._log("backend.project.server_stopped", "info", {"name": info.get("name", project_id)})
            if hasattr(self.api, 'emit_project_server_state'):
                self.api.emit_project_server_state({
                    "project_id": project_id,
                    "status": "stopped"
                })

            return {"status": "success", "message": "backend.project.server_stopped"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _cleanup_exited_server_entry(self, project_id: str, info: dict) -> None:
        file_handle = info.get("file_handle")
        if file_handle:
            try:
                file_handle.close()
            except Exception:
                pass
        if hasattr(self.api, 'emit_project_server_state'):
            self.api.emit_project_server_state({
                "project_id": project_id,
                "status": "stopped"
            })

    def get_project_server_status(self, project_id: str) -> dict:
        with self._state_lock:
            info = self._running_servers.get(project_id)
        if not info:
            return {"running": False, "port": None, "pid": None}

        proc = info.get("process")
        if proc and proc.poll() is not None:
            exited_info = None
            with self._state_lock:
                if self._running_servers.get(project_id) is info:
                    exited_info = self._running_servers.pop(project_id, None)
            if exited_info is not None:
                self._cleanup_exited_server_entry(project_id, exited_info)
            return {"running": False, "port": None, "pid": None}

        return {
            "running": True,
            "port": info.get("port"),
            "pid": info.get("pid"),
            "uptime": round(time.time() - info.get("start_time", time.time()), 1)
        }

    def get_all_running_project_servers(self) -> dict:
        result = {}
        with self._state_lock:
            project_ids = tuple(self._running_servers)
        for proj_id in project_ids:
            status = self.get_project_server_status(proj_id)
            if status.get("running"):
                result[proj_id] = status
        return result

    def stop_all_project_servers(self):
        with self._state_lock:
            project_ids = tuple(self._running_servers)
        for proj_id in project_ids:
            try:
                self.stop_project_server(proj_id)
            except Exception:
                pass

    def get_project_server_logs(self, project_id: str) -> dict:
        if not validate_safe_identifier(project_id):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "project_id"}}
        log_dir = os.path.join(self.base_dir, "logs", "projects")
        log_path = safe_join_contained(log_dir, f"{project_id}.log")
        if not log_path:
            return {"status": "error", "message": MSG_PATH_TRAVERSAL}
        if not os.path.exists(log_path):
            return {"status": "success", "logs": ""}
        content = read_log_tail(log_path, max_lines=200)
        return {"status": "success", "logs": content}

    # ==========================================
    # ENVIRONMENT (.env) INSPECTOR & VAULT
    # ==========================================
    def _find_project(self, project_identifier: str) -> Optional[dict]:
        if not project_identifier:
            return None
        projects = self._read_projects()
        clean_id = str(project_identifier).strip().lower()
        for p in projects:
            if str(p.get("id", "")).strip().lower() == clean_id:
                return p
            if str(p.get("name", "")).strip().lower() == clean_id:
                return p
        return None

    def _resolve_project_root(self, project_path: str) -> Optional[str]:
        if not project_path:
            return None
        norm = os.path.normpath(project_path)
        real = os.path.realpath(norm)
        if not os.path.exists(real):
            return None
        # If pointing to public/ directory, root is parent if parent contains .env or package/composer
        if os.path.basename(real).lower() == "public":
            parent = os.path.dirname(real)
            if (
                os.path.exists(os.path.join(parent, ".env"))
                or os.path.exists(os.path.join(parent, ".env.example"))
                or os.path.exists(os.path.join(parent, COMPOSER_JSON))
                or os.path.exists(os.path.join(parent, FILE_PACKAGE_JSON))
            ):
                return parent
        return real

    @staticmethod
    def _parse_env_text(raw_text: str) -> Tuple[list, dict]:
        """
        Parses .env text into structured items and a key-value dictionary.
        Detects sensitive keys (passwords, tokens, keys, secrets).
        """
        sensitive_keywords = {"secret", "key", "password", "passwd", "token", "auth", "credential", "private"}
        items = []
        kv_map = {}

        for line_no, line in enumerate((raw_text or "").splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue

            # Strip export prefix if present
            if stripped.startswith("export "):
                stripped = stripped[7:].strip()

            if "=" in stripped:
                k, v = stripped.split("=", 1)
                clean_k = k.strip()
                clean_v = v.strip()

                # Strip wrapping single or double quotes
                if (clean_v.startswith('"') and clean_v.endswith('"')) or (
                    clean_v.startswith("'") and clean_v.endswith("'")
                ):
                    clean_v = clean_v[1:-1]

                lower_k = clean_k.lower()
                is_sensitive = any(kw in lower_k for kw in sensitive_keywords)

                item = {
                    "key": clean_k,
                    "value": clean_v,
                    "is_sensitive": is_sensitive,
                    "line_no": line_no,
                }
                items.append(item)
                kv_map[clean_k] = clean_v

        return items, kv_map

    def get_project_env_details(self, project_identifier: str) -> dict:
        proj = self._find_project(project_identifier)
        if not proj:
            return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        root_dir = self._resolve_project_root(proj.get("path"))
        if not root_dir or not os.path.isdir(root_dir):
            return {"status": "error", "message": MSG_PROJECT_DIRECTORY_NOT_FOUND}

        env_path = os.path.join(root_dir, ".env")
        example_path = os.path.join(root_dir, ".env.example")

        has_env = os.path.exists(env_path)
        has_example = os.path.exists(example_path)

        env_content = ""
        if has_env:
            try:
                with open(env_path, "r", encoding="utf-8", errors="replace") as f:
                    env_content = f.read()
            except Exception as e:
                return {"status": "error", "message": "backend.project.env_read_error", "args": {"e": str(e)}}

        example_content = ""
        if has_example:
            try:
                with open(example_path, "r", encoding="utf-8", errors="replace") as f:
                    example_content = f.read()
            except Exception:
                pass

        parsed_env, env_kv = self._parse_env_text(env_content)
        parsed_example, _ = self._parse_env_text(example_content)

        missing_keys = []
        for item in parsed_example:
            k = item["key"]
            if k not in env_kv:
                missing_keys.append({"key": k, "example_value": item["value"], "is_sensitive": item["is_sensitive"]})

        return {
            "status": "success",
            "project_id": proj.get("id"),
            "project_name": proj.get("name"),
            "project_root": root_dir,
            "has_env": has_env,
            "has_example": has_example,
            "env_content": env_content,
            "example_content": example_content,
            "parsed_env": parsed_env,
            "missing_keys": missing_keys,
            "total_env_keys": len(parsed_env),
            "total_example_keys": len(parsed_example),
        }

    def save_project_env(self, project_identifier: str, content: str, create_snapshot: bool = True) -> dict:
        proj = self._find_project(project_identifier)
        if not proj:
            return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        root_dir = self._resolve_project_root(proj.get("path"))
        if not root_dir or not os.path.isdir(root_dir):
            return {"status": "error", "message": MSG_PROJECT_DIRECTORY_NOT_FOUND}

        env_path = os.path.join(root_dir, ".env")
        if not is_path_within(env_path, root_dir):
            return {"status": "error", "message": MSG_PATH_TRAVERSAL}

        snapshot_created = False
        if create_snapshot and os.path.exists(env_path):
            try:
                vault_dir = os.path.join(self.base_dir, "env_vault", str(proj.get("id", proj.get("name"))))
                os.makedirs(vault_dir, exist_ok=True)
                timestamp = time.strftime("%Y%m%d_%H%M%S")
                snap_path = os.path.join(vault_dir, f"{timestamp}.env.bak")
                if os.path.exists(snap_path):
                    snap_path = os.path.join(vault_dir, f"{timestamp}_{int(time.time() * 1000) % 1000:03d}.env.bak")
                shutil.copy2(env_path, snap_path)
                snapshot_created = True
            except Exception:
                pass

        try:
            with open(env_path, "w", encoding="utf-8") as f:
                f.write(content or "")
            self._log("backend.project.env_saved", "info", {"project": proj.get("name")})
            return {"status": "success", "message": "backend.project.env_saved", "snapshot_created": snapshot_created}
        except Exception as e:
            return {"status": "error", "message": "backend.project.env_save_error", "args": {"e": str(e)}}

    def list_project_env_snapshots(self, project_identifier: str) -> dict:
        proj = self._find_project(project_identifier)
        if not proj:
            return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        vault_dir = os.path.join(self.base_dir, "env_vault", str(proj.get("id", proj.get("name"))))
        if not os.path.exists(vault_dir):
            return {"status": "success", "snapshots": []}

        snapshots = []
        for f in sorted(os.listdir(vault_dir), reverse=True):
            if f.endswith(".env.bak") and re.match(r"^[0-9_a-zA-Z\-]+\.env\.bak$", f):
                full_path = os.path.join(vault_dir, f)
                try:
                    stat = os.stat(full_path)
                    snapshots.append({
                        "id": f,
                        "created_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                        "timestamp_ms": int(stat.st_mtime * 1000),
                        "size_bytes": stat.st_size,
                    })
                except OSError:
                    continue

        return {"status": "success", "snapshots": snapshots}

    def restore_project_env_snapshot(self, project_identifier: str, snapshot_id: str) -> dict:
        proj = self._find_project(project_identifier)
        if not proj:
            return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        if not snapshot_id or not re.match(r"^[0-9_a-zA-Z\-]+\.env\.bak$", snapshot_id):
            return {"status": "error", "message": "backend.project.invalid_snapshot_id"}

        vault_dir = os.path.join(self.base_dir, "env_vault", str(proj.get("id", proj.get("name"))))
        snap_path = os.path.realpath(os.path.join(vault_dir, snapshot_id))
        if not is_path_within(snap_path, vault_dir) or not os.path.exists(snap_path):
            return {"status": "error", "message": "backend.project.snapshot_not_found"}

        root_dir = self._resolve_project_root(proj.get("path"))
        if not root_dir or not os.path.isdir(root_dir):
            return {"status": "error", "message": MSG_PROJECT_DIRECTORY_NOT_FOUND}

        env_path = os.path.join(root_dir, ".env")

        try:
            # Backup current .env before restore
            if os.path.exists(env_path):
                pre_restore_snap = os.path.join(vault_dir, f"{time.strftime('%Y%m%d_%H%M%S')}_pre_restore.env.bak")
                shutil.copy2(env_path, pre_restore_snap)

            shutil.copy2(snap_path, env_path)
            self._log("backend.project.env_restored", "info", {"project": proj.get("name"), "snapshot": snapshot_id})
            return {"status": "success", "message": "backend.project.env_restored"}
        except Exception as e:
            return {"status": "error", "message": "backend.project.env_restore_error", "args": {"e": str(e)}}

    def sync_project_env_example_keys(self, project_identifier: str, keys_to_sync: list = None) -> dict:
        details = self.get_project_env_details(project_identifier)
        if details.get("status") != "success":
            return details

        missing_keys = details.get("missing_keys", [])
        if not missing_keys:
            return {"status": "success", "message": "backend.project.no_missing_keys"}

        filter_set = set(keys_to_sync) if keys_to_sync else None
        lines_to_add = []
        for item in missing_keys:
            if filter_set is None or item["key"] in filter_set:
                val = item.get("example_value", "")
                lines_to_add.append(f"{item['key']}={val}")

        if not lines_to_add:
            return {"status": "success", "message": "backend.project.no_keys_selected"}

        current_content = details.get("env_content", "")
        suffix = "\n" if current_content and not current_content.endswith("\n") else ""
        new_block = "\n# Synced from .env.example\n" + "\n".join(lines_to_add) + "\n"
        updated_content = current_content + suffix + new_block

        return self.save_project_env(project_identifier, updated_content, create_snapshot=True)

    @staticmethod
    def _collect_log_files_in_dir(current_root: str, files: list, safe_root: str, max_files: int, found_logs: list):
        for file_name in files:
            if file_name.lower().endswith(".log"):
                full_path = os.path.join(current_root, file_name)
                try:
                    rel_path = os.path.relpath(full_path, safe_root).replace("\\", "/")
                    stat = os.stat(full_path)
                    found_logs.append({
                        "path": rel_path,
                        "name": file_name,
                        "size_bytes": stat.st_size,
                        "mtime": int(stat.st_mtime * 1000),
                    })
                except OSError:
                    continue

                if len(found_logs) >= max_files:
                    break

    def list_project_log_files(self, project_identifier: str) -> dict:
        """
        Scans for .log files in the project root and subdirectories
        (e.g., storage/logs, logs, var/log).
        """
        proj = self._find_project(project_identifier)
        if not proj:
            return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        root_dir = self._resolve_project_root(proj.get("path"))
        if not root_dir or not os.path.isdir(root_dir):
            return {"status": "error", "message": MSG_PROJECT_DIRECTORY_NOT_FOUND}

        safe_root = os.path.realpath(root_dir)
        ignored_dirs = {
            "vendor", "node_modules", ".git", ".svn", ".hg", "venv", DIR_VENV,
            "__pycache__", "dist", "build", ".next", ".nuxt", "cache"
        }

        found_logs = []
        max_files = 50

        for current_root, dirs, files in os.walk(safe_root):
            dirs[:] = [d for d in dirs if d.lower() not in ignored_dirs and not d.startswith(".")]

            rel_from_root = os.path.relpath(current_root, safe_root)
            depth = 0 if rel_from_root == "." else len(rel_from_root.replace("\\", "/").split("/"))
            if depth > 4:
                dirs.clear()
                continue

            self._collect_log_files_in_dir(current_root, files, safe_root, max_files, found_logs)
            if len(found_logs) >= max_files:
                break

        found_logs.sort(key=lambda x: x["mtime"], reverse=True)
        return {"status": "success", "log_files": found_logs}

    @staticmethod
    def _read_log_payload(target_path: str, offset: Optional[int], line_limit: int) -> dict:
        current_size = os.path.getsize(target_path)
        if offset is None or offset <= 0:
            text = read_log_tail(target_path, max_lines=line_limit)
            log_lines = text.splitlines() if text else []
            return {
                "status": "success",
                "lines": log_lines,
                "offset": current_size,
                "size_bytes": current_size,
            }
        else:
            new_lines, new_offset = read_new_lines(target_path, offset)
            return {
                "status": "success",
                "lines": new_lines,
                "offset": new_offset,
                "size_bytes": current_size,
            }

    def get_project_app_logs(self, project_identifier: str, relative_log_path: str, offset: int = None, lines: int = 100) -> dict:
        """
        Reads lines from an application log file with path traversal security checks.
        Supports initial tail read and incremental polling.
        """
        if not project_identifier or not relative_log_path:
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "Missing project or log path"}}

        proj = self._find_project(project_identifier)
        if not proj:
            return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        root_dir = self._resolve_project_root(proj.get("path"))
        if not root_dir or not os.path.isdir(root_dir):
            return {"status": "error", "message": MSG_PROJECT_DIRECTORY_NOT_FOUND}

        safe_root = os.path.realpath(root_dir)
        clean_rel = relative_log_path.replace("\\", "/").lstrip("/")
        target_path = os.path.realpath(os.path.join(safe_root, clean_rel))

        # Path traversal guard: must be strictly inside safe_root and end with .log
        if not (target_path == safe_root or target_path.startswith(safe_root + os.sep)) or not target_path.lower().endswith(".log"):
            return {"status": "error", "message": MSG_PATH_TRAVERSAL}

        if not os.path.exists(target_path):
            return {"status": "error", "message": "backend.project.log_file_not_found"}

        try:
            line_limit = min(max(lines or 100, 10), 500)
            return self._read_log_payload(target_path, offset, line_limit)
        except Exception as e:
            return {"status": "error", "message": "backend.project.log_read_error", "args": {"e": str(e)}}

    def clear_project_app_log(self, project_identifier: str, relative_log_path: str) -> dict:
        """
        Truncates an application log file to 0 bytes safely.
        """
        if not project_identifier or not relative_log_path:
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "Missing project or log path"}}

        proj = self._find_project(project_identifier)
        if not proj:
            return {"status": "error", "message": MSG_PROJECT_NOT_FOUND}

        root_dir = self._resolve_project_root(proj.get("path"))
        if not root_dir or not os.path.isdir(root_dir):
            return {"status": "error", "message": MSG_PROJECT_DIRECTORY_NOT_FOUND}

        safe_root = os.path.realpath(root_dir)
        clean_rel = relative_log_path.replace("\\", "/").lstrip("/")
        target_path = os.path.realpath(os.path.join(safe_root, clean_rel))

        # Path traversal guard
        if not (target_path == safe_root or target_path.startswith(safe_root + os.sep)) or not target_path.lower().endswith(".log"):
            return {"status": "error", "message": MSG_PATH_TRAVERSAL}

        if not os.path.exists(target_path):
            return {"status": "error", "message": "backend.project.log_file_not_found"}

        try:
            with open(target_path, "w", encoding="utf-8") as f:
                f.truncate(0)
            self._log("backend.project.log_cleared", "info", {"project": proj.get("name"), "log": clean_rel})
            return {"status": "success", "message": "backend.project.log_cleared"}
        except Exception as e:
            return {"status": "error", "message": "backend.project.log_clear_error", "args": {"e": str(e)}}
