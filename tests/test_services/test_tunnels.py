import os
import pytest
from unittest.mock import patch, MagicMock
from core.services.tunnels import TunnelsManager

@pytest.fixture
def tunnels_manager(tmp_path):
    with patch('core.services.tunnels.get_project_root', return_value=str(tmp_path)):
        manager = TunnelsManager(MagicMock())
        with patch.object(manager, '_get_tunnel_dir', side_effect=lambda engine: os.path.join(manager.base_dir, 'bin', 'tunnels', engine, 'unknown')):
            yield manager

# ==========================================
# uninstall_zrok
# ==========================================

@patch('core.services.tunnels.shutil.rmtree')
@patch('core.services.tunnels.os.path.exists')
def test_uninstall_zrok_removes_zrok_dir(mock_exists, mock_rmtree, tunnels_manager):
    mock_exists.return_value = True

    res = tunnels_manager.uninstall_zrok()

    assert res == {"status": "success", "message": "backend.zrok.uninstalled"}
    assert mock_rmtree.call_count == 3

@patch('core.services.tunnels.shutil.rmtree')
@patch('core.services.tunnels.os.path.exists')
def test_uninstall_zrok_stops_all_active_shares_first(mock_exists, mock_rmtree, tunnels_manager):
    mock_exists.return_value = True
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    tunnels_manager.active_shares = {
        "share_1": {"process": mock_proc, "project_id": "proj_a"},
        "share_2": {"process": mock_proc, "project_id": "proj_b"},
    }

    with patch.object(tunnels_manager, 'stop_zrok_share', wraps=tunnels_manager.stop_zrok_share) as mock_stop:
        tunnels_manager.uninstall_zrok()

    assert mock_stop.call_count == 2
    mock_stop.assert_any_call("share_1")
    mock_stop.assert_any_call("share_2")
    assert tunnels_manager.active_shares == {}

@patch('core.services.tunnels.os.path.exists')
def test_uninstall_zrok_skips_rmtree_when_not_installed(mock_exists, tunnels_manager):
    mock_exists.return_value = False

    with patch('core.services.tunnels.shutil.rmtree') as mock_rmtree:
        res = tunnels_manager.uninstall_zrok()

    assert res['status'] == 'success'
    mock_rmtree.assert_not_called()

@patch('core.services.tunnels.os.path.exists', side_effect=RuntimeError("disk error"))
def test_uninstall_zrok_handles_exception(mock_exists, tunnels_manager):
    res = tunnels_manager.uninstall_zrok()

    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'
    assert res['args']['e'] == 'disk error'

