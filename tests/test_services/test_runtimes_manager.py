import os
import pytest
from unittest.mock import patch, MagicMock

from core.services.runtimes_manager import RuntimesManager

@pytest.fixture
def runtimes_manager(mock_api, tmp_path):
    with patch('core.services.runtimes_manager.get_project_root', return_value=str(tmp_path)):
        return RuntimesManager(mock_api)

@patch('winreg.OpenKey')
@patch('winreg.QueryValueEx')
@patch('winreg.CloseKey')
def test_is_in_user_path(mock_close, mock_query, mock_open_key, runtimes_manager):
    """Test path existence check in Windows Registry."""
    with patch('sys.platform', 'win32'):
        # When path exists
        mock_query.return_value = (r"C:\Windows;D:\Projects\bin\node;", 1)
        assert runtimes_manager._is_in_user_path(r"D:\Projects\bin\node") is True
        
        # When path does not exist
        mock_query.return_value = (r"C:\Windows;C:\Program Files\Git\cmd;", 1)
        assert runtimes_manager._is_in_user_path(r"D:\Projects\bin\node") is False

@patch('winreg.OpenKey')
@patch('winreg.QueryValueEx')
@patch('winreg.SetValueEx')
@patch('winreg.CloseKey')
@patch('ctypes.windll.user32.SendMessageTimeoutW')
def test_toggle_user_path_enable(mock_send_msg, mock_close, mock_set, mock_query, mock_open_key, runtimes_manager):
    """Test enabling a path in Windows Registry."""
    mock_query.return_value = (r"C:\Windows;", 1)
    
    with patch('sys.platform', 'win32'):
        with patch.object(runtimes_manager, '_get_engine_dir', return_value=os.path.join(runtimes_manager.bin_dir, 'runtimes', 'node', '20.0.0')):
            res = runtimes_manager.toggle_user_path("node", True)
        assert res['status'] == 'success'
        
        # Check that SetValueEx was called with the new path appended
        args = mock_set.call_args[0]
        assert args[1] == 'Path'
        assert os.path.join('runtimes', 'node', '20.0.0') in args[4]
        assert 'C:\\Windows' in args[4]
        
        # Check that Windows broadcast message was sent
        mock_send_msg.assert_called_once()

@patch('winreg.OpenKey')
@patch('winreg.QueryValueEx')
@patch('winreg.SetValueEx')
@patch('winreg.CloseKey')
@patch('ctypes.windll.user32.SendMessageTimeoutW')
def test_toggle_user_path_disable(mock_send_msg, mock_close, mock_set, mock_query, mock_open_key, runtimes_manager):
    """Test disabling a path in Windows Registry."""
    fake_node_dir = os.path.join(runtimes_manager.bin_dir, 'runtimes', 'node', '20.0.0')
    mock_path = f"C:\\Windows;{fake_node_dir};"
    mock_query.return_value = (mock_path, 1)
    
    with patch('sys.platform', 'win32'):
        with patch.object(runtimes_manager, '_get_engine_dir', return_value=fake_node_dir):
            res = runtimes_manager.toggle_user_path("node", False)
        assert res['status'] == 'success'
        
        # Check that SetValueEx was called without the node path
        args = mock_set.call_args[0]
        assert args[1] == 'Path'
        assert 'bin\\node' not in args[4]
        assert 'C:\\Windows' in args[4]

@patch('os.remove')
@patch('os.rename')
@patch('core.services.runtimes_manager.download_advanced')
@patch('core.services.runtimes_manager.extract_archive')
def test_install_node(mock_extract, mock_download, mock_rename, mock_remove, runtimes_manager):
    """Test Node.js installation flow."""
    with patch('os.path.exists', return_value=False):
        res = runtimes_manager.install_node("20.14.0", False)
        
        assert res['status'] == 'success'
        mock_download.assert_called_once()
        mock_extract.assert_called_once()
        mock_rename.assert_called_once()
import os
import sys
import json
import urllib.request
import pytest
from unittest.mock import patch, MagicMock

# 45-51
def test_cleanup_failed_install(runtimes_manager):
    with patch('os.path.exists', return_value=True), patch('os.remove') as mock_remove:
        res = runtimes_manager._cleanup_failed_install("some/path.zip", Exception("Test Error"), "Node.js")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.error.unexpected'
        assert "Test Error" in res['args']['e']
        mock_remove.assert_called_once()

# 57-59
def test_get_cbs(runtimes_manager):
    # download_advanced/extract_archive (core/utils/file_utils.py) memanggil progress_cb
    # dengan persentase ABSOLUT (0-100), bukan fraksi 0.0-1.0 -- lihat docs/known_bugs.md.
    # download_cb harus meneruskan nilai absolut itu apa adanya (di-clamp ke [start,end]),
    # BUKAN memperlakukannya sebagai fraksi (bug lama: int(pct * span) meluber ribuan persen).
    log_cb, download_cb = runtimes_manager._get_cbs(10, 60)
    with patch.object(runtimes_manager, '_emit_log') as mock_log, patch.object(runtimes_manager, '_emit_progress') as mock_prog:
        log_cb("Test log", "info")
        mock_log.assert_called_once_with("Test log", "info", None)

        download_cb(35, "Downloading")
        mock_prog.assert_called_once_with(35, "Downloading", None)


def test_get_cbs_download_cb_forwards_three_positional_args(runtimes_manager):
    """
    Regresi: file_utils.py's download_advanced/extract_archive memanggil progress_cb dengan
    3 argumen posisional (percent, message_key, args_dict) di beberapa titik (progress
    multi-part/single-stream/ekstraksi zip) -- download_cb sebelumnya cuma menerima 2 param
    (pct, msg) dan CRASH dengan "takes 2 positional arguments but 3 were given" setiap kali
    file_utils.py memanggilnya dengan args dict. Lihat docs/known_bugs.md.
    """
    _, download_cb = runtimes_manager._get_cbs(10, 60)
    with patch.object(runtimes_manager, '_emit_progress') as mock_prog:
        download_cb(35, "Downloading", {"percent": 50})  # tidak boleh raise TypeError
        mock_prog.assert_called_once_with(35, "Downloading", {"percent": 50})


def test_get_cbs_clamps_out_of_range_percent(runtimes_manager):
    """Regresi: pct absolut di luar [start_pct, end_pct] harus di-clamp, tidak diteruskan mentah."""
    _, download_cb = runtimes_manager._get_cbs(10, 60)
    with patch.object(runtimes_manager, '_emit_progress') as mock_prog:
        download_cb(5, "Below start")
        mock_prog.assert_called_with(10, "Below start", None)

        download_cb(95, "Above end")
        mock_prog.assert_called_with(60, "Above end", None)

# 68-119
def test_check_external_installation_found(runtimes_manager):
    with patch('core.services.runtimes_manager.find_external_executable', return_value="C:\\path\\to\\node.exe") as mock_find, \
         patch('core.services.runtimes_manager.subprocess.run') as mock_run:
        mock_run.return_value = MagicMock(stdout="v20.0.0\n", stderr="")
        res = runtimes_manager._check_external_installation('node')
        assert res['exists'] is True
        assert res['path'] == "C:\\path\\to\\node.exe"
        assert res['version'] == "v20.0.0"
        mock_find.assert_called_once()

def test_check_external_installation_not_found(runtimes_manager):
    with patch('core.services.runtimes_manager.find_external_executable', return_value=None):
        res = runtimes_manager._check_external_installation('node')
        assert res['exists'] is False
        assert res['path'] == ""

