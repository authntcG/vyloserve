import os
import sys
import glob
import urllib.request
import re
import shutil
import socket
import concurrent.futures
import time
import subprocess
import json
from typing import Optional, Tuple, List

# ---> IMPORT UTILITIES (DRY PRINCIPLE) <---
from core.services.base_service import BaseService
from core.utils.system_utils import (
    get_project_root,
    check_port_in_use,
    run_silent_command,
    get_silent_flags,
    check_system_service_conflict,
    open_path_in_file_manager,
)
from core.utils.file_utils import (
    read_json, write_json, download_advanced, extract_archive,
    read_log_tail, read_new_lines, parse_ini_key_values, safe_rmtree,
    safe_join_contained, validate_safe_identifier, validate_https_url,
)
from core.utils.network_utils import is_network_error
from core.utils.cancellation import InstallationManager, OperationCancelledError

DB_NOT_FOUND_MSG = "backend.database.not_found"
MSG_UNEXPECTED_ERROR = "backend.error.unexpected"
USER_AGENT_MOZILLA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
MY_INI = "my.ini"
POSTGRESQL_CON = "postgresql.conf"
REDIS_CONF = "redis.conf"
MYSQLD_SECTION = "[mysqld]"
DB_STARTUP_LOG = "db_startup.log"
SCHEMA_NAME_PATTERN = re.compile(r'^\w{1,64}$')
SYSTEM_SCHEMAS = {'information_schema', 'performance_schema', 'mysql', 'sys', 'postgres', 'template0', 'template1'}
MARIADB_CACHE_TTL_SECONDS = 43200  # 12 jam
EXT_TAR_GZ = ".tar.gz"
MYSQL_SSL_DISABLE_FLAG = "--ssl=0"

MSG_MUST_BE_RUNNING = "backend.database.must_be_running"
MSG_SCHEMA_CLI_NOT_FOUND = "backend.database.schema_cli_not_found"
MSG_SCHEMA_EXEC_FAILED = "backend.database.schema_exec_failed"
MSG_REDIS_NOT_SUPPORTED = "backend.database.redis_not_supported_for_schemas"
MSG_SCHEMA_NAME_INVALID = "backend.database.schema_name_invalid"
MSG_SCHEMA_ALREADY_EXISTS = "backend.database.schema_already_exists"
MSG_INSTALL_CANCELLED = "backend.database.install_cancelled"
MSG_UPDATE_CANCELLED = "backend.database.update_cancelled"
ENGINE_DISPLAY_NAMES = {"postgres": "PostgreSQL", "mysql": "MySQL", "redis": "Redis"}
VALID_ENGINES = ("mysql", "postgres", "redis")
CONFIG_FILE_MAP = {"mysql": MY_INI, "redis": REDIS_CONF}

