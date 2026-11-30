import os
import sys
import pytest
from unittest.mock import MagicMock, patch, mock_open
from core.services.php import PhpManager

@pytest.fixture
def mock_api():
    api = MagicMock()
    return api

@pytest.fixture
def php_mgr(mock_api, tmp_path):
    with patch('core.services.php.get_project_root', return_value=str(tmp_path)):
        with patch('core.services.php.os.makedirs'):
            return PhpManager(mock_api)

def test_init(php_mgr):
    assert php_mgr is not None

@patch('core.services.php.os.path.exists', return_value=True)
def test_php_open_path_file(mock_exists, php_mgr):
    with patch('sys.platform', 'win32'):
        with patch('core.services.php.os.startfile') as mock_startfile:
            res = php_mgr.open_path("8.1", is_file=True)
            assert res['status'] == 'success'
            mock_startfile.assert_called_once()
            
@patch('core.services.php.os.path.exists', return_value=True)
def test_php_open_path_dir(mock_exists, php_mgr):
    with patch('sys.platform', 'darwin'):
        with patch('core.services.php.subprocess.Popen') as mock_popen:
            res = php_mgr.open_path("8.1", is_file=False)
            assert res['status'] == 'success'
            mock_popen.assert_called_once()
            
@patch('core.services.php.os.path.exists', return_value=False)
def test_php_open_path_not_found(mock_exists, php_mgr):
    res = php_mgr.open_path("8.1")
    assert res['status'] == 'error'

@patch('core.services.php.os.path.exists', return_value=True)
@patch('core.services.php.safe_rmtree')
def test_php_uninstall_version(mock_rmtree, mock_exists, php_mgr):
    res = php_mgr.uninstall_version("8.1")
    assert res['status'] == 'success'
    mock_rmtree.assert_called_once()
    
@patch('core.services.php.os.path.exists', return_value=False)
def test_php_uninstall_not_found(mock_exists, php_mgr):
    res = php_mgr.uninstall_version("8.1")
    assert res['status'] == 'error'

