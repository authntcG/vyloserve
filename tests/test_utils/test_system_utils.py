import os
import sys
import subprocess
import pytest
from unittest.mock import patch, MagicMock

from core.utils.system_utils import (
    get_project_root,
    get_resource_path,
    get_backup_dir,
    get_silent_flags,
    run_silent_command,
    start_silent_process,
    check_port_in_use,
    hex_to_colorref,
    get_theme_titlebar_palette,
    get_window_handle,
    apply_window_titlebar_theme,
    THEME_TITLEBAR_CONFIGS,
    sync_theme_bootstrap_file,
)

def test_get_project_root_py_mode():
    """Test get_project_root when running as a normal Python script."""
    # Ensure sys.frozen is False
    with patch('sys.frozen', False, create=True):
        root = get_project_root()
        # It should go up 3 levels from core/utils/system_utils.py
        assert os.path.basename(root) == "vyloserve" or os.path.isdir(os.path.join(root, 'core'))

def test_get_project_root_frozen_mode():
    """Test get_project_root when running as a frozen PyInstaller executable."""
    with patch('sys.frozen', True, create=True):
        with patch('sys.executable', r'C:\FakePath\vyloserve.exe'):
            root = get_project_root()
            assert root == r'C:\FakePath'

def test_get_resource_path_dev_mode():
    """Test get_resource_path in dev mode (without sys._MEIPASS)."""
    with patch.object(sys, '_MEIPASS', None, create=True):
        res = get_resource_path(os.path.join("frontend", "src", "assets", "notify-success.png"))
        assert res.endswith(os.path.join("frontend", "src", "assets", "notify-success.png"))

def test_get_resource_path_frozen_mode(monkeypatch):
    """Test get_resource_path in PyInstaller frozen mode (using sys._MEIPASS)."""
    monkeypatch.setattr(sys, '_MEIPASS', r'C:\fake\meipass\dir', raising=False)
    res = get_resource_path("frontend/dist")
    assert res == os.path.join(r'C:\fake\meipass\dir', "frontend/dist")

def test_get_backup_dir_windows(tmp_path):
    with patch('sys.platform', 'win32'):
        with patch.dict(os.environ, {'APPDATA': str(tmp_path)}):
            res = get_backup_dir()
            assert res == os.path.join(str(tmp_path), 'VyloServe', 'backups')
            assert os.path.exists(res)

def test_get_backup_dir_linux(tmp_path):
    with patch('sys.platform', 'linux'):
        with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(tmp_path)}):
            res = get_backup_dir()
            assert res == os.path.join(str(tmp_path), 'vyloserve', 'backups')
            assert os.path.exists(res)

def test_get_silent_flags():
    """Test get_silent_flags for Windows and non-Windows."""
    with patch('sys.platform', 'win32'):
        assert get_silent_flags() == 0x08000000
    with patch('sys.platform', 'darwin'):
        assert get_silent_flags() == 0
    with patch('sys.platform', 'linux'):
        assert get_silent_flags() == 0

@patch('core.utils.system_utils.subprocess.run')
def test_run_silent_command(mock_run):
    """Test run_silent_command passes the correct arguments to subprocess.run."""
    mock_run.return_value = subprocess.CompletedProcess(args=['cmd'], returncode=0, stdout='ok')
    
    with patch('core.utils.system_utils.sys.platform', 'win32'):
        res = run_silent_command(['echo', 'hello'], cwd='/tmp', env={'VAR': '1'})
        
        mock_run.assert_called_once_with(
            ['echo', 'hello'],
            cwd='/tmp',
            env={'VAR': '1'},
            creationflags=0x08000000,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=30
        )
        assert res.stdout == 'ok'