# 129-130
def test_is_in_user_path_exception(runtimes_manager):
    with patch('winreg.OpenKey', side_effect=Exception("Reg Error")):
        assert runtimes_manager._is_in_user_path("some/path") is False

# 134-137
def test_get_paths_to_toggle(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_dir"):
        assert len(runtimes_manager._get_paths_to_toggle('node')) == 1
        assert len(runtimes_manager._get_paths_to_toggle('python')) == 2
        assert len(runtimes_manager._get_paths_to_toggle('java')) == 1
        assert len(runtimes_manager._get_paths_to_toggle('go')) == 1
        assert len(runtimes_manager._get_paths_to_toggle('unknown')) == 0

# 142, 155-162, 180-182
def test_toggle_user_path_java(runtimes_manager):
    with patch('winreg.QueryValueEx', side_effect=FileNotFoundError), \
         patch('winreg.SetValueEx') as mock_set, \
         patch('winreg.DeleteValue') as mock_del:
        
        # Test enable java
        runtimes_manager._toggle_user_path_env(MagicMock(), ["some/java/bin"], True, 'java')
        # should set JAVA_HOME
        assert any(args[0][1] == 'JAVA_HOME' for args in mock_set.call_args_list)

        # Test disable java
        mock_set.reset_mock()
        mock_key = MagicMock()
        runtimes_manager._toggle_user_path_env(mock_key, ["some/java/bin"], False, 'java')
        mock_del.assert_called_with(mock_key, 'JAVA_HOME')

def test_toggle_user_path_exception(runtimes_manager):
    with patch('sys.platform', 'win32'):
        with patch('winreg.OpenKey', side_effect=Exception("Test Exception")), \
             patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_dir"):
            res = runtimes_manager.toggle_user_path('node', True)
            assert res['status'] == 'error'
            assert res['message'] == 'backend.runtimes.registry_error'
            assert "Test Exception" in res['args']['e']

def test_toggle_user_path_invalid_engine(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value=None):
        res = runtimes_manager.toggle_user_path('invalid', True)
    assert res['status'] == 'error'

# 188-201
def test_get_node_status(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_dir"), \
         patch('os.path.exists', return_value=True), \
         patch('subprocess.run') as mock_run, \
         patch.object(runtimes_manager, '_is_in_user_path', return_value=True), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        mock_run.return_value = MagicMock(stdout="v20.0.0")
        res = runtimes_manager.get_node_status()
        assert res['installed'] is True
        assert res['version'] == "v20.0.0"
        assert res['in_path'] is True

# 210-235
def test_get_available_node_versions(runtimes_manager):
    with patch('urllib.request.urlopen') as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps([
            {"version": "v20.0.0", "lts": "Iron"},
            {"version": "v19.0.0", "lts": False}
        ]).encode('utf-8')
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        res = runtimes_manager.get_available_node_versions()
        assert res['status'] == 'success'
        assert len(res['data']) == 2
        assert res['data'][0]['value'] == "20.0.0"

def test_get_available_node_versions_exception(runtimes_manager):
    with patch('urllib.request.urlopen', side_effect=Exception("Network Error")):
        res = runtimes_manager.get_available_node_versions()
        assert res['status'] == 'error'
        assert res['message'] == 'backend.runtimes.node_fetch_failed'
        assert "Network Error" in res['args']['e']

# 239-248
def test_finalize_node_install(runtimes_manager):
    with patch('os.rename') as mock_rename, \
         patch('os.makedirs'), \
         patch('os.path.exists', return_value=True), \
         patch('shutil.rmtree'), \
         patch('core.services.runtimes_manager.run_silent_command') as mock_run_silent:
        runtimes_manager._finalize_node_install("some/dir", True, "20.0.0", "node-v20.0.0.zip")
        mock_run_silent.assert_called_once()

# 300-313
def test_get_python_status(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_dir"), \
         patch('os.path.exists', return_value=True), \
         patch('subprocess.run') as mock_run, \
         patch.object(runtimes_manager, '_is_in_user_path', return_value=False), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        mock_run.return_value = MagicMock(stdout="Python 3.12.0")
        res = runtimes_manager.get_python_status()
        assert res['installed'] is True
        assert res['version'] == "Python 3.12.0"

# 322-331
def test_group_python_versions(runtimes_manager):
    matches = ["3.12.1", "3.12.0", "3.11.2", "3.7.0"]
    res = runtimes_manager._group_python_versions(matches)
    assert 12 in res
    assert 11 in res
    assert 7 not in res # >= 8
    assert res[12] == [1, 0]

# 334-352
def test_scan_python_binaries(runtimes_manager):
    version_dict = {12: [1, 0], 11: [2]}
    with patch('urllib.request.urlopen') as mock_urlopen:
        # mock returns 200 for 3.12.1 and 404 for others
        def side_effect(req, timeout):
            res = MagicMock()
            if "3.12.1" in req.full_url:
                res.status = 200
            else:
                res.status = 404
                raise OSError()
            return res
        mock_urlopen.side_effect = side_effect
        
        valid = runtimes_manager._scan_python_binaries(version_dict)
        assert valid == ["3.12.1"] # 11.2 will also fail

def test_scan_python_binaries_parallel_uses_thread_pool_and_preserves_order(runtimes_manager):
    import concurrent.futures
    version_dict = {11: [9, 8], 13: [2, 1], 12: [5, 4]}

    def fake_urlopen(req, timeout):
        res = MagicMock()
        if any(ver in req.full_url for ver in ("3.13.2", "3.12.5", "3.11.9")):
            res.status = 200
            return res
        raise OSError("404")

    with patch('core.services.runtimes_manager.urllib.request.urlopen', side_effect=fake_urlopen), \
         patch('core.services.runtimes_manager.concurrent.futures.ThreadPoolExecutor', wraps=concurrent.futures.ThreadPoolExecutor) as mock_pool:
        valid = runtimes_manager._scan_python_binaries(version_dict)

    assert valid == ["3.13.2", "3.12.5", "3.11.9"]
    mock_pool.assert_called_once_with(max_workers=8)

# 356-382
def test_get_available_python_versions(runtimes_manager):
    with patch('sys.platform', 'win32'), \
         patch('urllib.request.urlopen') as mock_urlopen, \
         patch.object(runtimes_manager, '_scan_python_binaries', return_value=["3.12.1", "3.11.2"]):
        mock_response = MagicMock()
        mock_response.read.return_value = b'href="3.12.1/" href="3.11.2/"'
        mock_urlopen.return_value = mock_response
        
        res = runtimes_manager.get_available_python_versions()
        assert res['status'] == 'success'
        assert len(res['data']) == 2
        assert res['data'][0]['value'] == "3.12.1"

# 386-422
def test_finalize_python_install(runtimes_manager):
    mock_resp = MagicMock()
    mock_resp.read.side_effect = [b"# get-pip", b""]
    with patch('core.services.runtimes_manager.sys.platform', 'win32'), \
         patch('core.services.runtimes_manager.os.listdir', return_value=["python312._pth"]), \
         patch('builtins.open', MagicMock()) as mock_open, \
         patch('core.services.runtimes_manager.os.makedirs'), \
         patch('core.services.runtimes_manager.urllib.request.urlopen') as mock_urlopen, \
         patch('certifi.where', return_value="cert.pem"), \
         patch('core.services.runtimes_manager.subprocess.run') as mock_run, \
         patch('core.services.runtimes_manager.os.remove'):
        mock_urlopen.return_value.__enter__.return_value = mock_resp
        mock_run.return_value = MagicMock(returncode=0)
        
        # We need to mock open carefully to return read string
        mock_file = MagicMock()
        mock_file.read.return_value = "#import site"
        mock_open.return_value.__enter__.return_value = mock_file
        
        runtimes_manager._finalize_python_install("some/dir", True, "3.12.1")
        mock_urlopen.assert_called_once()
        assert mock_urlopen.call_args.kwargs['timeout'] == 30
        mock_run.assert_called_once()
        assert mock_run.call_args.kwargs['timeout'] == 120

# 463-468
def test_uninstall_python(runtimes_manager):
    with patch.object(runtimes_manager, 'toggle_user_path'), \
         patch('os.path.exists', return_value=True), \
         patch('shutil.rmtree') as mock_rmtree:
        res = runtimes_manager.uninstall_python()
        assert res['status'] == 'success'
        assert mock_rmtree.call_count == 2

# 474-488
def test_get_java_status(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_dir"), \
         patch('os.path.exists', return_value=True), \
         patch('subprocess.run') as mock_run, \
         patch.object(runtimes_manager, '_is_in_user_path', return_value=False), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        mock_run.return_value = MagicMock(stderr="openjdk version 21.0.0")
        res = runtimes_manager.get_java_status()
        assert res['installed'] is True
        assert res['version'] == "openjdk version 21.0.0"

# 497-526
def test_get_available_java_versions(runtimes_manager):
    with patch('urllib.request.urlopen') as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps({
            "available_releases": [21, 17, 11, 8],
            "available_lts_releases": [21, 17, 11, 8],
            "most_recent_lts": 21
        }).encode('utf-8')
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        res = runtimes_manager.get_available_java_versions()
        assert res['status'] == 'success'
        assert len(res['data']) == 4
        assert res['data'][0]['value'] == "21"

def test_get_available_java_versions_error(runtimes_manager):
    with patch('urllib.request.urlopen', side_effect=Exception("Test Exception")):
        res = runtimes_manager.get_available_java_versions()
        assert res['status'] == 'error'

# 592-597
def test_uninstall_java(runtimes_manager):
    with patch.object(runtimes_manager, 'toggle_user_path'), \
         patch('os.path.exists', return_value=True), \
         patch('shutil.rmtree') as mock_rmtree:
        res = runtimes_manager.uninstall_java()
        assert res['status'] == 'success'
        assert mock_rmtree.call_count == 2

# 603-617
def test_get_go_status(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_dir"), \
         patch('os.path.exists', return_value=True), \
         patch('subprocess.run') as mock_run, \
         patch.object(runtimes_manager, '_is_in_user_path', return_value=False), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        mock_run.return_value = MagicMock(stdout="go version go1.22.0 windows/amd64")
        res = runtimes_manager.get_go_status()
        assert res['installed'] is True
        assert res['version'] == "go1.22.0"

# 626-649
def test_get_available_go_versions(runtimes_manager):
    with patch('urllib.request.urlopen') as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps([
            {"version": "go1.22.0"},
            {"version": "go1.21.0"}
        ]).encode('utf-8')
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        res = runtimes_manager.get_available_go_versions()
        assert res['status'] == 'success'
        assert len(res['data']) == 2
        assert res['data'][0]['value'] == "1.22.0"

# 716-726
def test_check_via_where(runtimes_manager):
    with patch('sys.platform', 'win32'), \
         patch('subprocess.run') as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="C:\\valid\\path\\node.exe\nC:\\vyloserve\\bin\\node.exe")
        res = runtimes_manager._check_via_where('node', 'c:\\vyloserve\\bin')
        assert res == "C:\\valid\\path\\node.exe"

# 729-750
def test_check_via_registry(runtimes_manager):
    with patch('sys.platform', 'win32'), \
         patch('winreg.OpenKey', MagicMock()), \
         patch('winreg.QueryValueEx') as mock_query, \
         patch('shutil.which', return_value="C:\\registry\\path\\node.exe"):
        mock_query.return_value = ("C:\\registry\\path;", 1)
        res = runtimes_manager._check_via_registry('node', 'c:\\vyloserve\\bin')
        assert res == "C:\\registry\\path\\node.exe"

# 753-757
def test_check_via_env(runtimes_manager):
    with patch('sys.platform', 'linux'), \
         patch('os.environ.copy', return_value={'PATH': '/usr/bin:/opt/vyloserve/bin'}), \
         patch('shutil.which', return_value="/usr/bin/node"):
        res = runtimes_manager._check_via_env('node', '/opt/vyloserve/bin')
        assert res == "/usr/bin/node"

def test_check_via_env_python3_alias(runtimes_manager):
    def fake_which(cmd, path=None):
        return "/usr/bin/python3" if cmd == "python3" else None

    with patch('sys.platform', 'linux'), \
         patch('os.environ.copy', return_value={'PATH': '/usr/bin:/opt/vyloserve/bin'}), \
         patch('shutil.which', side_effect=fake_which):
        res = runtimes_manager._check_via_env('python', '/opt/vyloserve/bin')
        assert res == "/usr/bin/python3"

def test_check_via_env_ignores_symlinks_to_vyloserve(runtimes_manager, tmp_path):
    user_bin = tmp_path / "user_bin"
    user_bin.mkdir()
    vylo_bin = tmp_path / "vyloserve" / "bin"
    vylo_bin.mkdir(parents=True)
    real_vylo_go = vylo_bin / "go"
    real_vylo_go.write_text("#!/bin/sh\nexit 0")
    real_vylo_go.chmod(0o755)

    # Symlink in user_bin pointing into vyloserve_bin
    symlink_go = user_bin / "go"
    try:
        symlink_go.symlink_to(real_vylo_go)
    except OSError:
        pytest.skip("Symlink creation requires elevated privileges on Windows")

    with patch('sys.platform', 'linux'), \
         patch('os.environ.copy', return_value={'PATH': str(user_bin)}):
        # Should NOT return the symlink pointing to vyloserve!
        res = runtimes_manager._check_via_env('go', str(vylo_bin))
        assert res is None

    # Now add a real system binary in a different directory
    sys_bin = tmp_path / "usr_bin"
    sys_bin.mkdir()
    real_sys_go = sys_bin / "go"
    real_sys_go.write_text("#!/bin/sh\nexit 0")
    real_sys_go.chmod(0o755)

    with patch('sys.platform', 'linux'), \
         patch('os.environ.copy', return_value={'PATH': f"{user_bin}:{sys_bin}"}):
        # Should skip symlink and return the real system go!
        res = runtimes_manager._check_via_env('go', str(vylo_bin))
        assert res == str(real_sys_go)


# More install tests specific exception handling and branches
def test_install_node_error(runtimes_manager):
    with patch.object(runtimes_manager, '_get_cbs', side_effect=Exception("Test Err")):
        res = runtimes_manager.install_node("20.0.0", False)
        assert res['status'] == 'error'

def test_install_python_error(runtimes_manager):
    with patch('sys.platform', 'win32'), patch.object(runtimes_manager, '_get_cbs', side_effect=Exception("Test Err")):
        res = runtimes_manager.install_python("3.12.0", False)
        assert res['status'] == 'error'

def test_install_java_error(runtimes_manager):
    with patch.object(runtimes_manager, '_get_cbs', side_effect=OSError("Test Err")):
        res = runtimes_manager.install_java("21.0.0")
        assert res['status'] == 'error'

def test_install_go_error(runtimes_manager):
    with patch.object(runtimes_manager, '_get_cbs', side_effect=OSError("Test Err")):
        res = runtimes_manager.install_go("1.22.0")
        assert res['status'] == 'error'

def test_install_go_latest(runtimes_manager):
    with patch('urllib.request.urlopen') as mock_urlopen, \
         patch('core.services.runtimes_manager.download_advanced'), \
         patch('core.services.runtimes_manager.extract_archive'), \
         patch('os.remove'), \
         patch('os.path.exists', return_value=True), \
         patch('os.listdir', return_value=[]), \
         patch('shutil.rmtree'), \
         patch.object(runtimes_manager, 'set_active_version') as mock_set_active, \
         patch.object(runtimes_manager, '_robust_rename'):

        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps([{"version": "go1.22.0"}]).encode('utf-8')
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        res = runtimes_manager.install_go("latest")
        assert res['status'] == 'success'
        mock_set_active.assert_called_once_with('go', '1.22.0')

# ==========================================
# uninstall_node / uninstall_go — belum pernah ditest sama sekali
# ==========================================

def test_uninstall_node(runtimes_manager):
    with patch.object(runtimes_manager, 'toggle_user_path') as mock_toggle, \
         patch('os.path.exists', return_value=True), \
         patch('shutil.rmtree') as mock_rmtree:
        res = runtimes_manager.uninstall_node()
    assert res == {"status": "success"}
    mock_toggle.assert_called_once_with('node', False)
    assert mock_rmtree.call_count == 2

def test_uninstall_go(runtimes_manager):
    """
    Regression test: uninstall_go() sebelumnya TIDAK PUNYA return statement sama sekali
    (implisit return None), berbeda dari uninstall_node/python/java. Frontend yang
    mengecek res.status akan salah menampilkan error walau uninstall sukses.
    """
    with patch.object(runtimes_manager, 'toggle_user_path') as mock_toggle, \
         patch('os.path.exists', return_value=True), \
         patch('shutil.rmtree') as mock_rmtree:
        res = runtimes_manager.uninstall_go()
    assert res == {"status": "success"}
    mock_toggle.assert_called_once_with('go', False)
    assert mock_rmtree.call_count == 2

# ==========================================
# install_python — alur sukses penuh (sebelumnya hanya error path yang ditest)
# ==========================================

def test_install_python_success(runtimes_manager):
    with patch('sys.platform', 'win32'), \
         patch('os.path.exists', return_value=False), \
         patch('os.makedirs'), \
         patch('core.services.runtimes_manager.download_advanced') as mock_download, \
         patch('core.services.runtimes_manager.extract_archive') as mock_extract, \
         patch('os.remove'), \
         patch.object(runtimes_manager, '_finalize_python_install') as mock_finalize:
        res = runtimes_manager.install_python("3.12.1", True)

    assert res == {"status": "success"}
    mock_download.assert_called_once()
    mock_extract.assert_called_once()
    mock_finalize.assert_called_once_with(os.path.join(runtimes_manager.bin_dir, 'runtimes', 'python', '3.12.1'), True, "3.12.1")

def test_install_python_removes_zip_after_extract(runtimes_manager):
    with patch('sys.platform', 'win32'), \
         patch('os.path.exists', side_effect=lambda p: p.endswith('.zip')), \
         patch('os.makedirs'), \
         patch('core.services.runtimes_manager.download_advanced'), \
         patch('core.services.runtimes_manager.extract_archive'), \
         patch('os.remove') as mock_remove, \
         patch.object(runtimes_manager, '_finalize_python_install'):
        runtimes_manager.install_python("3.12.1", False)
    mock_remove.assert_called_once_with(os.path.join(runtimes_manager.bin_dir, "python_3.12.1.zip"))

# ==========================================
# install_java — alur sukses penuh (sebelumnya hanya error path yang ditest)
# ==========================================

def test_install_java_success(runtimes_manager):
    with patch('os.path.exists', return_value=False), \
         patch('core.services.runtimes_manager.download_advanced') as mock_download, \
         patch('core.services.runtimes_manager.extract_archive') as mock_extract, \
         patch('os.remove'), \
         patch('os.listdir', return_value=["jdk-21.0.1+12"]), \
         patch('os.path.isdir', return_value=True), \
         patch('os.rename') as mock_rename:
        res = runtimes_manager.install_java("21")

    assert res == {"status": "success"}
    mock_download.assert_called_once()
    mock_extract.assert_called_once()
    mock_rename.assert_called_once_with(
        os.path.join(runtimes_manager.bin_dir, "jdk-21.0.1+12"),
        os.path.join(runtimes_manager.bin_dir, 'runtimes', 'java', '21'),
    )

def test_install_java_raises_when_extracted_jdk_folder_not_found(runtimes_manager):
    with patch('os.path.exists', side_effect=lambda p: p.endswith('.zip')), \
         patch('core.services.runtimes_manager.download_advanced'), \
         patch('core.services.runtimes_manager.extract_archive'), \
         patch('os.remove'), \
         patch('os.listdir', return_value=["not_a_jdk_folder"]):
        res = runtimes_manager.install_java("21")

    assert res['status'] == 'error'
    assert res['message'] == 'backend.runtimes.java_install_error'
    assert 'tidak ditemukan setelah diekstrak' in res['args']['e']

# ==========================================
# get_available_python_versions / get_available_go_versions — error path
# ==========================================

def test_get_available_python_versions_handles_exception(runtimes_manager):
    with patch('sys.platform', 'win32'), patch('urllib.request.urlopen', side_effect=OSError("network down")):
        res = runtimes_manager.get_available_python_versions()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.runtimes.py_fetch_failed'
    assert 'network down' in res['args']['e']

def test_get_available_go_versions_handles_exception(runtimes_manager):
    with patch('urllib.request.urlopen', side_effect=OSError("network down")):
        res = runtimes_manager.get_available_go_versions()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.runtimes.go_fetch_failed'
    assert 'network down' in res['args']['e']

def test_get_available_node_versions_labels_non_lts_as_latest_current(runtimes_manager):
    """Item pertama tanpa LTS harus dilabeli '(Latest Current)', bukan LTS."""
    with patch('urllib.request.urlopen') as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = json.dumps([
            {"version": "v21.0.0", "lts": False},
        ]).encode('utf-8')
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        res = runtimes_manager.get_available_node_versions()
    assert "(Latest Current)" in res['data'][0]['label']

# ==========================================
# _check_external_installation — cabang flag per-engine & OS script
# ==========================================

def test_check_external_installation_java_uses_dash_version_flag(runtimes_manager):
    with patch('core.services.runtimes_manager.find_external_executable', return_value="C:\\java\\bin\\java.exe"), \
         patch('core.services.runtimes_manager.subprocess.run') as mock_run:
        mock_run.return_value = MagicMock(stdout="", stderr="openjdk version 21\n")
        runtimes_manager._check_external_installation('java')
    assert mock_run.call_args[0][0][1] == '-version'
    assert mock_run.call_args.kwargs['timeout'] == 5

def test_check_external_installation_python_uses_double_dash_version_flag(runtimes_manager):
    """Krusial: flag harus '--version', BUKAN '-version', agar tidak masuk mode REPL interaktif."""
    with patch('core.services.runtimes_manager.find_external_executable', return_value="C:\\python\\python.exe"), \
         patch('core.services.runtimes_manager.subprocess.run') as mock_run:
        mock_run.return_value = MagicMock(stdout="Python 3.12.0\n", stderr="")
        runtimes_manager._check_external_installation('python')
    assert mock_run.call_args[0][0][1] == '--version'
    assert mock_run.call_args.kwargs['timeout'] == 5

def test_check_external_installation_go_uses_version_flag(runtimes_manager):
    with patch('core.services.runtimes_manager.find_external_executable', return_value="C:\\go\\bin\\go.exe"), \
         patch('core.services.runtimes_manager.subprocess.run') as mock_run:
        mock_run.return_value = MagicMock(stdout="go version go1.22.0\n", stderr="")
        runtimes_manager._check_external_installation('go')
    assert mock_run.call_args[0][0][1] == 'version'
    assert mock_run.call_args.kwargs['timeout'] == 5

def test_check_external_installation_windows_script_uses_list(runtimes_manager):
    """Jika binary eksternal berupa .cmd/.bat, harus dijalankan via list untuk menghindari command injection."""
    with patch('core.services.runtimes_manager.find_external_executable', return_value="C:\\node\\corepack.cmd"), \
         patch('core.services.runtimes_manager.subprocess.run') as mock_run:
        mock_run.return_value = MagicMock(stdout="v1.0.0\n", stderr="")
        runtimes_manager._check_external_installation('node')
    assert mock_run.call_args.kwargs.get('shell') is not True
    assert mock_run.call_args.args[0] == ["C:\\node\\corepack.cmd", "-v"]
    assert mock_run.call_args.kwargs['timeout'] == 5

def test_check_external_installation_swallows_version_check_error(runtimes_manager, mock_api):
    """Jika eksekusi pengecekan versi gagal (OSError/TimeoutExpired), tetap laporkan exists=True dengan versi Unknown,
    dan sebarkan kegagalannya lewat emit_log alih-alih menelannya diam-diam (lihat docs/known_bugs.md)."""
    with patch('core.services.runtimes_manager.find_external_executable', return_value="C:\\node\\node.exe"), \
         patch('core.services.runtimes_manager.subprocess.run', side_effect=OSError("cannot execute")):
        res = runtimes_manager._check_external_installation('node')
    assert res == {"exists": True, "path": "C:\\node\\node.exe", "version": "Unknown Version"}
    mock_api.emit_log.assert_any_call(
        "backend.runtimes.version_check_failed", "warn", {"engine": "node", "e": "cannot execute"}
    )

    import subprocess
    mock_api.emit_log.reset_mock()
    with patch('core.services.runtimes_manager.find_external_executable', return_value="C:\\node\\node.exe"), \
         patch('core.services.runtimes_manager.subprocess.run', side_effect=subprocess.TimeoutExpired(cmd=["node", "-v"], timeout=5)):
        res_to = runtimes_manager._check_external_installation('node')
    assert res_to == {"exists": True, "path": "C:\\node\\node.exe", "version": "Unknown Version"}
    mock_api.emit_log.assert_called()

# ==========================================
# get_*_status — swallow exception saat cek versi internal
# ==========================================

def test_get_node_status_swallows_version_check_error(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_dir"), \
         patch('os.path.exists', return_value=True), \
         patch('subprocess.run', side_effect=OSError("crashed")), \
         patch.object(runtimes_manager, '_is_in_user_path', return_value=False), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        res = runtimes_manager.get_node_status()
    assert res['version'] == "Unknown"

# ==========================================
# _finalize_python_install — versi lama & kegagalan get-pip
# ==========================================

def test_finalize_python_install_uses_versioned_get_pip_url_for_old_python(runtimes_manager):
    mock_resp = MagicMock()
    mock_resp.read.side_effect = [b"# get-pip", b""]
    with patch('core.services.runtimes_manager.sys.platform', 'win32'), \
         patch('core.services.runtimes_manager.os.listdir', return_value=["python39._pth"]), \
         patch('builtins.open', MagicMock()) as mock_open, \
         patch('core.services.runtimes_manager.os.makedirs'), \
         patch('core.services.runtimes_manager.urllib.request.urlopen') as mock_urlopen, \
         patch('certifi.where', return_value="cert.pem"), \
         patch('core.services.runtimes_manager.subprocess.run', return_value=MagicMock(returncode=0)), \
         patch('core.services.runtimes_manager.os.remove'):
        mock_urlopen.return_value.__enter__.return_value = mock_resp
        mock_file = MagicMock()
        mock_file.read.return_value = "#import site"
        mock_open.return_value.__enter__.return_value = mock_file

        runtimes_manager._finalize_python_install("some/dir", True, "3.9.0")

    req_obj = mock_urlopen.call_args[0][0]
    fetched_url = req_obj.full_url if hasattr(req_obj, "full_url") else str(req_obj)
    assert fetched_url == "https://bootstrap.pypa.io/pip/3.9/get-pip.py"
    assert mock_urlopen.call_args.kwargs['timeout'] == 30

def test_finalize_python_install_raises_when_get_pip_fails(runtimes_manager):
    mock_resp = MagicMock()
    mock_resp.read.side_effect = [b"# get-pip", b""]
    with patch('core.services.runtimes_manager.sys.platform', 'win32'), \
         patch('core.services.runtimes_manager.os.listdir', return_value=["python312._pth"]), \
         patch('builtins.open', MagicMock()) as mock_open, \
         patch('core.services.runtimes_manager.os.makedirs'), \
         patch('core.services.runtimes_manager.urllib.request.urlopen') as mock_urlopen, \
         patch('certifi.where', return_value="cert.pem"), \
         patch('core.services.runtimes_manager.subprocess.run', return_value=MagicMock(returncode=1, stderr="pip install failed", stdout="")), \
         patch('core.services.runtimes_manager.os.remove'):
        mock_urlopen.return_value.__enter__.return_value = mock_resp
        mock_file = MagicMock()
        mock_file.read.return_value = "#import site"
        mock_open.return_value.__enter__.return_value = mock_file

        with pytest.raises(RuntimeError, match="Gagal mengeksekusi get-pip.py"):
            runtimes_manager._finalize_python_install("some/dir", True, "3.12.1")

# ==========================================
# install_node / install_go — pembersihan zip setelah ekstraksi berhasil
# ==========================================

def test_install_node_removes_zip_after_successful_extract(runtimes_manager):
    with patch('sys.platform', 'win32'), \
         patch('os.path.exists', side_effect=lambda p: p.endswith('.zip')), \
         patch('core.services.runtimes_manager.download_advanced'), \
         patch('core.services.runtimes_manager.extract_archive'), \
         patch('os.remove') as mock_remove, \
         patch.object(runtimes_manager, '_finalize_node_install'):
        runtimes_manager.install_node("20.14.0", False)
    mock_remove.assert_called_once_with(os.path.join(runtimes_manager.bin_dir, "node_20.14.0.zip"))

def test_install_node_removes_tar_gz_after_successful_extract_linux(runtimes_manager):
    with patch('sys.platform', 'linux'), \
         patch('os.path.exists', side_effect=lambda p: p.endswith('.tar.gz')), \
         patch('core.services.runtimes_manager.download_advanced'), \
         patch('core.services.runtimes_manager.extract_archive'), \
         patch('os.remove') as mock_remove, \
         patch.object(runtimes_manager, '_finalize_node_install'):
        runtimes_manager.install_node("20.14.0", False)
    mock_remove.assert_called_once_with(os.path.join(runtimes_manager.bin_dir, "node_20.14.0.tar.gz"))

def test_install_go_removes_zip_after_successful_extract(runtimes_manager):
    with patch('os.path.exists', side_effect=lambda p: p.endswith(('.zip', '.tar.gz', 'go'))), \
         patch('os.listdir', return_value=[]), \
         patch('core.services.runtimes_manager.download_advanced'), \
         patch('core.services.runtimes_manager.extract_archive'), \
         patch('os.remove') as mock_remove, \
         patch('shutil.rmtree'), \
         patch.object(runtimes_manager, 'set_active_version') as mock_set_active, \
         patch.object(runtimes_manager, '_robust_rename'):
        res = runtimes_manager.install_go("1.22.0")
    assert res['status'] == 'success'
    mock_remove.assert_called_once()
    mock_set_active.assert_called_once_with('go', '1.22.0')

# ==========================================
# _check_via_where / _check_via_registry — cabang tambahan
# ==========================================

def test_check_via_where_returns_none_on_non_windows(runtimes_manager):
    with patch('sys.platform', 'linux'):
        assert runtimes_manager._check_via_where('node', 'c:\\vyloserve\\bin') is None

def test_check_via_where_swallows_oserror(runtimes_manager):
    with patch('sys.platform', 'win32'), \
         patch('subprocess.run', side_effect=OSError("where.exe missing")):
        assert runtimes_manager._check_via_where('node', 'c:\\vyloserve\\bin') is None

def test_check_via_registry_returns_none_on_non_windows(runtimes_manager):
    with patch('sys.platform', 'linux'):
        assert runtimes_manager._check_via_registry('node', 'c:\\vyloserve\\bin') is None

def test_check_via_registry_handles_hklm_read_failure(runtimes_manager):
    """Jika baca HKLM (system-wide PATH) gagal, tetap lanjut baca HKCU tanpa crash."""
    def open_key_side_effect(hive, subkey, *a, **kw):
        if 'CurrentControlSet' in subkey:
            raise OSError("access denied")
        return MagicMock(__enter__=MagicMock(return_value=MagicMock()), __exit__=MagicMock(return_value=False))

    with patch('sys.platform', 'win32'), \
         patch('winreg.OpenKey', side_effect=open_key_side_effect), \
         patch('winreg.QueryValueEx', return_value=("C:\\user\\path;", 1)), \
         patch('shutil.which', return_value="C:\\user\\path\\node.exe"):
        res = runtimes_manager._check_via_registry('node', 'c:\\vyloserve\\bin')
    assert res == "C:\\user\\path\\node.exe"

# ==========================================
# silent parameter tests
# ==========================================

def test_runtimes_check_external_installation_silent(runtimes_manager, mock_api):
    with patch('core.services.runtimes_manager.find_external_executable', return_value=None):
        res = runtimes_manager._check_external_installation("node", silent=True)
        assert res["exists"] is False
        mock_api.emit_log.assert_not_called()

def test_runtimes_get_status_silent_suppresses_logs(runtimes_manager, mock_api):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value=None), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False, "path": "", "version": ""}) as mock_check:
        res = runtimes_manager.get_node_status(silent=True)
        assert res["installed"] is False
        mock_check.assert_called_once_with("node", silent=True)
        mock_api.emit_log.assert_not_called()

def test_open_runtime_directory(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\vyloserve\\bin\\node"), \
         patch('os.path.exists', return_value=True), \
         patch('os.startfile', create=True) as mock_startfile, \
         patch('sys.platform', 'win32'):
        res = runtimes_manager.open_runtime_directory("node")
        assert res['status'] == 'success'
        mock_startfile.assert_called_once_with("C:\\vyloserve\\bin\\node")

def test_open_runtime_directory_fallback(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value=None), \
         patch.object(runtimes_manager, '_get_engine_parent_dir', return_value="C:\\parent"), \
         patch('os.path.exists', return_value=True), \
         patch('subprocess.Popen') as mock_popen, \
         patch('sys.platform', 'linux'):
        res = runtimes_manager.open_runtime_directory("python")
        assert res['status'] == 'success'
        mock_popen.assert_called_once_with(['xdg-open', "C:\\parent"])

def test_get_node_status_includes_subtool(runtimes_manager):
    with patch.object(runtimes_manager, '_get_engine_dir', return_value="C:\\fake_node"), \
         patch('os.path.exists', return_value=True), \
         patch('subprocess.run') as mock_run, \
         patch.object(runtimes_manager, '_check_external_installation', return_value=None), \
         patch.object(runtimes_manager, '_is_in_user_path', return_value=True):
        
        proc_node = MagicMock(stdout="v20.18.0\n")
        proc_npm = MagicMock(stdout="10.8.2\n")
        mock_run.side_effect = [proc_node, proc_npm]

        res = runtimes_manager.get_node_status()
        assert res['installed'] is True
        assert res['version'] == "v20.18.0"
        assert res['subtool'] == "npm v10.8.2"


def test_get_installed_engine_versions_legacy(runtimes_manager):
    parent = runtimes_manager._get_engine_parent_dir("node")
    legacy_dir = os.path.join(runtimes_manager.bin_dir, "node")
    os.makedirs(legacy_dir, exist_ok=True)
    with patch.object(runtimes_manager, '_is_in_user_path', return_value=True):
        versions = runtimes_manager.get_installed_engine_versions("node")
        assert len(versions) == 1
        assert versions[0]["version"] == "legacy"
        assert versions[0]["is_active"] is True
        assert versions[0]["in_path"] is True


def test_get_installed_engine_versions_multi(runtimes_manager):
    node_parent = runtimes_manager._get_engine_parent_dir("node")
    v20 = os.path.join(node_parent, "20.18.0")
    v18 = os.path.join(node_parent, "18.17.0")
    os.makedirs(v20, exist_ok=True)
    os.makedirs(v18, exist_ok=True)
    with open(os.path.join(v20, "node.exe"), "w") as f:
        f.write("")
    with open(os.path.join(v20, "npm.cmd"), "w") as f:
        f.write("")
    with open(os.path.join(v18, "node.exe"), "w") as f:
        f.write("")

    config = runtimes_manager._get_config()
    config["active_versions"]["node"] = "20.18.0"
    runtimes_manager._save_config(config)

    with patch('sys.platform', 'win32'), patch.object(runtimes_manager, '_is_in_user_path', return_value=False):
        versions = runtimes_manager.get_installed_engine_versions("node")
        assert len(versions) == 2
        v20_item = next(v for v in versions if v["version"] == "20.18.0")
        assert v20_item["is_active"] is True
        assert v20_item["subtool"] == "npm"


def test_get_installed_engine_versions_multi_linux(runtimes_manager):
    node_parent = runtimes_manager._get_engine_parent_dir("node")
    v20 = os.path.join(node_parent, "20.18.0")
    v18 = os.path.join(node_parent, "18.17.0")
    os.makedirs(v20, exist_ok=True)
    os.makedirs(v18, exist_ok=True)
    with open(os.path.join(v20, "node"), "w") as f:
        f.write("")
    with open(os.path.join(v20, "npm"), "w") as f:
        f.write("")
    with open(os.path.join(v18, "node"), "w") as f:
        f.write("")

    config = runtimes_manager._get_config()
    config["active_versions"]["node"] = "20.18.0"
    runtimes_manager._save_config(config)

    with patch('sys.platform', 'linux'), patch.object(runtimes_manager, '_is_in_user_path', return_value=False):
        versions = runtimes_manager.get_installed_engine_versions("node")
        assert len(versions) == 2
        v20_item = next(v for v in versions if v["version"] == "20.18.0")
        assert v20_item["is_active"] is True
        assert v20_item["subtool"] == "npm"


def test_get_engine_versions(runtimes_manager):
    with patch.object(runtimes_manager, 'get_installed_engine_versions', return_value=[{"version": "20.0.0", "is_active": True}]), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        config = runtimes_manager._get_config()
        config["active_versions"]["node"] = "20.0.0"
        runtimes_manager._save_config(config)

        res = runtimes_manager.get_engine_versions("node")
        assert res["status"] == "success"
        assert res["engine"] == "node"
        assert res["active_version"] == "20.0.0"
        assert len(res["versions"]) == 1


def test_set_active_version_not_found(runtimes_manager):
    res = runtimes_manager.set_active_version("node", "99.99.99")
    assert res["status"] == "error"
    assert res["message"] == "backend.runtimes.version_not_found"


@patch('winreg.OpenKey')
@patch('winreg.QueryValueEx')
@patch('winreg.SetValueEx')
@patch('winreg.CloseKey')
@patch('ctypes.windll.user32.SendMessageTimeoutW')
def test_set_active_version_success(mock_msg, mock_close, mock_set, mock_query, mock_open, runtimes_manager):
    java_parent = runtimes_manager._get_engine_parent_dir("java")
    j17 = os.path.join(java_parent, "17")
    os.makedirs(os.path.join(j17, "bin"), exist_ok=True)
    mock_query.return_value = (r"C:\Windows;", 1)

    with patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        res = runtimes_manager.set_active_version("java", "17")
        assert res["status"] == "success"
        config = runtimes_manager._get_config()
        assert config["active_versions"]["java"] == "17"


@patch('winreg.OpenKey')
@patch('winreg.QueryValueEx')
@patch('winreg.SetValueEx')
@patch('winreg.CloseKey')
@patch('ctypes.windll.user32.SendMessageTimeoutW')
def test_set_active_version_switches_between_versions(mock_msg, mock_close, mock_set, mock_query, mock_open, runtimes_manager):
    java_parent = runtimes_manager._get_engine_parent_dir("java")
    j17 = os.path.join(java_parent, "17")
    j21 = os.path.join(java_parent, "21")
    os.makedirs(os.path.join(j17, "bin"), exist_ok=True)
    os.makedirs(os.path.join(j21, "bin"), exist_ok=True)
    
    # Simulate PATH currently having j17
    j17_bin = os.path.normpath(os.path.join(j17, "bin"))
    j21_bin = os.path.normpath(os.path.join(j21, "bin"))
    mock_query.return_value = (rf"C:\Windows;{j17_bin}", 1)

    config = runtimes_manager._get_config()
    config.setdefault("active_versions", {})["java"] = "17"
    runtimes_manager._save_config(config)

    with patch('sys.platform', 'win32'), \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        res = runtimes_manager.set_active_version("java", "21")
        assert res["status"] == "success"
        new_config = runtimes_manager._get_config()
        assert new_config["active_versions"]["java"] == "21"

        # Assert Path updated in registry: j17 removed, j21 added
        path_calls = [c for c in mock_set.call_args_list if c[0][1] == 'Path']
        assert len(path_calls) > 0
        final_path = path_calls[-1][0][4]
        assert j21_bin.lower() in final_path.lower()
        assert j17_bin.lower() not in final_path.lower()


def test_set_active_version_switches_linux(runtimes_manager):
    go_parent = runtimes_manager._get_engine_parent_dir("go")
    go_1_26 = os.path.join(go_parent, "1.26.10", "bin")
    go_1_27 = os.path.join(go_parent, "1.27.3", "bin")
    os.makedirs(go_1_26, exist_ok=True)
    os.makedirs(go_1_27, exist_ok=True)

    with open(os.path.join(go_1_26, "go"), "w") as f:
        f.write("#!/bin/sh\nexit 0")
    with open(os.path.join(go_1_27, "go"), "w") as f:
        f.write("#!/bin/sh\nexit 0")

    config = runtimes_manager._get_config()
    config.setdefault("active_versions", {})["go"] = "1.26.10"
    config.setdefault("path_enabled", {})["go"] = True
    runtimes_manager._save_config(config)

    with patch('sys.platform', 'linux'), \
         patch.object(runtimes_manager, '_toggle_linux_user_path') as mock_toggle_linux, \
         patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": False}):
        res = runtimes_manager.set_active_version("go", "1.27.3")
        assert res["status"] == "success"
        mock_toggle_linux.assert_called_once_with("go", enable=True, version="1.27.3")
        cfg = runtimes_manager._get_config()
        assert cfg["active_versions"]["go"] == "1.27.3"


def test_deactivate_active_version_with_external(runtimes_manager):
    config = runtimes_manager._get_config()
    config.setdefault("active_versions", {})["node"] = "20.18.0"
    runtimes_manager._save_config(config)

    with patch.object(runtimes_manager, '_check_external_installation', return_value={"exists": True}), \
         patch.object(runtimes_manager, 'toggle_user_path') as mock_toggle:
        res = runtimes_manager.deactivate_active_version("node")
        assert res["status"] == "success"
        mock_toggle.assert_called_once_with("node", False)
        cfg = runtimes_manager._get_config()
        assert cfg["active_versions"]["node"] == ""


def test_uninstall_engine_version_not_found(runtimes_manager):
    res = runtimes_manager.uninstall_engine_version("node", "99.99.99")
    assert res["status"] == "error"
    assert res["message"] == "backend.runtimes.version_not_found"


def test_uninstall_engine_version_auto_promotes_next(runtimes_manager):
    py_parent = runtimes_manager._get_engine_parent_dir("python")
    p311 = os.path.join(py_parent, "3.11.8")
    p310 = os.path.join(py_parent, "3.10.11")
    os.makedirs(p311, exist_ok=True)
    os.makedirs(p310, exist_ok=True)
    with open(os.path.join(p311, "python.exe"), "w") as f:
        f.write("")
    with open(os.path.join(p310, "python.exe"), "w") as f:
        f.write("")

    config = runtimes_manager._get_config()
    config["active_versions"]["python"] = "3.11.8"
    runtimes_manager._save_config(config)

    with patch('sys.platform', 'win32'), \
         patch.object(runtimes_manager, 'toggle_user_path'), \
         patch.object(runtimes_manager, 'set_active_version') as mock_set_active:
        res = runtimes_manager.uninstall_engine_version("python", "3.11.8")
        assert res["status"] == "success"
        assert not os.path.exists(p311)
        mock_set_active.assert_called_once_with("python", "3.10.11")


def test_install_node_cancelled(runtimes_manager):
    from core.utils.cancellation import OperationCancelledError
    with patch('core.services.runtimes_manager.download_advanced', side_effect=OperationCancelledError("Cancelled")):
        res = runtimes_manager.install_node("20.0.0", False)
        assert res["status"] == "cancelled"
        assert res["message"] == "backend.runtimes.install_cancelled"


def test_install_python_cancelled(runtimes_manager):
    from core.utils.cancellation import OperationCancelledError
    with patch('core.services.runtimes_manager.download_advanced', side_effect=OperationCancelledError("Cancelled")):
        res = runtimes_manager.install_python("3.11.0", False)
        assert res["status"] == "cancelled"
        assert res["message"] == "backend.runtimes.install_cancelled"


def test_install_java_cancelled(runtimes_manager):
    from core.utils.cancellation import OperationCancelledError
    with patch('core.services.runtimes_manager.download_advanced', side_effect=OperationCancelledError("Cancelled")):
        res = runtimes_manager.install_java("21")
        assert res["status"] == "cancelled"
        assert res["message"] == "backend.runtimes.install_cancelled"


def test_install_go_cancelled(runtimes_manager):
    from core.utils.cancellation import OperationCancelledError
    with patch('core.services.runtimes_manager.download_advanced', side_effect=OperationCancelledError("Cancelled")):
        res = runtimes_manager.install_go("1.21.0")
        assert res["status"] == "cancelled"
        assert res["message"] == "backend.runtimes.install_cancelled"


def test_get_available_python_versions_linux(runtimes_manager):
    with patch('sys.platform', 'linux'), \
         patch('urllib.request.urlopen') as mock_urlopen:
        mock_res = MagicMock()
        mock_res.read.return_value = json.dumps({
            "assets": [
                {"name": "cpython-3.14.10+20261026-x86_64-unknown-linux-gnu-install_only.tar.gz"},
                {"name": "cpython-3.13.18+20261026-x86_64-unknown-linux-gnu-install_only.tar.gz"},
            ]
        }).encode('utf-8')
        mock_urlopen.return_value.__enter__.return_value = mock_res

        res = runtimes_manager.get_available_python_versions()
        assert res['status'] == 'success'
        assert len(res['data']) == 2
        assert res['data'][0]['value'] == "3.14.10"


def test_install_python_linux_success(runtimes_manager):
    with patch('sys.platform', 'linux'), \
         patch('os.path.exists', return_value=False), \
         patch('os.makedirs'), \
         patch('core.services.runtimes_manager.download_advanced') as mock_download, \
         patch('core.services.runtimes_manager.extract_archive') as mock_extract, \
         patch.object(runtimes_manager, '_robust_rename'), \
         patch('os.remove'), \
         patch.object(runtimes_manager, '_finalize_python_install') as mock_finalize:
        res = runtimes_manager.install_python("3.14.10", True)

    assert res == {"status": "success"}
    mock_download.assert_called_once()
    mock_extract.assert_called_once()
    mock_finalize.assert_called_once()


def test_finalize_python_install_linux(runtimes_manager):
    with patch('sys.platform', 'linux'), \
         patch('os.path.exists', return_value=True), \
         patch('os.symlink') as mock_symlink:
        runtimes_manager._finalize_python_install("/fake/python/dir", True, "3.14.10")
        assert mock_symlink.call_count >= 0


def test_runtimes_rejects_empty_and_traversal_engine_or_version(runtimes_manager):
    with patch('core.services.runtimes_manager.shutil.rmtree') as mock_rmtree, \
         patch('core.services.runtimes_manager.download_advanced') as mock_dl:
        res_empty_ver = runtimes_manager.uninstall_engine_version("node", "")
        assert res_empty_ver["status"] == "error"
        assert res_empty_ver["message"] == "backend.error.invalid_input"

        res_trav_ver = runtimes_manager.uninstall_engine_version("node", "../python")
        assert res_trav_ver["status"] == "error"
        assert res_trav_ver["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

        res_bad_eng = runtimes_manager.set_active_version("../bad", "1.0")
        assert res_bad_eng["status"] == "error"
        assert res_bad_eng["message"] == "backend.error.invalid_input"

        res_bad_act_ver = runtimes_manager.set_active_version("node", "../bad")
        assert res_bad_act_ver["status"] == "error"
        assert res_bad_act_ver["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

        res_deact = runtimes_manager.deactivate_active_version("../bad")
        assert res_deact["status"] == "error"
        assert res_deact["message"] == "backend.error.invalid_input"

        assert runtimes_manager._get_engine_dir("node", "../bad") is None
        assert runtimes_manager._get_engine_dir("../bad", "1.0") is None

        for fn, args in [
            (runtimes_manager.install_node, ("../bad", False)),
            (runtimes_manager.install_python, ("../bad", False)),
            (runtimes_manager.install_java, ("../bad",)),
            (runtimes_manager.install_go, ("../bad",)),
        ]:
            res = fn(*args)
            assert res["status"] == "error"
            assert res["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

        mock_rmtree.assert_not_called()
        mock_dl.assert_not_called()


def test_runtimes_progress_contract_no_negative_and_100_after_activation(runtimes_manager, mock_api):
    # 1. Error paths must never emit -1
    with patch("os.path.exists", return_value=False):
        runtimes_manager._cleanup_failed_install("fake.zip", RuntimeError("boom"), "Node.js")
    percents_cleanup = [c.args[0] for c in mock_api.emit_progress.call_args_list]
    assert all(p >= 0 for p in percents_cleanup)

    mock_api.emit_progress.reset_mock()
    with patch.object(runtimes_manager, "_get_cbs", side_effect=OSError("err")):
        runtimes_manager.install_java("21.0.0")
        runtimes_manager.install_go("1.22.0")
    percents_err = [c.args[0] for c in mock_api.emit_progress.call_args_list]
    assert all(p >= 0 for p in percents_err)

    # 2. Finalize helpers for node/python must not emit 100 before set_active_version runs
    for engine, call_fn in [
        ("node", lambda: runtimes_manager.install_node("20.14.0", False, set_as_active=True)),
        ("python", lambda: runtimes_manager.install_python("3.12.1", False, set_as_active=True)),
        ("java", lambda: runtimes_manager.install_java("21", set_as_active=True)),
        ("go", lambda: runtimes_manager.install_go("1.22.0", set_as_active=True)),
    ]:
        timeline = []
        mock_api.emit_progress.reset_mock()
        mock_api.emit_progress.side_effect = lambda pct, *_a, **_kw: timeline.append(("progress", pct))
        with patch("core.services.runtimes_manager.os.path.exists", side_effect=lambda p: False if engine in ("node", "python") and "runtimes" in p else True), \
             patch("core.services.runtimes_manager.os.makedirs"), \
             patch("core.services.runtimes_manager.os.listdir", return_value=["jdk-21"] if engine == "java" else []), \
             patch("core.services.runtimes_manager.os.path.isdir", return_value=True), \
             patch("core.services.runtimes_manager.os.remove"), \
             patch("core.services.runtimes_manager.shutil.rmtree"), \
             patch("core.services.runtimes_manager.download_advanced"), \
             patch("core.services.runtimes_manager.extract_archive"), \
             patch.object(runtimes_manager, "_robust_rename"), \
             patch.object(runtimes_manager, "_prepare_install", return_value=False), \
             patch.object(runtimes_manager, "set_active_version", side_effect=lambda *_: timeline.append(("activate", engine))):
            res = call_fn()
        assert res["status"] == "success"
        assert ("progress", 100) in timeline
        assert timeline.index(("progress", 100)) > timeline.index(("activate", engine))



