import json
import os
import sys
import shutil
import socket
import subprocess
import time
import psutil
from typing import List, Optional, Dict, Any, Tuple
from core.utils.file_utils import is_path_within

def get_project_root():
    """ 
    Mendapatkan root direktori yang aman.
    Jika berupa .exe, gunakan folder tempat .exe berada (Portable Mode).
    Jika berupa .py, gunakan folder root proyek.
    """
    if getattr(sys, 'frozen', False):
        # Berjalan sebagai executable PyInstaller (.exe)
        # Menghasilkan path folder tempat executable tersebut diletakkan
        exe = sys.executable
        if '\\' in exe and '/' not in exe:
            import ntpath
            return ntpath.dirname(exe)
        return os.path.dirname(exe)
    else:
        # Berjalan sebagai script Python normal (.py)
        # Asumsi: file ini ada di core/utils/system_utils.py (mundur 3 level ke root)
        return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def is_test_mode() -> bool:
    """
    Mendeteksi mode test E2E terisolasi (VYLOSERVE_TEST_MODE=1).
    Fail-closed: selalu False jika berjalan sebagai binary frozen (.exe).
    """
    if getattr(sys, 'frozen', False):
        return False
    return os.environ.get('VYLOSERVE_TEST_MODE') == '1'


def get_data_dir(root_dir: Optional[str] = None) -> str:
    """
    Mengembalikan direktori data aplikasi.
    Dalam mode test terisolasi, mengarahkan ke VYLOSERVE_TEST_DATA_DIR yang dinormalisasi
    (atau direktori temp khusus test) agar tidak pernah menyentuh data/ repo.
    """
    if is_test_mode():
        env_dir = os.environ.get('VYLOSERVE_TEST_DATA_DIR', '').strip()
        if env_dir:
            return os.path.realpath(env_dir)
        import tempfile
        return os.path.realpath(os.path.join(tempfile.gettempdir(), 'vyloserve_test_data'))
    base_root = root_dir if root_dir is not None else get_project_root()
    return os.path.join(base_root, 'data')

def get_resource_path(relative_path: str) -> str:
    """
    Mendapatkan path absolut ke resource/aset internal aplikasi,
    kompatibel untuk mode Development maupun PyInstaller bundle (sys._MEIPASS).
    """
    base_path = getattr(sys, '_MEIPASS', None)
    if not base_path:
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)

def get_backup_dir() -> str:
    """
    Mendapatkan path direktori penyimpanan persisten cadangan (backup) aplikasi VyloServe.
    Di Windows: %APPDATA%/VyloServe/backups
    Di Linux / Mac: ~/.config/vyloserve/backups
    Direktori ini berada di luar root folder instalasi aplikasi sehingga tidak pernah
    terhapus/tertimpa saat installer update dieksekusi.
    """
    if sys.platform == 'win32':
        appdata = os.environ.get('APPDATA')
        if not appdata:
            appdata = os.path.expanduser('~')
        backup_dir = os.path.join(appdata, 'VyloServe', 'backups')
    else:
        xdg_config = os.environ.get('XDG_CONFIG_HOME', os.path.expanduser('~/.config'))
        backup_dir = os.path.join(xdg_config, 'vyloserve', 'backups')

    try:
        os.makedirs(backup_dir, exist_ok=True)
    except Exception:
        pass
    return backup_dir

def get_silent_flags() -> int:
    """
    Mendapatkan creation flags untuk menyembunyikan jendela console (CMD) di OS Windows.
    Sangat penting agar background process tidak memunculkan popup hitam.
    
    Returns:
        int: Flag CREATE_NO_WINDOW untuk Windows, atau 0 untuk Mac/Linux.
    """
    return 0x08000000 if sys.platform == 'win32' else 0