@patch('subprocess.Popen')
def test_start_silent_process(mock_popen):
    """Test start_silent_process passes the correct arguments to subprocess.Popen."""
    mock_process = MagicMock()
    mock_popen.return_value = mock_process
    
    with patch('sys.platform', 'win32'):
        res = start_silent_process(['ping', 'localhost'], cwd='/tmp')
        
        mock_popen.assert_called_once_with(
            ['ping', 'localhost'],
            cwd='/tmp',
            env=None,
            creationflags=0x08000000,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        assert res == mock_process

@patch('socket.create_connection')
def test_check_port_in_use_success(mock_create_conn):
    """Test check_port_in_use when connection succeeds on the primary host."""
    # If create_connection does not raise an exception, it means the port is open
    mock_create_conn.return_value = MagicMock()
    
    assert check_port_in_use(8080) is True
    mock_create_conn.assert_called_once_with(('127.0.0.1', 8080), timeout=0.05)

@patch('socket.socket')
@patch('socket.create_connection')
def test_check_port_in_use_fallback_ipv6(mock_create_conn, mock_socket):
    """Test check_port_in_use when IPv4 fails but IPv6 succeeds (localhost fallback)."""
    # Force primary connection to fail
    mock_create_conn.side_effect = ConnectionRefusedError()
    
    # Mock IPv6 fallback
    mock_sock_instance = MagicMock()
    mock_sock_instance.connect_ex.return_value = 0 # 0 means success
    
    # Support context manager
    mock_sock_instance.__enter__.return_value = mock_sock_instance
    mock_socket.return_value = mock_sock_instance
    
    assert check_port_in_use(5432, 'localhost') is True
    mock_create_conn.assert_called_once_with(('localhost', 5432), timeout=0.05)
    mock_sock_instance.connect_ex.assert_called_once_with(('::1', 5432))

@patch('socket.socket')
@patch('socket.create_connection')
def test_check_port_in_use_all_fail(mock_create_conn, mock_socket):
    """Test check_port_in_use when all connections fail."""
    mock_create_conn.side_effect = ConnectionRefusedError()

    mock_sock_instance = MagicMock()
    mock_sock_instance.connect_ex.return_value = 10061 # Connection refused
    mock_sock_instance.__enter__.return_value = mock_sock_instance
    mock_socket.return_value = mock_sock_instance

    assert check_port_in_use(3306) is False

@patch('socket.socket')
@patch('socket.create_connection')
def test_check_port_in_use_ipv6_fallback_itself_unsupported(mock_create_conn, mock_socket):
    """
    Edge case: jika IPv4 gagal DAN pembuatan socket IPv6 fallback itu sendiri melempar
    exception (mis. address family tidak didukung OS), harus tetap return False dengan
    aman, bukan crash.
    """
    mock_create_conn.side_effect = OSError("IPv4 connection refused")
    mock_socket.side_effect = OSError("AF_INET6 not supported on this system")

    assert check_port_in_use(5432, 'localhost') is False


# ==========================================
# DWM WIN32 TITLEBAR UNIT TESTS
# ==========================================

def test_hex_to_colorref_standard_6_digits():
    """Menguji konversi format hex 6 digit standar ke COLORREF (0x00BBGGRR)."""
    # #0f172a -> R:0x0f, G:0x17, B:0x2a -> (0x2a << 16) | (0x17 << 8) | 0x0f = 0x2a170f
    assert hex_to_colorref("#0f172a") == 0x2a170f
    # #ffffff -> R:0xff, G:0xff, B:0xff -> 0x00ffffff
    assert hex_to_colorref("#ffffff") == 0x00ffffff
    # #000000 -> 0
    assert hex_to_colorref("#000000") == 0
    # Tanpa tanda pagar
    assert hex_to_colorref("0f172a") == 0x2a170f


def test_hex_to_colorref_shorthand_3_digits():
    """Menguji konversi format shorthand 3 digit (#RGB)."""
    # #fff -> #ffffff -> 0x00ffffff
    assert hex_to_colorref("#fff") == 0x00ffffff
    # #123 -> #112233 -> R:0x11, G:0x22, B:0x33 -> (0x33 << 16) | (0x22 << 8) | 0x11
    assert hex_to_colorref("#123") == (0x33 << 16) | (0x22 << 8) | 0x11


def test_hex_to_colorref_invalid_input():
    """Menguji penanganan input tidak valid mengembalikan 0 dengan aman."""
    assert hex_to_colorref("") == 0
    assert hex_to_colorref(None) == 0
    assert hex_to_colorref("#12") == 0
    assert hex_to_colorref("#1234567") == 0
    assert hex_to_colorref("#zzzzzz") == 0


def test_get_theme_titlebar_palette_presets():
    """Menguji palet warna untuk 15 tema bawaan (termasuk XP Luna, Zune, Catppuccin, Tokyo Night, & Gruvbox) terdefinisi dengan benar."""
    assert get_theme_titlebar_palette("catppuccin-dark")["bg"] == "#1e1e2e"
    assert get_theme_titlebar_palette("tokyo-night-dark")["bg"] == "#1a1b26"
    assert get_theme_titlebar_palette("gruvbox-dark")["bg"] == "#282828"
    luna_palette = get_theme_titlebar_palette("xp-luna-light")
    assert luna_palette == {
        "bg": "#0054e3",
        "text": "#ffffff",
        "border": "#003c74",
        "dark_mode": False,
    }
    zune_palette = get_theme_titlebar_palette("xp-zune-dark")
    assert zune_palette == {
        "bg": "#1e1e21",
        "text": "#f4f4f5",
        "border": "#e35c00",
        "dark_mode": True,
    }
    for theme_name, expected_config in THEME_TITLEBAR_CONFIGS.items():
        palette = get_theme_titlebar_palette(theme_name)
        assert palette == expected_config
        assert "bg" in palette
        assert "text" in palette
        assert "border" in palette
        assert "dark_mode" in palette


def test_get_theme_titlebar_palette_fallbacks():
    """Menguji fallback cerdas untuk tema kustom atau tidak dikenal."""
    # Tema tidak dikenal mengandung kata 'light' -> fallback tema terang
    light_fallback = get_theme_titlebar_palette("my-custom-light-theme")
    assert light_fallback["dark_mode"] is False
    assert light_fallback["bg"] == "#f8fafc"

    # Tema tidak dikenal tidak mengandung 'light' -> fallback tema gelap
    dark_fallback = get_theme_titlebar_palette("my-custom-dark-theme")
    assert dark_fallback["dark_mode"] is True
    assert dark_fallback["bg"] == "#0f172a"

    # Input None / kosong -> fallback tema gelap default
    none_fallback = get_theme_titlebar_palette(None)
    assert none_fallback["dark_mode"] is True


def test_vyloserve_dark_titlebar_matches_vylovault_palette():
    cfg = THEME_TITLEBAR_CONFIGS["vyloserve-dark"]
    assert cfg["bg"] == "#0b0e14"
    assert cfg["border"] == "#131822"
    assert cfg["text"] == "#f8fafc"
    assert cfg["dark_mode"] is True


def test_get_window_handle_direct_int():
    """Jika input sudah berupa integer HWND positif, kembalikan langsung."""
    with patch('sys.platform', 'win32'):
        assert get_window_handle(123456) == 123456


def test_get_window_handle_non_windows():
    """Di platform non-Windows, get_window_handle harus mengembalikan None."""
    with patch('sys.platform', 'linux'):
        assert get_window_handle(123456) is None


def test_get_window_handle_from_native():
    """Menguji resolusi HWND dari atribut window.native.Handle."""
    mock_window = MagicMock()
    mock_window.native.Handle.ToInt64.return_value = 654321

    with patch('sys.platform', 'win32'):
        hwnd = get_window_handle(mock_window)
        assert hwnd == 654321


def test_get_window_handle_from_browserview_instances():
    """Menguji resolusi HWND dari BrowserView.instances pywebview (WinForms)."""
    mock_window = MagicMock()
    mock_window.uid = 'test_uid_123'
    mock_window.title = "VyloServe"
    mock_window.native = None

    mock_form = MagicMock()
    mock_form.Handle.ToInt64.return_value = 789012

    mock_wf = MagicMock()
    mock_wf.BrowserView.instances = {'test_uid_123': mock_form}

    with patch('sys.platform', 'win32'), patch.dict('sys.modules', {'webview.platforms.winforms': mock_wf}):
        hwnd = get_window_handle(mock_window)
        assert hwnd == 789012


def test_get_window_handle_fallback_find_window():
    """Menguji fallback pencarian HWND lewat FindWindowW jika native/instances tidak ada."""
    mock_window = MagicMock(spec=['title'])
    mock_window.title = "VyloServe"

    with patch('sys.platform', 'win32'), \
         patch('ctypes.windll.user32.FindWindowW', return_value=888999):
        hwnd = get_window_handle(mock_window)
        assert hwnd == 888999


def test_apply_window_titlebar_theme_non_windows():
    """Di platform non-Windows, apply_window_titlebar_theme harus mengembalikan False."""
    with patch('sys.platform', 'darwin'):
        assert apply_window_titlebar_theme(12345, "vyloserve-dark") is False


def test_apply_window_titlebar_theme_invalid_hwnd():
    """Jika HWND tidak valid (0, negatif, bool, atau None), harus mengembalikan False tanpa memanggil Win32 API."""
    with patch('sys.platform', 'win32'), \
         patch('ctypes.windll.user32.FindWindowW') as mock_find, \
         patch('ctypes.windll.dwmapi.DwmSetWindowAttribute') as mock_dwm:
        assert apply_window_titlebar_theme(None, "vyloserve-dark") is False
        assert apply_window_titlebar_theme(0, "vyloserve-dark") is False
        assert apply_window_titlebar_theme(-1, "vyloserve-dark") is False
        assert apply_window_titlebar_theme(False, "vyloserve-dark") is False
        mock_find.assert_not_called()
        mock_dwm.assert_not_called()


def test_apply_window_titlebar_theme_success():
    """Menguji pemanggilan DwmSetWindowAttribute dengan parameter warna yang sesuai."""
    with patch('sys.platform', 'win32'), \
         patch('ctypes.windll.dwmapi.DwmSetWindowAttribute', return_value=0) as mock_dwm:
        success = apply_window_titlebar_theme(12345, "vyloserve-dark")
        assert success is True
        # Dipanggil untuk dark mode (20), caption (35), text (36), dan border (34)
        assert mock_dwm.call_count >= 4
        called_attrs = [call[0][1] for call in mock_dwm.call_args_list]
        assert 20 in called_attrs # DWMWA_USE_IMMERSIVE_DARK_MODE
        assert 35 in called_attrs # DWMWA_CAPTION_COLOR
        assert 36 in called_attrs # DWMWA_TEXT_COLOR
        assert 34 in called_attrs # DWMWA_BORDER_COLOR


def test_apply_window_titlebar_theme_dark_mode_fallback():
    """Jika attr 20 gagal (misal Windows 10 build 1809), coba attr 19 sebagai fallback."""
    def fake_dwm(hwnd, attr, p_val, size):
        if attr == 20:
            return -1 # Gagal
        return 0

    with patch('sys.platform', 'win32'), \
         patch('ctypes.windll.dwmapi.DwmSetWindowAttribute', side_effect=fake_dwm) as mock_dwm:
        apply_window_titlebar_theme(12345, "vyloserve-dark")
        called_attrs = [call[0][1] for call in mock_dwm.call_args_list]
        assert 19 in called_attrs # DWMWA_USE_IMMERSIVE_DARK_MODE_BEFORE_20H1


def test_apply_window_titlebar_theme_handles_exceptions_gracefully():
    """Jika terjadi exception tak terduga di ctypes dwmapi, harus ditangani aman tanpa crash."""
    with patch('sys.platform', 'win32'), \
         patch('ctypes.windll.dwmapi.DwmSetWindowAttribute', side_effect=RuntimeError("DWM unavailable")):
        success = apply_window_titlebar_theme(12345, "vyloserve-dark")
        assert success is False


# ==========================================
# TESTS FOR USER PATH & EXTERNAL EXECUTABLE HELPERS
# ==========================================

def test_broadcast_environment_change_windows_success():
    with patch('sys.platform', 'win32'), \
         patch('ctypes.windll.user32.SendMessageTimeoutW', return_value=1) as mock_send:
        from core.utils.system_utils import broadcast_environment_change
        assert broadcast_environment_change() is True
        mock_send.assert_called_once()


def test_broadcast_environment_change_non_windows():
    with patch('sys.platform', 'linux'):
        from core.utils.system_utils import broadcast_environment_change
        assert broadcast_environment_change() is False


def test_broadcast_environment_change_exception():
    with patch('sys.platform', 'win32'), \
         patch('ctypes.windll.user32.SendMessageTimeoutW', side_effect=RuntimeError("Broadcast failed")):
        from core.utils.system_utils import broadcast_environment_change
        assert broadcast_environment_change() is False


def test_get_user_path_entries_windows():
    from core.utils.system_utils import get_user_path_entries
    mock_key = MagicMock()
    with patch('sys.platform', 'win32'), \
         patch('winreg.OpenKey', return_value=mock_key), \
         patch('winreg.QueryValueEx', return_value=(r'C:\tools;C:\bin', 1)):
        entries = get_user_path_entries()
        assert entries == [r'C:\tools', r'C:\bin']


def test_get_user_path_entries_non_windows():
    from core.utils.system_utils import get_user_path_entries
    with patch('sys.platform', 'darwin'):
        assert get_user_path_entries() == []


def test_is_in_user_path():
    from core.utils.system_utils import is_in_user_path
    with patch('core.utils.system_utils.get_user_path_entries', return_value=[r'C:\tools', r'C:\vyloserve\bin']):
        with patch('sys.platform', 'win32'):
            assert is_in_user_path(r'C:\TOOLS') is True
            assert is_in_user_path(r'C:\other') is False


def test_modify_user_path_add_and_remove():
    from core.utils.system_utils import modify_user_path
    mock_key = MagicMock()
    with patch('sys.platform', 'win32'), \
         patch('winreg.OpenKey', return_value=mock_key), \
         patch('winreg.QueryValueEx', return_value=(r'C:\tools;C:\old_php', 1)), \
         patch('winreg.SetValueEx') as mock_set, \
         patch('core.utils.system_utils.broadcast_environment_change') as mock_broadcast:
        
        # Add new and remove prefix
        modified = modify_user_path(
            add_paths=[r'C:\new_php'],
            remove_prefix=r'C:\old',
            auto_broadcast=True
        )
        assert modified is True
        mock_set.assert_called_once()
        new_path_val = mock_set.call_args[0][4]
        assert r'C:\tools' in new_path_val
        assert r'C:\old_php' not in new_path_val
        assert r'C:\new_php' in new_path_val
        mock_broadcast.assert_called_once()


def test_modify_user_path_no_change():
    from core.utils.system_utils import modify_user_path
    mock_key = MagicMock()
    with patch('sys.platform', 'win32'), \
         patch('winreg.OpenKey', return_value=mock_key), \
         patch('winreg.QueryValueEx', return_value=(r'C:\tools', 1)), \
         patch('winreg.SetValueEx') as mock_set:
        
        # Adding already existing path
        modified = modify_user_path(add_paths=[r'C:\tools'])
        assert modified is False
        mock_set.assert_not_called()


def test_find_external_executable_via_where():
    from core.utils.system_utils import find_external_executable, clear_external_exe_cache
    clear_external_exe_cache()
    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = "C:\\Program Files\\Git\\bin\\git.exe\n"

    with patch('sys.platform', 'win32'), \
         patch('subprocess.run', return_value=mock_res):
        exe = find_external_executable('git', vyloserve_bin='C:\\vyloserve\\bin')
        assert exe == os.path.normpath("C:\\Program Files\\Git\\bin\\git.exe")


def test_find_external_executable_ttl_cache():
    from core.utils.system_utils import find_external_executable, clear_external_exe_cache
    clear_external_exe_cache()
    mock_res = MagicMock()
    mock_res.returncode = 0
    mock_res.stdout = "C:\\Tools\\node.exe\n"

    with patch('sys.platform', 'win32'), \
         patch('subprocess.run', return_value=mock_res) as mock_subp, \
         patch('os.path.exists', return_value=True):
        exe1 = find_external_executable('node', vyloserve_bin='C:\\vyloserve\\bin')
        exe2 = find_external_executable('node', vyloserve_bin='C:\\vyloserve\\bin')
        assert exe1 == exe2
        assert mock_subp.call_count == 1  # Reused from cache!


def test_find_external_executable_posix_mixed_case_vyloserve_bin_and_sibling_prefix():
    import posixpath
    from core.utils.system_utils import find_external_executable, clear_external_exe_cache

    clear_external_exe_cache()
    vylo_bin = "/home/User/VyloServe/bin"
    symlinked_node = os.path.join("/usr/local/bin", "node")
    sibling_node = os.path.join("/home/User/VyloServe/bin_evil", "node")

    def posix_is_within(target_path, base_dir):
        if not target_path or not base_dir:
            return False
        t_norm = posixpath.normpath(target_path.replace("\\", "/"))
        b_norm = posixpath.normpath(base_dir.replace("\\", "/"))
        return posixpath.commonpath([b_norm, t_norm]) == b_norm

    def fake_realpath(p):
        if p == symlinked_node:
            return "/home/User/VyloServe/bin/node"
        return p

    # 1. Mixed-case symlink into vyloserve_bin must be filtered out using case-preserving base_dir
    with patch('core.utils.system_utils.sys.platform', 'linux'), \
         patch('core.utils.system_utils.os.pathsep', ':'), \
         patch.dict(os.environ, {'PATH': '/usr/local/bin'}), \
         patch('core.utils.system_utils.os.path.isdir', return_value=True), \
         patch('core.utils.system_utils.os.path.isfile', side_effect=lambda p: p == symlinked_node), \
         patch('core.utils.system_utils.os.access', return_value=True), \
         patch('core.utils.system_utils.os.path.realpath', side_effect=fake_realpath), \
         patch('core.utils.system_utils.is_path_within', side_effect=posix_is_within) as mock_within:
        assert find_external_executable('node', vyloserve_bin=vylo_bin) is None
        assert any(call.args[1] == os.path.normpath(vylo_bin) for call in mock_within.call_args_list)

    # 2. Sibling prefix (/home/User/VyloServe/bin_evil) must NOT be falsely filtered out
    clear_external_exe_cache()
    with patch('core.utils.system_utils.sys.platform', 'linux'), \
         patch('core.utils.system_utils.os.pathsep', ':'), \
         patch.dict(os.environ, {'PATH': '/home/User/VyloServe/bin_evil'}), \
         patch('core.utils.system_utils.os.path.isdir', return_value=True), \
         patch('core.utils.system_utils.os.path.isfile', side_effect=lambda p: p == sibling_node), \
         patch('core.utils.system_utils.os.access', return_value=True), \
         patch('core.utils.system_utils.os.path.realpath', side_effect=fake_realpath), \
         patch('core.utils.system_utils.is_path_within', side_effect=posix_is_within):
        found = find_external_executable('node', vyloserve_bin=vylo_bin)
        assert found == sibling_node



def test_sync_theme_bootstrap_file_writes_to_targets(tmp_path):
    """sync_theme_bootstrap_file harus menulis window.__VYLO_INITIAL_THEME__ ke folder public dan dist."""
    public_dir = tmp_path / "frontend" / "public"
    public_dir.mkdir(parents=True)
    dist_dir = tmp_path / "frontend" / "dist"
    dist_dir.mkdir(parents=True)

    with patch('core.utils.system_utils.get_project_root', return_value=str(tmp_path)):
        success = sync_theme_bootstrap_file("tokyo-night-dark")
        assert success is True

        pub_file = public_dir / "vylo-theme.js"
        dist_file = dist_dir / "vylo-theme.js"
        assert pub_file.exists()
        assert dist_file.exists()
        assert 'window.__VYLO_INITIAL_THEME__ = "tokyo-night-dark";' in pub_file.read_text(encoding="utf-8")
        assert 'window.__VYLO_INITIAL_THEME__ = "tokyo-night-dark";' in dist_file.read_text(encoding="utf-8")


def test_sync_theme_bootstrap_file_fallback_on_invalid_theme(tmp_path):
    """sync_theme_bootstrap_file fallback ke vyloserve-dark jika argumen tidak valid."""
    public_dir = tmp_path / "frontend" / "public"
    public_dir.mkdir(parents=True)

    with patch('core.utils.system_utils.get_project_root', return_value=str(tmp_path)):
        success = sync_theme_bootstrap_file(None)
        assert success is True
        pub_file = public_dir / "vylo-theme.js"
        assert 'window.__VYLO_INITIAL_THEME__ = "vyloserve-dark";' in pub_file.read_text(encoding="utf-8")


def test_sync_theme_bootstrap_file_blocks_xss_payload(tmp_path):
    """sync_theme_bootstrap_file wajib menolak tema tak dikenal/XSS payload dan serialize via json.dumps."""
    public_dir = tmp_path / "frontend" / "public"
    public_dir.mkdir(parents=True)

    with patch('core.utils.system_utils.get_project_root', return_value=str(tmp_path)):
        success = sync_theme_bootstrap_file('dark"; alert(1); //')
        assert success is True
        written = (public_dir / "vylo-theme.js").read_text(encoding="utf-8")
        assert 'alert(1)' not in written
        assert written.strip() == 'window.__VYLO_INITIAL_THEME__ = "vyloserve-dark";'


def test_open_path_in_file_manager_invalid_path():
    from core.utils.system_utils import open_path_in_file_manager
    assert open_path_in_file_manager("") is False
    with patch('sys.platform', 'linux'):
        assert open_path_in_file_manager("/path/does/not/exist/anywhere") is False


def test_open_path_in_file_manager_windows(tmp_path):
    from core.utils.system_utils import open_path_in_file_manager
    test_dir = str(tmp_path)
    with patch('sys.platform', 'win32'), patch('os.startfile', create=True) as mock_start:
        assert open_path_in_file_manager(test_dir) is True
        mock_start.assert_called_once_with(test_dir)


def test_open_path_in_file_manager_linux(tmp_path):
    from core.utils.system_utils import open_path_in_file_manager
    test_dir = str(tmp_path)
    with patch('sys.platform', 'linux'), patch('subprocess.Popen') as mock_popen:
        assert open_path_in_file_manager(test_dir) is True
        mock_popen.assert_called_once_with(['xdg-open', test_dir])


def test_open_path_in_file_manager_darwin(tmp_path):
    from core.utils.system_utils import open_path_in_file_manager
    test_dir = str(tmp_path)
    with patch('sys.platform', 'darwin'), patch('subprocess.Popen') as mock_popen:
        assert open_path_in_file_manager(test_dir) is True
        mock_popen.assert_called_once_with(['open', test_dir])


def test_kill_process_tree_invalid_pid():
    from core.utils.system_utils import kill_process_tree
    assert kill_process_tree(0) is False
    assert kill_process_tree(-1) is False


def test_kill_process_tree_success():
    from core.utils.system_utils import kill_process_tree
    mock_parent = MagicMock()
    mock_child = MagicMock()
    mock_parent.children.return_value = [mock_child]

    with patch('psutil.Process', return_value=mock_parent), \
         patch('psutil.wait_procs', return_value=([mock_child, mock_parent], [])):
        assert kill_process_tree(1234) is True
        mock_child.terminate.assert_called_once()
        mock_parent.terminate.assert_called_once()


def test_get_ipc_endpoint_windows():
    from core.utils.system_utils import get_ipc_endpoint
    with patch('sys.platform', 'win32'):
        endpoint_prod, family_prod = get_ipc_endpoint(is_production=True)
        assert endpoint_prod == r'\\.\pipe\VyloServe_IPC_v1'
        assert family_prod == 'AF_PIPE'

        endpoint_dev, family_dev = get_ipc_endpoint(is_production=False)
        assert endpoint_dev == r'\\.\pipe\VyloServe_Dev_IPC_v1'
        assert family_dev == 'AF_PIPE'


def test_get_ipc_endpoint_linux():
    from core.utils.system_utils import get_ipc_endpoint
    with patch('sys.platform', 'linux'):
        endpoint_prod, family_prod = get_ipc_endpoint(is_production=True)
        assert 'vyloserve_ipc.sock' in endpoint_prod
        assert family_prod == 'AF_UNIX'

        endpoint_dev, family_dev = get_ipc_endpoint(is_production=False)
        assert 'vyloserve_dev_ipc.sock' in endpoint_dev
        assert family_dev == 'AF_UNIX'


def test_acquire_single_instance_lock_windows():
    from core.utils.system_utils import acquire_single_instance_lock
    with patch('sys.platform', 'win32'):
        is_first, handle = acquire_single_instance_lock("test_lock")
        assert is_first is True
        assert handle is None


def test_acquire_single_instance_lock_linux(tmp_path):
    from core.utils.system_utils import acquire_single_instance_lock
    mock_fcntl = MagicMock()
    with patch('sys.platform', 'linux'), patch('os.path.expanduser', return_value=str(tmp_path)), patch.dict('sys.modules', {'fcntl': mock_fcntl}):
        is_first, handle = acquire_single_instance_lock("test_lock")
        assert is_first is True
        assert handle is not None
        handle.close()


def test_set_path_in_env_windows():
    from core.utils.system_utils import set_path_in_env
    with patch('sys.platform', 'win32'):
        env = {"Path": r"C:\Windows\System32;C:\Windows", "OTHER": "val"}
        result = set_path_in_env(env, [r"C:\VyloServe\bin\node", r"C:\VyloServe\bin\python"])
        # Di Windows, key 'PATH' dan 'Path' harus disinkronkan dan tidak ada duplikasi
        assert "PATH" in result
        assert "Path" in result
        assert result["PATH"] == result["Path"]
        parts = result["PATH"].split(";")
        assert parts[0] == r"C:\VyloServe\bin\node"
        assert parts[1] == r"C:\VyloServe\bin\python"
        assert r"C:\Windows\System32" in parts


def test_set_path_in_env_linux():
    from core.utils.system_utils import set_path_in_env
    with patch('sys.platform', 'linux'), patch('os.pathsep', ':'):
        env = {"PATH": "/usr/bin:/bin"}
        result = set_path_in_env(env, ["/opt/vyloserve/bin/node", "/opt/vyloserve/bin/python"])
        assert "PATH" in result
        parts = result["PATH"].split(os.pathsep)
        assert parts[0] == "/opt/vyloserve/bin/node"
        assert parts[1] == "/opt/vyloserve/bin/python"
        assert "/usr/bin" in parts


def test_set_path_in_env_deduplication():
    from core.utils.system_utils import set_path_in_env
    with patch('sys.platform', 'linux'), patch('os.pathsep', ':'):
        env = {"PATH": "/bin:/usr/bin"}
        result = set_path_in_env(env, ["/opt/vyloserve/bin", "/bin"])
        parts = result["PATH"].split(os.pathsep)
        assert parts.count("/bin") == 1
        assert parts[0] == "/opt/vyloserve/bin"
        assert parts[1] == "/bin"


def test_get_current_username():
    from core.utils.system_utils import get_current_username
    username = get_current_username()
    assert isinstance(username, str)
    assert len(username) > 0


def test_get_current_user_group():
    from core.utils.system_utils import get_current_user_group
    with patch('sys.platform', 'win32'):
        assert get_current_user_group() == ''

    with patch('sys.platform', 'linux'):
        grp = get_current_user_group()
        assert isinstance(grp, str)


def test_ensure_user_path_env_linux(tmp_path):
    from core.utils.system_utils import ensure_user_path_env_linux
    with patch('sys.platform', 'win32'):
        assert ensure_user_path_env_linux() is False

    fake_home = tmp_path / "home"
    fake_home.mkdir()
    bashrc = fake_home / ".bashrc"
    bashrc.write_text("# existing bashrc\n")

    with patch('sys.platform', 'linux'):
        with patch('os.path.expanduser', side_effect=lambda p: str(fake_home / p.replace('~/', '').replace('~', ''))):
            with patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}, clear=True):
                res = ensure_user_path_env_linux()
                assert res is True
                assert 'export PATH="$HOME/.local/bin:$PATH"' in bashrc.read_text()