# ==========================================
# start_zrok_share -- regresi: harus pakai port Apache asli, bukan key 'apache_port'
# yang sebenarnya tidak pernah ada di settings.json (lihat docs/known_bugs.md #31)
# ==========================================

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_uses_apache_get_http_port_for_project_target(mock_popen, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    mock_proc = MagicMock()
    mock_proc.stdout = iter([
        "\x1b[32maccess your zrok share: https://abc.shares.zrok.io\x1b[0m\n",
    ])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc

    tunnels_manager.api = MagicMock()
    tunnels_manager.api.apache.get_http_port.return_value = 8080
    tunnels_manager.api.project._read_projects.return_value = [{"id": "proj_1", "name": "My Site"}]

    res = tunnels_manager.start_zrok_share("proj_1")

    assert res['status'] == 'success'
    tunnels_manager.api.apache.get_http_port.assert_called_once()
    tunnels_manager.api.settings.get_settings.assert_not_called()
    called_cmd = mock_popen.call_args[0][0]
    assert "http://127.0.0.1:8080" in called_cmd

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.run_silent_command')
def test_get_zrok_status_enabled(mock_run, mock_exists, tunnels_manager):
    # Setup
    mock_exists.return_value = True
    
    # Mock return values for version and status
    mock_ver = MagicMock()
    mock_ver.returncode = 0
    mock_ver.stdout = "v2.0.7"
    
    mock_status = MagicMock()
    mock_status.returncode = 0
    mock_status.stdout = "Config:\nEnvironment:\n"
    
    mock_run.side_effect = [mock_ver, mock_status]
    
    # Execute
    res = tunnels_manager.get_zrok_status()
    
    # Assert
    assert res['installed'] is True
    assert res['enabled'] is True
    assert res['version'] == "v2.0.7"
    assert "Environment:" in res['env_status']

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.run_silent_command')
def test_get_zrok_status_disabled(mock_run, mock_exists, tunnels_manager):
    # Setup
    mock_exists.return_value = True
    
    # Mock return values for version and status
    mock_ver = MagicMock()
    mock_ver.returncode = 0
    mock_ver.stdout = "v2.0.7"
    
    mock_status = MagicMock()
    mock_status.returncode = 0
    mock_status.stdout = "Config:\n" # No Environment
    
    mock_run.side_effect = [mock_ver, mock_status]
    
    # Execute
    res = tunnels_manager.get_zrok_status()
    
    # Assert
    assert res['installed'] is True
    assert res['enabled'] is False
    assert res['version'] == "v2.0.7"
    assert res['env_status'] is None

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_success(mock_popen, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    
    mock_proc = MagicMock()
    # Mock stdout for the proc
    mock_proc.stdout = iter([
        "some log\n",
        "\x1b[32maccess your zrok share: https://18hf8.shares.zrok.io\x1b[0m\n",
    ])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc

    # Mock api to not fail
    tunnels_manager.api = MagicMock()

    res = tunnels_manager.start_zrok_share("localhost:3000")

    assert res['status'] == 'success'
    assert res['url'] == 'https://18hf8.shares.zrok.io'

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_uses_fallback_pattern_when_exact_phrase_differs(mock_popen, mock_exists, tunnels_manager):
    """
    Regresi: versi zrok yang berbeda bisa memakai frasa berbeda dari "access your zrok
    share:" -- pola cadangan (URL apa pun yang jelas domain *.zrok.io) harus tetap
    menangkapnya. Lihat docs/known_bugs.md root cause "url_not_found" meski share
    sebenarnya berhasil dibuat di sisi cloud zrok.
    """
    mock_exists.return_value = True
    mock_proc = MagicMock()
    mock_proc.stdout = iter([
        "some unrelated startup log\n",
        "the zrok share is now accessible via https://xyz123.share.zrok.io\n",
    ])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc
    tunnels_manager.api = MagicMock()

    res = tunnels_manager.start_zrok_share("localhost:3000")

    assert res['status'] == 'success'
    assert res['url'] == 'https://xyz123.share.zrok.io'

@patch('core.services.tunnels.ZROK_SHARE_DETECT_TIMEOUT_SECONDS', 0.3)
@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_times_out_and_kills_process_when_url_never_appears(mock_popen, mock_exists, tunnels_manager):
    """
    Kalau stdout zrok tidak pernah memuat URL dalam batas waktu, proses HARUS di-kill
    dan error 'url_not_found' dikembalikan -- bukan menunggu selamanya atau membiarkan
    proses zrok menggantung tanpa pernah di-track di active_shares.
    """
    mock_exists.return_value = True
    mock_proc = MagicMock()
    mock_proc.stdout = iter([
        "just some irrelevant startup noise, never prints a url\n",
    ])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc
    tunnels_manager.api = MagicMock()

    res = tunnels_manager.start_zrok_share("localhost:3000")

    assert res == {"status": "error", "message": "backend.zrok.url_not_found"}
    mock_proc.kill.assert_called_once()
    assert tunnels_manager.active_shares == {}

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_logs_every_raw_line_during_detection_for_diagnostics(mock_popen, mock_exists, tunnels_manager):
    """
    Regresi: dulu baris stdout zrok HANYA di-log ke System Logs SETELAH URL ditemukan --
    kalau deteksi gagal, output asli zrok hilang total tanpa jejak untuk didiagnosis.
    Sekarang setiap baris (termasuk yang tidak match) harus tetap di-log.
    """
    mock_exists.return_value = True
    mock_proc = MagicMock()
    mock_proc.stdout = iter([
        "connecting to zrok control plane...\n",
        "access your zrok share: https://abc.shares.zrok.io\n",
    ])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc
    tunnels_manager.api = MagicMock()

    tunnels_manager.start_zrok_share("localhost:3000")

    tunnels_manager.api.emit_log.assert_any_call(
        "backend.zrok.process_log", "info", {"msg": "connecting to zrok control plane..."}
    )

# ==========================================
# _extract_zrok_public_url -- regresi root cause nyata: zrok v2 mencetak JSON per baris,
# BUKAN teks biasa seperti diasumsikan kode lama. Baris di bawah ini adalah OUTPUT ASLI
# yang diverifikasi langsung dari binary zrok.exe v2.0.7 (`bin/zrok/zrok.exe`) di proyek
# ini, bukan contoh karangan -- lihat docs/known_bugs.md untuk kronologi lengkap.
# ==========================================

REAL_ZROK_V2_JSON_LINE = (
    r'{"time":"2026-10-03T22:44:05.1990113+07:00","level":"INFO",'
    r'"source":{"function":"main.(*sharePublicCommand).shareLocal",'
    r'"file":"/home/runner/work/zrok/zrok/cmd/zrok2/sharePublic.go","line":281},'
    r'"msg":"access your zrok share at the following endpoints:\n 1yiutxunuio0.shares.zrok.io"}'
    + "\n"
)

def test_extract_zrok_public_url_parses_real_v2_json_log_line():
    url = TunnelsManager._extract_zrok_public_url(REAL_ZROK_V2_JSON_LINE)
    assert url == "https://1yiutxunuio0.shares.zrok.io"

def test_extract_zrok_public_url_returns_none_for_unrelated_json_log_line():
    unrelated = r'{"time":"2026-10-03T22:44:00Z","level":"INFO","msg":"starting zrok share"}' + "\n"
    assert TunnelsManager._extract_zrok_public_url(unrelated) is None

def test_extract_zrok_public_url_still_handles_old_plain_text_format_with_scheme():
    old_style = "\x1b[32maccess your zrok share: https://18hf8.shares.zrok.io\x1b[0m\n"
    assert TunnelsManager._extract_zrok_public_url(old_style) == "https://18hf8.shares.zrok.io"

def test_extract_zrok_public_url_returns_none_for_blank_line():
    assert TunnelsManager._extract_zrok_public_url("\n") is None
    assert TunnelsManager._extract_zrok_public_url("") is None

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_succeeds_with_real_zrok_v2_json_output(mock_popen, mock_exists, tunnels_manager):
    """
    Regresi end-to-end: skenario PERSIS yang dilaporkan user -- share vhost VyloServe,
    zrok.exe v2 mencetak JSON, URL publik harus berhasil terdeteksi dan di-trim jadi
    https://<domain> (bukan gagal dengan 'url_not_found' seperti sebelum fix ini).
    """
    mock_exists.return_value = True
    mock_proc = MagicMock()
    mock_proc.stdout = iter([REAL_ZROK_V2_JSON_LINE])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc

    tunnels_manager.api = MagicMock()
    tunnels_manager.api.apache.get_http_port.return_value = 80
    tunnels_manager.api.project._read_projects.return_value = [{"id": "proj_1", "name": "laravel.test"}]

    res = tunnels_manager.start_zrok_share("proj_1")

    assert res['status'] == 'success'
    assert res['url'] == 'https://1yiutxunuio0.shares.zrok.io'
    # ServerAlias harus disuntik ke vhost Apache project ini dengan URL publik yang benar
    tunnels_manager.api.project.update_project.assert_called_once_with(
        {"id": "proj_1", "tunnel_url": "https://1yiutxunuio0.shares.zrok.io"}
    )

# ==========================================
# Enhancement: setiap tahap (instal -> enable -> share -> stop -> uninstall) WAJIB emit_log
# ==========================================

@patch('core.services.tunnels.os.path.exists', return_value=False)
def test_enable_zrok_logs_warning_when_not_installed(mock_exists, tunnels_manager):
    tunnels_manager.enable_zrok("sometoken")
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.not_installed", "warn", None)

@patch('core.services.tunnels.os.path.exists', return_value=True)
@patch('core.services.tunnels.run_silent_command')
def test_disable_zrok_logs_disabling_then_success(mock_run, mock_exists, tunnels_manager):
    mock_run.return_value = MagicMock(returncode=0, stderr="")
    res = tunnels_manager.disable_zrok()
    assert res['status'] == 'success'
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.disabling", "info", None)
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.disable_success", "success", None)

@patch('core.services.tunnels.os.path.exists', return_value=True)
@patch('core.services.tunnels.run_silent_command')
def test_disable_zrok_reports_real_failure_instead_of_always_success(mock_run, mock_exists, tunnels_manager):
    """Regresi: dulu SELALU return sukses tanpa cek returncode sama sekali."""
    mock_run.return_value = MagicMock(returncode=1, stderr="some real zrok error")
    res = tunnels_manager.disable_zrok()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.zrok.disable_failed'
    tunnels_manager.api.emit_log.assert_any_call(
        "backend.zrok.disable_failed", "error", {"err": "some real zrok error"}
    )

def test_uninstall_zrok_logs_uninstalling_before_removing(tunnels_manager):
    with patch('core.services.tunnels.os.path.exists', return_value=False):
        tunnels_manager.uninstall_zrok()
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.uninstalling", "info", None)

@patch('core.services.tunnels.os.path.exists', return_value=True)
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_logs_resolved_target_and_vhost_sync(mock_popen, mock_exists, tunnels_manager):
    mock_proc = MagicMock()
    mock_proc.stdout = iter(["access your zrok share: https://abc.shares.zrok.io\n"])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc

    tunnels_manager.api = MagicMock()
    tunnels_manager.api.apache.get_http_port.return_value = 8080
    tunnels_manager.api.project._read_projects.return_value = [{"id": "proj_1", "name": "My Site"}]

    tunnels_manager.start_zrok_share("proj_1")

    tunnels_manager.api.emit_log.assert_any_call(
        "backend.zrok.resolved_target", "info", {"target": "http://127.0.0.1:8080"}
    )
    tunnels_manager.api.emit_log.assert_any_call(
        "backend.zrok.syncing_vhost", "info", {"url": "https://abc.shares.zrok.io"}
    )

def test_start_zrok_share_logs_project_not_found(tunnels_manager):
    tunnels_manager.api = MagicMock()
    tunnels_manager.api.project._read_projects.return_value = []
    with patch('core.services.tunnels.os.path.exists', return_value=True):
        res = tunnels_manager.start_zrok_share("missing_proj")
    assert res['status'] == 'error'
    tunnels_manager.api.emit_log.assert_any_call("backend.project.project_not_found", "error", None)

def test_stop_zrok_share_logs_share_not_found(tunnels_manager):
    res = tunnels_manager.stop_zrok_share("nonexistent")
    assert res['status'] == 'error'
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.share_not_found", "warn", None)

def test_stop_zrok_share_removes_apache_alias_for_project_target(tunnels_manager):
    """
    Regresi: untuk project_id yang BUKAN "localhost:port" (mis. id project VyloServe
    biasa), stop_zrok_share() sebelumnya menabrak NameError ("target" tidak pernah
    didefinisikan di method ini -- sisa copy-paste dari _resolve_share_target) yang diam-diam
    ditelan oleh except Exception, sehingga alias vhost Apache tidak pernah terhapus walau
    share sudah "berhasil" di-stop dan dihapus dari active_shares.
    """
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    tunnels_manager.active_shares["share_1"] = {"process": mock_proc, "project_id": "proj_a"}

    project = {"id": "proj_a", "name": "Proj A", "tunnel_url": "https://old.zrok.io"}
    tunnels_manager.api.project._read_projects.return_value = [project]

    res = tunnels_manager.stop_zrok_share("share_1")

    assert res == {"status": "success", "message": "backend.zrok.share_stopped"}
    assert "tunnel_url" not in project
    tunnels_manager.api.project._save_projects.assert_called_once_with([project])
    tunnels_manager.api.project.sync_apache_vhosts.assert_called_once()

import urllib.request
import json
import threading

# ==========================================
# install_zrok Tests
# ==========================================

@patch('sys.platform', 'win32')
@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.os.remove')
@patch('core.services.tunnels.os.makedirs')
@patch('core.services.tunnels.urllib.request.urlopen')
@patch('core.services.tunnels.extract_archive')
@patch('glob.glob')
@patch('core.services.tunnels.os.rename')
@patch('builtins.open', new_callable=MagicMock)
def test_install_zrok_success(mock_open, mock_rename, mock_glob, mock_extract, mock_urlopen, mock_makedirs, mock_remove, mock_exists, tunnels_manager):
    # Setup mocks
    mock_exists.return_value = True
    
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps({
        "assets": [{"name": "zrok_windows_amd64.zip", "browser_download_url": "http://fake.url/zrok.zip"}]
    }).encode('utf-8')
    
    mock_bin_response = MagicMock()
    mock_bin_response.info.return_value.get.return_value = "100"
    mock_bin_response.read.side_effect = [b"1234567890", b""] # 10 bytes then EOF
    
    # Context manager returns
    mock_urlopen.return_value.__enter__.side_effect = [mock_json_response, mock_bin_response]
    
    mock_glob.return_value = ["fake_extracted_zrok.exe"]
    
    tunnels_manager.api = MagicMock()
    
    res = tunnels_manager.install_zrok("latest")
    
    assert res['status'] == 'success'
    tunnels_manager.api.emit_progress.assert_any_call(100, "backend.zrok.install_success", None)

@patch('sys.platform', 'linux')
@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.os.remove')
@patch('core.services.tunnels.os.makedirs')
@patch('core.services.tunnels.urllib.request.urlopen')
@patch('core.services.tunnels.extract_archive')
@patch('glob.glob')
@patch('core.services.tunnels.os.rename')
@patch('builtins.open', new_callable=MagicMock)
def test_install_zrok_success_linux(mock_open, mock_rename, mock_glob, mock_extract, mock_urlopen, mock_makedirs, mock_remove, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps({
        "assets": [{"name": "zrok_linux_amd64.tar.gz", "browser_download_url": "http://fake.url/zrok.tar.gz"}]
    }).encode('utf-8')
    
    mock_bin_response = MagicMock()
    mock_bin_response.info.return_value.get.return_value = "100"
    mock_bin_response.read.side_effect = [b"1234567890", b""]
    
    mock_urlopen.return_value.__enter__.side_effect = [mock_json_response, mock_bin_response]
    mock_glob.return_value = ["fake_extracted_zrok"]
    
    tunnels_manager.api = MagicMock()
    
    res = tunnels_manager.install_zrok("latest")
    assert res['status'] == 'success'
    tunnels_manager.api.emit_progress.assert_any_call(100, "backend.zrok.install_success", None)

@patch('core.services.tunnels.urllib.request.urlopen')
def test_install_zrok_release_not_found(mock_urlopen, tunnels_manager):
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps({"assets": []}).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_json_response
    
    res = tunnels_manager.install_zrok("v1.0.0")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.zrok.release_not_found'

@patch('sys.platform', 'win32')
@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.os.makedirs')
@patch('core.services.tunnels.urllib.request.urlopen')
@patch('core.services.tunnels.extract_archive')
@patch('builtins.open', new_callable=MagicMock)
@patch('core.services.tunnels.os.remove')
def test_install_zrok_extract_fail(mock_remove, mock_open, mock_extract, mock_urlopen, mock_makedirs, mock_exists, tunnels_manager):
    mock_exists.return_value = False # Force binary not found at the end
    
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps({
        "assets": [{"name": "zrok_windows_amd64.tar.gz", "browser_download_url": "http://fake.url/zrok.tar.gz"}]
    }).encode('utf-8')
    
    mock_bin_response = MagicMock()
    mock_bin_response.info.return_value.get.return_value = "0"
    mock_bin_response.read.side_effect = [b""]
    
    mock_urlopen.return_value.__enter__.side_effect = [mock_json_response, mock_bin_response]
    
    res = tunnels_manager.install_zrok("latest")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.zrok.extract_failed'

@patch('sys.platform', 'win32')
@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.os.makedirs')
@patch('core.services.tunnels.urllib.request.urlopen')
@patch('core.services.tunnels.extract_archive')
@patch('builtins.open', new_callable=MagicMock)
@patch('core.services.tunnels.os.remove')
@patch('glob.glob')
@patch('core.services.tunnels.os.rename')
@patch('core.services.tunnels.time.sleep')
def test_install_zrok_rename_retry_loop(mock_sleep, mock_rename, mock_glob, mock_remove, mock_open, mock_extract, mock_urlopen, mock_makedirs, mock_exists, tunnels_manager):
    mock_exists.side_effect = [False, False, False, False, True, True, True]
    
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps({
        "assets": [{"name": "zrok_windows_amd64.zip", "browser_download_url": "http://fake.url/zrok.zip"}]
    }).encode('utf-8')
    
    mock_bin_response = MagicMock()
    mock_bin_response.info.return_value.get.return_value = "0"
    mock_bin_response.read.side_effect = [b""]
    
    mock_urlopen.return_value.__enter__.side_effect = [mock_json_response, mock_bin_response]
    mock_glob.return_value = ["fake.exe"]
    
    # Raise exception first time, succeed second time
    mock_rename.side_effect = [OSError("Locked"), None]
    
    res = tunnels_manager.install_zrok("latest")
    assert res['status'] == 'success'
    mock_sleep.assert_called_once()
    assert mock_rename.call_count == 2

@patch('sys.platform', 'win32')
@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.os.makedirs')
@patch('core.services.tunnels.urllib.request.urlopen')
@patch('core.services.tunnels.extract_archive')
@patch('builtins.open', new_callable=MagicMock)
@patch('core.services.tunnels.os.remove')
@patch('glob.glob')
@patch('core.services.tunnels.os.rename')
@patch('core.services.tunnels.time.sleep')
def test_install_zrok_rename_total_failure(mock_sleep, mock_rename, mock_glob, mock_remove, mock_open, mock_extract, mock_urlopen, mock_makedirs, mock_exists, tunnels_manager):
    mock_exists.return_value = False
    
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps({
        "assets": [{"name": "zrok_windows_amd64.zip", "browser_download_url": "http://fake.url/zrok.zip"}]
    }).encode('utf-8')
    
    mock_bin_response = MagicMock()
    mock_bin_response.info.return_value.get.return_value = "0"
    mock_bin_response.read.side_effect = [b""]
    
    mock_urlopen.return_value.__enter__.side_effect = [mock_json_response, mock_bin_response]
    mock_glob.return_value = ["fake.exe"]
    
    # Fail all 10 times
    mock_rename.side_effect = OSError("Locked")
    
    res = tunnels_manager.install_zrok("latest")
    assert res['status'] == 'error'
    assert mock_rename.call_count == 10
    assert mock_sleep.call_count == 10

@patch('core.services.tunnels.TunnelsManager._resolve_zrok_download_url')
def test_install_zrok_unexpected_error(mock_resolve, tunnels_manager):
    mock_resolve.side_effect = Exception("Network failure")
    res = tunnels_manager.install_zrok("latest")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'
    assert res['args']['e'] == 'Network failure'

# ==========================================
# enable_zrok Tests
# ==========================================

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.run_silent_command')
def test_enable_zrok_success_with_logs(mock_run, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    mock_run.return_value = MagicMock(returncode=0, stdout="[32mSuccess Token[0m", stderr="")
    
    tunnels_manager.api = MagicMock()
    res = tunnels_manager.enable_zrok("sometoken")
    
    assert res['status'] == 'success'
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.process_log", "info", {"msg": "Success Token"})
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.enable_success", "success", None)

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.run_silent_command')
def test_enable_zrok_failure_with_logs(mock_run, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="[31mFailed to enable[0m")
    
    tunnels_manager.api = MagicMock()
    res = tunnels_manager.enable_zrok("sometoken")
    
    assert res['status'] == 'error'
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.enable_failed", "error", {"err": "Failed to enable"})

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.run_silent_command')
def test_enable_zrok_unexpected_error(mock_run, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    mock_run.side_effect = Exception("System crash")
    
    res = tunnels_manager.enable_zrok("sometoken")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'

# ==========================================
# Edge Cases & Daemon Threads
# ==========================================

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_zrok_share_unexpected_error(mock_popen, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    mock_popen.side_effect = Exception("Popen failed")
    
    res = tunnels_manager.start_zrok_share("localhost:3000")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.run_silent_command')
def test_disable_zrok_unexpected_error(mock_run, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    mock_run.side_effect = Exception("Run failed")
    
    res = tunnels_manager.disable_zrok()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'

def test_stop_zrok_share_unexpected_error(tunnels_manager):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    mock_proc.kill.side_effect = Exception("Kill failed")
    tunnels_manager.active_shares["share_123"] = {"process": mock_proc, "project_id": "localhost:3000"}
    
    res = tunnels_manager.stop_zrok_share("share_123")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
@patch('core.services.tunnels.threading.Thread')
@patch('queue.Queue.get')
def test_consume_stdout_thread(mock_queue_get, mock_thread, mock_popen, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    
    mock_proc = MagicMock()
    mock_proc.stdout = iter([
        '{"level":"INFO","msg":"some json url"}\n'
    ])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc
    
    mock_queue_get.side_effect = ["INFO: normal log\n", "ERROR: failed log\n", "WARN: some warn\n", " \n", None]
    
    def run_thread_sync(*args, **kwargs):
        target = kwargs.get('target')
        # Only run the consumer thread, ignore the reader thread
        if target and target.__name__ == 'consume_stdout':
            target()
        return MagicMock()
    
    mock_thread.side_effect = run_thread_sync
    tunnels_manager.api = MagicMock()
    
    tunnels_manager.start_zrok_share("localhost:3000")
    
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.process_log", "info", {"msg": "INFO: normal log"})
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.process_error", "error", {"msg": "ERROR: failed log"})
    tunnels_manager.api.emit_log.assert_any_call("backend.zrok.process_error", "error", {"msg": "WARN: some warn"})


# ==========================================
# CLOUDFLARE TESTS
# ==========================================

REAL_CLOUDFLARE_JSON_LINE = "INF |  https://random-words.trycloudflare.com                                                    |"

def test_extract_cloudflare_public_url_parses_real_log_line(tunnels_manager):
    url = tunnels_manager._extract_cloudflare_public_url(REAL_CLOUDFLARE_JSON_LINE)
    assert url == "https://random-words.trycloudflare.com"

def test_extract_cloudflare_public_url_returns_none_for_unrelated_log_line(tunnels_manager):
    unrelated = "INF +--------------------------------------------------------------------------------------------+"
    assert tunnels_manager._extract_cloudflare_public_url(unrelated) is None

@patch('core.services.tunnels.os.path.exists')
@patch('core.services.tunnels.subprocess.Popen')
def test_start_cloudflare_share_success(mock_popen, mock_exists, tunnels_manager):
    mock_exists.return_value = True
    
    mock_proc = MagicMock()
    mock_proc.stdout = iter([
        "INF |  https://random-words.trycloudflare.com  |\n"
    ])
    mock_proc.poll.return_value = None
    mock_popen.return_value = mock_proc

    tunnels_manager.api = MagicMock()

    res = tunnels_manager.start_cloudflare_share("localhost:3000")

    assert res['status'] == 'success'
    assert res['url'] == 'https://random-words.trycloudflare.com'

@patch('sys.platform', 'win32')
@patch('core.services.tunnels.urllib.request.urlopen')
def test_get_available_cloudflare_versions(mock_urlopen, tunnels_manager):
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps([
        {"tag_name": "2024.1.0", "name": "2024.1.0", "assets": [{"name": "cloudflared-windows-amd64.exe"}]}
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_json_response
    
    res = tunnels_manager.get_available_cloudflare_versions()
    assert res['status'] == 'success'
    assert len(res['data']) == 1
    assert res['data'][0]['id'] == "2024.1.0"

@patch('sys.platform', 'linux')
@patch('core.services.tunnels.urllib.request.urlopen')
def test_get_available_cloudflare_versions_linux(mock_urlopen, tunnels_manager):
    mock_json_response = MagicMock()
    mock_json_response.read.return_value = json.dumps([
        {"tag_name": "2024.1.0", "name": "2024.1.0", "assets": [{"name": "cloudflared-linux-amd64"}]}
    ]).encode('utf-8')
    mock_urlopen.return_value.__enter__.return_value = mock_json_response
    
    res = tunnels_manager.get_available_cloudflare_versions()
    assert res['status'] == 'success'
    assert len(res['data']) == 1
    assert res['data'][0]['id'] == "2024.1.0"


# ==========================================
# Tunnel directory & versioning edge cases
# ==========================================

def test_get_tunnel_dir_subdir_found(tunnels_manager):
    with patch('core.services.tunnels.os.path.exists') as mock_exists, \
         patch('core.services.tunnels.os.listdir') as mock_listdir, \
         patch('core.services.tunnels.os.path.isdir') as mock_isdir:
        mock_exists.return_value = True
        mock_listdir.return_value = ['v0.4.42']
        mock_isdir.return_value = True
        
        path = TunnelsManager._get_tunnel_dir(tunnels_manager, 'zrok')
        assert 'v0.4.42' in path

def test_get_tunnel_dir_old_dir_exists(tunnels_manager):
    with patch('core.services.tunnels.os.path.exists') as mock_exists:
        mock_exists.side_effect = lambda p: p.endswith(os.path.join('bin', 'zrok'))
        path = TunnelsManager._get_tunnel_dir(tunnels_manager, 'zrok')
        assert path.endswith(os.path.join('bin', 'zrok'))

def test_get_tunnel_dir_fallback_unknown(tunnels_manager):
    with patch('core.services.tunnels.os.path.exists', return_value=False):
        path = TunnelsManager._get_tunnel_dir(tunnels_manager, 'zrok')
        assert path.endswith('unknown')

def test_get_available_zrok_versions_rate_limit(tunnels_manager):
    import urllib.error
    tunnels_manager.api = MagicMock()
    err = urllib.error.HTTPError("https://api.github.com", 403, "rate limit", {}, None)
    with patch.object(tunnels_manager, '_fetch_github_api', side_effect=err):
        res = tunnels_manager.get_available_zrok_versions()
        assert res['status'] == 'success'
        assert res['data'][0]['id'] == 'latest'

def test_get_available_zrok_versions_unexpected_error(tunnels_manager):
    with patch.object(tunnels_manager, '_fetch_github_api', side_effect=RuntimeError("boom")):
        res = tunnels_manager.get_available_zrok_versions()
        assert res['status'] == 'error'
        assert res['message'] == 'backend.error.unexpected'

def test_read_zrok_version_non_zero_or_no_version(tunnels_manager):
    with patch('core.services.tunnels.run_silent_command') as mock_cmd:
        mock_cmd.return_value = MagicMock(returncode=1, stdout="")
        assert tunnels_manager._read_zrok_version() is None
        
        mock_cmd.return_value = MagicMock(returncode=0, stdout="some other output\nno version line")
        assert tunnels_manager._read_zrok_version() is None

def test_list_active_shares_running_process(tunnels_manager):
    proc = MagicMock()
    proc.poll.return_value = None
    tunnels_manager.active_shares = {
        "s1": {"process": proc, "project_id": "p1", "url": "https://test.zrok"}
    }
    shares = tunnels_manager._list_active_shares()
    assert len(shares) == 1
    assert shares[0]['id'] == "s1"

def test_resolve_zrok_download_url_variants(tunnels_manager):
    with patch('core.services.tunnels.urllib.request.urlopen') as mock_urlopen:
        mock_urlopen.side_effect = Exception("network down")
        url, ver = tunnels_manager._resolve_zrok_download_url("latest")
        assert ver == "v0.4.42"

    with patch('core.services.tunnels.urllib.request.urlopen') as mock_urlopen:
        mock_resp = MagicMock()
        mock_urlopen.side_effect = [Exception("API error"), mock_resp]
        url, ver = tunnels_manager._resolve_zrok_download_url("v0.4.42")
        assert url is not None
        assert "v0.4.42" in url

    with patch('core.services.tunnels.urllib.request.urlopen', side_effect=Exception("All fail")):
        url, ver = tunnels_manager._resolve_zrok_download_url("v0.4.42")
        assert url is None

# ==========================================
# Cloudflare Status, Install & Uninstall
# ==========================================

def test_get_cloudflare_status_not_installed(tunnels_manager):
    with patch('core.services.tunnels.os.path.exists', return_value=False):
        res = tunnels_manager.get_cloudflare_status()
        assert res['installed'] is False
        assert res['version'] is None
        assert res['active_shares'] == []

def test_get_cloudflare_status_installed_with_shares(tunnels_manager):
    proc = MagicMock()
    proc.poll.return_value = None
    tunnels_manager.active_cloudflare_shares = {
        "cf_1": {"process": proc, "project_id": "proj_1", "url": "https://cf.trycloudflare.com"}
    }
    with patch('core.services.tunnels.os.path.exists', return_value=True), \
         patch.object(tunnels_manager, '_read_cloudflare_version', return_value="2024.1.0"):
        res = tunnels_manager.get_cloudflare_status()
        assert res['installed'] is True
        assert res['version'] == "2024.1.0"
        assert len(res['active_shares']) == 1

def test_read_cloudflare_version_scenarios(tunnels_manager):
    with patch('core.services.tunnels.run_silent_command') as mock_cmd:
        mock_cmd.return_value = MagicMock(returncode=1, stdout="")
        assert tunnels_manager._read_cloudflare_version() is None

        mock_cmd.return_value = MagicMock(returncode=0, stdout="cloudflared build info without ver")
        assert tunnels_manager._read_cloudflare_version() is None

        mock_cmd.return_value = MagicMock(returncode=0, stdout="cloudflared version 2024.2.0 (built 2024-02-01)")
        assert tunnels_manager._read_cloudflare_version() == "2024.2.0"

def test_resolve_cloudflare_download_url_variants(tunnels_manager):
    with patch('sys.platform', 'win32'):
        with patch('core.services.tunnels.urllib.request.urlopen', side_effect=Exception("timeout")):
            url, ver = tunnels_manager._resolve_cloudflare_download_url("latest")
            assert url == "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
            assert ver == "latest"

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "assets": [{"name": "cloudflared-windows-amd64.exe", "browser_download_url": "https://example.com/cf.exe"}]
        }).encode('utf-8')
        with patch('core.services.tunnels.urllib.request.urlopen') as mock_open:
            mock_open.return_value.__enter__.return_value = mock_resp
            url, ver = tunnels_manager._resolve_cloudflare_download_url("2024.2.0")
            assert url == "https://example.com/cf.exe"
            assert ver == "2024.2.0"

    with patch('sys.platform', 'linux'):
        with patch('core.services.tunnels.urllib.request.urlopen', side_effect=Exception("timeout")):
            url, ver = tunnels_manager._resolve_cloudflare_download_url("latest")
            assert url == "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
            assert ver == "latest"

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({
            "assets": [{"name": "cloudflared-linux-amd64", "browser_download_url": "https://example.com/cf-linux"}]
        }).encode('utf-8')
        with patch('core.services.tunnels.urllib.request.urlopen') as mock_open:
            mock_open.return_value.__enter__.return_value = mock_resp
            url, ver = tunnels_manager._resolve_cloudflare_download_url("2024.2.0")
            assert url == "https://example.com/cf-linux"
            assert ver == "2024.2.0"

    mock_resp_empty = MagicMock()
    mock_resp_empty.read.return_value = json.dumps({"assets": []}).encode('utf-8')
    with patch('core.services.tunnels.urllib.request.urlopen') as mock_open:
        mock_open.return_value.__enter__.return_value = mock_resp_empty
        url, ver = tunnels_manager._resolve_cloudflare_download_url("2024.2.0")
        assert url is None

    with patch('core.services.tunnels.urllib.request.urlopen', side_effect=Exception("error")):
        url, ver = tunnels_manager._resolve_cloudflare_download_url("2024.2.0")
        assert url is None

def test_install_cloudflare_release_not_found(tunnels_manager):
    with patch.object(tunnels_manager, '_resolve_cloudflare_download_url', return_value=(None, "2024.1.0")):
        res = tunnels_manager.install_cloudflare("2024.1.0")
        assert res['status'] == 'error'
        assert res['message'] == "backend.cloudflare.release_not_found"

def test_install_cloudflare_success(tunnels_manager):
    mock_resp = MagicMock()
    mock_resp.info.return_value.get.return_value = "16"
    mock_resp.read.side_effect = [b"chunk1_8b", b"chunk2_8b", b""]
    with patch.object(tunnels_manager, '_resolve_cloudflare_download_url', return_value=("https://example.com/cf.exe", "2024.1.0")), \
         patch('core.services.tunnels.urllib.request.urlopen') as mock_urlopen, \
         patch('core.services.tunnels.open', MagicMock()):
        mock_urlopen.return_value.__enter__.return_value = mock_resp
        res = tunnels_manager.install_cloudflare("2024.1.0")
        assert res['status'] == 'success'
        assert res['message'] == "backend.cloudflare.install_success"

def test_install_cloudflare_exception(tunnels_manager):
    with patch.object(tunnels_manager, '_resolve_cloudflare_download_url', side_effect=RuntimeError("disk full")):
        res = tunnels_manager.install_cloudflare()
        assert res['status'] == 'error'
        assert res['message'] == "backend.error.unexpected"

def test_uninstall_cloudflare_success_and_exception(tunnels_manager):
    tunnels_manager.active_cloudflare_shares = {"cf_1": {}}
    with patch.object(tunnels_manager, 'stop_cloudflare_share') as mock_stop, \
         patch.object(tunnels_manager, '_clear_engine') as mock_clear:
        res = tunnels_manager.uninstall_cloudflare()
        assert res['status'] == 'success'
        mock_stop.assert_called_once_with("cf_1")
        mock_clear.assert_called_once_with("cloudflared")

    with patch.object(tunnels_manager, '_clear_engine', side_effect=RuntimeError("rm fail")):
        res = tunnels_manager.uninstall_cloudflare()
        assert res['status'] == 'error'

def test_start_cloudflare_share_not_installed_or_invalid_target(tunnels_manager):
    with patch('core.services.tunnels.os.path.exists', return_value=False):
        res = tunnels_manager.start_cloudflare_share("localhost:3000")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.cloudflare.not_installed'

    with patch('core.services.tunnels.os.path.exists', return_value=True), \
         patch.object(tunnels_manager, '_resolve_share_target', return_value=None):
        res = tunnels_manager.start_cloudflare_share("invalid_project")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.project.project_not_found'

def test_start_cloudflare_share_timeout_and_unexpected_error(tunnels_manager):
    with patch('core.services.tunnels.os.path.exists', return_value=True), \
         patch.object(tunnels_manager, '_resolve_share_target', return_value="localhost:3000"), \
         patch('core.services.tunnels.subprocess.Popen') as mock_popen, \
         patch.object(tunnels_manager, '_wait_for_cloudflare_url', return_value=(None, False)):
        mock_proc = MagicMock()
        mock_popen.return_value = mock_proc
        res = tunnels_manager.start_cloudflare_share("localhost:3000")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.cloudflare.url_not_found'
        mock_proc.kill.assert_called_once()

    with patch('core.services.tunnels.os.path.exists', side_effect=RuntimeError("popen fail")):
        res = tunnels_manager.start_cloudflare_share("localhost:3000")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.error.unexpected'

def test_stop_cloudflare_share_scenarios(tunnels_manager):
    res = tunnels_manager.stop_cloudflare_share("non_existent")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.cloudflare.share_not_found'

    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    tunnels_manager.active_cloudflare_shares = {
        "cf_1": {"process": mock_proc, "project_id": "proj_x", "url": "https://cf.url"}
    }
    mock_project_mgr = MagicMock()
    mock_project_mgr._read_projects.return_value = [{"id": "proj_x", "tunnel_url": "https://cf.url"}]
    tunnels_manager.api = MagicMock(project=mock_project_mgr)

    with patch.object(tunnels_manager, '_is_localhost_target', return_value=False):
        res = tunnels_manager.stop_cloudflare_share("cf_1")
        assert res['status'] == 'success'
        mock_proc.kill.assert_called_once()
        mock_project_mgr._save_projects.assert_called_once()
        mock_project_mgr.sync_apache_vhosts.assert_called_once()

    with patch.object(tunnels_manager, '_is_localhost_target', side_effect=RuntimeError("sync fail")):
        tunnels_manager.active_cloudflare_shares = {"cf_2": {"process": None, "project_id": "proj_err"}}
        res = tunnels_manager.stop_cloudflare_share("cf_2")
        assert res['status'] == 'error'

def test_consume_cloudflare_stdout_logging(tunnels_manager):
    import queue
    q = queue.Queue()
    q.put("INFO: normal cloudflare output")
    q.put("ERR: connection failed")
    q.put(None)
    tunnels_manager.api = MagicMock()
    tunnels_manager._consume_cloudflare_stdout(q, stdout_closed=False)
    tunnels_manager.api.emit_log.assert_any_call("backend.cloudflare.process_log", "info", {"msg": "INFO: normal cloudflare output"})
    tunnels_manager.api.emit_log.assert_any_call("backend.cloudflare.process_error", "error", {"msg": "ERR: connection failed"})


def test_install_zrok_cancelled(tunnels_manager):
    from core.utils.cancellation import OperationCancelledError
    with patch.object(tunnels_manager, '_resolve_zrok_download_url', return_value=("http://fake.url/zrok.zip", "v0.4.42")), \
         patch.object(tunnels_manager, '_download_zrok_archive', side_effect=OperationCancelledError("Cancelled")):
        res = tunnels_manager.install_zrok()
        assert res["status"] == "cancelled"
        assert res["message"] == "backend.tunnels.install_cancelled"


def test_install_cloudflare_cancelled(tunnels_manager):
    from core.utils.cancellation import InstallationManager
    token = InstallationManager.get_token("tunnels")
    token.cancel()
    with patch.object(tunnels_manager, '_resolve_cloudflare_download_url', return_value=("http://url", "2024.1.0")):
        res = tunnels_manager.install_cloudflare()
        assert res["status"] == "cancelled"
        assert res["message"] == "backend.tunnels.install_cancelled"


def test_start_cloudflare_share_syncs_apache_alias_for_project_target(tunnels_manager):
    mock_proc = MagicMock()
    mock_proc.stdout = iter(["INF |  https://proj-tunnel.trycloudflare.com  |\n"])
    mock_proc.poll.return_value = None

    tunnels_manager.api = MagicMock()
    tunnels_manager.api.apache.get_http_port.return_value = 8080
    tunnels_manager.api.project._read_projects.return_value = [{"id": "proj_cf", "name": "CF Site"}]

    with patch('core.services.tunnels.os.path.exists', return_value=True), \
         patch('core.services.tunnels.subprocess.Popen', return_value=mock_proc) as mock_popen:
        res = tunnels_manager.start_cloudflare_share("proj_cf")

    assert res["status"] == "success"
    assert res["url"] == "https://proj-tunnel.trycloudflare.com"
    called_cmd = mock_popen.call_args[0][0]
    assert called_cmd == [tunnels_manager.cloudflared_exe, "tunnel", "--url", "http://127.0.0.1:8080"]
    tunnels_manager.api.project.update_project.assert_called_once_with(
        {"id": "proj_cf", "tunnel_url": "https://proj-tunnel.trycloudflare.com"}
    )


def test_list_active_provider_shares_excludes_exited_processes(tunnels_manager):
    alive_proc = MagicMock()
    alive_proc.poll.return_value = None
    dead_proc = MagicMock()
    dead_proc.poll.return_value = 0

    shares = {
        "s_alive": {"process": alive_proc, "project_id": "p1", "url": "https://a.trycloudflare.com"},
        "s_dead": {"process": dead_proc, "project_id": "p2", "url": "https://b.trycloudflare.com"},
    }
    res = tunnels_manager._list_active_provider_shares(shares)
    assert res == [{"id": "s_alive", "project_id": "p1", "url": "https://a.trycloudflare.com"}]