def run_silent_command(
    cmd: List[str],
    cwd: Optional[str] = None,
    env: Optional[dict] = None,
    encoding: str = "utf-8",
    timeout: Optional[float] = 30
) -> subprocess.CompletedProcess:
    """
    Menjalankan command shell (subprocess.run) secara tersembunyi (tanpa jendela console).
    Digunakan untuk perintah yang ditunggu hingga selesai (Synchronous).
    
    Args:
        cmd (List[str]): Perintah yang akan dieksekusi dalam bentuk list.
        cwd (str, optional): Direktori kerja (Current Working Directory).
        env (dict, optional): Environment variables khusus (misal untuk PHP).
        encoding (str, optional): Encoding untuk output stdout/stderr.
        timeout (float, optional): Batas waktu eksekusi dalam detik (default 30).
        
    Returns:
        subprocess.CompletedProcess: Hasil eksekusi dari subprocess.
    """
    try:
        return subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            creationflags=get_silent_flags(),
            capture_output=True,
            text=True,
            encoding=encoding,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        stdout_val = exc.stdout.decode(encoding, errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr_val = exc.stderr.decode(encoding, errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        if not stderr_val:
            stderr_val = f"Command timed out after {timeout}s"
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=-1,
            stdout=stdout_val,
            stderr=stderr_val,
        )

def start_silent_process(cmd: List[str], cwd: Optional[str] = None, env: Optional[dict] = None) -> subprocess.Popen:
    """
    Menjalankan proses di latar belakang (subprocess.Popen) secara tersembunyi.
    Digunakan untuk service yang berjalan terus-menerus (Asynchronous) seperti PHP-CGI/Apache.
    
    Args:
        cmd (List[str]): Perintah eksekusi.
        cwd (str, optional): Direktori kerja.
        env (dict, optional): Environment variables khusus.
        
    Returns:
        subprocess.Popen: Objek proses yang sedang berjalan.
    """
    return subprocess.Popen(
        cmd, 
        cwd=cwd,
        env=env,
        creationflags=get_silent_flags(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )

def check_port_in_use(port: int, host: str = '127.0.0.1', timeout: float = 0.05) -> bool:
    """
    Mengecek apakah sebuah Port TCP sedang digunakan/terbuka.
    Dioptimasi menggunakan Timeout kecil agar tidak membekukan (blocking) aplikasi.
    
    Args:
        port (int): Nomor port yang akan di cek.
        host (str, optional): Host target (Default localhost).
        timeout (float, optional): Batas waktu tunggu dalam detik.
        
    Returns:
        bool: True jika port sedang digunakan (terbuka), False jika kosong.
    """
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except OSError:
        # Fallback manual ke IPv6 murni jika socket.create_connection gagal di localhost
        if host == '127.0.0.1' or host == 'localhost':
            try:
                with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
                    s.settimeout(timeout)
                    return s.connect_ex(('::1', int(port))) == 0
            except Exception: pass
        return False

# ==========================================
# CROSS-PLATFORM SYSTEM ABSTRACTIONS
# ==========================================

def open_path_in_file_manager(target: str) -> bool:
    """
    Membuka file atau folder pada File Manager default OS (Explorer di Windows, Finder di macOS, xdg-open di Linux).
    Menggantikan pemanggilan os.startfile() secara cross-platform.
    """
    if not target:
        return False
    if sys.platform != 'win32' and not os.path.exists(target):
        return False
    if sys.platform == 'win32':
        os.startfile(target)
        return True
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', target])
        return True
    else:
        subprocess.Popen(['xdg-open', target])
        return True

def _signal_process(proc: Any, force: bool = False) -> None:
    try:
        if force:
            proc.kill()
        else:
            proc.terminate()
    except psutil.Error:
        pass


def kill_process_tree(
    pid: int,
    timeout: float = 3.0,
    include_parent: bool = True,
    force: bool = False,
) -> bool:
    """
    Menghentikan proses beserta seluruh child process secara aman dan bersih lintas-platform
    menggunakan psutil (menggantikan pemanggilan command shell taskkill / kill -9).
    """
    if not pid:
        return False
    try:
        int_pid = int(pid)
        if int_pid <= 1 or (include_parent and int_pid == os.getpid()):
            return False
    except (ValueError, TypeError):
        return False
    try:
        parent = psutil.Process(int_pid)
        children = parent.children(recursive=True)
        for child in children:
            _signal_process(child, force=force)
        if include_parent:
            _signal_process(parent, force=force)

        targets = children + ([parent] if include_parent else [])
        _, alive = psutil.wait_procs(targets, timeout=timeout)
        for p in alive:
            _signal_process(p, force=True)
        return True
    except psutil.Error:
        return False
    except Exception:
        return False

def acquire_single_instance_lock(lock_name: str) -> Tuple[bool, Any]:
    """
    Mendapatkan single-instance lock pada OS non-Windows menggunakan fcntl.flock.
    Mengembalikan (is_first_instance, lock_file_handle).
    """
    if sys.platform == 'win32':
        return True, None
    try:
        import fcntl
        lock_dir = os.path.join(os.path.expanduser('~'), '.vyloserve')
        os.makedirs(lock_dir, exist_ok=True)
        lock_file_path = os.path.join(lock_dir, f"{lock_name}.lock")
        lock_file = open(lock_file_path, 'w')
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True, lock_file
    except OSError:
        return False, None
    except Exception:
        return True, None

def get_ipc_endpoint(is_production: bool = False) -> Tuple[str, str]:
    """
    Mendapatkan (address, family) untuk multiprocessing.connection Listener/Client lintas platform.
    Windows menggunakan Named Pipe ('AF_PIPE'), Linux/macOS menggunakan Unix Domain Socket ('AF_UNIX').
    """
    test_mode = is_test_mode()
    if sys.platform == 'win32':
        if test_mode:
            return r'\\.\pipe\VyloServe_Test_IPC_v1', 'AF_PIPE'
        pipe_name = r'\\.\pipe\VyloServe_IPC_v1' if is_production else r'\\.\pipe\VyloServe_Dev_IPC_v1'
        return pipe_name, 'AF_PIPE'
    else:
        sock_dir = os.path.join(os.path.expanduser('~'), '.vyloserve')
        os.makedirs(sock_dir, exist_ok=True)
        if test_mode:
            sock_name = 'vyloserve_test_ipc.sock'
        else:
            sock_name = 'vyloserve_ipc.sock' if is_production else 'vyloserve_dev_ipc.sock'
        sock_path = os.path.join(sock_dir, sock_name)
        return sock_path, 'AF_UNIX'

# ==========================================
# WINDOWS USER REGISTRY & PATH MANAGEMENT
# ==========================================
HWND_BROADCAST = 0xFFFF
WM_SETTINGCHANGE = 0x001A
SMTO_ABORTIFHUNG = 0x0002

def broadcast_environment_change(timeout_ms: int = 5000) -> bool:
    """
    Mengirimkan broadcast WM_SETTINGCHANGE ('Environment') ke seluruh jendela OS
    agar perubahan PATH / Environment Variable Windows langsung aktif di sesi CMD/PowerShell baru.
    """
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST,
            WM_SETTINGCHANGE,
            0,
            'Environment',
            SMTO_ABORTIFHUNG,
            timeout_ms,
            ctypes.byref(result)
        )
        return True
    except Exception:
        return False

def get_user_path_entries() -> List[str]:
    """
    Membaca daftar entri PATH pengguna dari Registry Windows (HKCU\\Environment).
    """
    if sys.platform != 'win32':
        return []
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Environment', 0, winreg.KEY_READ)
        try:
            path_val, _ = winreg.QueryValueEx(key, 'Path')
            return [p for p in path_val.split(';') if p.strip()]
        except FileNotFoundError:
            return []
        finally:
            try: winreg.CloseKey(key)
            except Exception: pass
    except Exception:
        return []

def is_in_user_path(target_path: str) -> bool:
    """
    Mengecek apakah suatu direktori/file sudah terdaftar di HKCU User PATH (Windows)
    atau memiliki symlink aktif di ~/.local/bin (Linux).
    """
    if not target_path:
        return False
    if sys.platform != 'win32':
        user_bin = os.path.expanduser('~/.local/bin')
        if not os.path.exists(user_bin):
            return False
        real_target = os.path.realpath(target_path)
        try:
            for item in os.listdir(user_bin):
                p = os.path.join(user_bin, item)
                if os.path.islink(p):
                    target = os.path.realpath(p)
                    if is_path_within(target, real_target):
                        return True
        except Exception:
            pass
        return False

    normalized_target = os.path.normpath(target_path).lower().rstrip('\\/')
    entries = [os.path.normpath(p).lower().rstrip('\\/') for p in get_user_path_entries()]
    return normalized_target in entries

def _filter_prefix(current: List[str], prefix: str) -> Tuple[List[str], bool]:
    norm_prefix = os.path.normpath(prefix).lower()
    new_list = [p for p in current if not os.path.normpath(p).lower().startswith(norm_prefix)]
    return new_list, len(new_list) != len(current)

def _remove_path_entries(current: List[str], remove_paths: List[str]) -> Tuple[List[str], bool]:
    res = list(current)
    modified = False
    for rp in remove_paths:
        norm_rp = os.path.normpath(rp).lower()
        idx = next((i for i, p in enumerate(res) if os.path.normpath(p).lower() == norm_rp), None)
        if idx is not None:
            res.pop(idx)
            modified = True
    return res, modified

def _append_unique_paths(current: List[str], add_paths: List[str]) -> Tuple[List[str], bool]:
    res = list(current)
    norm_set = {os.path.normpath(p).lower() for p in res}
    modified = False
    for ap in add_paths:
        norm_ap = os.path.normpath(ap)
        if norm_ap.lower() not in norm_set:
            res.append(norm_ap)
            norm_set.add(norm_ap.lower())
            modified = True
    return res, modified

def modify_user_path(
    add_paths: Optional[List[str]] = None,
    remove_paths: Optional[List[str]] = None,
    remove_prefix: Optional[str] = None,
    auto_broadcast: bool = False
) -> bool:
    """
    Menambah atau menghapus path dari Registry User PATH (HKCU\\Environment).
    Jika auto_broadcast=True, otomatis memanggil broadcast_environment_change().
    Mengembalikan True jika terjadi perubahan pada PATH.
    """
    if sys.platform != 'win32':
        return False
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Environment', 0, winreg.KEY_ALL_ACCESS)
    try:
        try:
            path_val, _ = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            path_val = ""
        current = [p for p in path_val.split(';') if p.strip()]
        modified = False

        if remove_prefix:
            current, mod = _filter_prefix(current, remove_prefix)
            modified = modified or mod

        if remove_paths:
            current, mod = _remove_path_entries(current, remove_paths)
            modified = modified or mod

        if add_paths:
            current, mod = _append_unique_paths(current, add_paths)
            modified = modified or mod

        if modified:
            new_path_str = ';'.join(current)
            winreg.SetValueEx(key, 'Path', 0, winreg.REG_EXPAND_SZ, new_path_str)
            if auto_broadcast:
                broadcast_environment_change()
        return modified
    finally:
        try: winreg.CloseKey(key)
        except Exception: pass



# ==========================================
# EXTERNAL EXECUTABLE DETECTION (WITH TTL CACHE)
# ==========================================
_EXTERNAL_EXE_CACHE: Dict[str, Tuple[float, Optional[str]]] = {}
_CACHE_TTL_SECONDS = 30.0

def clear_external_exe_cache() -> None:
    """Mengosongkan cache deteksi biner eksternal."""
    _EXTERNAL_EXE_CACHE.clear()

def find_external_executable(
    command: str,
    vyloserve_bin: str = "",
    extra_paths: Optional[List[str]] = None,
    ttl: float = _CACHE_TTL_SECONDS
) -> Optional[str]:
    """
    Mendeteksi file biner executable di host OS di luar direktori VyloServe.
    Menerapkan 3 lapis deteksi (where.exe / registry PATH / extra paths & shutil.which)
    serta dilengkapi in-memory TTL caching untuk efisiensi performa.
    """
    extra_key = "|".join(extra_paths) if extra_paths else ""
    cache_key = f"{command}:{vyloserve_bin}:{extra_key}"
    now = time.time()
    if cache_key in _EXTERNAL_EXE_CACHE:
        cached_time, cached_val = _EXTERNAL_EXE_CACHE[cache_key]
        if now - cached_time < ttl:
            if cached_val is None or os.path.exists(cached_val):
                return cached_val

    result = _lookup_external_executable(command, vyloserve_bin, extra_paths)
    _EXTERNAL_EXE_CACHE[cache_key] = (now, result)
    return result

def _find_via_where_cmd(command: str, vyloserve_bin: str) -> Optional[str]:
    try:
        res = subprocess.run(
            ['where', command],
            capture_output=True,
            text=True,
            creationflags=get_silent_flags(),
            timeout=5,
        )
        if res.returncode == 0:
            for p in res.stdout.strip().split('\n'):
                p_clean = os.path.normpath(p.strip())
                if p_clean and (not vyloserve_bin or not is_path_within(p_clean, vyloserve_bin)):
                    real_p = os.path.realpath(p_clean)
                    if vyloserve_bin and is_path_within(real_p, vyloserve_bin):
                        continue
                    return p_clean
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None

def _read_registry_path_entries(hkey, subkey: str) -> List[str]:
    import winreg
    try:
        with winreg.OpenKey(hkey, subkey, 0, winreg.KEY_READ) as key:
            sys_path, _ = winreg.QueryValueEx(key, 'Path')
            if sys_path:
                return sys_path.split(';')
    except (OSError, winreg.error):
        pass
    return []

def _find_via_registry_path(command: str, vyloserve_bin: str) -> Optional[str]:
    import shutil
    import winreg
    raw_paths = _read_registry_path_entries(
        winreg.HKEY_LOCAL_MACHINE,
        r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'
    )
    raw_paths.extend(_read_registry_path_entries(
        winreg.HKEY_CURRENT_USER,
        r'Environment'
    ))

    clean_paths = []
    for p in raw_paths:
        p_clean = p.strip(' "\'')
        if p_clean:
            p_expanded = os.path.expandvars(p_clean)
            if not vyloserve_bin or not is_path_within(p_expanded, vyloserve_bin):
                clean_paths.append(p_expanded)

    return shutil.which(command, path=os.pathsep.join(clean_paths))

def _find_in_extra_paths(extra_paths: Optional[List[str]]) -> Optional[str]:
    if extra_paths:
        for ep in extra_paths:
            if ep and os.path.exists(ep):
                return ep
    return None

def _find_via_windows(
    command: str,
    vyloserve_bin: str,
    extra_paths: Optional[List[str]] = None
) -> Optional[str]:
    found = _find_via_where_cmd(command, vyloserve_bin)
    if found:
        return found

    try:
        found_reg = _find_via_registry_path(command, vyloserve_bin)
        if found_reg:
            return found_reg
    except Exception:
        pass

    return _find_in_extra_paths(extra_paths)

def _find_via_posix_path(
    command: str,
    vyloserve_bin: str,
    extra_paths: Optional[List[str]] = None
) -> Optional[str]:
    env_path = os.environ.get('PATH', '')
    raw_paths = [
        p for p in env_path.split(os.pathsep)
        if p and (not vyloserve_bin or not is_path_within(p, vyloserve_bin))
    ]
    if extra_paths:
        for ep in extra_paths:
            if ep and ep not in raw_paths and (not vyloserve_bin or not is_path_within(ep, vyloserve_bin)):
                raw_paths.append(ep)
    for p_dir in raw_paths:
        if not os.path.isdir(p_dir):
            continue
        cand_path = os.path.join(p_dir, command)
        if os.path.isfile(cand_path) and os.access(cand_path, os.X_OK):
            real_target = os.path.realpath(cand_path)
            if vyloserve_bin and is_path_within(real_target, vyloserve_bin):
                continue
            return cand_path
    return None

def _lookup_external_executable(
    command: str,
    vyloserve_bin: str = "",
    extra_paths: Optional[List[str]] = None
) -> Optional[str]:
    norm_vylo = os.path.normpath(vyloserve_bin) if vyloserve_bin else ""
    if sys.platform == 'win32':
        return _find_via_windows(command, norm_vylo, extra_paths)
    return _find_via_posix_path(command, norm_vylo, extra_paths)

# ==========================================
# DWM WIN32 TITLEBAR THEME CONSTANTS & PALETTES
# ==========================================
DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1 = 19
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36

THEME_TITLEBAR_CONFIGS = {
    "vyloserve-dark": {
        "bg": "#0b0e14",
        "text": "#f8fafc",
        "border": "#131822",
        "dark_mode": True,
    },
    "vyloserve-light": {
        "bg": "#f8fafc",
        "text": "#0f172a",
        "border": "#e2e8f0",
        "dark_mode": False,
    },
    "darcula-dark": {
        "bg": "#2b2b2b",
        "text": "#a9b7c6",
        "border": "#3c3f41",
        "dark_mode": True,
    },
    "solarized-dark": {
        "bg": "#002b36",
        "text": "#93a1a1",
        "border": "#073642",
        "dark_mode": True,
    },
    "solarized-light": {
        "bg": "#fdf6e3",
        "text": "#657b83",
        "border": "#eee8d5",
        "dark_mode": False,
    },
    "high-contrast-dark": {
        "bg": "#000000",
        "text": "#ffffff",
        "border": "#333333",
        "dark_mode": True,
    },
    "high-contrast-light": {
        "bg": "#ffffff",
        "text": "#000000",
        "border": "#cccccc",
        "dark_mode": False,
    },
    "monokai-dark": {
        "bg": "#272822",
        "text": "#f8f8f2",
        "border": "#3e3d32",
        "dark_mode": True,
    },
    "dracula-dark": {
        "bg": "#282a36",
        "text": "#f8f8f2",
        "border": "#44475a",
        "dark_mode": True,
    },
    "xp-luna-light": {
        "bg": "#0054e3",
        "text": "#ffffff",
        "border": "#003c74",
        "dark_mode": False,
    },
    "xp-zune-dark": {
        "bg": "#1e1e21",
        "text": "#f4f4f5",
        "border": "#e35c00",
        "dark_mode": True,
    },
    "catppuccin-dark": {
        "bg": "#1e1e2e",
        "text": "#cdd6f4",
        "border": "#313244",
        "dark_mode": True,
    },
    "tokyo-night-dark": {
        "bg": "#1a1b26",
        "text": "#c0caf5",
        "border": "#24283b",
        "dark_mode": True,
    },
    "gruvbox-dark": {
        "bg": "#282828",
        "text": "#ebdbb2",
        "border": "#3c3836",
        "dark_mode": True,
    },
    "nord-dark": {
        "bg": "#2e3440",
        "text": "#eceff4",
        "border": "#3b4252",
        "dark_mode": True,
    },
}

def hex_to_colorref(hex_color: str) -> int:
    """
    Mengonversi string hex warna (#RRGGBB atau #RGB) ke format COLORREF Win32 (0x00BBGGRR).
    Jika format tidak valid, mengembalikan 0.
    """
    if not hex_color or not isinstance(hex_color, str):
        return 0
    clean_hex = hex_color.lstrip('#').strip()
    if len(clean_hex) == 3:
        clean_hex = ''.join(c * 2 for c in clean_hex)
    if len(clean_hex) != 6:
        return 0
    try:
        r = int(clean_hex[0:2], 16)
        g = int(clean_hex[2:4], 16)
        b = int(clean_hex[4:6], 16)
        return (b << 16) | (g << 8) | r
    except ValueError:
        return 0

def get_theme_titlebar_palette(theme_name: Optional[str]) -> Dict[str, Any]:
    """
    Mendapatkan konfigurasi warna titlebar (bg, text, border, dark_mode) berdasarkan nama tema.
    Menyediakan fallback cerdas jika tema kustom atau tidak dikenali.
    """
    if theme_name and theme_name in THEME_TITLEBAR_CONFIGS:
        return THEME_TITLEBAR_CONFIGS[theme_name]

    # Fallback cerdas berdasarkan deteksi kata kunci nama tema
    is_light = bool(theme_name and "light" in theme_name.lower())
    if is_light:
        return {
            "bg": "#f8fafc",
            "text": "#0f172a",
            "border": "#e2e8f0",
            "dark_mode": False,
        }
    return {
        "bg": "#0f172a",
        "text": "#f8fafc",
        "border": "#1e293b",
        "dark_mode": True,
    }

def sync_theme_bootstrap_file(theme_name: Optional[str]) -> bool:
    """
    Menuliskan variabel __VYLO_INITIAL_THEME__ ke file JavaScript statis (vylo-theme.js)
    di folder public dan dist frontend. File ini dimuat secara sinkron di <head> index.html
    sehingga tema terpilih langsung aktif pada First Contentful Paint (FCP) dan skeleton loading,
    mencegah Flash of Incorrect Theme (FOIT) saat aplikasi dibuka kembali.
    """
    if not isinstance(theme_name, str) or theme_name not in THEME_TITLEBAR_CONFIGS:
        theme_name = "vyloserve-dark"
    root = get_project_root()
    content = f"window.__VYLO_INITIAL_THEME__ = {json.dumps(theme_name)};\n"
    targets = [
        os.path.join(root, 'frontend', 'public', 'vylo-theme.js'),
        os.path.join(root, 'frontend', 'dist', 'vylo-theme.js'),
    ]
    updated = False
    for target in targets:
        try:
            parent = os.path.dirname(target)
            if os.path.exists(parent):
                with open(target, 'w', encoding='utf-8') as f:
                    f.write(content)
                updated = True
        except Exception:
            pass
    return updated

def _get_hwnd_native(window: Any) -> Optional[int]:
    if window and hasattr(window, 'native') and window.native:
        handle = getattr(window.native, 'Handle', None)
        if handle is not None:
            return int(handle.ToInt64() if hasattr(handle, 'ToInt64') else handle)
    return None

def _extract_handle_int(handle: Any) -> Optional[int]:
    if handle is None:
        return None
    if hasattr(handle, 'ToInt64'):
        return int(handle.ToInt64())
    if hasattr(handle, 'ToInt32'):
        return int(handle.ToInt32())
    if isinstance(handle, int):
        return handle
    return None

def _get_hwnd_winforms(window: Any) -> Optional[int]:
    if not (window and hasattr(window, 'uid')):
        return None
    try:
        wf = sys.modules.get('webview.platforms.winforms')
        if not wf:
            import webview.platforms.winforms as wf
        form_inst = wf.BrowserView.instances.get(getattr(window, 'uid', None))
        if form_inst and hasattr(form_inst, 'Handle'):
            return _extract_handle_int(getattr(form_inst, 'Handle', None))
    except Exception:
        pass
    return None

def _get_hwnd_by_title(window: Any) -> Optional[int]:
    if not window:
        return None
    raw_title = getattr(window, 'title', None)
    title = raw_title if isinstance(raw_title, str) and raw_title.strip() else "VyloServe"
    try:
        import ctypes
        hwnd = ctypes.windll.user32.FindWindowW(None, title)
        if hwnd:
            return int(hwnd)
    except Exception:
        pass
    return None

def get_window_handle(window: Any = None) -> Optional[int]:
    """
    Mendapatkan HWND (Windows handle) untuk window PyWebview.
    Mendukung input HWND int langsung, window.native, BrowserView.instances pywebview,
    atau fallback FindWindowW.
    """
    if sys.platform != 'win32' or window is None or isinstance(window, bool):
        return None

    if isinstance(window, int):
        return window if window > 0 else None

    return _get_hwnd_native(window) or _get_hwnd_winforms(window) or _get_hwnd_by_title(window)


def apply_window_titlebar_theme(window_or_hwnd: Any, theme_name: Optional[str] = "vyloserve-dark") -> bool:
    """
    Menyelaraskan warna titlebar native Windows via DWM (DwmSetWindowAttribute)
    dengan tema aktif VyloServe tanpa merusak chrome native (frameless=False).
    Mendukung Windows 10 (Immersive Dark Mode) dan Windows 11 (Caption/Text/Border Color).
    
    Returns:
        bool: True jika minimal satu atribut DWM berhasil diterapkan, False jika gagal/non-Windows.
    """
    if sys.platform != 'win32':
        return False

    hwnd = get_window_handle(window_or_hwnd)
    if not hwnd or hwnd <= 0:
        return False

    palette = get_theme_titlebar_palette(theme_name)
    success = False

    try:
        import ctypes
        dwmapi = ctypes.windll.dwmapi

        # 1. Terapkan Immersive Dark Mode (Windows 10 19041+ & Windows 11)
        dark_mode_val = ctypes.c_int(1 if palette["dark_mode"] else 0)
        hr_dark = dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(dark_mode_val),
            ctypes.sizeof(dark_mode_val)
        )
        if hr_dark == 0:
            success = True
        else:
            # Fallback untuk Windows 10 build 17763 - 18985 (attr 19)
            dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1,
                ctypes.byref(dark_mode_val),
                ctypes.sizeof(dark_mode_val)
            )

        # 2. Terapkan Warna Background Titlebar (Windows 11 22000+)
        caption_ref = hex_to_colorref(palette["bg"])
        caption_val = ctypes.c_uint32(caption_ref)
        hr_caption = dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_CAPTION_COLOR,
            ctypes.byref(caption_val),
            ctypes.sizeof(caption_val)
        )
        if hr_caption == 0:
            success = True

        # 3. Terapkan Warna Teks Titlebar (Windows 11 22000+)
        text_ref = hex_to_colorref(palette["text"])
        text_val = ctypes.c_uint32(text_ref)
        hr_text = dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_TEXT_COLOR,
            ctypes.byref(text_val),
            ctypes.sizeof(text_val)
        )
        if hr_text == 0:
            success = True

        # 4. Terapkan Warna Border Window (Windows 11 22000+)
        border_ref = hex_to_colorref(palette["border"])
        border_val = ctypes.c_uint32(border_ref)
        dwmapi.DwmSetWindowAttribute(
            hwnd,
            DWMWA_BORDER_COLOR,
            ctypes.byref(border_val),
            ctypes.sizeof(border_val)
        )
    except Exception:
        pass

    return success