def test_check_system_service_conflict():
    from core.utils.system_utils import check_system_service_conflict
    with patch('sys.platform', 'win32'):
        assert check_system_service_conflict(80) is None

    with patch('sys.platform', 'linux'):
        with patch('shutil.which', return_value='/usr/bin/systemctl'):
            with patch('subprocess.run') as mock_sub:
                # First service returns 1 (inactive), second returns 0 (active)
                mock_sub.side_effect = [
                    MagicMock(returncode=1),
                    MagicMock(returncode=0),
                ]
                svc = check_system_service_conflict(80)
                assert svc == "httpd"


@patch('core.utils.system_utils.subprocess.run')
def test_run_silent_command_custom_timeout_and_timeout_expired(mock_run):
    mock_run.side_effect = subprocess.TimeoutExpired(
        cmd=['ping', 'localhost'],
        timeout=5,
        output=b'partial out',
        stderr=b'stuck err',
    )
    res = run_silent_command(['ping', 'localhost'], timeout=5)
    assert mock_run.call_args.kwargs['timeout'] == 5
    assert isinstance(res, subprocess.CompletedProcess)
    assert res.returncode == -1
    assert res.stdout == 'partial out'
    assert res.stderr == 'stuck err'

    mock_run.side_effect = subprocess.TimeoutExpired(cmd=['hang'], timeout=2)
    res_empty = run_silent_command(['hang'], timeout=2)
    assert res_empty.returncode == -1
    assert 'timed out' in res_empty.stderr.lower()