class DatabaseManager(BaseService):
    """Manager untuk siklus hidup Engine Database (MySQL, MariaDB, PostgreSQL, Redis)"""
    def __init__(self, api_ref):
        super().__init__(api_ref)
        self.root_dir = get_project_root()
        self.data_dir = os.path.join(self.root_dir, 'data')
        self.bin_dir = os.path.join(self.root_dir, 'bin', 'database') 
        self.config_path = os.path.join(self.data_dir, 'databases.json')
        self.processes = {}
        self._log_offsets: dict = {}
        self._mariadb_cache = None
        self._mariadb_cache_time = 0.0
        self._resolved_urls_cache = {}
        self._cache_dir = os.path.join(self.data_dir, 'cache')
        self._mariadb_cache_file = os.path.join(self._cache_dir, 'mariadb_versions.json')

        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.bin_dir, exist_ok=True)
        if not os.path.exists(self.config_path):
            write_json(self.config_path, [])

    # ---> FIX: Mengembalikan is_port_in_use dengan memanggil utility <---
    def is_port_in_use(self, port):
        return check_port_in_use(port)

    @staticmethod
    def _resolve_default_db_port(engine: str) -> int:
        if engine == 'mysql':
            return 3306
        if engine == 'redis':
            return 6379
        return 5432

    def _enrich_db_status(self, db: dict) -> dict:
        if not isinstance(db, dict):
            return db

        engine = str(db.get('engine') or 'mysql').lower()
        db['engine'] = engine

        if not db.get('version'):
            db['version'] = ''

        if not db.get('name'):
            capitalized_engine = ENGINE_DISPLAY_NAMES.get(engine, engine.capitalize())
            db['name'] = f"{capitalized_engine} {db['version']}".strip() or capitalized_engine

        db_id = str(db.get('id') or 'db_instance')
        db['id'] = db_id

        if not db.get('dataDir'):
            db['dataDir'] = os.path.join(self.bin_dir, db_id)

        port = db.get('port')
        if not port:
            db['port'] = self._resolve_default_db_port(engine)
        else:
            try:
                db['port'] = int(port)
            except (ValueError, TypeError):
                db['port'] = 3306

        if db_id in self.processes and self.processes[db_id].poll() is None:
            db['status'] = 'running'
            return db

        db['status'] = 'running' if check_port_in_use(db['port']) else 'stopped'
        return db

    def get_installed(self):
        try:
            data = read_json(self.config_path)
            if not data: return {"status": "success", "data": []}

            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                data = list(executor.map(self._enrich_db_status, data))

            return {"status": "success", "data": data}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    # ==========================================
    # START / STOP CONTROLLER (SILENT SUBPROCESS)
    # ==========================================
    @staticmethod
    def _read_startup_crash_log(log_path: str) -> str:
        try:
            with open(log_path, 'r', encoding='utf-8') as rf:
                return rf.read().strip()[-250:]
        except Exception:
            return "Unknown error (log unreadable)"

    def _wait_for_startup(self, db_obj: dict, log_f) -> dict:
        db_id = db_obj['id']
        log_path = os.path.join(db_obj['dataDir'], DB_STARTUP_LOG)
        
        for _ in range(150):
            if check_port_in_use(db_obj['port']):
                self._log("backend.database.engine_running", "success", {"name": db_obj["name"], "port": db_obj["port"]})
                try: log_f.close()
                except Exception: pass
                return {"status": "success", "message": "backend.database.started_success", "args": {"name": db_obj["name"]}}
            
            if self.processes[db_id].poll() is not None:
                log_f.close()
                err_msg = self._read_startup_crash_log(log_path)
                self._log("backend.database.process_crashed_log", "error", {"err": err_msg})
                return {"status": "error", "message": "backend.database.crashed_on_startup", "args": {"err": err_msg}}
            
            time.sleep(0.1)

        try: log_f.close()
        except Exception: pass
        return {"status": "error", "message": "backend.database.timeout_starting"}

    def start_database(self, db_id: str):
        data = read_json(self.config_path)
        db_obj = next((db for db in data if db['id'] == db_id), None)
        if not db_obj: return {"status": "error", "message": DB_NOT_FOUND_MSG}

        if check_port_in_use(db_obj['port']):
            conflict = check_system_service_conflict(db_obj['port'], db_obj.get('engine', ''))
            if conflict:
                self._log("backend.system.service_conflict_detected", "warn", {"port": db_obj["port"], "service": conflict})
            return {"status": "error", "message": "backend.database.port_in_use", "args": {"port": db_obj["port"]}}

        try:
            _, cmd = self._build_startup_cmd(db_obj)
            log_path = os.path.join(db_obj['dataDir'], DB_STARTUP_LOG)
            log_f = open(log_path, 'w', encoding='utf-8')
            
            import subprocess
            from core.utils.system_utils import get_silent_flags
            self.processes[db_id] = subprocess.Popen(
                cmd, creationflags=get_silent_flags(), stdout=log_f, stderr=log_f
            )

            return self._wait_for_startup(db_obj, log_f)
            
        except Exception as e:
            try: log_f.close()
            except Exception: pass
            return {"status": "error", "message": "backend.database.start_failed", "args": {"e": str(e)}}

    def _resolve_db_cli(self, db_obj: dict, name: str) -> Optional[str]:
        install_dir = db_obj.get('installDir', '')
        if not install_dir or not os.path.exists(install_dir):
            return None
        candidates = [
            os.path.join(install_dir, 'bin', name),
            os.path.join(install_dir, 'bin', f"{name}.exe"),
            os.path.join(install_dir, name),
            os.path.join(install_dir, f"{name}.exe")
        ]
        for c in candidates:
            if os.path.exists(c) and os.path.isfile(c):
                return c
        return None

    def _resolve_password(self, db_obj: dict, password: str = "") -> str:
        if password:
            return password
        return db_obj.get('rootPassword', '')

    def _build_startup_cmd(self, db_obj: dict) -> tuple:
        engine = db_obj['engine']
        install_dir = db_obj['installDir']
        data_dir = db_obj['dataDir']
        
        if engine == 'mysql':
            exe = os.path.join(install_dir, 'bin', 'mysqld.exe' if sys.platform == 'win32' else 'mysqld')
            cmd = [exe, f"--datadir={data_dir}", f"--port={db_obj['port']}"]
        elif engine == 'redis':
            exe_name = 'redis-server.exe' if sys.platform == 'win32' else 'redis-server'
            exe = self._resolve_db_cli(db_obj, exe_name) or os.path.join(install_dir, exe_name)
            conf_file = os.path.join(data_dir, REDIS_CONF)
            if not os.path.exists(conf_file):
                self._init_redis(install_dir, data_dir)
            cmd = [exe, conf_file, "--port", str(db_obj['port']), "--dir", data_dir]
        else:
            exe = os.path.join(install_dir, 'bin', 'postgres.exe' if sys.platform == 'win32' else 'postgres')
            cmd = [exe, "-D", data_dir, "-p", str(db_obj['port'])]
            
        return exe, cmd

    def _kill_process(self, db_id: str):
        if db_id in self.processes:
            proc = self.processes[db_id]
            if proc.poll() is None:
                proc.terminate()
                try: proc.wait(timeout=5)
                except Exception: proc.kill()
            self.processes.pop(db_id, None)

    def _graceful_shutdown(self, db_obj: dict):
        install_dir, data_dir = db_obj['installDir'], db_obj['dataDir']
        try:
            if db_obj['engine'] == 'postgres':
                exe = os.path.join(install_dir, 'bin', 'pg_ctl.exe' if sys.platform == 'win32' else 'pg_ctl')
                run_silent_command([exe, "-D", data_dir, "stop"])
            elif db_obj['engine'] == 'mysql':
                exe = os.path.join(install_dir, 'bin', 'mysqladmin.exe' if sys.platform == 'win32' else 'mysqladmin')
                run_silent_command([exe, "-u", "root", f"--port={db_obj['port']}", "shutdown"])
            elif db_obj['engine'] == 'redis':
                cli_name = 'redis-cli.exe' if sys.platform == 'win32' else 'redis-cli'
                exe = self._resolve_db_cli(db_obj, cli_name) or os.path.join(install_dir, cli_name)
                if os.path.exists(exe):
                    run_silent_command([exe, "-p", str(db_obj['port']), "shutdown", "nosave"])
        except Exception: pass

    def stop_database(self, db_id: str):
        data = read_json(self.config_path)
        db_obj = next((db for db in data if db['id'] == db_id), None)

        self._kill_process(db_id)

        if db_obj and check_port_in_use(db_obj['port']):
            self._graceful_shutdown(db_obj)

        if hasattr(self, 'api') and db_obj: 
            self._log("backend.database.engine_stopped", "warn", {"name": db_obj["name"]})
        return {"status": "success", "message": "backend.database.stopped_success"}

    # ==========================================
    # OS-AWARE ONLINE VERSION FETCHER
    # ==========================================
    def get_available_versions(self, engine: str):
        try:
            self._log("backend.database.checking_releases", "info", {"engine": engine})
            if engine == 'mysql': return self._fetch_mariadb_versions()
            elif engine == 'postgres': return self._fetch_postgres_versions()
            elif engine == 'redis': return self._fetch_redis_versions()
            return {"status": "error", "message": "backend.database.engine_unsupported"}
        except Exception as e:
            return {"status": "error", "message": "backend.database.fetch_versions_failed", "args": {"e": str(e)}}

    def _is_cache_valid(self, timestamp: float, now: float, allow_stale: bool) -> bool:
        return allow_stale or (now - timestamp < MARIADB_CACHE_TTL_SECONDS)

    def _read_disk_cached_mariadb_versions(self, now: float, allow_stale: bool) -> Optional[list]:
        if not os.path.exists(self._mariadb_cache_file):
            return None
        cached_data = read_json(self._mariadb_cache_file, dict)
        if not isinstance(cached_data, dict):
            return None
        saved_time = cached_data.get("timestamp", 0)
        versions = cached_data.get("data", [])
        if isinstance(versions, list) and versions and self._is_cache_valid(saved_time, now, allow_stale):
            self._mariadb_cache = versions
            self._mariadb_cache_time = saved_time
            return list(versions)
        return None

    def _get_cached_mariadb_versions(self, allow_stale: bool = False):
        now = time.time()
        if self._mariadb_cache and self._is_cache_valid(self._mariadb_cache_time, now, allow_stale):
            return list(self._mariadb_cache)

        try:
            return self._read_disk_cached_mariadb_versions(now, allow_stale)
        except Exception:
            return None

    def _save_cached_mariadb_versions(self, versions: list):
        try:
            now = time.time()
            self._mariadb_cache = list(versions)
            self._mariadb_cache_time = now
            os.makedirs(self._cache_dir, exist_ok=True)
            write_json(self._mariadb_cache_file, {
                "timestamp": now,
                "data": versions
            })
        except Exception:
            pass

    def _resolve_mariadb_url(self, version: str) -> str:
        if hasattr(self, '_resolved_urls_cache') and version in self._resolved_urls_cache:
            return self._resolved_urls_cache[version]

        base_url = f"https://archive.mariadb.org/mariadb-{version}/"
        try:
            req = urllib.request.Request(base_url, headers={'User-Agent': USER_AGENT_MOZILLA})
            html = urllib.request.urlopen(req, timeout=10).read().decode('utf-8')
        except Exception:
            raise RuntimeError(f"Folder mariadb-{version} tidak ditemukan.")
            
        if sys.platform == 'darwin':
            dir_pattern, ext_pattern = r'href="(osx/|mac/)"', r'href="([^"]+\.tar\.gz|[^"]+\.pkg)"'
        elif sys.platform.startswith('linux'):
            dir_pattern, ext_pattern = r'href="(bintar-linux-systemd-x86_64/|bintar-linux-x86_64/|linux/)"', r'href="([^"]+\.tar\.gz)"'
        else:
            dir_pattern, ext_pattern = r'href="(winx64-packages/|windows/|win64/|win32-packages/)"', r'href="([^"]+\.zip)"'

        dir_match = re.search(dir_pattern, html, re.IGNORECASE)
        folder_url, target_html = base_url, html
        if dir_match:
            folder_url = base_url + dir_match.group(1)
            target_html = urllib.request.urlopen(urllib.request.Request(folder_url, headers={'User-Agent': USER_AGENT_MOZILLA}), timeout=10).read().decode('utf-8')
            
        for f in re.findall(ext_pattern, target_html, re.IGNORECASE):
            if 'debugsymbols' not in f.lower() and 'test' not in f.lower():
                resolved = folder_url + f
                if hasattr(self, '_resolved_urls_cache'):
                    self._resolved_urls_cache[version] = resolved
                return resolved
        raise RuntimeError("Binary untuk OS ini belum tersedia.")

    @staticmethod
    def _filter_target_mariadb_branches(raw_versions: list) -> list:
        latest_versions_dict = {}
        for v in raw_versions:
            parts = v.split('.')
            if len(parts) == 3:
                major_minor, patch = f"{parts[0]}.{parts[1]}", int(parts[2])
                if major_minor not in latest_versions_dict or patch > latest_versions_dict[major_minor]['patch']:
                    latest_versions_dict[major_minor] = {'patch': patch, 'full_version': v}
                    
        sorted_mm = sorted(latest_versions_dict.keys(), key=lambda x: [int(i) for i in x.split('.')], reverse=True)
        filtered_mm = [mm for mm in sorted_mm if [int(i) for i in mm.split('.')] >= [10, 4]]
        target_mm = (filtered_mm if filtered_mm else sorted_mm)[:12]
        return [latest_versions_dict[mm]['full_version'] for mm in target_mm]

    def _fetch_mariadb_versions(self, force_refresh: bool = False):
        if not force_refresh:
            cached = self._get_cached_mariadb_versions(allow_stale=False)
            if cached:
                return {"status": "success", "data": cached}

        req = urllib.request.Request("https://archive.mariadb.org/", headers={'User-Agent': USER_AGENT_MOZILLA})
        try:
            html = urllib.request.urlopen(req, timeout=10).read().decode('utf-8')
        except Exception as e:
            # Fallback ke cache kadaluarsa (stale) jika jaringan bermasalah
            stale = self._get_cached_mariadb_versions(allow_stale=True)
            if stale:
                return {"status": "success", "data": stale}
            res = {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
            if is_network_error(e):
                res["is_offline"] = True
            return res

        raw_versions = list(set(re.findall(r'href="mariadb-(\d+\.\d+\.\d+)/"', html)))
        targets = self._filter_target_mariadb_branches(raw_versions)
        results = []

        def check_resolve(v):
            try: return {"version": v, "url": self._resolve_mariadb_url(v), "name": f"MariaDB {v}"}
            except Exception: return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            futures = [executor.submit(check_resolve, ver) for ver in targets]
            for f in concurrent.futures.as_completed(futures):
                if f.result(): results.append(f.result())
                    
        results.sort(key=lambda x: [int(i) for i in x['version'].split('.')], reverse=True)
        if results:
            self._save_cached_mariadb_versions(results)
        return {"status": "success", "data": results}

    def _parse_postgres_block(self, block: str, os_target: str, seen: set, results: list):
        if "(not supported)" in block[:200].lower(): return
        v_match = re.search(r'Version.*?([\d\.]+)', block[:200], re.IGNORECASE)
        if not v_match: return
        
        link_match = re.search(fr'href="([^"]+)">\s*<img[^>]*alt="{os_target}"', block, re.IGNORECASE)
        if link_match:
            link = link_match.group(1)
            if not link.startswith('http'):
                if link.startswith('//'): link = "https:" + link
                else: link = f"https://www.enterprisedb.com/{link.lstrip('/')}"
            
            version = v_match.group(1)
            if version not in seen:
                seen.add(version)
                results.append({"version": version, "url": link, "name": f"PostgreSQL {version}"})

    def _fetch_postgres_versions_linux(self):
        import xml.etree.ElementTree as ET
        url = "https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-linux-amd64/maven-metadata.xml"
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT_MOZILLA})
        try:
            xml_data = urllib.request.urlopen(req, timeout=10).read()
            root = ET.fromstring(xml_data)
            all_versions = [v.text for v in root.findall('.//version') if v.text]
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

        grouped = {}
        for ver in all_versions:
            parts = ver.split('.')
            if len(parts) >= 2 and parts[0].isdigit():
                major = int(parts[0])
                if major >= 10:
                    if major not in grouped:
                        grouped[major] = []
                    grouped[major].append(ver)

        results = []
        for major in sorted(grouped.keys(), reverse=True)[:10]:
            latest_v = grouped[major][-1]
            dl_url = f"https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-linux-amd64/{latest_v}/embedded-postgres-binaries-linux-amd64-{latest_v}.jar"
            results.append({
                "version": latest_v,
                "url": dl_url,
                "name": f"PostgreSQL {latest_v}"
            })

        return {"status": "success", "data": results}

    def _fetch_postgres_versions_enterprisedb(self):
        req = urllib.request.Request("https://www.enterprisedb.com/download-postgresql-binaries", headers={'User-Agent': USER_AGENT_MOZILLA})
        try: html = urllib.request.urlopen(req, timeout=10).read().decode('utf-8')
        except Exception as e:
            res = {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
            if is_network_error(e):
                res["is_offline"] = True
            return res

        if sys.platform == 'win32': os_target = "Windows x86-64"
        elif sys.platform == 'darwin': os_target = "Mac OS X"
        else: os_target = "Linux x86-64"
        
        results, seen = [], set()
        for block in html.split("Binaries from installer")[1:]:
            self._parse_postgres_block(block, os_target, seen, results)

        results.sort(key=lambda x: [int(i) for i in re.findall(r'\d+', x['version'])], reverse=True)
        return {"status": "success", "data": results}

    def _fetch_postgres_versions(self):
        if sys.platform.startswith('linux'):
            return self._fetch_postgres_versions_linux()
        return self._fetch_postgres_versions_enterprisedb()

    def _find_redis_release_asset(self, rel: dict) -> Optional[dict]:
        if rel.get('prerelease') or rel.get('draft'):
            return None
        tag = rel.get('tag_name', '').lstrip('v').lstrip('V')
        for asset in rel.get('assets', []):
            name = asset.get('name', '').lower()
            if name.endswith('.zip') and any(k in name for k in ('x64', 'win', 'redis')):
                return {
                    "version": tag,
                    "url": asset.get('browser_download_url'),
                    "name": f"Redis {tag}"
                }
        return None

    def _fetch_redis_versions(self):
        req = urllib.request.Request("https://api.github.com/repos/tporadowski/redis/releases", headers={'User-Agent': USER_AGENT_MOZILLA})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode('utf-8'))
        except Exception as e:
            res = {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
            if is_network_error(e):
                res["is_offline"] = True
            return res

        results = []
        if isinstance(data, list):
            for rel in data:
                entry = self._find_redis_release_asset(rel)
                if entry:
                    results.append(entry)
        return {"status": "success", "data": results}

    def _bootstrap_mariadb_root(self, install_dir: str, db_data_dir: str, root_pass: str):
        mysqld_candidates = [
            os.path.join(install_dir, 'bin', 'mysqld.exe' if sys.platform == 'win32' else 'mysqld'),
            os.path.join(install_dir, 'bin', 'mariadbd.exe' if sys.platform == 'win32' else 'mariadbd'),
        ]
        mysqld = next((m for m in mysqld_candidates if os.path.exists(m)), None)
        if not mysqld:
            return

        escaped_pass = self._escape_mysql_literal(root_pass) if root_pass else ""
        pass_clause = f"IDENTIFIED BY '{escaped_pass}'" if root_pass else ""
        sql_lines = [
            "FLUSH PRIVILEGES;",
            f"ALTER USER 'root'@'localhost' {pass_clause};" if root_pass else "ALTER USER 'root'@'localhost' IDENTIFIED VIA mysql_native_password;",
            f"CREATE USER IF NOT EXISTS 'root'@'127.0.0.1' {pass_clause};",
            f"ALTER USER 'root'@'127.0.0.1' {pass_clause};" if root_pass else "ALTER USER 'root'@'127.0.0.1' IDENTIFIED VIA mysql_native_password;",
            "GRANT ALL PRIVILEGES ON *.* TO 'root'@'localhost' WITH GRANT OPTION;",
            "GRANT ALL PRIVILEGES ON *.* TO 'root'@'127.0.0.1' WITH GRANT OPTION;",
            "FLUSH PRIVILEGES;",
            ""
        ]
        sql_input = "\n".join(sql_lines)
        try:
            from core.utils.system_utils import get_silent_flags
            subprocess.run(
                [mysqld, f"--datadir={db_data_dir}", "--bootstrap"],
                input=sql_input,
                text=True,
                capture_output=True,
                creationflags=get_silent_flags(),
                timeout=15
            )
        except Exception:
            pass

    def _init_mariadb(self, install_dir: str, db_data_dir: str, root_pass: str = ""):
        exe_name = 'mysql_install_db.exe' if sys.platform == 'win32' else 'mysql_install_db'
        installer = os.path.join(install_dir, 'bin', exe_name)
        if not os.path.exists(installer):
            for candidate in [
                os.path.join(install_dir, 'scripts', 'mysql_install_db'),
                os.path.join(install_dir, 'bin', 'mariadb-install-db'),
            ]:
                if os.path.exists(candidate):
                    installer = candidate
                    break
        if not os.path.exists(installer):
            raise RuntimeError(f"MariaDB Init Error: installer tidak ditemukan di {installer}")
        if sys.platform != 'win32' and os.path.exists(installer):
            try:
                os.chmod(installer, 0o700)
            except OSError:
                pass

        cmd = [installer, f"--datadir={db_data_dir}"]
        if sys.platform != 'win32':
            cmd.extend(["--auth-root-authentication-method=normal", "--skip-test-db"])

        res = run_silent_command(cmd)
        if res.returncode != 0:
            raise RuntimeError(f"MariaDB Init Error: {res.stderr}")

        if sys.platform != 'win32':
            self._bootstrap_mariadb_root(install_dir, db_data_dir, root_pass)

    def _init_redis(self, _install_dir: str, db_data_dir: str):
        os.makedirs(db_data_dir, exist_ok=True)
        conf_path = os.path.join(db_data_dir, REDIS_CONF)
        if not os.path.exists(conf_path):
            default_conf = (
                "bind 127.0.0.1\n"
                "protected-mode yes\n"
                "port 6379\n"
                "timeout 0\n"
                "tcp-keepalive 300\n"
                "maxmemory 256mb\n"
                "maxmemory-policy noeviction\n"
                "databases 16\n"
                "appendonly no\n"
                "dir .\n"
            )
            with open(conf_path, 'w', encoding='utf-8') as f:
                f.write(default_conf)

    def ensure_instance_config(self, db_obj: dict) -> bool:
        """
        Memeriksa dan meregenerasi file konfigurasi (my.ini / redis.conf) jika terhapus
        dari dataDir, tanpa merusak berkas tabel/data SQL milik pengguna.
        """
        data_dir = db_obj.get('dataDir')
        if not data_dir or not os.path.exists(data_dir):
            return False

        engine = str(db_obj.get('engine') or 'mysql').lower()
        port = db_obj.get('port', 3306)
        repaired = False

        if engine == 'mysql':
            my_ini_path = os.path.join(data_dir, MY_INI)
            if not os.path.exists(my_ini_path):
                content = f"{MYSQLD_SECTION}\nport={port}\ndatadir={data_dir}\n"
                with open(my_ini_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                repaired = True
        elif engine == 'redis':
            redis_conf_path = os.path.join(data_dir, REDIS_CONF)
            if not os.path.exists(redis_conf_path):
                self._init_redis(db_obj.get('installDir', ''), data_dir)
                repaired = True

        return repaired

    def _init_postgres(self, install_dir: str, db_data_dir: str, root_pass: str):
        exe_name = 'initdb.exe' if sys.platform == 'win32' else 'initdb'
        installer = os.path.join(install_dir, 'bin', exe_name)
        if not os.path.exists(installer):
            raise RuntimeError(f"PostgreSQL Init Error: installer tidak ditemukan di {installer}")
        pw_file = os.path.join(install_dir, 'pw.txt')
        with open(pw_file, 'w') as f:
            f.write(root_pass or 'root')
        try:
            res = run_silent_command([installer, "-D", db_data_dir, "-U", "postgres", f"--pwfile={pw_file}", "--encoding=UTF8"])
            if res.returncode != 0:
                raise RuntimeError(f"PostgreSQL Init Error: {res.stderr}")
        finally:
            if os.path.exists(pw_file):
                os.remove(pw_file)

    def _init_database(self, engine: str, install_dir: str, db_data_dir: str, root_pass: str):
        os.makedirs(db_data_dir, exist_ok=True)
        if engine == 'mysql':
            self._init_mariadb(install_dir, db_data_dir, root_pass=root_pass)
        elif engine == 'redis':
            self._init_redis(install_dir, db_data_dir)
        else:
            self._init_postgres(install_dir, db_data_dir, root_pass)

    def _extract_db_archive(self, archive_path: str, install_dir: str, progress_cb=None, cancel_check=None):
        if archive_path.endswith(".jar"):
            import zipfile
            with zipfile.ZipFile(archive_path, 'r') as zf:
                txz_candidates = [n for n in zf.namelist() if n.endswith(('.txz', '.tar.xz', '.tar.gz'))]
                if not txz_candidates:
                    raise RuntimeError("Biner PostgreSQL Linux (.txz) tidak ditemukan di dalam paket JAR.")
                txz_name = txz_candidates[0]
                txz_temp = archive_path + "_temp.txz"
                try:
                    with open(txz_temp, 'wb') as tf_out, zf.open(txz_name) as tf_in:
                        shutil.copyfileobj(tf_in, tf_out)
                    extract_archive(txz_temp, install_dir, progress_cb=progress_cb, cancel_check=cancel_check)
                finally:
                    if os.path.exists(txz_temp):
                        try: os.remove(txz_temp)
                        except OSError: pass
        else:
            extract_archive(archive_path, install_dir, progress_cb=progress_cb, cancel_check=cancel_check)
        if os.path.exists(archive_path):
            try: os.remove(archive_path)
            except OSError: pass

    def _unwrap_single_subdir(self, install_dir: str):
        extracted_subdirs = os.listdir(install_dir)
        if len(extracted_subdirs) == 1 and os.path.isdir(os.path.join(install_dir, extracted_subdirs[0])):
            inner = os.path.join(install_dir, extracted_subdirs[0])
            for item in os.listdir(inner): shutil.move(os.path.join(inner, item), install_dir)
            os.rmdir(inner)

    def _register_database(self, db_id, engine, version, port, db_data_dir, install_dir, root_pass: str = ""):
        data = read_json(self.config_path)
        data = [d for d in data if d["id"] != db_id]
        if engine == 'mysql':
            engine_name = 'MariaDB'
        elif engine == 'redis':
            engine_name = 'Redis'
        else:
            engine_name = 'PostgreSQL'
        entry = {
            "id": db_id, "name": f"{engine_name} {version}",
            "engine": engine, "version": version, "port": int(port),
            "dataDir": db_data_dir, "installDir": install_dir
        }
        if root_pass:
            entry["rootPassword"] = root_pass
        data.append(entry)
        write_json(self.config_path, data)

    def _detect_db_engine_and_exe(self, folder_path: str) -> Optional[Tuple[str, str, str]]:
        """
        Mendeteksi engine dan biner utama dari suatu direktori database fisik.
        Returns: Tuple[engine, exe_path, engine_family] atau None jika bukan folder database valid.
        """
        win = sys.platform == 'win32'
        
        # 1. Cek MySQL / MariaDB
        mysqld_candidates = [
            os.path.join(folder_path, 'bin', 'mysqld.exe' if win else 'mysqld'),
            os.path.join(folder_path, 'bin', 'mariadbd.exe' if win else 'mariadbd'),
        ]
        for mc in mysqld_candidates:
            if os.path.exists(mc) and os.path.isfile(mc):
                is_mariadb = 'mariadb' in os.path.basename(mc).lower()
                return ('mysql', mc, 'mariadb' if is_mariadb else 'mysql')

        # 2. Cek Redis
        redis_candidates = [
            os.path.join(folder_path, 'redis-server.exe' if win else 'redis-server'),
            os.path.join(folder_path, 'bin', 'redis-server.exe' if win else 'redis-server'),
        ]
        for rc in redis_candidates:
            if os.path.exists(rc) and os.path.isfile(rc):
                return ('redis', rc, 'redis')

        # 3. Cek PostgreSQL
        postgres_exe = os.path.join(folder_path, 'bin', 'postgres.exe' if win else 'postgres')
        if os.path.exists(postgres_exe) and os.path.isfile(postgres_exe):
            return ('postgres', postgres_exe, 'postgres')

        return None

    def _extract_db_version_from_binary(self, engine: str, exe_path: str, folder_name: str) -> Tuple[str, str]:
        """
        Mengekstrak versi dan nama display dari biner database (CLI flag --version) atau fallback nama folder.
        Returns: Tuple[version_string, display_name]
        """
        version = ""
        display_name = ""
        try:
            res = run_silent_command([exe_path, "--version"])
            out = (res.stdout or "") + " " + (res.stderr or "")
            if engine == 'mysql':
                v_match = re.search(r'Ver\s+([0-9]+(?:\.[0-9]+)+)', out, re.IGNORECASE)
                if v_match:
                    version = v_match.group(1)
                is_mariadb = 'mariadb' in out.lower() or 'mariadbd' in exe_path.lower()
                family = "MariaDB" if is_mariadb else "MySQL"
                display_name = f"{family} {version}".strip() if version else family
            elif engine == 'redis':
                v_match = re.search(r'v=([0-9]+(?:\.[0-9]+)+)', out, re.IGNORECASE)
                if v_match:
                    version = v_match.group(1)
                display_name = f"Redis {version}".strip() if version else "Redis"
            elif engine == 'postgres':
                v_match = re.search(r'(?:PostgreSQL|postgres).*?([0-9]+(?:\.[0-9]+)+)', out, re.IGNORECASE)
                if v_match:
                    version = v_match.group(1)
                display_name = f"PostgreSQL {version}".strip() if version else "PostgreSQL"
        except Exception:
            pass

        # Fallback parsing versi dari nama direktori jika output CLI kosong/gagal
        if not version:
            m = re.search(r'(\d+[_.]\d+(?:[_.]\d+)*)', folder_name)
            if m:
                version = m.group(1).replace('_', '.')
            else:
                version = "1.0.0"

        if not display_name:
            folder_lower = folder_name.lower()
            if "mariadb" in folder_lower or "mysql" in folder_lower:
                cap = "MariaDB" if "mariadb" in folder_lower else "MySQL"
            else:
                cap = ENGINE_DISPLAY_NAMES.get(engine, engine.capitalize())
            display_name = f"{cap} {version}".strip()

        return version, display_name

    def discover_orphan_databases(self) -> List[dict]:
        """
        Memindai direktori bin/database dan direktori bin root untuk mendeteksi biner
        database fisik yang belum tercatat di data/databases.json, memverifikasi kesehatan
        konfigurasinya, dan mengadopsinya ke databases.json.
        """
        existing_data = read_json(self.config_path, default_type=list)
        if not isinstance(existing_data, list):
            existing_data = []

        registered_paths = set()
        registered_ids = set()
        used_ports = set()
        for db in existing_data:
            if isinstance(db, dict):
                inst = db.get('installDir')
                if inst:
                    registered_paths.add(os.path.realpath(inst))
                db_id = db.get('id')
                if db_id:
                    registered_ids.add(str(db_id))
                port = db.get('port')
                if port:
                    try:
                        used_ports.add(int(port))
                    except (ValueError, TypeError):
                        pass

        candidate_dirs = []

        # 1. Subfolder di bin/database/
        if os.path.exists(self.bin_dir) and os.path.isdir(self.bin_dir):
            for entry in os.listdir(self.bin_dir):
                full_p = os.path.join(self.bin_dir, entry)
                if os.path.isdir(full_p) and not entry.startswith('.'):
                    candidate_dirs.append(full_p)

        # 2. Subfolder legacy di bin/ (misal bin/mysql_xxx, bin/redis_xxx, dll.)
        bin_root = os.path.dirname(self.bin_dir) if os.path.basename(self.bin_dir) == 'database' else os.path.join(self.root_dir, 'bin')
        if os.path.exists(bin_root) and os.path.isdir(bin_root):
            for entry in os.listdir(bin_root):
                full_p = os.path.join(bin_root, entry)
                entry_lower = entry.lower()
                if (
                    os.path.isdir(full_p)
                    and os.path.realpath(full_p) != os.path.realpath(self.bin_dir)
                    and (
                        entry_lower.startswith('mysql')
                        or entry_lower.startswith('mariadb')
                        or entry_lower.startswith('redis')
                        or entry_lower.startswith('postgres')
                    )
                ):
                    candidate_dirs.append(full_p)

        adopted = []

        for cand_dir in candidate_dirs:
            norm_cand = os.path.realpath(cand_dir)
            if norm_cand in registered_paths:
                continue

            detected = self._detect_db_engine_and_exe(cand_dir)
            if not detected:
                continue

            engine, exe_path, _ = detected
            folder_name = os.path.basename(cand_dir)
            version, display_name = self._extract_db_version_from_binary(engine, exe_path, folder_name)

            # Buat ID yang unik
            base_id = folder_name
            instance_id = base_id
            counter = 1
            while instance_id in registered_ids:
                instance_id = f"{base_id}_{counter}"
                counter += 1

            # Tentukan port bebas yang tidak bentrok
            target_port = self._resolve_default_db_port(engine)
            while target_port in used_ports:
                target_port += 1

            # Tentukan direktori data
            data_dir_candidate = os.path.join(self.data_dir, instance_id)
            if not os.path.exists(data_dir_candidate):
                inner_data = os.path.join(cand_dir, 'data')
                if os.path.exists(inner_data) and os.path.isdir(inner_data):
                    data_dir_candidate = inner_data
                else:
                    data_dir_candidate = os.path.join(self.data_dir, instance_id)

            os.makedirs(data_dir_candidate, exist_ok=True)

            db_entry = {
                "id": instance_id,
                "name": display_name,
                "engine": engine,
                "version": version,
                "port": target_port,
                "dataDir": data_dir_candidate,
                "installDir": cand_dir
            }

            self.ensure_instance_config(db_entry)

            existing_data.append(db_entry)
            registered_paths.add(norm_cand)
            registered_ids.add(instance_id)
            used_ports.add(target_port)

            adopted.append(db_entry)

        if adopted:
            write_json(self.config_path, existing_data)

        return adopted

    def _cleanup_install_failure(self, zip_path, install_dir, is_existing_data, db_data_dir):
        if os.path.exists(zip_path): 
            try: os.remove(zip_path)
            except Exception: pass
        if os.path.exists(install_dir): safe_rmtree(install_dir, force=True)
        if not is_existing_data and os.path.exists(db_data_dir): safe_rmtree(db_data_dir, force=True)

    @staticmethod
    def _resolve_archive_extension(url: str) -> str:
        if url and url.lower().endswith(".jar"):
            return ".jar"
        if url and url.lower().endswith(EXT_TAR_GZ):
            return EXT_TAR_GZ
        return ".zip"

    # ==========================================
    # SYNCHRONOUS INSTALLATION ENGINE (SUPER FAST)
    # ==========================================
    def install_database(self, engine: str, version: str, url: str, port: int, root_pass: str):
        if not isinstance(engine, str) or engine not in VALID_ENGINES:
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "engine"}}
        if not validate_safe_identifier(version):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "version"}}
        if not validate_https_url(url):
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "url"}}

        db_id = f"{engine}_{version.replace('.', '_')}"
        install_dir = safe_join_contained(self.bin_dir, db_id)
        db_data_dir = safe_join_contained(self.data_dir, db_id)
        ext = self._resolve_archive_extension(url)
        zip_path = safe_join_contained(self.bin_dir, f"{db_id}{ext}")
        if not install_dir or not db_data_dir or not zip_path:
            return {"status": "error", "message": "backend.error.path_traversal"}

        is_existing_data = os.path.exists(db_data_dir) and len(os.listdir(db_data_dir)) > 0
        token = InstallationManager.get_token("database")

        try:
            self._log("backend.database.initiating_install", "info", {"engine": engine, "version": version, "port": port})
            if os.path.exists(install_dir):
                return {"status": "error", "message": "backend.database.already_installed", "args": {"engine": engine, "version": version}}

            if engine == 'mysql':
                self._progress(2, "backend.database.tracking_mariadb")
                url = self._resolve_mariadb_url(version)
                if url and url.lower().endswith(EXT_TAR_GZ) and not zip_path.endswith(EXT_TAR_GZ):
                    zip_path = os.path.join(self.bin_dir, f"{db_id}{EXT_TAR_GZ}")

            def log_cb(msg, lvl): 
                self._log(msg, lvl)
            def prog_cb(pct, msg, args=None):
                if hasattr(self, 'api') and self.api: self.api.emit_progress(pct, msg, args)

            download_advanced(url, zip_path, log_cb=log_cb, progress_cb=prog_cb, cancel_check=token.is_cancelled)

            self._log("backend.database.download_complete_extracting", "info")
            self._progress(65, "backend.database.extracting_zip")
            
            self._extract_db_archive(zip_path, install_dir, progress_cb=prog_cb, cancel_check=token.is_cancelled)

            self._unwrap_single_subdir(install_dir)

            if is_existing_data:
                self._log("backend.database.data_dir_filled_skipping_init", "success", {"db_id": db_id})
            else:
                self._log("backend.database.preparing_raw_schema", "info")
                self._init_database(engine, install_dir, db_data_dir, root_pass)

            self._register_database(db_id, engine, version, port, db_data_dir, install_dir, root_pass=root_pass)

            self._progress(100, "backend.database.installation_complete")
            self._log("backend.database.ready_to_use", "success", {"engine": engine, "version": version})
            return {"status": "success", "message": "backend.database.install_success", "args": {"engine": engine, "version": version}}

        except OperationCancelledError:
            self._cleanup_install_failure(zip_path, install_dir, is_existing_data, db_data_dir)
            self._progress(0, MSG_INSTALL_CANCELLED)
            self._log(MSG_INSTALL_CANCELLED, "warn")
            return {"status": "cancelled", "message": MSG_INSTALL_CANCELLED}

        except Exception as e:
            self._cleanup_install_failure(zip_path, install_dir, is_existing_data, db_data_dir)
                
            self._progress(0, "backend.database.install_failed_log", {"e": str(e)})
            self._log("backend.database.install_failed_log", "error", {"e": str(e)})
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
        finally:
            InstallationManager.reset("database")


    @staticmethod
    def _backup_install_and_data_dirs(install_dir: str, install_dir_backup: str, db_data_dir: str, db_data_dir_backup: str, backup_data: bool):
        if os.path.exists(install_dir_backup):
            safe_rmtree(install_dir_backup, force=True)
        if os.path.exists(install_dir):
            shutil.move(install_dir, install_dir_backup)
            
        if backup_data:
            if os.path.exists(db_data_dir_backup):
                safe_rmtree(db_data_dir_backup, force=True)
            if os.path.exists(db_data_dir):
                shutil.copytree(db_data_dir, db_data_dir_backup)

    @staticmethod
    def _rollback_directories(install_dir: str, install_dir_backup: str):
        safe_rmtree(install_dir, force=True)
        if os.path.exists(install_dir_backup):
            shutil.move(install_dir_backup, install_dir)

    def _rollback_update_failure(
        self, install_dir: str, install_dir_backup: str, db_data_dir: str, db_data_dir_backup: str, backup_data: bool, zip_path: str
    ) -> None:
        self._rollback_directories(install_dir, install_dir_backup)
        if backup_data and os.path.exists(db_data_dir_backup):
            safe_rmtree(db_data_dir, force=True)
            shutil.move(db_data_dir_backup, db_data_dir)
        if os.path.exists(zip_path):
            try:
                os.remove(zip_path)
            except OSError:
                pass

    def _perform_update_download_and_extract(
        self, db_obj: dict, new_version: str, url: str, zip_path: str, install_dir: str, token
    ) -> None:
        def log_cb(msg, lvl):
            self._log(msg, lvl)
        def prog_cb(pct, msg, args=None):
            if hasattr(self, 'api') and self.api:
                self.api.emit_progress(pct, msg, args)

        self._log("backend.database.downloading_update", "info")
        if db_obj['engine'] == 'mysql' and not url.startswith('http'):
            target_url = self._resolve_mariadb_url(new_version)
        elif db_obj['engine'] == 'postgres' and sys.platform.startswith('linux') and not url.startswith('http'):
            target_url = f"https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-linux-amd64/{new_version}/embedded-postgres-binaries-linux-amd64-{new_version}.jar"
        else:
            target_url = url

        download_advanced(target_url, zip_path, log_cb=log_cb, progress_cb=prog_cb, cancel_check=token.is_cancelled)

        self._log("backend.database.extracting_update", "info")
        self._progress(65, "backend.database.extracting_zip")
        self._extract_db_archive(zip_path, install_dir, progress_cb=prog_cb, cancel_check=token.is_cancelled)
        self._unwrap_single_subdir(install_dir)

    def update_database(self, db_id: str, new_version: str, url: str, backup_data: bool = False):
        data = read_json(self.config_path)
        db_obj = next((db for db in data if db['id'] == db_id), None)
        if not db_obj:
            return {"status": "error", "message": "backend.database.not_found"}

        self.stop_database(db_id)

        install_dir = db_obj['installDir']
        db_data_dir = db_obj['dataDir']
        install_dir_backup = install_dir + "_backup"
        db_data_dir_backup = db_data_dir + "_backup"
        token = InstallationManager.get_token("database")

        ext = self._resolve_archive_extension(url)
        zip_path = os.path.join(self.bin_dir, f"update{ext}")

        try:
            self._backup_install_and_data_dirs(install_dir, install_dir_backup, db_data_dir, db_data_dir_backup, backup_data)
            os.makedirs(install_dir, exist_ok=True)
            self._perform_update_download_and_extract(db_obj, new_version, url, zip_path, install_dir, token)
            db_obj['version'] = new_version
            engine_title = {'mysql': 'MariaDB', 'redis': 'Redis'}.get(db_obj.get('engine'), 'PostgreSQL')
            db_obj['name'] = f"{engine_title} {new_version}"
            write_json(self.config_path, data)
            safe_rmtree(install_dir_backup, force=True)

            self._log("backend.database.update_success", "success")
            self._progress(100, "backend.database.update_complete")
            return {"status": "success", "message": "backend.database.update_success"}

        except OperationCancelledError:
            self._rollback_update_failure(install_dir, install_dir_backup, db_data_dir, db_data_dir_backup, backup_data, zip_path)
            self._log(MSG_UPDATE_CANCELLED, "warn")
            self._progress(0, MSG_UPDATE_CANCELLED)
            return {"status": "cancelled", "message": MSG_UPDATE_CANCELLED}

        except Exception as e:
            self._rollback_update_failure(install_dir, install_dir_backup, db_data_dir, db_data_dir_backup, backup_data, zip_path)
            self._log("backend.database.update_failed_rollback", "error", {"e": str(e)})
            self._progress(0, "backend.database.update_failed")
            return {"status": "error", "message": "backend.database.update_failed_rollback", "args": {"e": str(e)}}
        finally:
            InstallationManager.reset("database")

    def uninstall_database(self, db_id: str, delete_data: bool = False):
        try:
            data = read_json(self.config_path)
            db_to_remove = next((db for db in data if db['id'] == db_id), None)
            if not db_to_remove: return {"status": "error", "message": DB_NOT_FOUND_MSG}
                
            if check_port_in_use(db_to_remove['port']):
                return {"status": "error", "message": "backend.database.running_cannot_remove"}

            install_dir, data_dir = db_to_remove.get('installDir'), db_to_remove.get('dataDir')
            if install_dir and os.path.exists(install_dir): safe_rmtree(install_dir, force=True)
            if delete_data and data_dir and os.path.exists(data_dir): safe_rmtree(data_dir, force=True)
                
            data = [db for db in data if db['id'] != db_id]
            write_json(self.config_path, data)
            
            self._log("backend.database.engine_removed_log", "success", {"name": db_to_remove["name"]})
            return {"status": "success", "message": "backend.database.removed_success"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
        
    # ==========================================
    # DATABASE CONFIGURATION & CREDENTIALS
    # ==========================================
    def _resolve_db_target_path(self, db_obj: dict, is_file: bool) -> str:
        if not is_file:
            return db_obj['dataDir']
        engine = db_obj.get('engine')
        if engine == 'mysql':
            filename = MY_INI
        elif engine == 'redis':
            filename = REDIS_CONF
        else:
            filename = POSTGRESQL_CON
        target = os.path.join(db_obj['dataDir'], filename)
        if not os.path.exists(target):
            if engine == 'mysql':
                with open(target, 'w', encoding='utf-8') as f:
                    f.write(MYSQLD_SECTION)
            elif engine == 'redis':
                self._init_redis(db_obj['installDir'], db_obj['dataDir'])
        return target

    def open_path(self, db_id: str, is_file: bool = False):
        db_obj = next((db for db in read_json(self.config_path) if db['id'] == db_id), None)
        if not db_obj:
            return {"status": "error", "message": DB_NOT_FOUND_MSG}

        target = self._resolve_db_target_path(db_obj, is_file)
        if not os.path.exists(target):
            return {"status": "error", "message": "backend.database.target_not_created"}

        try:
            open_path_in_file_manager(target)
            return {"status": "success", "message": "backend.database.opened_success"}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def get_log_content(self, db_id: str, log_type: str = 'startup'):
        """
        Membaca isi (tail) file log sebuah instance database untuk ditampilkan di dalam aplikasi.
        'startup': log proses start/crash milik VyloServe sendiri (db_startup.log, semua engine).
        'native': log error native milik engine (saat ini hanya MySQL/MariaDB yang menulis file *.err sendiri;
        Postgres tidak punya log native karena logging_collector default off).
        """
        try:
            db_obj = next((db for db in read_json(self.config_path) if db['id'] == db_id), None)
            if not db_obj: return {"status": "error", "message": DB_NOT_FOUND_MSG}

            if log_type == 'startup':
                log_path = os.path.join(db_obj['dataDir'], DB_STARTUP_LOG)
            elif log_type == 'native' and db_obj.get('engine') == 'mysql':
                err_files = glob.glob(os.path.join(db_obj['dataDir'], '*.err'))
                if not err_files: return {"status": "error", "message": "backend.database.log_not_found"}
                log_path = max(err_files, key=os.path.getmtime)
            else:
                return {"status": "error", "message": "backend.database.log_not_available"}

            content = read_log_tail(log_path)
            return {"status": "success", "data": content}
        except Exception as e: return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _emit_new_db_logs(self, log_path: str):
        if log_path not in self._log_offsets:
            self._log_offsets[log_path] = os.path.getsize(log_path) if os.path.exists(log_path) else 0
            return

        lines, new_offset = read_new_lines(log_path, self._log_offsets[log_path])
        self._log_offsets[log_path] = new_offset
        for line in lines:
            level = 'error' if 'error' in line.lower() else 'info'
            # source_override='DatabaseFileLog' (BUKAN auto-detect 'DatabaseManager') supaya
            # baris dari file log bisa difilter terpisah dari pesan sistem Database biasa
            # di modal "System Logs".
            self.api.emit_log(line, level, {}, source_override='DatabaseFileLog')

    def _tail_db_instance_logs(self, db: dict):
        db_id = db.get('id')
        is_running = (db_id in self.processes and self.processes[db_id].poll() is None) or check_port_in_use(db.get('port'))
        if not is_running:
            return

        log_paths = [os.path.join(db['dataDir'], DB_STARTUP_LOG)]
        if db.get('engine') == 'mysql':
            err_files = glob.glob(os.path.join(db['dataDir'], '*.err'))
            if err_files:
                log_paths.append(max(err_files, key=os.path.getmtime))

        for log_path in log_paths:
            self._emit_new_db_logs(log_path)

    def tail_new_logs(self):
        """
        Menyalurkan baris BARU di db_startup.log (semua engine) dan native .err
        (MySQL/MariaDB saja) sejak polling terakhir ke System Logs lewat
        emit_log() -- dipanggil berkala oleh Api.start_log_watcher() (lihat
        docs/backend_services.md §11.2). Hanya untuk instance yang sedang
        berjalan; file yang baru pertama kali dipantau mulai dihitung dari
        AKHIR-nya (gaya `tail -f`), bukan me-replay seluruh histori lama.
        """
        try:
            for db in read_json(self.config_path):
                self._tail_db_instance_logs(db)
        except Exception:
            # Sengaja diam -- dipanggil tiap 2 detik dari api.py log watcher selama aplikasi
            # berjalan; melaporkan tiap kegagalan baca-file (race rotasi log, I/O transien)
            # lewat emit_log akan membanjiri panel System Logs kalau errornya persisten.
            pass

    def _parse_mysql_config(self, conf_file: str, config: dict):
        keys_map = {
            'bind-address': 'bind_address',
            'innodb_buffer_pool_size': 'innodb_buffer_pool_size',
            'max_allowed_packet': 'max_allowed_packet',
            'max_connections': 'max_connections',
            'character-set-server': 'character_set_server',
            'collation-server': 'collation_server',
            'default-storage-engine': 'default_storage_engine'
        }
        config.update(parse_ini_key_values(conf_file, keys_map, comment_chars=('#',)))

    def _parse_postgres_config(self, conf_file: str, config: dict):
        keys_map = {
            'listen_addresses': 'listen_addresses',
            'shared_buffers': 'shared_buffers',
            'work_mem': 'work_mem',
            'maintenance_work_mem': 'maintenance_work_mem',
            'effective_cache_size': 'effective_cache_size',
            'max_connections': 'max_connections',
            'timezone': 'timezone'
        }
        config.update(parse_ini_key_values(conf_file, keys_map, comment_chars=('#',)))

    def _parse_redis_config(self, conf_file: str, config: dict):
        if not os.path.exists(conf_file):
            return
        keys_map = {
            'bind': 'bind',
            'maxmemory': 'maxmemory',
            'maxmemory-policy': 'maxmemory_policy',
            'databases': 'databases',
            'appendonly': 'appendonly'
        }
        try:
            with open(conf_file, 'r', encoding='utf-8') as f:
                for line in f:
                    stripped = line.strip()
                    if not stripped or stripped.startswith('#'):
                        continue
                    parts = stripped.split(None, 1)
                    if len(parts) == 2 and parts[0] in keys_map:
                        config[keys_map[parts[0]]] = parts[1].strip()
        except Exception:
            pass

    def get_db_config(self, db_id: str):
        db_obj = next((db for db in read_json(self.config_path) if db['id'] == db_id), None)
        if not db_obj: return {"status": "error", "message": DB_NOT_FOUND_MSG}

        engine, data_dir = db_obj['engine'], db_obj['dataDir']
        config = {"port": db_obj.get("port")}

        if engine == 'mysql':
            config.update({"bind_address": "127.0.0.1", "innodb_buffer_pool_size": "256M", "max_allowed_packet": "64M", "max_connections": "151", "character_set_server": "utf8mb4", "collation_server": "utf8mb4_unicode_ci", "default_storage_engine": "InnoDB"})
            self._parse_mysql_config(os.path.join(data_dir, MY_INI), config)
        elif engine == 'redis':
            config.update({"bind": "127.0.0.1", "maxmemory": "256mb", "maxmemory_policy": "noeviction", "databases": "16", "appendonly": "no"})
            self._parse_redis_config(os.path.join(data_dir, REDIS_CONF), config)
        else:
            config.update({"listen_addresses": "*", "shared_buffers": "128MB", "work_mem": "4MB", "maintenance_work_mem": "64MB", "effective_cache_size": "256MB", "max_connections": "100", "timezone": "UTC"})
            self._parse_postgres_config(os.path.join(data_dir, POSTGRESQL_CON), config)
            
        return {"status": "success", "config": config}

    def _process_config_line(self, line: str, keys: dict, found_keys: set) -> Optional[str]:
        for k, v in keys.items():
            if line.strip().startswith(k) and not line.strip().startswith('#'):
                found_keys.add(k)
                return f"{k} = {v}\n"
        return line

    def _insert_mysql_keys(self, new_lines: list, keys: dict, found_keys: set):
        section_idx = next((i for i, line in enumerate(new_lines) if MYSQLD_SECTION in line), None)
        if section_idx is None:
            new_lines.insert(0, f"{MYSQLD_SECTION}\n")
            idx = 1
        else:
            if not new_lines[section_idx].endswith("\n"):
                new_lines[section_idx] = f"{new_lines[section_idx]}\n"
            idx = section_idx + 1
        for k, v in keys.items():
            if k not in found_keys and v is not None: new_lines.insert(idx, f"{k} = {v}\n")

    def _update_config_lines(self, lines: list, keys: dict, is_mysql: bool) -> list:
        new_lines, found_keys = [], set()
        for line in lines:
            new_lines.append(self._process_config_line(line, keys, found_keys))
        
        if is_mysql:
            self._insert_mysql_keys(new_lines, keys, found_keys)
        else:
            for k, v in keys.items():
                if k not in found_keys and v is not None: new_lines.append(f"{k} = {v}\n")
                
        return new_lines

    def _update_redis_config_lines(self, lines: list, keys: dict) -> list:
        new_lines = []
        found_keys = set()
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith('#'):
                new_lines.append(line)
                continue
            parts = stripped.split(None, 1)
            key_name = parts[0] if (parts and parts[0] in keys) else None
            if key_name:
                found_keys.add(key_name)
                new_lines.append(f"{key_name} {keys[key_name]}\n")
            else:
                new_lines.append(line)

        for k, v in keys.items():
            if k not in found_keys and v is not None:
                new_lines.append(f"{k} {v}\n")
        return new_lines

    def save_db_config(self, db_id: str, new_config: dict):
        data = read_json(self.config_path)
        db_obj = next((db for db in data if db['id'] == db_id), None)
        if not db_obj: return {"status": "error", "message": DB_NOT_FOUND_MSG}

        was_running = check_port_in_use(db_obj['port'])
        db_obj['port'] = int(new_config.get('port', db_obj['port']))
        write_json(self.config_path, data)

        is_mysql = db_obj['engine'] == 'mysql'
        is_redis = db_obj['engine'] == 'redis'
        conf_name = CONFIG_FILE_MAP.get(db_obj['engine'], POSTGRESQL_CON)
        conf_file = os.path.join(db_obj['dataDir'], conf_name)
        lines = [f"{MYSQLD_SECTION}\n"] if is_mysql else []
        if os.path.exists(conf_file):
            with open(conf_file, 'r', encoding='utf-8') as f: lines = f.readlines()

        if is_mysql:
            keys = {"port": str(new_config.get("port")), "bind-address": new_config.get("bind_address"), "innodb_buffer_pool_size": new_config.get("innodb_buffer_pool_size"), "max_allowed_packet": new_config.get("max_allowed_packet"), "max_connections": str(new_config.get("max_connections")), "character-set-server": new_config.get("character_set_server"), "collation-server": new_config.get("collation_server"), "default-storage-engine": new_config.get("default_storage_engine")}
            new_lines = self._update_config_lines(lines, keys, is_mysql=True)
        elif is_redis:
            keys = {
                "port": str(new_config.get("port", db_obj['port'])),
                "bind": str(new_config.get("bind", "127.0.0.1")),
                "maxmemory": str(new_config.get("maxmemory", "256mb")),
                "maxmemory-policy": str(new_config.get("maxmemory_policy", "noeviction")),
                "databases": str(new_config.get("databases", "16")),
                "appendonly": str(new_config.get("appendonly", "no"))
            }
            new_lines = self._update_redis_config_lines(lines, keys)
        else:
            keys = {"port": str(new_config.get("port")), "listen_addresses": f"'{new_config.get('listen_addresses')}'", "shared_buffers": f"{new_config.get('shared_buffers')}", "work_mem": f"{new_config.get('work_mem')}", "maintenance_work_mem": f"{new_config.get('maintenance_work_mem')}", "effective_cache_size": f"{new_config.get('effective_cache_size')}", "max_connections": str(new_config.get("max_connections")), "timezone": f"'{new_config.get('timezone')}'"}
            new_lines = self._update_config_lines(lines, keys, is_mysql=False)

        with open(conf_file, 'w', encoding='utf-8') as f: f.writelines(new_lines)

        if was_running:
            self.stop_database(db_id)
            time.sleep(1)
            msg_key = "backend.database.config_saved_restarted" if self.start_database(db_id).get('status') == 'success' else "backend.database.config_saved_restart_failed"
        else:
            msg_key = "backend.database.config_saved_pending"

        self._log(msg_key, "success")
        return {"status": "success", "message": msg_key}
    
    @staticmethod
    def _escape_mysql_literal(val: str) -> str:
        return (val or "").replace("\\", "\\\\").replace("'", "''").replace("\n", "\\n").replace("\r", "\\r")

    @staticmethod
    def _build_env_with_secret(env_var: str, secret: str) -> dict:
        env = os.environ.copy()
        if secret:
            env[env_var] = secret
        return env

    @staticmethod
    def _build_resp_command(*tokens: str) -> bytes:
        parts = [f"*{len(tokens)}\r\n".encode("ascii")]
        for tok in tokens:
            tok_bytes = str(tok).encode("utf-8")
            parts.append(f"${len(tok_bytes)}\r\n".encode("ascii"))
            parts.append(tok_bytes)
            parts.append(b"\r\n")
        return b"".join(parts)

    def _change_mysql_credentials(self, db_obj: dict, username: str, old_pass: str, new_pass: str):
        exe = os.path.join(db_obj['installDir'], 'bin', 'mysql.exe' if sys.platform == 'win32' else 'mysql')
        cmd = [exe, "-u", username, f"-P{db_obj['port']}", "-h", "127.0.0.1"]
        env = self._build_env_with_secret("MYSQL_PWD", old_pass)

        safe_user = self._escape_mysql_literal(username)
        safe_pass = self._escape_mysql_literal(new_pass)
        cmd.extend(["-e", f"ALTER USER '{safe_user}'@'localhost' IDENTIFIED BY '{safe_pass}'; FLUSH PRIVILEGES;"])

        result = run_silent_command(cmd, env=env)
        if result.returncode != 0: raise RuntimeError(f"backend.database.mysql_fail|{result.stderr.strip()}")

    def _change_postgres_credentials(self, db_obj: dict, username: str, old_pass: str, new_pass: str):
        exe = os.path.join(db_obj['installDir'], 'bin', 'psql.exe' if sys.platform == 'win32' else 'psql')
        env = self._build_env_with_secret("PGPASSWORD", old_pass)
        
        safe_user = username.replace("\"", "\"\"")
        safe_pass = new_pass.replace("'", "''")
        cmd = [exe, "-U", username, "-p", str(db_obj['port']), "-h", "127.0.0.1", "-c", f"ALTER ROLE \"{safe_user}\" WITH PASSWORD '{safe_pass}';"]
        
        result = run_silent_command(cmd, env=env)
        if result.returncode != 0: raise RuntimeError(f"backend.database.postgres_fail|{result.stderr.strip()}")

    def change_db_credentials(self, db_id: str, username: str, old_pass: str, new_pass: str):
        db_obj = next((db for db in read_json(self.config_path) if db['id'] == db_id), None)
        if not db_obj: return {"status": "error", "message": DB_NOT_FOUND_MSG}
        if not check_port_in_use(db_obj['port']): return {"status": "error", "message": "backend.database.must_be_running"}

        try:
            if db_obj['engine'] == 'mysql':
                self._change_mysql_credentials(db_obj, username, old_pass, new_pass)
            elif db_obj['engine'] == 'postgres':
                self._change_postgres_credentials(db_obj, username, old_pass, new_pass)

            if username in ('root', 'postgres'):
                all_data = read_json(self.config_path)
                for item in all_data:
                    if item.get('id') == db_id:
                        item['rootPassword'] = new_pass
                write_json(self.config_path, all_data)

            self._log("backend.database.credentials_updated_log", "success")
            return {"status": "success", "message": "backend.database.password_updated_success"}
        except RuntimeError as e:
            err_parts = str(e).split('|', 1)
            return {"status": "error", "message": err_parts[0], "args": {"err": err_parts[1] if len(err_parts) > 1 else ""}}
        except Exception as e:
            return {"status": "error", "message": "backend.database.system_error", "args": {"e": str(e)}}

    # ==========================================
    # SCHEMA MANAGEMENT (MYSQL & POSTGRESQL)
    # ==========================================
    def _validate_schema_context(
        self, db_id: str, password: str = "", schema_name: Optional[str] = None, check_system: Optional[str] = None
    ) -> Tuple[Optional[dict], Optional[dict], str]:
        data = read_json(self.config_path)
        db_obj = next((db for db in data if db['id'] == db_id), None)
        if not db_obj:
            return None, {"status": "error", "message": DB_NOT_FOUND_MSG}, ""
        if db_obj.get('engine') == 'redis':
            return None, {"status": "error", "message": MSG_REDIS_NOT_SUPPORTED}, ""
        if schema_name is not None:
            clean_name = schema_name.strip()
            if not SCHEMA_NAME_PATTERN.match(clean_name):
                return None, {"status": "error", "message": MSG_SCHEMA_NAME_INVALID}, ""
            if check_system == "create" and clean_name.lower() in SYSTEM_SCHEMAS:
                return None, {"status": "error", "message": MSG_SCHEMA_ALREADY_EXISTS, "args": {"name": clean_name}}, ""
            if check_system == "drop" and clean_name.lower() in SYSTEM_SCHEMAS:
                return None, {"status": "error", "message": "backend.database.schema_system_protected", "args": {"name": clean_name}}, ""
        if not check_port_in_use(db_obj['port']):
            return None, {"status": "error", "message": MSG_MUST_BE_RUNNING}, ""
        pw = self._resolve_password(db_obj, password)
        return db_obj, None, pw

    def _run_mysql_cli(self, db_obj: dict, pw: str, query: str, extra_args: Optional[list]):
        cli = self._resolve_db_cli(db_obj, 'mysql')
        if not cli:
            return None, {"status": "error", "message": MSG_SCHEMA_CLI_NOT_FOUND, "args": {"cli": "mysql"}}
        cmd = [cli, "-u", "root", f"-P{db_obj['port']}", "-h", "127.0.0.1", MYSQL_SSL_DISABLE_FLAG]
        if extra_args:
            cmd.extend(extra_args)
        cmd.extend(["-e", query])
        env = self._build_env_with_secret("MYSQL_PWD", pw)
        return run_silent_command(cmd, env=env), None

    def _run_pg_cli(self, db_obj: dict, pw: str, query: str, extra_args: Optional[list]):
        cli = self._resolve_db_cli(db_obj, 'psql')
        if not cli:
            return None, {"status": "error", "message": MSG_SCHEMA_CLI_NOT_FOUND, "args": {"cli": "psql"}}
        cmd = [cli, "-U", "postgres", "-p", str(db_obj['port']), "-h", "127.0.0.1"]
        if extra_args:
            cmd.extend(extra_args)
        cmd.extend(["-c", query])
        env = self._build_env_with_secret("PGPASSWORD", pw)
        return run_silent_command(cmd, env=env), None

    def _execute_cli_command(
        self,
        db_obj: dict,
        pw: str,
        mysql_query: str,
        pg_query: str,
        extra_mysql_args: Optional[list] = None,
        extra_pg_args: Optional[list] = None
    ) -> Tuple[Optional[List[str]], Optional[dict], str]:
        engine = db_obj.get('engine')
        if engine == 'mysql':
            res, err_resp = self._run_mysql_cli(db_obj, pw, mysql_query, extra_mysql_args)
        else:
            res, err_resp = self._run_pg_cli(db_obj, pw, pg_query, extra_pg_args)

        if err_resp:
            return None, err_resp, ""

        raw_err = res.stderr.strip() if res.stderr else ""
        if res.returncode != 0:
            return None, {"status": "error", "message": MSG_SCHEMA_EXEC_FAILED, "args": {"err": raw_err}}, raw_err
        lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
        return lines, None, ""

    def list_schemas(self, db_id: str, password: str = "") -> dict:
        try:
            db_obj, err_resp, pw = self._validate_schema_context(db_id, password)
            if err_resp:
                return err_resp

            lines, err_exec, _ = self._execute_cli_command(
                db_obj,
                pw,
                "SHOW DATABASES;",
                "SELECT datname FROM pg_database WHERE datistemplate = false;",
                extra_mysql_args=["--batch", "--skip-column-names"],
                extra_pg_args=["-t", "-A"]
            )
            if err_exec:
                return err_exec

            schemas = [{"name": name, "is_system": name.lower() in SYSTEM_SCHEMAS} for name in (lines or [])]
            schemas.sort(key=lambda s: (1 if s["is_system"] else 0, s["name"].lower()))
            return {"status": "success", "data": schemas}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def create_schema(self, db_id: str, schema_name: str, password: str = "") -> dict:
        try:
            db_obj, err_resp, pw = self._validate_schema_context(db_id, password, schema_name, check_system="create")
            if err_resp:
                return err_resp

            schema_name = (schema_name or "").strip()
            mysql_q = f"CREATE DATABASE `{schema_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
            pg_q = f"CREATE DATABASE \"{schema_name}\" ENCODING 'UTF8';"
            _, err_exec, raw_err = self._execute_cli_command(db_obj, pw, mysql_q, pg_q)

            if err_exec:
                if raw_err and ("already exists" in raw_err.lower() or "database exists" in raw_err.lower()):
                    return {"status": "error", "message": MSG_SCHEMA_ALREADY_EXISTS, "args": {"name": schema_name}}
                return err_exec

            self._log("backend.database.schema_created_success", "success", {"name": schema_name})
            return {"status": "success", "message": "backend.database.schema_created_success", "args": {"name": schema_name}}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def drop_schema(self, db_id: str, schema_name: str, password: str = "") -> dict:
        try:
            db_obj, err_resp, pw = self._validate_schema_context(db_id, password, schema_name, check_system="drop")
            if err_resp:
                return err_resp

            schema_name = (schema_name or "").strip()
            mysql_q = f"DROP DATABASE `{schema_name}`;"
            pg_q = f"DROP DATABASE \"{schema_name}\";"
            _, err_exec, _ = self._execute_cli_command(db_obj, pw, mysql_q, pg_q)
            if err_exec:
                return err_exec

            self._log("backend.database.schema_dropped_success", "warn", {"name": schema_name})
            return {"status": "success", "message": "backend.database.schema_dropped_success", "args": {"name": schema_name}}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _run_mysql_export(self, db_obj: dict, pw: str, schema_name: str, target_path: str) -> Optional[dict]:
        cli = self._resolve_db_cli(db_obj, 'mysqldump') or self._resolve_db_cli(db_obj, 'mariadb-dump')
        if not cli:
            return {"status": "error", "message": MSG_SCHEMA_CLI_NOT_FOUND, "args": {"cli": "mysqldump"}}
        cmd = [cli, "-u", "root", f"-P{db_obj['port']}", "-h", "127.0.0.1", MYSQL_SSL_DISABLE_FLAG, schema_name]
        env = self._build_env_with_secret("MYSQL_PWD", pw)
        with open(target_path, 'wb') as out_f:
            res = subprocess.run(cmd, stdout=out_f, stderr=subprocess.PIPE, env=env, creationflags=get_silent_flags())
        if res.returncode != 0:
            err = res.stderr.decode('utf-8', errors='replace').strip()
            if os.path.exists(target_path):
                try:
                    os.remove(target_path)
                except Exception:
                    pass
            return {"status": "error", "message": MSG_SCHEMA_EXEC_FAILED, "args": {"err": err}}
        return None

    def _run_postgres_export(self, db_obj: dict, pw: str, schema_name: str, target_path: str) -> Optional[dict]:
        cli = self._resolve_db_cli(db_obj, 'pg_dump')
        if not cli:
            return {"status": "error", "message": MSG_SCHEMA_CLI_NOT_FOUND, "args": {"cli": "pg_dump"}}
        cmd = [cli, "-U", "postgres", "-p", str(db_obj['port']), "-h", "127.0.0.1", "-f", target_path, schema_name]
        env = self._build_env_with_secret("PGPASSWORD", pw)
        res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, env=env, creationflags=get_silent_flags())
        if res.returncode != 0:
            err = res.stderr.decode('utf-8', errors='replace').strip()
            if os.path.exists(target_path):
                try:
                    os.remove(target_path)
                except Exception:
                    pass
            return {"status": "error", "message": MSG_SCHEMA_EXEC_FAILED, "args": {"err": err}}
        return None

    def _resolve_schema_export_path(self, schema_name: str, target_path: str) -> Tuple[Optional[str], Optional[dict]]:
        backups_dir = os.path.join(self.data_dir, "backups")
        if not target_path or (isinstance(target_path, str) and not target_path.strip()):
            os.makedirs(backups_dir, exist_ok=True)
            resolved = safe_join_contained(backups_dir, f"{schema_name}_{int(time.time())}.sql")
            if not resolved:
                return None, {"status": "error", "message": "backend.error.path_traversal"}
            return resolved, None
        if not isinstance(target_path, str) or "\x00" in target_path:
            return None, {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "target_path"}}
        if ".." in target_path.replace("\\", "/").split("/"):
            return None, {"status": "error", "message": "backend.error.path_traversal"}
        if not os.path.isabs(target_path):
            resolved = safe_join_contained(backups_dir, target_path)
            if not resolved:
                return None, {"status": "error", "message": "backend.error.path_traversal"}
        else:
            resolved = os.path.realpath(target_path)
        if os.path.isdir(resolved):
            return None, {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "target_path"}}
        os.makedirs(os.path.dirname(resolved), exist_ok=True)
        return resolved, None

    @staticmethod
    def _validate_schema_import_path(source_path: str) -> Optional[dict]:
        if not isinstance(source_path, str) or "\x00" in source_path:
            return {"status": "error", "message": "backend.error.invalid_input", "args": {"detail": "source_path"}}
        if not source_path.strip():
            return {"status": "error", "message": "backend.database.schema_sql_file_invalid"}
        if ".." in source_path.replace("\\", "/").split("/"):
            return {"status": "error", "message": "backend.error.path_traversal"}
        if not os.path.exists(source_path) or os.path.isdir(source_path):
            return {"status": "error", "message": "backend.database.schema_sql_file_invalid"}
        return None

    def export_schema(self, db_id: str, schema_name: str, target_path: str = "", password: str = "") -> dict:
        try:
            db_obj, err_resp, pw = self._validate_schema_context(db_id, password, schema_name)
            if err_resp:
                return err_resp

            schema_name = (schema_name or "").strip()
            target_path, path_err = self._resolve_schema_export_path(schema_name, target_path)
            if path_err:
                return path_err

            if db_obj.get('engine') == 'mysql':
                err = self._run_mysql_export(db_obj, pw, schema_name, target_path)
            else:
                err = self._run_postgres_export(db_obj, pw, schema_name, target_path)

            if err:
                return err

            self._log("backend.database.schema_export_success", "success", {"name": schema_name})
            return {"status": "success", "message": "backend.database.schema_export_success", "args": {"name": schema_name}, "target_path": target_path}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def _run_mysql_import(self, db_obj: dict, pw: str, schema_name: str, source_path: str) -> Optional[dict]:
        cli = self._resolve_db_cli(db_obj, 'mysql')
        if not cli:
            return {"status": "error", "message": MSG_SCHEMA_CLI_NOT_FOUND, "args": {"cli": "mysql"}}
        cmd = [cli, "-u", "root", f"-P{db_obj['port']}", "-h", "127.0.0.1", MYSQL_SSL_DISABLE_FLAG, schema_name]
        env = self._build_env_with_secret("MYSQL_PWD", pw)
        with open(source_path, 'rb') as in_f:
            res = subprocess.run(cmd, stdin=in_f, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, creationflags=get_silent_flags())
        if res.returncode != 0:
            err = res.stderr.decode('utf-8', errors='replace').strip()
            return {"status": "error", "message": MSG_SCHEMA_EXEC_FAILED, "args": {"err": err}}
        return None

    def _run_postgres_import(self, db_obj: dict, pw: str, schema_name: str, source_path: str) -> Optional[dict]:
        cli = self._resolve_db_cli(db_obj, 'psql')
        if not cli:
            return {"status": "error", "message": MSG_SCHEMA_CLI_NOT_FOUND, "args": {"cli": "psql"}}
        cmd = [cli, "-U", "postgres", "-p", str(db_obj['port']), "-h", "127.0.0.1", "-d", schema_name, "-f", source_path]
        env = self._build_env_with_secret("PGPASSWORD", pw)
        res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, env=env, creationflags=get_silent_flags())
        if res.returncode != 0:
            err = res.stderr.decode('utf-8', errors='replace').strip()
            return {"status": "error", "message": MSG_SCHEMA_EXEC_FAILED, "args": {"err": err}}
        return None

    def import_schema(self, db_id: str, schema_name: str, source_path: str, password: str = "") -> dict:
        try:
            db_obj, err_resp, pw = self._validate_schema_context(db_id, password, schema_name)
            if err_resp:
                return err_resp

            schema_name = (schema_name or "").strip()
            path_err = self._validate_schema_import_path(source_path)
            if path_err:
                return path_err

            # Auto-ensure database exists before importing into it
            self.create_schema(db_id, schema_name, password)

            if db_obj.get('engine') == 'mysql':
                err = self._run_mysql_import(db_obj, pw, schema_name, source_path)
            else:
                err = self._run_postgres_import(db_obj, pw, schema_name, source_path)

            if err:
                return err

            self._log("backend.database.schema_import_success", "success", {"name": schema_name})
            return {"status": "success", "message": "backend.database.schema_import_success", "args": {"name": schema_name}}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    # ==========================================
    # REDIS QUICK ACTIONS & METRICS
    # ==========================================
    @staticmethod
    def _parse_redis_key_value_lines(text: str) -> tuple[dict, int]:
        parsed = {}
        total_keys = 0
        for line in text.splitlines():
            clean = line.strip()
            if not clean or clean.startswith('#') or ':' not in clean:
                continue
            k, v = clean.split(':', 1)
            k, v = k.strip(), v.strip()
            parsed[k] = v
            if k.startswith('db') and 'keys=' in v:
                m = re.search(r'keys=(\d+)', v)
                if m:
                    total_keys += int(m.group(1))
        return parsed, total_keys

    def _parse_redis_info_text(self, text: str) -> dict:
        parsed, total_keys = self._parse_redis_key_value_lines(text)

        clients = int(parsed.get('connected_clients', 0)) if parsed.get('connected_clients', '').isdigit() else 0
        uptime_days = int(parsed.get('uptime_in_days', 0)) if parsed.get('uptime_in_days', '').isdigit() else 0
        uptime_seconds = int(parsed.get('uptime_in_seconds', 0)) if parsed.get('uptime_in_seconds', '').isdigit() else 0
        ops_per_sec = int(parsed.get('instantaneous_ops_per_sec', 0)) if parsed.get('instantaneous_ops_per_sec', '').isdigit() else 0
        used_memory_human = parsed.get('used_memory_human', '0B')
        used_memory_peak_human = parsed.get('used_memory_peak_human', '0B')
        redis_version = parsed.get('redis_version', '')

        return {
            "version": redis_version,
            "uptime_days": uptime_days,
            "uptime_seconds": uptime_seconds,
            "clients": clients,
            "used_memory_human": used_memory_human,
            "used_memory_peak_human": used_memory_peak_human,
            "total_keys": total_keys,
            "ops_per_sec": ops_per_sec,
            "raw": parsed
        }

    @staticmethod
    def _send_redis_socket(port: int, pw: str, cmd_str: str) -> Tuple[bool, str]:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=2.0) as s:
                s.settimeout(2.0)
                if pw:
                    s.sendall(DatabaseManager._build_resp_command("AUTH", pw))
                    auth_resp = s.recv(1024).decode('utf-8', errors='replace')
                    if not auth_resp.startswith("+OK"):
                        return False, f"AUTH error: {auth_resp.strip()}"
                s.sendall(f"{cmd_str}\r\n".encode('utf-8'))
                chunks = []
                while True:
                    try:
                        chunk = s.recv(4096)
                        if not chunk:
                            break
                        chunks.append(chunk)
                        if b"+OK\r\n" in chunk or b"-ERR" in chunk or len(chunk) < 4096:
                            break
                    except socket.timeout:
                        break
                data = b"".join(chunks).decode('utf-8', errors='replace')
                if data:
                    return True, data
        except Exception:
            pass
        return False, ""

    def _execute_redis_command(self, db_obj: dict, cmd_tokens: list) -> Tuple[bool, str]:
        port = int(db_obj.get('port', 6379))
        pw = db_obj.get('rootPassword', '')
        cmd_str = " ".join(cmd_tokens)

        # 1. Try TCP socket
        sock_ok, sock_data = self._send_redis_socket(port, pw, cmd_str)
        if sock_ok or (sock_data and sock_data.startswith("AUTH error:")):
            return sock_ok, sock_data

        # 2. Fallback to redis-cli if available
        cli = self._resolve_db_cli(db_obj, 'redis-cli')
        if cli:
            cmd = [cli, "-p", str(port)]
            cmd.extend(cmd_tokens)
            env = self._build_env_with_secret("REDISCLI_AUTH", pw)
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, env=env, creationflags=get_silent_flags(), timeout=5)
                if res.returncode == 0:
                    return True, res.stdout
                return False, res.stderr or res.stdout
            except Exception as e:
                return False, str(e)

        return False, "Failed to connect to Redis"

    def get_redis_stats(self, db_id: str) -> dict:
        try:
            data = read_json(self.config_path)
            db_obj = next((db for db in data if db['id'] == db_id), None)
            if not db_obj:
                return {"status": "error", "message": DB_NOT_FOUND_MSG}
            if db_obj.get('engine') != 'redis':
                return {"status": "error", "message": "backend.database.not_redis_instance"}
            if not check_port_in_use(db_obj['port']):
                return {"status": "error", "message": MSG_MUST_BE_RUNNING}

            success, output = self._execute_redis_command(db_obj, ["INFO"])
            if not success or not output:
                return {"status": "error", "message": "backend.database.redis_command_failed", "args": {"err": output}}

            stats = self._parse_redis_info_text(output)
            return {"status": "success", "stats": stats}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}

    def flush_redis_db(self, db_id: str, async_flush: bool = True) -> dict:
        try:
            data = read_json(self.config_path)
            db_obj = next((db for db in data if db['id'] == db_id), None)
            if not db_obj:
                return {"status": "error", "message": DB_NOT_FOUND_MSG}
            if db_obj.get('engine') != 'redis':
                return {"status": "error", "message": "backend.database.not_redis_instance"}
            if not check_port_in_use(db_obj['port']):
                return {"status": "error", "message": MSG_MUST_BE_RUNNING}

            cmd_tokens = ["FLUSHALL", "ASYNC"] if async_flush else ["FLUSHALL"]
            success, output = self._execute_redis_command(db_obj, cmd_tokens)
            if not success or ("+OK" not in output and "OK" not in output):
                return {"status": "error", "message": "backend.database.redis_flush_failed", "args": {"err": output}}

            self._log("backend.database.redis_flushed", "success", {"port": db_obj['port']})
            return {"status": "success", "message": "backend.database.redis_flushed", "args": {"port": db_obj['port']}}
        except Exception as e:
            return {"status": "error", "message": MSG_UNEXPECTED_ERROR, "args": {"e": str(e)}}
        
    # ==========================================
    # MASTER CONTROLLER (UNIVERSAL SERVICE STANDARD)
    # ==========================================
    def check_is_running(self):
        for v in tuple(self.processes):
            if self.processes[v].poll() is not None:
                self.processes.pop(v, None)
        return len(self.processes) > 0

    def _get_preferred_dbs(self, dbs):
        dashboard_json = os.path.join(self.data_dir, 'dashboard.json')
        dashboard_data = read_json(dashboard_json, dict)
        # read_json() TIDAK menjamin dict hanya karena default_type=dict -- parameter itu
        # cuma dipakai saat file kosong/tidak ada. Jika isi file valid JSON tapi bukan objek
        # (mis. string sisa dari file lama/rusak), .get() langsung akan melempar
        # AttributeError "'str' object has no attribute 'get'". Lihat docs/known_bugs.md.
        selected = dashboard_data.get('selected_database', []) if isinstance(dashboard_data, dict) else []
        valid = [db['id'] for db in dbs if db['id'] in selected]
        if valid: return valid
            
        fallback = []
        mysql_dbs = sorted([db for db in dbs if db['engine'] == 'mysql'], key=lambda x: [int(i) for i in re.findall(r'\d+', x['version'])], reverse=True)
        if mysql_dbs: fallback.append(mysql_dbs[0]['id'])
            
        pg_dbs = sorted([db for db in dbs if db['engine'] == 'postgres'], key=lambda x: [int(i) for i in re.findall(r'\d+', x['version'])], reverse=True)
        if pg_dbs: fallback.append(pg_dbs[0]['id'])
            
        redis_dbs = sorted([db for db in dbs if db['engine'] == 'redis'], key=lambda x: [int(i) for i in re.findall(r'\d+', x['version'])], reverse=True)
        if redis_dbs: fallback.append(redis_dbs[0]['id'])
        return fallback

    def start_all(self):
        dbs = self.get_installed().get('data', [])
        if not dbs: return {"status": "error", "message": "backend.database.none_installed"}
            
        target_ids, success = self._get_preferred_dbs(dbs), 0
        for db in dbs:
            if db['id'] in target_ids and not check_port_in_use(db['port']):
                if self.start_database(db['id']).get('status') == 'success': success += 1
        
        if success > 0: return {"status": "success", "message": "backend.database.multi_running", "args": {"count": success}}
        return {"status": "success", "message": "backend.database.already_running"} if self.check_is_running() else {"status": "error", "message": "backend.database.start_failed"}

    def stop_all(self):
        dbs, stopped = self.get_installed().get('data', []), 0
        for db in dbs:
            if db['id'] in self._get_preferred_dbs(dbs) and check_port_in_use(db['port']):
                self.stop_database(db['id'])
                stopped += 1
        return {"status": "success", "message": "backend.database.multi_stopped" if stopped > 0 else "backend.database.none_running", "args": {"count": stopped}}
