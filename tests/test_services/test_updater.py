import ctypes
import io
import os
import sys
import urllib.error
import urllib.request
import pytest
from unittest.mock import MagicMock, patch
from core.services.updater import UpdaterManager, _SafeRedirectHandler
import json

@pytest.fixture
def api_mock():
    api = MagicMock()
    # Mock settings manager
    api.settings.get_settings.return_value = {
        "status": "success",
        "data": {"receive_prerelease_updates": False}
    }
    return api

@pytest.fixture
def updater(api_mock, tmp_path):
    with patch('core.services.updater.get_project_root', return_value=str(tmp_path)):
        return UpdaterManager(api_mock)

def test_parse_version(updater):
    # Testing pre-releases
    assert updater._parse_version("v.0.0.1-alpha") == (0, 0, 1, "alpha")
    assert updater._parse_version("0.0.3-beta") == (0, 0, 3, "beta")
    assert updater._parse_version("v1.0.0-rc1") == (1, 0, 0, "rc1")
    
    # Testing stable
    assert updater._parse_version("v.1.0.0") == (1, 0, 0, "z")
    assert updater._parse_version("1.0.0") == (1, 0, 0, "z")
    assert updater._parse_version("2.1") == (2, 1, 0, "z")

    # Comparisons
    assert updater._parse_version("v.1.0.0") > updater._parse_version("v.0.0.1-alpha")
    assert updater._parse_version("v.1.0.0") > updater._parse_version("v.1.0.0-rc1")
    assert updater._parse_version("v.1.0.1") > updater._parse_version("v.1.0.0")
    assert updater._parse_version("v.2.0.0-beta") > updater._parse_version("v.1.9.9")

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_already_latest(mock_urlopen, updater):
    # Mock github response
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([
        {"tag_name": "v.0.0.2", "draft": False, "prerelease": False}
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "success"
        assert res["is_update_available"] == False

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_new_stable_available(mock_urlopen, updater):
    # Mock github response
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([
        {
            "tag_name": "v.0.0.4", 
            "draft": False, 
            "prerelease": False,
            "body": "Fixed some bugs.",
            "assets": [
                {"name": "VyloServe_Setup_v0.0.4.exe", "browser_download_url": "http://example.com/setup.exe"}
            ]
        }
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "success"
        assert res["is_update_available"] == True
        assert res["version"] == "v.0.0.4"
        assert res["asset_url"] == "http://example.com/setup.exe"
        assert res["asset_name"] == "VyloServe_Setup_v0.0.4.exe"

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_new_prerelease_available_but_opt_out(mock_urlopen, updater):
    # Opt out of pre-releases
    updater.api.settings.get_settings.return_value = {"status": "success", "data": {"receive_prerelease_updates": False}}
    
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([
        {
            "tag_name": "v.0.0.4-beta", 
            "draft": False, 
            "prerelease": True,
            "assets": [{"name": "VyloServe_Setup.exe", "browser_download_url": "http://url"}]
        }
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "success"
        assert res["is_update_available"] == False

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_new_prerelease_available_and_opt_in(mock_urlopen, updater):
    # Opt IN to pre-releases
    updater.api.settings.get_settings.return_value = {"status": "success", "data": {"receive_prerelease_updates": True}}
    
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([
        {
            "tag_name": "v.0.0.4-beta", 
            "draft": False, 
            "prerelease": True,
            "assets": [{"name": "VyloServe_Setup.exe", "browser_download_url": "http://url"}]
        }
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "success"
        assert res["is_update_available"] == True
        assert res["version"] == "v.0.0.4-beta"

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_network_error(mock_urlopen, updater):
    mock_urlopen.side_effect = Exception("Timeout")

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "error"
        assert res["message"] == "backend.updater.network_error"

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_no_releases(mock_urlopen, updater):
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "error"
        assert res["message"] == "backend.updater.no_releases"

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_no_installer_asset(mock_urlopen, updater):
    # Rilis baru ditemukan, tetapi tidak ada satupun asset .exe.
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([
        {
            "tag_name": "v.0.0.4",
            "draft": False,
            "prerelease": False,
            "assets": [{"name": "source.zip", "browser_download_url": "http://example.com/source.zip"}]
        }
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "error"
        assert res["message"] == "backend.updater.no_installer"

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_ignores_draft_releases(mock_urlopen, updater):
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([
        {
            "tag_name": "v.0.0.9",
            "draft": True,
            "prerelease": False,
            "assets": [{"name": "VyloServe_Setup.exe", "browser_download_url": "http://url"}]
        }
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.3-beta'):
        res = updater.check_for_updates()
        assert res["status"] == "success"
        assert res["is_update_available"] == False

@patch('core.services.updater.urllib.request.urlopen')
def test_check_for_updates_respects_patched_app_version(mock_urlopen, updater):
    """
    Regression guard untuk rule 19 (Patch Target Harus Presisi): kode produksi
    melakukan `from main import APP_VERSION` di DALAM fungsi, sehingga hanya
    patch('main.APP_VERSION', ...) yang benar-benar terbaca -- patch ke
    'core.services.updater.APP_VERSION' (target lama, sudah salah) tidak akan
    pernah dilihat oleh fungsi ini. Sengaja dites dengan dua versi berbeda agar
    test ini pasti GAGAL jika patch target-nya salah lagi di kemudian hari.
    """
    mock_response = MagicMock()
    mock_response.read.return_value = json.dumps([
        {
            "tag_name": "v.0.0.5",
            "draft": False,
            "prerelease": False,
            "assets": [{"name": "VyloServe_Setup.exe", "browser_download_url": "http://url"}]
        }
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_response

    with patch('main.APP_VERSION', '0.0.1-beta'):
        res = updater.check_for_updates()
        assert res["is_update_available"] == True

    with patch('main.APP_VERSION', '0.0.9-beta'):
        res = updater.check_for_updates()
        assert res["is_update_available"] == False

def test_find_installer_asset_prefers_setup_exe(updater):
    release = {
        "assets": [
            {"name": "source.zip", "browser_download_url": "http://url/source.zip"},
            {"name": "VyloServe_Portable.exe", "browser_download_url": "http://url/portable.exe"},
            {"name": "VyloServe_Setup_v1.0.0.exe", "browser_download_url": "http://url/setup.exe"},
        ]
    }
    asset = updater._find_installer_asset(release)
    assert asset["name"] == "VyloServe_Setup_v1.0.0.exe"

def test_find_installer_asset_falls_back_to_any_exe(updater):
    release = {
        "assets": [
            {"name": "source.zip", "browser_download_url": "http://url/source.zip"},
            {"name": "VyloServe_Portable.exe", "browser_download_url": "http://url/portable.exe"},
        ]
    }
    asset = updater._find_installer_asset(release)
    assert asset["name"] == "VyloServe_Portable.exe"

def test_find_installer_asset_none_when_no_exe(updater):
    release = {"assets": [{"name": "source.zip", "browser_download_url": "http://url/source.zip"}]}
    assert updater._find_installer_asset(release) is None

@patch('core.services.updater.os.remove')
@patch('core.services.updater.os.listdir')
@patch('core.services.updater.os.path.exists')
@patch('core.services.updater.get_project_root')
def test_cleanup_temp_removes_installer_leftovers_on_init(mock_root, mock_exists, mock_listdir, mock_remove, api_mock):
    mock_root.return_value = "C:\\fake_project"
    mock_exists.return_value = True
    mock_listdir.return_value = ["old_setup.exe", "script.bat", "cache.tmp", "readme.txt"]

    UpdaterManager(api_mock)

    removed_paths = {call.args[0] for call in mock_remove.call_args_list}
    assert os.path.join("C:\\fake_project", "temp", "old_setup.exe") in removed_paths
    assert os.path.join("C:\\fake_project", "temp", "script.bat") in removed_paths
    assert os.path.join("C:\\fake_project", "temp", "cache.tmp") in removed_paths
    assert not any(p.endswith("readme.txt") for p in removed_paths)

@patch('core.services.updater.os.path.exists')
@patch('core.services.updater.get_project_root')
def test_cleanup_temp_noop_when_temp_dir_missing(mock_root, mock_exists, api_mock):
    mock_root.return_value = "C:\\fake_project"
    mock_exists.return_value = False
    # Tidak boleh melempar error walau folder 'temp' belum pernah dibuat.
    UpdaterManager(api_mock)

def test_start_download_update_already_downloading_returns_error(updater):
    updater.state["is_downloading"] = True
    res = updater.start_download_update(
        "https://github.com/authntcG/vyloserve/releases/download/v1.0.0/setup.exe",
        "setup.exe",
    )
    assert res["status"] == "error"
    assert res["message"] == "backend.updater.already_downloading"

@patch('core.services.updater.threading.Thread')
def test_start_download_update_spawns_background_thread(mock_thread, updater):
    url = "https://github.com/authntcG/vyloserve/releases/download/v1.0.0/setup.exe"
    res = updater.start_download_update(url, "setup.exe")

    assert res["status"] == "success"
    assert updater.state["is_downloading"] is True
    assert updater.state["asset_name"] == "setup.exe"
    mock_thread.assert_called_once()
    _, kwargs = mock_thread.call_args
    assert kwargs["target"] == updater._download_thread
    assert kwargs["args"] == (url, "setup.exe")
    assert kwargs["daemon"] is True
    mock_thread.return_value.start.assert_called_once()
    updater.api.emit_progress.assert_called_once_with(1, "backend.updater.downloading", {"file": "setup.exe"})

@patch('builtins.open')
@patch('core.services.updater.os.makedirs')
@patch('core.services.updater.urllib.request.build_opener')
def test_download_thread_success_marks_ready_and_notifies_ui(mock_build_opener, mock_makedirs, mock_open, updater):
    mock_response = MagicMock()
    mock_response.getheader.return_value = "10"
    mock_response.read.side_effect = [b"0123456789", b""]
    mock_opener = mock_build_opener.return_value
    mock_opener.open.return_value.__enter__.return_value = mock_response
    updater.api._window = MagicMock()

    url = "https://objects.githubusercontent.com/github-production-release-asset/setup.exe"
    updater._download_thread(url, "setup.exe")

    assert updater.state["is_ready"] is True
    assert updater.state["is_downloading"] is False
    assert updater.state["progress_percent"] == 100
    assert updater.state["progress_text"] == "backend.updater.ready_to_install"
    assert updater.downloaded_file == os.path.join(updater.base_dir, "temp", "setup.exe")
    assert isinstance(mock_build_opener.call_args.args[0], _SafeRedirectHandler)
    assert mock_opener.open.call_args.kwargs.get("timeout") == 30
    updater.api.emit_progress.assert_called_with(100, "backend.updater.ready_to_install", {})
    updater.api.emit_update_ready.assert_called_once_with("")
    updater.api._window.evaluate_js.assert_not_called()

@patch('core.services.updater.os.makedirs')
@patch('core.services.updater.urllib.request.build_opener')
def test_download_thread_network_failure_resets_state_and_logs_error(mock_build_opener, mock_makedirs, updater):
    mock_build_opener.return_value.open.side_effect = Exception("connection reset")

    updater._download_thread(
        "https://github.com/authntcG/vyloserve/releases/download/v1.0.0/setup.exe",
        "setup.exe",
    )

    assert updater.state["is_downloading"] is False
    assert updater.state["progress_percent"] == 0
    assert updater.state["progress_text"] == "backend.updater.download_failed"
    assert updater.downloaded_file is None
    updater.api.emit_log.assert_called_once_with(
        "backend.updater.download_error", "error", {"e": "connection reset"}
    )
    updater.api.emit_progress.assert_called_with(100, "backend.updater.download_failed", {})

@patch('core.services.updater.os.makedirs')
@patch('core.services.updater.os.path.exists', return_value=True)
@patch('core.services.updater.os.remove')
@patch('core.services.updater.urllib.request.build_opener')
def test_download_thread_cancelled_cleans_up(mock_build_opener, mock_remove, mock_exists, mock_makedirs, updater):
    from core.utils.cancellation import InstallationManager
    token = InstallationManager.get_token("updater")
    token.cancel()

    updater._download_thread(
        "https://release-assets.githubusercontent.com/authntcG/setup.exe",
        "setup.exe",
    )

    assert updater.state["is_downloading"] is False
    assert updater.state["progress_percent"] == 0
    assert updater.state["progress_text"] == "backend.updater.download_cancelled"
    assert updater.downloaded_file is None
    mock_remove.assert_called_once()
    updater.api.emit_log.assert_called_with("backend.updater.download_cancelled", "warn")
    updater.api.emit_progress.assert_called_with(0, "backend.updater.download_cancelled", {})

def test_install_update_not_ready_returns_error(updater):
    updater.state["is_ready"] = False
    res = updater.install_update()
    assert res["status"] == "error"
    assert res["message"] == "backend.updater.not_ready"

@patch('core.services.updater.os.path.exists')
def test_install_update_missing_file_on_disk_returns_error(mock_exists, updater):
    updater.state["is_ready"] = True
    updater.state["asset_name"] = "setup.exe"
    mock_exists.return_value = False

    res = updater.install_update()
    assert res["status"] == "error"
    assert res["message"] == "backend.updater.not_ready"


def _patch_shell_execute_ex(side_effect=None, return_value=1):
    if hasattr(ctypes, "windll"):
        if side_effect is not None:
            return patch("core.services.updater.ctypes.windll.shell32.ShellExecuteExW", side_effect=side_effect)
        return patch("core.services.updater.ctypes.windll.shell32.ShellExecuteExW", return_value=return_value)
    mock_windll = MagicMock()
    if side_effect is not None:
        mock_windll.shell32.ShellExecuteExW.side_effect = side_effect
    else:
        mock_windll.shell32.ShellExecuteExW.return_value = return_value
    return patch("core.services.updater.ctypes.windll", mock_windll, create=True)


@patch('core.services.updater.UpdaterManager._create_pre_update_backup')
@patch('core.services.updater.threading.Timer')
@patch('core.services.updater.subprocess.Popen')
@patch('core.services.updater.os.path.exists')
def test_install_update_success_launches_silent_installer(mock_exists, mock_popen, mock_timer, mock_backup, updater):
    updater.state["is_ready"] = True
    updater.state["asset_name"] = "setup.exe"
    mock_exists.return_value = True
    captured_sei = {}

    def fake_shell(p_sei):
        sei = p_sei._obj
        captured_sei["lpVerb"] = sei.lpVerb
        captured_sei["lpFile"] = sei.lpFile
        captured_sei["lpParameters"] = sei.lpParameters
        return 1

    with patch('sys.platform', 'win32'), _patch_shell_execute_ex(side_effect=fake_shell) as mock_shell:
        res = updater.install_update()

    expected_path = os.path.join(updater.base_dir, "temp", "setup.exe")
    assert res["status"] == "success"
    assert res["message"] == "backend.updater.restarting"
    assert mock_backup.called
    assert mock_shell.called
    assert captured_sei["lpVerb"] == "runas"
    assert captured_sei["lpFile"] == expected_path
    assert captured_sei["lpParameters"] == "/SILENT /SUPPRESSMSGBOXES"
    mock_popen.assert_not_called()
    mock_timer.return_value.start.assert_called_once()


@patch('core.services.updater.UpdaterManager._create_pre_update_backup')
@patch('core.services.updater.threading.Timer')
@patch('core.services.updater.subprocess.Popen')
@patch('core.services.updater.os.path.exists')
def test_install_update_linux_success(mock_exists, mock_popen, mock_timer, mock_backup, updater):
    updater.state["is_ready"] = True
    updater.state["asset_name"] = "VyloServe.AppImage"
    mock_exists.return_value = True

    with patch('sys.platform', 'linux'), patch('core.services.updater.sys.frozen', False, create=True):
        res = updater.install_update()

    expected_path = os.path.join(updater.base_dir, "temp", "VyloServe.AppImage")
    assert res["status"] == "success"
    assert res["message"] == "backend.updater.restarting"
    assert mock_backup.called
    args, kwargs = mock_popen.call_args
    cmd_list = args[0]
    assert cmd_list[0] == sys.executable
    assert cmd_list[1] == '-c'
    assert 'os.execv(sys.argv[1], [sys.argv[1]])' in cmd_list[2]
    assert cmd_list[3] == expected_path
    assert kwargs.get("start_new_session") is True
    mock_timer.return_value.start.assert_called_once()


@patch('core.services.updater.UpdaterManager._create_pre_update_backup')
@patch('core.services.updater.threading.Timer')
@patch('core.services.updater.subprocess.Popen')
@patch('core.services.updater.os.path.exists')
def test_install_update_linux_frozen_uses_system_python_or_direct_exec(mock_exists, mock_popen, mock_timer, mock_backup, updater):
    updater.state["is_ready"] = True
    updater.state["asset_name"] = "VyloServe.AppImage"
    mock_exists.return_value = True
    expected_path = os.path.join(updater.base_dir, "temp", "VyloServe.AppImage")

    # Frozen POSIX with system python3 available: uses /usr/bin/python3, never sys.executable
    with patch('sys.platform', 'linux'), \
         patch('core.services.updater.sys.frozen', True, create=True), \
         patch('core.services.updater.shutil.which', return_value='/usr/bin/python3'):
        res_with_py = updater.install_update()

    assert res_with_py["status"] == "success"
    assert mock_backup.called
    cmd_with_py = mock_popen.call_args.args[0]
    assert cmd_with_py[0] == '/usr/bin/python3'
    assert cmd_with_py[1] == '-c'
    assert 'os.execv(sys.argv[1], [sys.argv[1]])' in cmd_with_py[2]
    assert cmd_with_py[3] == expected_path

    # Frozen POSIX with no python3/python on PATH: falls back to direct binary exec
    mock_popen.reset_mock()
    with patch('sys.platform', 'linux'), \
         patch('core.services.updater.sys.frozen', True, create=True), \
         patch('core.services.updater.shutil.which', return_value=None):
        res_no_py = updater.install_update()

    assert res_no_py["status"] == "success"
    args, kwargs = mock_popen.call_args
    assert args[0] == [expected_path]
    assert kwargs.get("start_new_session") is True


@patch('core.services.updater.UpdaterManager._create_pre_update_backup')
@patch('core.services.updater.os.path.exists')
def test_install_update_launch_failure_returns_generic_error(mock_exists, mock_backup, updater):
    updater.state["is_ready"] = True
    updater.state["asset_name"] = "setup.exe"
    mock_exists.return_value = True

    with patch('sys.platform', 'win32'), \
         _patch_shell_execute_ex(side_effect=OSError("permission denied")):
        res = updater.install_update()
    assert res["status"] == "error"
    assert res["message"] == "backend.error.unexpected"
    assert res["args"] == {"e": "permission denied"}

    with patch('sys.platform', 'win32'), \
         _patch_shell_execute_ex(return_value=0):
        res_false = updater.install_update()
    assert res_false["status"] == "error"
    assert res_false["message"] == "backend.error.unexpected"

    with patch('sys.platform', 'linux'), \
         patch('core.services.updater.subprocess.Popen', side_effect=OSError("permission denied")):
        res_linux = updater.install_update()
    assert res_linux["status"] == "error"
    assert res_linux["message"] == "backend.error.unexpected"
    assert res_linux["args"] == {"e": "permission denied"}


@patch("core.services.updater.threading.Thread")
@pytest.mark.parametrize(
    "asset_url,asset_name,expected_detail",
    [
        ("http://evil.com/a.exe", "VyloServe_Setup.exe", "asset_url"),
        ("https://evil.com/a.exe", "VyloServe_Setup.exe", "asset_url"),
        ("https://github.com.evil.com/a.exe", "VyloServe_Setup.exe", "asset_url"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/evil.exe", "../../evil.exe", "asset_name"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/evil.exe", "sub/evil.exe", "asset_name"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/evil.exe", "sub\\evil.exe", "asset_name"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/evil.exe", 'foo"; calc.exe #.exe', "asset_name"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/bad.txt", "bad.txt", "asset_name"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/.exe", ".exe", "asset_name"),
    ],
)
def test_start_download_update_rejects_untrusted_url_and_traversal_filename(
    mock_thread, updater, asset_url, asset_name, expected_detail
):
    res = updater.start_download_update(asset_url, asset_name)

    assert res["status"] == "error"
    assert res["message"] == "backend.error.invalid_input"
    assert res["args"] == {"detail": expected_detail}
    assert updater.state["is_downloading"] is False
    mock_thread.assert_not_called()


def test_install_update_rejects_shell_metacharacters_and_uses_no_vbs_or_sh_c(updater, tmp_path):
    temp_dir = os.path.join(updater.base_dir, "temp")
    os.makedirs(temp_dir, exist_ok=True)
    # Create a real dummy bad.txt on disk so extension validation (not file-missing) is genuinely tested
    bad_txt_path = os.path.join(temp_dir, "bad.txt")
    with open(bad_txt_path, "wb") as f:
        f.write(b"not-an-installer")

    # 1. Reject unsafe filenames (metacharacters, traversal, disallowed extension)
    with patch("core.services.updater.subprocess.Popen") as mock_popen, \
         _patch_shell_execute_ex() as mock_shell:
        for bad_name in ['foo"; calc.exe #.exe', "../../evil.exe", "bad.txt"]:
            updater.state["is_ready"] = True
            updater.state["asset_name"] = bad_name
            updater.downloaded_file = None
            res = updater.install_update()
            assert res["status"] == "error"
            assert res["message"] == "backend.error.invalid_input"
            assert res["args"] == {"detail": "asset_name"}
        mock_popen.assert_not_called()
        mock_shell.assert_not_called()

        # Also reject tampered downloaded_file outside temp_dir or with disallowed extension inside temp_dir
        outside_file = str(tmp_path / "outside.exe")
        with open(outside_file, "wb") as f:
            f.write(b"MZ")
        updater.state["is_ready"] = True
        updater.state["asset_name"] = "VyloServe_Setup.exe"
        updater.downloaded_file = outside_file
        res_outside = updater.install_update()
        assert res_outside["status"] == "error"
        assert res_outside["message"] == "backend.error.path_traversal"

        updater.downloaded_file = bad_txt_path
        res_bad_ext = updater.install_update()
        assert res_bad_ext["status"] == "error"
        assert res_bad_ext["message"] == "backend.error.path_traversal"
        mock_popen.assert_not_called()
        mock_shell.assert_not_called()

    # 2. Windows path: uses ShellExecuteExW ("runas") and creates NO launcher.vbs / NO Popen
    win_installer = os.path.join(temp_dir, "VyloServe_Setup_v1.0.0.exe")
    with open(win_installer, "wb") as f:
        f.write(b"MZ")
    updater.state["is_ready"] = True
    updater.state["asset_name"] = "VyloServe_Setup_v1.0.0.exe"
    updater.downloaded_file = win_installer

    captured_sei = {}

    def fake_shell_execute_ex(p_sei):
        sei = p_sei._obj
        captured_sei["lpVerb"] = sei.lpVerb
        captured_sei["lpFile"] = sei.lpFile
        captured_sei["lpParameters"] = sei.lpParameters
        captured_sei["nShow"] = sei.nShow
        return 1

    with patch("sys.platform", "win32"), \
         patch("core.services.updater.UpdaterManager._create_pre_update_backup"), \
         patch("core.services.updater.threading.Timer") as mock_timer, \
         patch("core.services.updater.subprocess.Popen") as mock_popen, \
         _patch_shell_execute_ex(side_effect=fake_shell_execute_ex) as mock_shell:
        res_win = updater.install_update()

    assert res_win["status"] == "success"
    assert res_win["message"] == "backend.updater.restarting"
    assert mock_shell.called
    assert captured_sei["lpVerb"] == "runas"
    assert captured_sei["lpFile"] == win_installer
    assert captured_sei["lpParameters"] == "/SILENT /SUPPRESSMSGBOXES"
    mock_popen.assert_not_called()
    assert not os.path.exists(os.path.join(temp_dir, "launcher.vbs"))
    mock_timer.return_value.start.assert_called_once()

    # 3. POSIX path: uses [sys.executable, "-c", ...os.execv(sys.argv[1]...), installer_path], NO /bin/sh -c
    linux_installer = os.path.join(temp_dir, "VyloServe.AppImage")
    with open(linux_installer, "wb") as f:
        f.write(b"ELF")
    updater.state["is_ready"] = True
    updater.state["asset_name"] = "VyloServe.AppImage"
    updater.downloaded_file = linux_installer

    with patch("sys.platform", "linux"), \
         patch("core.services.updater.UpdaterManager._create_pre_update_backup"), \
         patch("core.services.updater.sys.frozen", False, create=True), \
         patch("core.services.updater.threading.Timer") as mock_timer, \
         patch("core.services.updater.os.stat", return_value=MagicMock(st_mode=0o644)), \
         patch("core.services.updater.os.chmod"), \
         patch("core.services.updater.subprocess.Popen") as mock_popen:
        res_linux = updater.install_update()

    assert res_linux["status"] == "success"
    assert res_linux["message"] == "backend.updater.restarting"
    args, kwargs = mock_popen.call_args
    cmd_list = args[0]
    assert cmd_list[0] == sys.executable
    assert cmd_list[1] == "-c"
    assert "os.execv(sys.argv[1], [sys.argv[1]])" in cmd_list[2]
    assert cmd_list[3] == linux_installer
    assert "/bin/sh" not in cmd_list
    assert kwargs.get("start_new_session") is True
    mock_timer.return_value.start.assert_called_once()


def test_safe_redirect_handler_and_download_thread_block_untrusted_redirects(updater):
    handler = _SafeRedirectHandler()
    req = urllib.request.Request("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/setup.exe")

    allowed = handler.redirect_request(
        req,
        io.BytesIO(b""),
        302,
        "Found",
        {"Location": "https://objects.githubusercontent.com/pkg/setup.exe"},
        "https://objects.githubusercontent.com/pkg/setup.exe",
    )
    assert allowed.full_url == "https://objects.githubusercontent.com/pkg/setup.exe"

    for bad_redirect in [
        "http://evil.com/malware.exe",
        "https://evil.com/malware.exe",
        "https://github.com.evil.com/malware.exe",
    ]:
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            handler.redirect_request(
                req,
                io.BytesIO(b""),
                302,
                "Found",
                {"Location": bad_redirect},
                bad_redirect,
            )
        assert exc_info.value.code == 302
        assert "Blocked redirect to untrusted URL" in exc_info.value.msg

    # Verify real opener wired by _download_thread blocks 302 redirect to untrusted host
    class _FakeHTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, request):
            return urllib.response.addinfourl(
                io.BytesIO(b""),
                {"Location": "https://evil.com/malware.exe"},
                request.full_url,
                code=302,
            )

    real_build_opener = urllib.request.build_opener

    def build_fake_opener(*handlers):
        return real_build_opener(*handlers, _FakeHTTPSHandler())

    with patch("core.services.updater.urllib.request.build_opener", side_effect=build_fake_opener):
        updater._download_thread(
            "https://github.com/authntcG/vyloserve/releases/download/v1.0.0/setup.exe",
            "setup.exe",
        )

    assert updater.state["is_ready"] is False
    assert updater.state["is_downloading"] is False
    assert updater.state["progress_text"] == "backend.updater.download_failed"
    assert updater.downloaded_file is None
    assert not os.path.exists(os.path.join(updater.base_dir, "temp", "setup.exe"))
    updater.api.emit_log.assert_called_once()
    assert updater.api.emit_log.call_args.args[0] == "backend.updater.download_error"


@patch("core.services.updater.threading.Thread")
@pytest.mark.parametrize(
    "asset_url,asset_name",
    [
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/VyloServe_Setup.exe", "VyloServe_Setup.exe"),
        ("https://objects.githubusercontent.com/pkg/VyloServe.msi", "VyloServe.msi"),
        ("https://release-assets.githubusercontent.com/pkg/VyloServe.AppImage", "VyloServe.AppImage"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/vyloserve.deb", "vyloserve.deb"),
        ("https://github.com/authntcG/vyloserve/releases/download/v1.0.0/vyloserve.tar.gz", "vyloserve.tar.gz"),
    ],
)
def test_start_download_update_accepts_trusted_hosts_and_extensions(mock_thread, updater, asset_url, asset_name):
    res = updater.start_download_update(asset_url, asset_name)

    assert res["status"] == "success"
    assert updater.state["is_downloading"] is True
    assert updater.state["asset_name"] == asset_name
    mock_thread.assert_called_once()


@patch("core.services.updater.threading.Thread")
@patch("core.services.updater.is_path_within", return_value=False)
def test_start_download_update_rejects_non_contained_path(mock_within, mock_thread, updater):
    res = updater.start_download_update(
        "https://github.com/authntcG/vyloserve/releases/download/v1.0.0/setup.exe",
        "setup.exe",
    )

    assert res["status"] == "error"
    assert res["message"] == "backend.error.path_traversal"
    assert updater.state["is_downloading"] is False
    mock_thread.assert_not_called()


@patch("core.services.updater.urllib.request.build_opener")
def test_download_thread_rejects_untrusted_url_without_fetching(mock_build_opener, updater):
    updater._download_thread("http://evil.com/setup.exe", "setup.exe")

    assert updater.state["is_downloading"] is False
    assert updater.state["progress_text"] == "backend.updater.download_failed"
    assert updater.downloaded_file is None
    mock_build_opener.assert_not_called()
    updater.api.emit_log.assert_called_once_with(
        "backend.error.invalid_input", "error", {"detail": "asset_url"}
    )

    updater.api.emit_log.reset_mock()
    updater._download_thread(
        "https://github.com/authntcG/vyloserve/releases/download/v1.0.0/evil.exe",
        "../../evil.exe",
    )
    mock_build_opener.assert_not_called()
    updater.api.emit_log.assert_called_once_with(
        "backend.error.invalid_input", "error", {"detail": "asset_name"}
    )


def test_create_pre_update_backup_creates_zip(updater, tmp_path):
    data_dir = os.path.join(updater.base_dir, 'data')
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, 'projects.json'), 'w') as f:
        f.write('[{"id": "p1"}]')
    with open(os.path.join(data_dir, 'databases.json'), 'w') as f:
        f.write('[{"id": "db1"}]')

    backup_dir = os.path.join(str(tmp_path), 'backups')
    with patch('core.services.updater.get_backup_dir', return_value=backup_dir):
        zip_path = updater._create_pre_update_backup()
        assert zip_path is not None
        assert os.path.exists(zip_path)
        assert os.path.exists(os.path.join(backup_dir, 'latest_pre_update.zip'))

        import zipfile
        with zipfile.ZipFile(zip_path, 'r') as zf:
            namelist = zf.namelist()
            assert 'projects.json' in namelist
            assert 'databases.json' in namelist


def test_create_pre_update_backup_empty_data_dir_returns_none(updater, tmp_path):
    # Folder data ada tapi kosong
    data_dir = os.path.join(updater.base_dir, 'data')
    os.makedirs(data_dir, exist_ok=True)

    backup_dir = os.path.join(str(tmp_path), 'backups')
    with patch('core.services.updater.get_backup_dir', return_value=backup_dir):
        zip_path = updater._create_pre_update_backup()
        assert zip_path is None
        # Memastikan tidak ada file zip kosong 22-byte yang tertinggal
        assert not os.path.exists(os.path.join(backup_dir, 'latest_pre_update.zip'))


def test_prune_old_backups(tmp_path):
    import time
    for i in range(7):
        fn = os.path.join(str(tmp_path), f"pre_update_backup_2026010{i}.zip")
        with open(fn, 'w') as f:
            f.write("fake zip")
        time.sleep(0.01)

    UpdaterManager._prune_old_backups(str(tmp_path), max_keep=5)
    remaining = [f for f in os.listdir(str(tmp_path)) if f.startswith("pre_update_backup_")]
    assert len(remaining) == 5


@patch("core.services.updater.threading.Thread")
def test_updater_progress_contract_starts_at_1_and_clamps_streaming(mock_thread, updater):
    res = updater.start_download_update(
        "https://github.com/authntcG/vyloserve/releases/download/v1.0.0/setup.exe",
        "setup.exe",
    )
    assert res["status"] == "success"
    updater.api.emit_progress.assert_called_once_with(1, "backend.updater.downloading", {"file": "setup.exe"})

    updater.api.emit_progress.reset_mock()
    mock_response = MagicMock()
    mock_response.getheader.return_value = "1000"
    # First chunk 1 byte -> 0.1% (must clamp to 1, not 0); final chunk -> 100% (must clamp to 99 during stream)
    mock_response.read.side_effect = [b"a", b"b" * 999, b""]
    mock_token = MagicMock()
    mock_token.is_cancelled.return_value = False

    with patch("builtins.open", MagicMock()):
        updater._download_stream_to_file(mock_response, "dest.exe", "setup.exe", mock_token)

    streamed = [c.args[0] for c in updater.api.emit_progress.call_args_list]
    assert streamed == [1, 99]