def _dedup_env_paths(paths: List[str], seen: set, is_win: bool) -> List[str]:
    result = []
    for p in paths:
        if p and isinstance(p, str):
            clean_p = p.strip()
            norm_key = clean_p.lower() if is_win else clean_p
            if clean_p and norm_key not in seen:
                seen.add(norm_key)
                result.append(clean_p)
    return result

def set_path_in_env(env: Dict[str, str], paths_to_prepend: List[str]) -> Dict[str, str]:
    """
    Menormalkan variabel PATH secara case-insensitive lintas platform (Windows & Linux).
    Menghindari duplikasi key 'Path' vs 'PATH' di Windows dan memastikan paths_to_prepend
    selalu berada di prioritas tertinggi tanpa duplikat.
    """
    if not isinstance(env, dict):
        env = {}

    is_win = (sys.platform == "win32")
    path_sep = ";" if is_win else os.pathsep

    path_keys = [k for k in env if k.upper() == "PATH"]
    existing_paths_str = ""
    for k in path_keys:
        val = env.pop(k, "")
        if val and not existing_paths_str:
            existing_paths_str = str(val)

    existing_parts = [p.strip() for p in existing_paths_str.split(path_sep) if p.strip()]

    seen: set = set()
    combined = _dedup_env_paths(paths_to_prepend, seen, is_win) + _dedup_env_paths(existing_parts, seen, is_win)

    new_path_str = path_sep.join(combined)
    env["PATH"] = new_path_str
    if is_win:
        env["Path"] = new_path_str

    return env