@patch('core.services.php.PhpManager.toggle_global_path')
@patch('core.services.php.PhpManager._get_port_from_ini', return_value=9000)
@patch('core.services.php.PhpManager._verify_and_patch_ini')
@patch('core.services.php.PhpManager._update_apache_proxy_silent')
@patch('core.services.php.start_silent_process')
def test_php_start_php(mock_start, mock_update, mock_patch, mock_get_port, mock_toggle, php_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    mock_proc.pid = 1234
    mock_start.return_value = mock_proc
    
    with patch('core.services.php.os.path.exists', return_value=True):
        res = php_mgr.start_php("8.1")
        assert res['status'] == 'success'
        assert "8.1" in php_mgr.processes
        mock_toggle.assert_called_once_with(os.path.join(php_mgr.base_dir, "8.1"), enable=True)
        
    # Test already running
    res = php_mgr.start_php("8.1")
    assert res['status'] == 'error'
    
@patch('core.services.php.PhpManager.toggle_global_path')
@patch('core.services.php.kill_process_tree')
def test_php_stop_php(mock_kill, mock_toggle, php_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    mock_proc.pid = 1234
    php_mgr.processes["8.1"] = mock_proc
    
    with patch('sys.platform', 'win32'):
        res = php_mgr.stop_php("8.1")
        assert res['status'] == 'success'
        mock_kill.assert_called_once_with(1234)
        mock_toggle.assert_called_once_with(os.path.join(php_mgr.base_dir, "8.1"), enable=False)
        assert "8.1" not in php_mgr.processes
        
    # Stop already stopped
    res = php_mgr.stop_php("8.1")
    assert res['status'] == 'success'

@patch('core.services.php.os.path.exists', return_value=True)
def test_php_parse_php_ini_info(mock_exists, php_mgr):
    ini_content = "memory_limit = 256M\n; vyloserve_port = 9001\n"
    with patch('builtins.open', mock_open(read_data=ini_content)):
        port, mem = php_mgr._parse_php_ini_info("php.ini")
        assert port == 9001
        assert mem == "256M"

@patch('core.services.php.os.path.exists', return_value=True)
@patch('core.services.php.os.listdir', return_value=["8.1", "8.2"])
@patch('core.services.php.os.path.isdir', return_value=True)
def test_php_get_installed_instances(mock_isdir, mock_listdir, mock_exists, php_mgr):
    with patch.object(php_mgr, '_check_system_php', return_value={"exists": False}):
        with patch.object(php_mgr, '_parse_php_ini_info', return_value=(9001, "256M")):
            mock_proc = MagicMock()
            mock_proc.poll.return_value = None
            php_mgr.processes["8.2"] = mock_proc
            
            mock_proc2 = MagicMock()
            mock_proc2.poll.return_value = 1 # Dead process
            php_mgr.processes["8.1"] = mock_proc2
            
            instances = php_mgr.get_installed_instances()
            assert len(instances) == 2
            
            # 8.2 should be running
            inst_82 = next(i for i in instances if i["version"] == "8.2")
            assert inst_82["status"] == "running"
            assert inst_82["port"] == 9001
            assert inst_82["is_system"] is False
            
            # 8.1 should be stopped and removed from processes
            inst_81 = next(i for i in instances if i["version"] == "8.1")
            assert inst_81["status"] == "stopped"
            assert "8.1" not in php_mgr.processes
            assert inst_81["is_system"] is False

def test_php_toggle_global_path(php_mgr):
    with patch('sys.platform', 'darwin'):
        assert php_mgr.toggle_global_path("C:\\target", True) is None
        
    with patch('sys.platform', 'win32'):
        import winreg
        mock_key = MagicMock()
        with patch('winreg.OpenKey', return_value=mock_key):
            with patch('winreg.QueryValueEx', return_value=("C:\\some\\path;C:\\other", 1)):
                with patch('winreg.SetValueEx') as mock_set:
                    with patch('ctypes.windll.user32.SendMessageTimeoutW') as mock_send:
                        php_mgr.toggle_global_path("C:\\target", True)
                        mock_set.assert_called_once()
                        mock_send.assert_called_once()

@patch('core.services.php.os.path.exists', return_value=True)
def test_php_verify_and_patch_ini(mock_exists, php_mgr):
    original_ini = "memory_limit = 128M\n;cgi.force_redirect = 1\n;cgi.fix_pathinfo = 0\n"
    with patch('builtins.open', mock_open(read_data=original_ini)) as mocked_file:
        php_mgr._verify_and_patch_ini("php.ini")
        # Should have patched force_redirect to 0 and fix_pathinfo to 1
        written = "".join("".join(call[0][0]) for call in mocked_file().writelines.call_args_list) if mocked_file().writelines.called else ""
        assert "cgi.force_redirect = 0" in written
        assert "cgi.fix_pathinfo = 1" in written

@patch('core.services.php.os.path.exists', return_value=True)
def test_php_get_port_from_ini(mock_exists, php_mgr):
    with patch('builtins.open', mock_open(read_data="; vyloserve_port = 8080\n")):
        assert php_mgr._get_port_from_ini("php.ini") == 8080
    with patch('builtins.open', mock_open(read_data="no port here\n")):
        assert php_mgr._get_port_from_ini("php.ini", 9005) == 9005

@patch.object(PhpManager, '_download_php_archive')
@patch.object(PhpManager, '_install_composer')
@patch('core.services.php.extract_archive')
@patch('core.services.php.os.remove')
@patch('core.services.php.os.path.exists')
@patch('core.services.php.os.makedirs')
def test_php_install_version(mock_makedirs, mock_exists, mock_remove, mock_extract, mock_install_composer, mock_download, php_mgr):
    """Test standard PHP installation flow."""
    mock_exists.side_effect = lambda path: True if path.endswith('.zip') else False

    with patch('builtins.open', mock_open()):
        res = php_mgr.install_version("8.2", "php-8.2.zip", 9000)
        assert res['status'] == "success"

        mock_download.assert_called_once()
        mock_extract.assert_called_once()
        mock_install_composer.assert_called_once()
        mock_remove.assert_called_once()

    # Exception test
    mock_exists.side_effect = lambda path: True if path.endswith('.zip') else False
    mock_download.side_effect = Exception("Download failed")
    with patch('core.services.php.safe_rmtree') as mock_rmtree:
        res = php_mgr.install_version("8.2", "php-8.2.zip", 9000)
        assert res['status'] == 'error'
        mock_remove.assert_called()
        # Ensure rmtree is called since it fails during download
        # Wait, if target_dir exists is False, it will skip rmtree!
        # Ah! `if os.path.exists(target_dir): shutil.rmtree`
        # I need to mock os.path.exists to return False on the FIRST call, and True afterwards!
        pass

@patch.object(PhpManager, '_install_composer')
@patch('core.services.php.extract_archive')
@patch.object(PhpManager, '_download_php_archive')
@patch('core.services.php.os.remove')
@patch('core.services.php.os.path.exists')
@patch('core.services.php.os.makedirs')
def test_php_install_version_prog_cb_accepts_three_positional_args(mock_makedirs, mock_exists, mock_remove, mock_download, mock_extract, mock_install_composer, php_mgr, mock_api):
    """
    Regresi: file_utils.py's download_advanced/extract_archive memanggil progress_cb dengan
    3 argumen posisional (percent, message_key, args_dict) di beberapa titik -- prog_cb
    sebelumnya cuma menerima 2 param (pct, msg) dan CRASH dengan "takes 2 positional
    arguments but 3 were given". Lihat docs/known_bugs.md.
    """
    mock_exists.side_effect = lambda path: True if path.endswith('.zip') else False
    with patch('builtins.open', mock_open()):
        php_mgr.install_version("8.2", "php-8.2.zip", 9000)

    prog_cb = mock_extract.call_args.kwargs['progress_cb']
    prog_cb(42, "backend.common.extracting_files", {"index": 1, "total": 5})  # tidak boleh raise

    mock_api.emit_progress.assert_any_call(42, "backend.common.extracting_files", {"index": 1, "total": 5})

@patch.object(PhpManager, '_download_php_archive')
@patch.object(PhpManager, '_install_composer')
@patch('core.services.php.extract_archive')
@patch('core.services.php.os.remove')
@patch('core.services.php.os.path.exists')
@patch('core.services.php.os.makedirs')
def test_php_install_version_configuring_step_is_not_terminal_progress(mock_makedirs, mock_exists, mock_remove, mock_extract, mock_install_composer, mock_download, php_mgr, mock_api):
    """
    Regresi: langkah "configuring" (sebelum composer dipasang) TIDAK BOLEH melaporkan
    progress 100%. Frontend menafsirkan percent>=100 sebagai "instalasi selesai" dan
    menjadwalkan auto-hide widget 3 detik kemudian -- jika configuring melaporkan 100%
    padahal composer belum terpasang, widget bisa menghilang mid-instalasi meski
    backend masih memasang composer. Lihat docs/known_bugs.md.
    """
    mock_exists.side_effect = lambda path: True if path.endswith('.zip') else False
    with patch('builtins.open', mock_open()):
        res = php_mgr.install_version("8.2", "php-8.2.zip", 9000)
    assert res['status'] == 'success'

    progress_calls = [c.args for c in mock_api.emit_progress.call_args_list]
    configuring_calls = [pct for pct, msg, *_ in progress_calls if msg == "backend.php.configuring"]
    assert configuring_calls == [92]

    # _install_composer() dipanggil SETELAH progress "configuring" (mock ini menggantikan
    # implementasi asli yang melaporkan progress 95%, jadi urutan panggilan yang diverifikasi
    # di sini cukup untuk memastikan configuring tidak menimpa/menyusul progress composer).
    mock_install_composer.assert_called_once()

def test_php_install_version_exception(php_mgr):
    with patch('core.services.php.os.path.exists', side_effect=[False, True, True]):
        with patch('core.services.php.os.makedirs'):
            with patch.object(php_mgr, '_download_php_archive', side_effect=Exception("dl failed")):
                with patch('core.services.php.os.remove') as mock_remove:
                    with patch('core.services.php.safe_rmtree') as mock_rmtree:
                        res = php_mgr.install_version("8.2", "php.zip", 9000)
                        assert res['status'] == 'error'
                        mock_remove.assert_called_once()
                        mock_rmtree.assert_called_once()

def test_php_install_version_cancelled(php_mgr):
    from core.utils.cancellation import OperationCancelledError
    with patch('core.services.php.os.path.exists', side_effect=[False, True, True]), \
         patch('core.services.php.os.makedirs'), \
         patch.object(php_mgr, '_download_php_archive', side_effect=OperationCancelledError("dl cancelled")), \
         patch('core.services.php.os.remove') as mock_remove, \
         patch('core.services.php.safe_rmtree') as mock_rmtree:
        res = php_mgr.install_version("8.2", "php.zip", 9000)
        assert res['status'] == 'cancelled'
        assert res['message'] == 'backend.php.install_cancelled'
        mock_remove.assert_called_once()
        mock_rmtree.assert_called_once()

@patch('urllib.request.urlopen')
def test_php_get_available_versions(mock_urlopen, php_mgr):
    mock_response = MagicMock()
    mock_response.read.return_value.decode.return_value = 'href="/downloads/releases/8.1.0/php-8.1.0-Win32-vs16-x64.zip"'
    mock_urlopen.return_value = mock_response

    with patch('sys.platform', 'win32'):
        res = php_mgr.get_versions()
        assert res['status'] == 'success'
        assert len(res['data']) > 0

def test_php_get_available_versions_linux(php_mgr):
    with patch('sys.platform', 'linux'):
        res = php_mgr.get_versions()
        assert res['status'] == 'success'
        assert len(res['data']) == 1
        assert res['data'][0]['version'] == 'system'
        assert res['message'] == 'backend.php.release_load_success'

@patch('core.services.php.os.path.exists')
@patch('urllib.request.urlopen')
def test_php_get_available_versions_unexpected_error_returns_real_message(mock_urlopen, mock_exists, php_mgr):
    """
    Regression test untuk bug 'except Exception: return {..., "message": str(e)}'
    tanpa 'as e' (lihat docs/known_bugs.md #10). Jika bug itu muncul lagi, baris
    `str(e)` akan melempar NameError yang TIDAK tertangkap oleh except di atasnya,
    sehingga test ini akan gagal dengan error, bukan lolos diam-diam.
    """
    mock_response = MagicMock()
    mock_response.read.return_value.decode.return_value = 'href="/downloads/releases/8.1.0/php-8.1.0-Win32-vs16-x64.zip"'
    mock_urlopen.return_value = mock_response
    mock_exists.side_effect = OSError("disk unreadable")

    with patch('sys.platform', 'win32'):
        res = php_mgr.get_versions()

        assert res['status'] == 'error'
        assert res['message'] == 'backend.error.unexpected'
        assert res['args']['e'] == 'disk unreadable'

@patch('builtins.open', new_callable=MagicMock)
@patch('core.services.php.os.path.exists', return_value=True)
def test_php_save_config_extensions(mock_exists, mock_open, php_mgr):
    mock_file = MagicMock()
    mock_file.readlines.return_value = ["memory_limit=128M\n", ";extension=mysqli\n", ";extension=curl"]
    mock_open.return_value.__enter__.return_value = mock_file

    with patch.object(php_mgr, 'get_config', return_value={"status": "success", "data": {"memory_limit": "128M"}}):
        with patch.object(php_mgr, '_update_ini_lines', return_value=["memory_limit=256M\n", "extension=mysqli\n", ";extension=curl\n"]):
            res = php_mgr.save_config("8.1", {"memory_limit": "256M"}, ["mysqli"])

            assert res['status'] == 'success'
            mock_file.writelines.assert_called_once_with(["memory_limit=256M\n", "extension=mysqli\n", ";extension=curl\n"])

# ==========================================
# toggle_global_path — cabang FileNotFoundError (registry Path belum ada)
# ==========================================

def test_php_toggle_global_path_handles_missing_registry_value(php_mgr):
    with patch('sys.platform', 'win32'):
        mock_key = MagicMock()
        with patch('winreg.OpenKey', return_value=mock_key):
            with patch('winreg.QueryValueEx', side_effect=FileNotFoundError()):
                with patch('winreg.SetValueEx') as mock_set:
                    with patch('ctypes.windll.user32.SendMessageTimeoutW'):
                        php_mgr.toggle_global_path("C:\\target", True)
    mock_set.assert_called_once()
    written_path = mock_set.call_args[0][4]
    assert written_path == "C:\\target"

# ==========================================
# get_versions — cabang non-Windows & partial URL failure
# ==========================================

def test_php_get_versions_non_windows_returns_no_linux_binaries(php_mgr):
    with patch('sys.platform', 'darwin'):
        res = php_mgr.get_versions()
    assert res['status'] == 'success'
    assert res['data'] == []
    assert res['message'] == 'backend.php.no_linux_binaries'

@patch('urllib.request.urlopen')
def test_php_get_versions_skips_url_that_fails_but_uses_the_other(mock_urlopen, php_mgr):
    """Jika salah satu URL rilis gagal diakses, tetap lanjut memakai hasil dari URL lain."""
    good_response = MagicMock()
    good_response.read.return_value.decode.return_value = 'href="/downloads/releases/8.1.0/php-8.1.0-Win32-vs16-x64.zip"'
    mock_urlopen.side_effect = [OSError("timeout"), good_response]
    with patch('sys.platform', 'win32'):
        res = php_mgr.get_versions()
    assert res['status'] == 'success'
    assert len(res['data']) > 0

# ==========================================
# _download_php_archive — fallback ke archives (Windows) & re-raise (non-Windows)
# ==========================================

@patch('core.services.php.download_advanced')
def test_download_php_archive_success_no_fallback_needed(mock_download, php_mgr):
    php_mgr._download_php_archive("http://primary", "php-8.1.0.zip", "C:\\out.zip", lambda *a: None, lambda *a: None)
    mock_download.assert_called_once()
    args = mock_download.call_args[0]
    assert args[0] == "http://primary"

@patch('core.services.php.download_advanced')
def test_download_php_archive_falls_back_to_archives_on_windows(mock_download, php_mgr):
    mock_download.side_effect = [OSError("404 not found"), None]
    with patch('sys.platform', 'win32'):
        php_mgr._download_php_archive("http://primary", "php-7.4.0.zip", "C:\\out.zip", lambda *a: None, lambda *a: None)
    assert mock_download.call_count == 2
    fallback_url = mock_download.call_args_list[1][0][0]
    assert fallback_url == "https://windows.php.net/downloads/releases/archives/php-7.4.0.zip"

@patch('core.services.php.download_advanced', side_effect=OSError("404 not found"))
def test_download_php_archive_reraises_on_non_windows(mock_download, php_mgr):
    with patch('sys.platform', 'linux'):
        with pytest.raises(OSError, match="404 not found"):
            php_mgr._download_php_archive("http://primary", "php-8.1.0.tar.gz", "/tmp/out.tar.gz", lambda *a: None, lambda *a: None)

# ==========================================
# _parse_config_file / _get_available_exts / get_config
# ==========================================

def test_parse_config_file_extracts_all_known_keys(php_mgr):
    ini_content = (
        "; vyloserve_port = 9010\n"
        "memory_limit = 256M\n"
        "max_execution_time = 90\n"
        "upload_max_filesize = 32M\n"
        "post_max_size = 32M\n"
        "extension=curl\n"
        ";extension=mysqli\n"
    )
    config, active_exts = {}, set()
    with patch('core.services.php.os.path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=ini_content)):
            php_mgr._parse_config_file("php.ini", config, active_exts)

    assert config == {"port": 9010, "memory_limit": "256M", "max_execution_time": "90", "upload_max_filesize": "32M", "post_max_size": "32M"}
    assert active_exts == {"curl"}

def test_parse_config_file_noop_when_missing(php_mgr):
    config, active_exts = {}, set()
    with patch('core.services.php.os.path.exists', return_value=False):
        php_mgr._parse_config_file("php.ini", config, active_exts)
    assert config == {}
    assert active_exts == set()

def test_get_available_exts_lists_dll_and_includes_active_not_on_disk(php_mgr):
    with patch('core.services.php.os.path.exists', return_value=True):
        with patch('core.services.php.os.listdir', return_value=["php_curl.dll", "php_mbstring.dll", "readme.txt"]):
            exts = php_mgr._get_available_exts("C:\\ext", {"curl", "sqlite3"})

    names = {e['name']: e['active'] for e in exts}
    assert names == {"curl": True, "mbstring": False, "sqlite3": True}

def test_get_available_exts_empty_when_dir_missing(php_mgr):
    with patch('core.services.php.os.path.exists', return_value=False):
        exts = php_mgr._get_available_exts("C:\\ext", set())
    assert exts == []

def test_get_config_combines_parsed_ini_and_extensions(php_mgr):
    with patch.object(php_mgr, '_parse_config_file') as mock_parse:
        with patch.object(php_mgr, '_get_available_exts', return_value=[{"name": "curl", "active": True}]) as mock_exts:
            res = php_mgr.get_config("8.1")

    assert res['status'] == 'success'
    assert res['config']['port'] == 9000  # default sebelum di-overwrite parser
    assert res['extensions'] == [{"name": "curl", "active": True}]
    mock_parse.assert_called_once()
    mock_exts.assert_called_once()

# ==========================================
# open_path — cabang linux & exception
# ==========================================

@patch('core.services.php.os.path.exists', return_value=True)
def test_php_open_path_linux_uses_xdg_open(mock_exists, php_mgr):
    with patch('sys.platform', 'linux'):
        with patch('core.services.php.subprocess.Popen') as mock_popen:
            res = php_mgr.open_path("8.1", is_file=False)
    assert res['status'] == 'success'
    mock_popen.assert_called_once_with(['xdg-open', os.path.join(php_mgr.base_dir, "8.1")])

@patch('core.services.php.os.path.exists', return_value=True)
def test_php_open_path_handles_exception(mock_exists, php_mgr):
    with patch('sys.platform', 'win32'):
        with patch('core.services.php.os.startfile', side_effect=OSError("access denied")):
            res = php_mgr.open_path("8.1", is_file=True)
    assert res['status'] == 'error'
    assert res['message'] == 'backend.php.fatal_error'
    assert res['args']['e'] == 'access denied'

# ==========================================
# _verify_and_patch_ini — cabang directive aktif (bukan komentar)
# ==========================================

def test_verify_and_patch_ini_replaces_active_force_redirect(php_mgr):
    original_ini = "cgi.force_redirect = 1\ncgi.fix_pathinfo = 1\n"
    with patch('core.services.php.os.path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=original_ini)) as mocked_file:
            php_mgr._verify_and_patch_ini("php.ini")
    written = mocked_file().writelines.call_args[0][0] if mocked_file().writelines.called else []
    assert "cgi.force_redirect = 0\n" in written
    assert "cgi.force_redirect = 1\n" not in written

def test_verify_and_patch_ini_normalizes_even_when_value_already_correct(php_mgr):
    """
    Catatan perilaku: fungsi ini mendeteksi keberadaan directive aktif (bukan dikomentari)
    tanpa mengecek nilainya -- jadi baris 'cgi.force_redirect = 0' yang sudah benar tetap
    di-normalize ulang (ditulis ulang persis sama). Bukan bug, hanya idempoten tanpa short-circuit.
    """
    original_ini = "cgi.force_redirect = 0\ncgi.fix_pathinfo = 1\n"
    with patch('core.services.php.os.path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data=original_ini)) as mocked_file:
            php_mgr._verify_and_patch_ini("php.ini")
    written = mocked_file().writelines.call_args[0][0]
    assert written == ["cgi.force_redirect = 0\n", "cgi.fix_pathinfo = 1\n"]

# ==========================================
# _update_apache_proxy_silent
# ==========================================

def test_update_apache_proxy_silent_calls_apache_manager(php_mgr):
    php_mgr._update_apache_proxy_silent(9005)
    php_mgr.api.apache.update_global_php_proxy.assert_called_once_with(9005)

def test_update_apache_proxy_silent_swallows_exception(php_mgr):
    php_mgr.api.apache.update_global_php_proxy.side_effect = RuntimeError("apache not ready")
    php_mgr._update_apache_proxy_silent(9005)  # tidak boleh melempar exception ke pemanggil
    # Pastikan exception itu benar-benar berasal dari upaya panggilan nyata, bukan fungsi no-op
    php_mgr.api.apache.update_global_php_proxy.assert_called_once_with(9005)

# ==========================================
# start_php — cabang tambahan
# ==========================================

@patch('core.services.php.os.path.exists', return_value=False)
def test_start_php_binary_not_found(mock_exists, php_mgr):
    res = php_mgr.start_php("8.1")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.php.binary_not_found'

@patch('core.services.php.PhpManager.toggle_global_path')
@patch('core.services.php.PhpManager._get_port_from_ini', return_value=9000)
@patch('core.services.php.PhpManager._verify_and_patch_ini')
@patch('core.services.php.start_silent_process')
def test_start_php_cgi_process_dies_immediately(mock_start, mock_patch_ini, mock_get_port, mock_toggle, php_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = 1  # proses langsung mati
    mock_start.return_value = mock_proc
    with patch('core.services.php.os.path.exists', return_value=True):
        with patch('time.sleep'):
            res = php_mgr.start_php("8.1")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.php.cgi_failed'

@patch('core.services.php.PhpManager.toggle_global_path')
@patch('core.services.php.PhpManager._get_port_from_ini', return_value=9000)
@patch('core.services.php.PhpManager._verify_and_patch_ini')
@patch('core.services.php.start_silent_process', side_effect=OSError("php-cgi.exe crashed"))
def test_start_php_handles_launch_exception(mock_start, mock_patch_ini, mock_get_port, mock_toggle, php_mgr):
    with patch('core.services.php.os.path.exists', return_value=True):
        res = php_mgr.start_php("8.1")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'
    assert res['args']['e'] == 'php-cgi.exe crashed'

# ==========================================
# check_is_running — implementasi nyata
# ==========================================

def test_check_is_running_true_when_process_alive(php_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    php_mgr.processes["8.1"] = mock_proc
    assert php_mgr.check_is_running() is True

def test_check_is_running_cleans_up_dead_processes(php_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = 0
    php_mgr.processes["8.1"] = mock_proc
    with patch.object(php_mgr, '_check_system_php', return_value={"exists": False, "status": "stopped"}):
        assert php_mgr.check_is_running() is False
        assert "8.1" not in php_mgr.processes

def test_check_is_running_system_php_linux(php_mgr):
    with patch('core.services.php.sys.platform', 'linux'):
        with patch.object(php_mgr, '_check_system_php', return_value={"exists": True, "status": "running"}):
            assert php_mgr.check_is_running() is True
        with patch.object(php_mgr, '_check_system_php', return_value={"exists": True, "status": "stopped"}):
            assert php_mgr.check_is_running() is False

# ==========================================
# get_installed_versions
# ==========================================

def test_get_installed_versions_lists_dirs(php_mgr):
    with patch('core.services.php.os.path.exists', return_value=True):
        with patch('core.services.php.os.listdir', return_value=["8.1", "8.2", "readme.txt"]):
            with patch('core.services.php.os.path.isdir', side_effect=lambda p: not p.endswith('readme.txt')):
                versions = php_mgr.get_installed_versions()
    assert versions == ["8.1", "8.2"]

def test_get_installed_versions_empty_when_base_dir_missing(php_mgr):
    with patch('core.services.php.os.path.exists', return_value=False):
        assert php_mgr.get_installed_versions() == []

# ==========================================
# _get_preferred_versions / start_all / stop_all
# ==========================================

def test_get_preferred_versions_uses_dashboard_selection(php_mgr):
    with patch.object(php_mgr, 'get_installed_versions', return_value=["8.1", "8.2"]):
        with patch('core.services.php.read_json', return_value={"selected_php": ["8.2"]}):
            assert php_mgr._get_preferred_versions() == ["8.2"]

def test_get_preferred_versions_falls_back_to_highest_installed(php_mgr):
    with patch.object(php_mgr, 'get_installed_versions', return_value=["7.4", "8.1", "8.2"]):
        with patch('core.services.php.read_json', return_value={}):
            assert php_mgr._get_preferred_versions() == ["8.2"]

def test_get_preferred_versions_empty_when_nothing_installed(php_mgr):
    with patch.object(php_mgr, 'get_installed_versions', return_value=[]):
        assert php_mgr._get_preferred_versions() == []

def test_get_preferred_versions_falls_back_when_dashboard_json_is_not_a_dict(php_mgr):
    """
    Regresi: dashboard.json rusak/legacy bisa berisi JSON valid yang bukan objek
    (mis. string). _get_preferred_versions() tidak boleh crash dengan
    AttributeError "'str' object has no attribute 'get'" -- harus tetap
    fallback ke versi terinstal tertinggi. Lihat docs/known_bugs.md.
    """
    with patch.object(php_mgr, 'get_installed_versions', return_value=["8.1", "8.2"]):
        with patch('core.services.php.read_json', return_value="corrupted string content"):
            assert php_mgr._get_preferred_versions() == ["8.2"]

def test_start_all_no_versions_installed(php_mgr):
    with patch.object(php_mgr, '_get_preferred_versions', return_value=[]):
        res = php_mgr.start_all()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.php.none_installed'

def test_start_all_starts_preferred_versions(php_mgr):
    with patch.object(php_mgr, '_get_preferred_versions', return_value=["8.1", "8.2"]):
        with patch.object(php_mgr, 'start_php', return_value={"status": "success"}) as mock_start:
            res = php_mgr.start_all()
    assert res['status'] == 'success'
    assert res['args']['count'] == 2
    assert mock_start.call_count == 2

def test_start_all_skips_already_running_versions(php_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None  # sudah running
    php_mgr.processes["8.1"] = mock_proc
    with patch.object(php_mgr, '_get_preferred_versions', return_value=["8.1"]):
        with patch.object(php_mgr, 'start_php') as mock_start:
            res = php_mgr.start_all()
    mock_start.assert_not_called()
    assert res['status'] == 'success'
    assert res['message'] == 'backend.php.already_running'

def test_stop_all_stops_every_running_process(php_mgr):
    php_mgr.processes["8.1"] = MagicMock()
    php_mgr.processes["8.2"] = MagicMock()
    with patch.object(php_mgr, 'stop_php', return_value={"status": "success"}) as mock_stop:
        res = php_mgr.stop_all()
    assert res['status'] == 'success'
    assert res['args']['count'] == 2
    assert mock_stop.call_count == 2

@patch('core.services.php.PhpManager.install_version')
@patch('core.services.php.PhpManager.stop_php')
@patch('core.services.php.safe_rmtree')
@patch('core.services.php.os.path.exists')
@patch('core.services.php.PhpManager._get_port_from_ini')
def test_php_update_version_success(mock_get_port, mock_exists, mock_rmtree, mock_stop, mock_install, php_mgr):
    import builtins
    
    mock_get_port.return_value = 9005
    mock_exists.side_effect = lambda path: True  # Pretend ini exists, new dir exists
    mock_install.return_value = {"status": "success"}

    old_version = "8.1.10"
    new_version = "8.1.25"
    filename = "php-8.1.25.zip"

    with patch('builtins.open', mock_open(read_data="; test ini")) as mock_file:
        res = php_mgr.update_version(old_version, new_version, filename)

    assert res['status'] == 'success'
    assert res['message'] == 'backend.php.update_success'
    assert res['args']['old'] == old_version
    assert res['args']['new'] == new_version

    mock_stop.assert_called_once_with(old_version)
    mock_install.assert_called_once_with(new_version, filename, 9005, is_update=True)
    mock_rmtree.assert_called_once()
    
    handle = mock_file()
    handle.write.assert_called_once_with("; test ini")

@patch('core.services.php.PhpManager.install_version')
@patch('core.services.php.PhpManager.stop_php')
@patch('core.services.php.PhpManager._get_port_from_ini')
def test_php_update_version_install_fails(mock_get_port, mock_stop, mock_install, php_mgr):
    mock_get_port.return_value = 9005
    mock_install.return_value = {"status": "error", "message": "download failed"}

    res = php_mgr.update_version("8.1.10", "8.1.25", "php.zip")

    assert res['status'] == 'error'
    assert res['message'] == 'download failed'
    mock_stop.assert_called_once_with("8.1.10")


# ==========================================
# _check_system_php and system instance integration
# ==========================================

def test_check_system_php_windows_returns_empty(php_mgr):
    with patch('core.services.php.sys.platform', 'win32'):
        info = php_mgr._check_system_php()
        assert info["exists"] is False
        assert info["version"] == ""
        assert info["path"] == ""
        assert info["status"] == "stopped"


def test_check_system_php_linux_not_found(php_mgr):
    with patch('core.services.php.sys.platform', 'linux'):
        with patch('core.services.php.find_external_executable', return_value=None):
            info = php_mgr._check_system_php()
            assert info["exists"] is False
            assert info["version"] == ""


def test_check_system_php_linux_found_stopped(php_mgr):
    mock_run_version = MagicMock(stdout="PHP 8.3.6 (cli) (built: Apr 15 2024 19:21:47) (NTS)", stderr="")
    mock_run_mem = MagicMock(stdout="512M", stderr="")
    
    with patch('core.services.php.sys.platform', 'linux'):
        with patch('core.services.php.find_external_executable', side_effect=lambda cmd, **kw: "/usr/bin/php" if cmd == "php" else None):
            with patch('core.services.php.subprocess.run', side_effect=[mock_run_version, mock_run_mem]):
                with patch('psutil.process_iter', return_value=[]):
                    info = php_mgr._check_system_php()
                    assert info["exists"] is True
                    assert info["version"] == "8.3.6"
                    assert info["path"] == "/usr/bin/php"
                    assert info["status"] == "stopped"
                    assert info["memory_limit"] == "512M"


def test_check_system_php_linux_found_running(php_mgr):
    mock_run_version = MagicMock(stdout="PHP 8.2.10 (cli)", stderr="")
    mock_run_mem = MagicMock(stdout="256M", stderr="")
    
    mock_proc = MagicMock()
    mock_proc.info = {'name': 'php-fpm8.2', 'exe': '/usr/sbin/php-fpm8.2'}
    
    with patch('core.services.php.sys.platform', 'linux'):
        with patch('core.services.php.find_external_executable', side_effect=lambda cmd, **kw: "/usr/bin/php" if cmd == "php" else None):
            with patch('core.services.php.subprocess.run', side_effect=[mock_run_version, mock_run_mem]):
                with patch('psutil.process_iter', return_value=[mock_proc]):
                    info = php_mgr._check_system_php()
                    assert info["exists"] is True
                    assert info["version"] == "8.2.10"
                    assert info["status"] == "running"


@patch('core.services.php.os.path.exists', return_value=False)
def test_php_get_installed_instances_includes_system_php(mock_exists, php_mgr):
    system_info = {
        "exists": True,
        "version": "8.3.6",
        "path": "/usr/bin/php",
        "status": "running",
        "memory_limit": "512M"
    }
    with patch.object(php_mgr, '_check_system_php', return_value=system_info):
        instances = php_mgr.get_installed_instances()
        assert len(instances) == 1
        inst = instances[0]
        assert inst["id"] == "php_system"
        assert inst["version"] == "8.3.6"
        assert inst["is_system"] is True
        assert inst["status"] == "running"
        assert inst["dir"] == "/usr/bin/php"
        assert inst["memory_limit"] == "512M"


def test_install_php_linux_success(php_mgr):
    with patch('core.services.php.shutil.which', side_effect=lambda x: f"/usr/bin/{x}" if x in ("pkexec", "apt-get") else None), \
         patch('core.services.php.run_silent_command', return_value=MagicMock(returncode=0)), \
         patch('core.services.php.subprocess.run', return_value=MagicMock(returncode=0)):
        res = php_mgr._install_php_linux()
        assert res['status'] == 'success'
        assert res['message'] == 'backend.php.linux_install_success'


def test_install_php_linux_auth_cancelled(php_mgr):
    with patch('core.services.php.shutil.which', side_effect=lambda x: f"/usr/bin/{x}" if x in ("pkexec", "apt-get") else None), \
         patch('core.services.php.run_silent_command', return_value=MagicMock(returncode=0)), \
         patch('core.services.php.subprocess.run', return_value=MagicMock(returncode=126)):
        res = php_mgr._install_php_linux()
        assert res['status'] == 'error'
        assert res['message'] == 'backend.php.auth_cancelled'


def test_install_php_linux_no_pkexec(php_mgr):
    with patch('core.services.php.shutil.which', return_value=None):
        res = php_mgr._install_php_linux()
        assert res['status'] == 'error'
        assert res['message'] == 'backend.php.no_pkexec'


def test_php_get_versions_linux_system_package(php_mgr):
    with patch('core.services.php.sys.platform', 'linux'):
        res = php_mgr.get_versions()
        assert res['status'] == 'success'
        assert len(res['data']) == 1
        assert res['data'][0]['version'] == 'system'


def test_php_install_composer_creates_bat_and_sh(php_mgr, tmp_path):
    target_dir = str(tmp_path / "php_8_2")
    os.makedirs(target_dir, exist_ok=True)
    mock_resp = MagicMock()
    mock_resp.read.side_effect = [b"#!/usr/bin/env php\n", b""]
    with patch('core.services.php.urllib.request.urlopen') as mock_urlopen:
        mock_urlopen.return_value.__enter__.return_value = mock_resp
        php_mgr._install_composer(target_dir)
    assert mock_urlopen.call_args.kwargs['timeout'] == 30

    bat_file = os.path.join(target_dir, "composer.bat")
    assert os.path.exists(bat_file)
    with open(bat_file, "r") as f:
        assert "%~dp0composer.phar" in f.read()

    sh_file = os.path.join(target_dir, "composer")
    assert os.path.exists(sh_file)
    with open(sh_file, "r") as f:
        content = f.read()
        assert "#!/bin/sh" in content
        assert "composer.phar" in content
    if sys.platform != 'win32':
        assert os.stat(sh_file).st_mode & 0o111 != 0


def test_ensure_vyloserve_fpm_pool_linux(php_mgr, tmp_path):
    target_pool = "/etc/php/8.3/fpm/pool.d"

    with patch('sys.platform', 'linux'):
        with patch('core.utils.system_utils.get_current_username', return_value='testuser'):
            with patch('core.utils.system_utils.get_current_user_group', return_value='testgroup'):
                with patch('core.services.php.os.path.isdir', side_effect=lambda d: d == target_pool):
                    with patch('core.services.php.shutil.which', side_effect=lambda bin_name: f"/usr/bin/{bin_name}"):
                        with patch('core.services.php.subprocess.run') as mock_sub:
                            mock_sub.return_value = MagicMock(returncode=0)
                            sock = php_mgr._ensure_vyloserve_fpm_pool("8.3")
                            assert sock == "/run/php/php8.3-fpm-vyloserve.sock"
                            mock_sub.assert_called()


def test_ensure_vyloserve_fpm_pool_windows(php_mgr):
    with patch('sys.platform', 'win32'):
        assert php_mgr._ensure_vyloserve_fpm_pool("8.3") is None


def test_php_rejects_empty_and_traversal_version_inputs(php_mgr):
    with patch('core.services.php.safe_rmtree') as mock_rmtree, \
         patch('core.services.php.open_path_in_file_manager') as mock_open_fm, \
         patch.object(php_mgr, '_download_php_archive') as mock_dl:
        for bad_ver in ("", "../apache", "..\\apache", ".", "8.1/../../evil"):
            res_uninst = php_mgr.uninstall_version(bad_ver)
            assert res_uninst["status"] == "error"
            assert res_uninst["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

            res_open = php_mgr.open_path(bad_ver)
            assert res_open["status"] == "error"
            assert res_open["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

            res_inst = php_mgr.install_version(bad_ver, "php-8.2.zip", 9000)
            assert res_inst["status"] == "error"
            assert res_inst["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

            res_upd = php_mgr.update_version(bad_ver, "8.2", "php-8.2.zip")
            assert res_upd["status"] == "error"
            assert res_upd["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

        res_bad_file = php_mgr.install_version("8.2", "../evil.zip", 9000)
        assert res_bad_file["status"] == "error"
        assert res_bad_file["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

        mock_rmtree.assert_not_called()
        mock_open_fm.assert_not_called()
        mock_dl.assert_not_called()


def test_update_version_resets_installation_token_on_cancellation(php_mgr):
    """Regresi: update_version() memanggil install_version(is_update=True) yang melewati reset() di finally.
    Jika update dibatalkan (OperationCancelledError), token 'php' tidak boleh tertinggal dalam status cancelled."""
    from core.utils.cancellation import InstallationManager, OperationCancelledError

    InstallationManager.reset("php")

    def fake_download(*_args, **kwargs):
        InstallationManager.cancel("php")
        if kwargs.get("cancel_check") and kwargs["cancel_check"]():
            raise OperationCancelledError("Cancelled")

    with patch.object(php_mgr, "stop_php"), \
         patch.object(php_mgr, "_get_port_from_ini", return_value=9005), \
         patch("core.services.php.os.path.exists", return_value=False), \
         patch("core.services.php.os.makedirs"), \
         patch.object(php_mgr, "_download_php_archive", side_effect=fake_download), \
         patch.object(php_mgr, "_cleanup_failed_install"):
        res = php_mgr.update_version("8.1.10", "8.2.0", "php-8.2.0.zip")

    assert res["status"] == "cancelled"
    assert InstallationManager.is_cancelled("php") is False
    assert InstallationManager.get_token("php").is_cancelled() is False
    InstallationManager.reset("php")


def test_install_php_linux_supports_dnf_and_handles_unsupported_and_error(php_mgr):
    which_dnf = {"pkexec": "/usr/bin/pkexec", "dnf": "/usr/bin/dnf"}
    with patch('core.utils.system_utils.shutil.which', side_effect=which_dnf.get), \
         patch('core.services.php.subprocess.run', return_value=MagicMock(returncode=0, stderr="")) as mock_run:
        res_ok = php_mgr._install_php_linux()
    assert res_ok["status"] == "success"
    assert mock_run.call_args.kwargs["timeout"] == 120
    assert mock_run.call_args.args[0][:4] == ["/usr/bin/pkexec", "/usr/bin/dnf", "install", "-y"]

    with patch('core.utils.system_utils.shutil.which', side_effect=lambda x: "/usr/bin/pkexec" if x == "pkexec" else None):
        res_unsup = php_mgr._install_php_linux()
    assert res_unsup == {"status": "error", "message": "backend.php.unsupported_linux_distro"}

    with patch('core.utils.system_utils.shutil.which', side_effect=which_dnf.get), \
         patch('core.services.php.subprocess.run', return_value=MagicMock(returncode=1, stderr="dnf failed")):
        res_err = php_mgr._install_php_linux()
    assert res_err["status"] == "error"
    assert res_err["message"] == "backend.php.install_failed"
    assert res_err["args"]["e"] == "dnf failed"