def test_find_external_executable_posix_extra_paths(tmp_path):
    from core.utils.system_utils import find_external_executable, clear_external_exe_cache
    clear_external_exe_cache()
    extra_dir = tmp_path / "extra_sbin"
    extra_dir.mkdir()
    fake_bin = extra_dir / "custom_tool"
    fake_bin.write_text("#!/bin/sh\n")

    with patch('core.utils.system_utils.sys.platform', 'linux'), \
         patch.dict(os.environ, {'PATH': ''}, clear=True), \
         patch('core.utils.system_utils.os.access', return_value=True):
        found = find_external_executable('custom_tool', vyloserve_bin=str(tmp_path / "vylo_bin"), extra_paths=[str(extra_dir)])
    assert found == str(fake_bin)


def test_install_linux_system_package_no_pkexec():
    from core.utils.system_utils import install_linux_system_package

    with patch('core.utils.system_utils.shutil.which', return_value=None):
        res = install_linux_system_package({"apt": ["git"]})

    assert res["status"] == "no_pkexec"
    assert res["pkg_manager"] is None


def test_install_linux_system_package_apt_updates_and_installs_with_timeout():
    from core.utils.system_utils import install_linux_system_package

    which_map = {"pkexec": "/usr/bin/pkexec", "apt-get": "/usr/bin/apt-get"}
    callback_calls = []

    with patch('core.utils.system_utils.shutil.which', side_effect=which_map.get), \
         patch('core.utils.system_utils.run_silent_command', return_value=MagicMock(returncode=0)) as mock_update, \
         patch('core.utils.system_utils.subprocess.run', return_value=MagicMock(returncode=0, stderr="")) as mock_run:
        res = install_linux_system_package(
            {"apt": ["php", "php-fpm"]},
            timeout=120,
            on_before_install=lambda: callback_calls.append("before"),
        )

    assert res["status"] == "success"
    assert res["pkg_manager"] == "apt"
    assert callback_calls == ["before"]
    mock_update.assert_called_once_with(["/usr/bin/pkexec", "/usr/bin/apt-get", "update"], timeout=120)
    mock_run.assert_called_once_with(
        ["/usr/bin/pkexec", "/usr/bin/apt-get", "install", "-y", "php", "php-fpm"],
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.mark.parametrize(
    "mgr_key,bin_name,pkgs,expected_args",
    [
        ("dnf", "dnf", ["httpd"], ["install", "-y", "httpd"]),
        ("pacman", "pacman", ["apache"], ["-S", "--noconfirm", "apache"]),
        ("zypper", "zypper", ["apache2"], ["install", "-y", "apache2"]),
        ("yum", "yum", ["git"], ["install", "-y", "git"]),
    ],
)
def test_install_linux_system_package_supports_dnf_pacman_zypper_yum(mgr_key, bin_name, pkgs, expected_args):
    from core.utils.system_utils import install_linux_system_package

    which_map = {"pkexec": "/usr/bin/pkexec", bin_name: f"/usr/bin/{bin_name}"}

    with patch('core.utils.system_utils.shutil.which', side_effect=which_map.get), \
         patch('core.utils.system_utils.subprocess.run', return_value=MagicMock(returncode=0, stderr="")) as mock_run:
        res = install_linux_system_package({mgr_key: pkgs}, timeout=120)

    assert res["status"] == "success"
    assert res["pkg_manager"] == mgr_key
    mock_run.assert_called_once_with(
        ["/usr/bin/pkexec", f"/usr/bin/{bin_name}", *expected_args],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_install_linux_system_package_unsupported_and_error_paths():
    from core.utils.system_utils import install_linux_system_package

    with patch('core.utils.system_utils.shutil.which', side_effect=lambda x: "/usr/bin/pkexec" if x == "pkexec" else None):
        assert install_linux_system_package({"apt": ["git"]})["status"] == "unsupported"

    which_map = {"pkexec": "/usr/bin/pkexec", "dnf": "/usr/bin/dnf"}
    with patch('core.utils.system_utils.shutil.which', side_effect=which_map.get), \
         patch('core.utils.system_utils.subprocess.run', return_value=MagicMock(returncode=126, stderr="")):
        assert install_linux_system_package("git")["status"] == "cancelled"

    with patch('core.utils.system_utils.shutil.which', side_effect=which_map.get), \
         patch('core.utils.system_utils.subprocess.run', return_value=MagicMock(returncode=1, stderr="pkg error\n")):
        err_res = install_linux_system_package("git")
        assert err_res["status"] == "error"
        assert err_res["returncode"] == 1
        assert err_res["stderr"] == "pkg error"

    with patch('core.utils.system_utils.shutil.which', side_effect=which_map.get), \
         patch('core.utils.system_utils.subprocess.run', side_effect=subprocess.TimeoutExpired(cmd=["pkexec"], timeout=120)):
        timeout_res = install_linux_system_package("git", timeout=120)
        assert timeout_res["status"] == "error"
        assert timeout_res["returncode"] is None


def test_kill_process_tree_force_and_children_only():
    from core.utils.system_utils import kill_process_tree

    mock_parent = MagicMock()
    mock_child = MagicMock()
    mock_parent.children.return_value = [mock_child]

    with patch('core.utils.system_utils.psutil.Process', return_value=mock_parent), \
         patch('core.utils.system_utils.psutil.wait_procs', return_value=([mock_child, mock_parent], [])):
        assert kill_process_tree(4321, timeout=3, force=True) is True
        mock_child.kill.assert_called_once()
        mock_parent.kill.assert_called_once()

    mock_child_only = MagicMock()
    mock_self = MagicMock()
    mock_self.children.return_value = [mock_child_only]
    with patch('core.utils.system_utils.psutil.Process', return_value=mock_self), \
         patch('core.utils.system_utils.psutil.wait_procs', return_value=([], [mock_child_only])):
        assert kill_process_tree(os.getpid(), timeout=0.5, include_parent=False) is True
        mock_child_only.terminate.assert_called_once()
        mock_child_only.kill.assert_called_once()
        mock_self.terminate.assert_not_called()
        mock_self.kill.assert_not_called()