def get_current_username() -> str:
    """ Mengembalikan nama user sistem aktif lintas platform. """
    import getpass
    try:
        return getpass.getuser()
    except Exception:
        return os.environ.get('USER') or os.environ.get('USERNAME') or 'user'

def get_current_user_group() -> str:
    """ Mengembalikan nama group primer dari user aktif di Linux/POSIX. """
    if sys.platform == 'win32':
        return ''
    try:
        import grp
        return grp.getgrgid(os.getgid()).gr_name
    except Exception:
        return get_current_username()

def ensure_user_path_env_linux() -> bool:
    """
    Memastikan direktori ~/.local/bin terdaftar di file konfigurasi shell Linux (~/.bashrc / ~/.profile).
    """
    if sys.platform == 'win32':
        return False
    user_bin = os.path.expanduser('~/.local/bin')
    os.makedirs(user_bin, exist_ok=True)
    
    current_path = os.environ.get('PATH', '')
    if user_bin in [p.rstrip('/') for p in current_path.split(':') if p]:
        return True
        
    export_line = 'export PATH="$HOME/.local/bin:$PATH"\n'
    home = os.path.expanduser('~')
    for rc_name in ['.bashrc', '.profile']:
        rc_path = os.path.join(home, rc_name)
        if os.path.exists(rc_path):
            try:
                with open(rc_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                if '.local/bin' not in content:
                    with open(rc_path, 'a', encoding='utf-8') as f:
                        f.write(f"\n# Added by VyloServe\n{export_line}")
                    return True
            except Exception:
                pass
    return False

def check_system_service_conflict(port: int, engine: str = "") -> Optional[str]:
    """
    Di Linux, memeriksa apakah port yang konflik sedang diduduki oleh service systemd aktif
    (seperti apache2, nginx, mysql, mariadb, postgresql).
    Mengembalikan nama service jika aktif, atau None.
    """
    if sys.platform == 'win32':
        return None
    systemctl = shutil.which("systemctl")
    if not systemctl:
        return None

    service_map = {
        80: ["apache2", "httpd", "nginx"],
        443: ["apache2", "httpd", "nginx"],
        3306: ["mysql", "mariadb"],
        5432: ["postgresql"],
        6379: ["redis", "redis-server"],
    }
    candidates = service_map.get(port, [])
    if engine and not candidates:
        candidates = [engine]

    for svc in candidates:
        try:
            res = subprocess.run([systemctl, "is-active", "--quiet", svc], capture_output=True, timeout=5)
            if res.returncode == 0:
                return svc
        except Exception:
            pass
    return None


_LINUX_PKG_MANAGERS: Tuple[Tuple[str, str, Tuple[str, ...]], ...] = (
    ("apt", "apt-get", ("install", "-y")),
    ("dnf", "dnf", ("install", "-y")),
    ("pacman", "pacman", ("-S", "--noconfirm")),
    ("zypper", "zypper", ("install", "-y")),
    ("yum", "yum", ("install", "-y")),
)


def _normalize_linux_packages(packages: Any) -> Dict[str, List[str]]:
    if isinstance(packages, dict):
        normalized: Dict[str, List[str]] = {}
        for key, value in packages.items():
            norm_key = "apt" if key == "apt-get" else str(key)
            if isinstance(value, str):
                pkg_list = [value] if value else []
            else:
                pkg_list = [str(p) for p in value if p]
            if pkg_list:
                normalized[norm_key] = pkg_list
        return normalized

    if isinstance(packages, str):
        pkg_list = [packages] if packages else []
    else:
        pkg_list = [str(p) for p in packages if p]
    return {mgr_key: pkg_list for mgr_key, _, _ in _LINUX_PKG_MANAGERS} if pkg_list else {}


def _select_linux_pkg_manager(pkg_map: Dict[str, List[str]]):
    for mgr_key, bin_name, install_args in _LINUX_PKG_MANAGERS:
        if mgr_key not in pkg_map:
            continue
        mgr_bin = shutil.which(bin_name)
        if mgr_bin:
            return mgr_key, mgr_bin, install_args, pkg_map[mgr_key]
    return None


def _build_pkg_install_result(status: str, returncode: Optional[int], stderr: str, pkg_manager: Optional[str]) -> Dict[str, Any]:
    return {
        "status": status,
        "returncode": returncode,
        "stderr": stderr,
        "pkg_manager": pkg_manager,
    }


def install_linux_system_package(
    packages: Any,
    timeout: int = 120,
    on_updating: Optional[Any] = None,
    on_before_install: Optional[Any] = None,
    update_runner: Optional[Any] = None,
    install_runner: Optional[Any] = None,
) -> Dict[str, Any]:
    """
    Menginstal paket sistem Linux melalui pkexec menggunakan package manager distro
    yang tersedia (apt-get, dnf, pacman, zypper, atau yum) dengan timeout eksplisit.
    """
    pkexec = shutil.which("pkexec")
    if not pkexec:
        return _build_pkg_install_result("no_pkexec", None, "", None)

    selected = _select_linux_pkg_manager(_normalize_linux_packages(packages))
    if not selected:
        return _build_pkg_install_result("unsupported", None, "", None)

    mgr_key, mgr_bin, install_args, pkg_list = selected
    run_update = update_runner or run_silent_command
    run_install = install_runner or subprocess.run

    try:
        if on_updating:
            on_updating()
        if mgr_key == "apt":
            run_update([pkexec, mgr_bin, "update"], timeout=timeout)
        if on_before_install:
            on_before_install()

        res = run_install(
            [pkexec, mgr_bin, *install_args, *pkg_list],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        stderr_text = res.stderr.strip() if getattr(res, "stderr", None) else ""
        if res.returncode in (126, 127):
            status = "cancelled"
        elif res.returncode != 0:
            status = "error"
        else:
            status = "success"
        return _build_pkg_install_result(status, res.returncode, stderr_text, mgr_key)
    except Exception as e:
        return _build_pkg_install_result("error", None, str(e), mgr_key)




