import os
import pytest
from unittest.mock import patch, MagicMock

from core.services.dashboard import DashboardManager

@pytest.fixture
def dashboard_manager(mock_api, tmp_path):
    """Fixture to create a DashboardManager instance with a temporary root directory."""
    with patch('core.services.dashboard.get_project_root', return_value=str(tmp_path)):
        manager = DashboardManager(mock_api)
        os.makedirs(manager.data_dir, exist_ok=True)
        return manager

def test_get_dashboard_default(dashboard_manager):
    """Test get_config when the dashboard settings file does not exist."""
    res = dashboard_manager.get_config()
    assert res['status'] == 'success'
    assert res['data']['apache'] is True
    assert res['data']['database'] is False
    assert res['data']['selected_php'] == []

def test_save_and_get_dashboard(dashboard_manager):
    """Test saving dashboard config and then retrieving it."""
    custom_config = {
        "apache": False,
        "database": True,
        "selected_php": ["php_8_2"],
        "selected_database": ["mysql_8_0"]
    }
    res_save = dashboard_manager.save_config(custom_config)
    assert res_save['status'] == 'success'
    
    res_get = dashboard_manager.get_config()
    assert res_get['status'] == 'success'
    assert res_get['data']['apache'] is False
    assert res_get['data']['database'] is True
    assert "php_8_2" in res_get['data']['selected_php']

@patch('core.services.dashboard.write_json')
def test_save_dashboard_error(mock_write_json, dashboard_manager, mock_api):
    """Test save_config when write_json fails."""
    mock_write_json.return_value = False
    
    res = dashboard_manager.save_config({"apache": True})
    assert res['status'] == 'error'
    assert res['message'] == 'backend.dashboard.save_failed'
    assert "diblokir oleh OS" in res['args']['e']

    mock_api.emit_log.assert_called_once_with("backend.dashboard.save_failed", "error", {"e": "Proses penulisan diblokir oleh OS."})

@patch('core.services.dashboard.read_json')
def test_get_dashboard_exception(mock_read_json, dashboard_manager, mock_api):
    """Test get_config when an unexpected exception occurs."""
    mock_read_json.side_effect = Exception("Disk failure")
    
    res = dashboard_manager.get_config()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.dashboard.read_failed'
    assert res['args'] == {"e": "Disk failure"}

    mock_api.emit_log.assert_called_once_with("backend.dashboard.read_failed", "error", {"e": "Disk failure"})


def test_get_summary_happy_path(dashboard_manager, mock_api):
    """Test get_summary aggregates all subsystems and detects non-VyloServe vital port conflicts."""
    mock_api.port_manager.get_listening_ports.return_value = {
        "status": "success",
        "data": [
            {"port": 80, "protocol": "TCP", "process_name": "nginx.exe", "is_vylo_managed": False},
            {"port": 443, "protocol": "TCP", "process_name": "httpd.exe", "is_vylo_managed": True},
            {"port": 3306, "protocol": "TCP", "process_name": "mysqld.exe", "is_vylo_managed": False},
            {"port": 8080, "protocol": "TCP", "process_name": "node.exe", "is_vylo_managed": False},
        ],
    }
    mock_api.ssl.is_ca_installed.return_value = False
    mock_api.project.get_projects.return_value = {
        "status": "success",
        "data": [{"id": "1"}, {"id": "2"}, {"id": "3"}],
    }
    mock_api.tunnels.get_zrok_status.return_value = {
        "installed": True,
        "active_shares": [{"id": "z1"}],
    }
    mock_api.tunnels.get_cloudflare_status.return_value = {
        "installed": True,
        "active_shares": [{"id": "c1"}, {"id": "c2"}],
    }
    mock_api.mail_sandbox.get_status.return_value = {
        "status": "success",
        "unread_count": 5,
    }
    mock_api.webhook_inspector.get_status.return_value = {
        "status": "success",
        "total_captured": 12,
    }

    res = dashboard_manager.get_summary()

    assert res == {
        "status": "success",
        "data": {
            "ports": {
                "total_listening": 4,
                "conflicts": [
                    {"port": 80, "process_name": "nginx.exe"},
                    {"port": 3306, "process_name": "mysqld.exe"},
                ],
            },
            "ssl": {"ca_installed": False},
            "projects_count": 3,
            "tunnels": {"active_count": 3},
            "mail": {"unread_count": 5},
            "webhooks": {"event_count": 12},
        },
    }


def test_get_summary_partial_subsystem_failure(dashboard_manager, mock_api):
    """Test get_summary degrades gracefully when port_manager fails while other subsystems succeed."""
    mock_api.port_manager.get_listening_ports.side_effect = RuntimeError("port scan failed")
    mock_api.ssl.is_ca_installed.return_value = True
    mock_api.project.get_projects.return_value = {"status": "success", "data": [{"id": "p1"}]}
    mock_api.tunnels.get_zrok_status.side_effect = RuntimeError("zrok failed")
    mock_api.tunnels.get_cloudflare_status.return_value = {"active_shares": [{"id": "c1"}]}
    mock_api.mail_sandbox.get_status.return_value = {"status": "success", "unread_count": 2}
    mock_api.webhook_inspector.get_status.return_value = {"status": "success", "total_captured": 4}

    res = dashboard_manager.get_summary()

    assert res == {
        "status": "success",
        "data": {
            "ports": {"total_listening": 0, "conflicts": []},
            "ssl": {"ca_installed": True},
            "projects_count": 1,
            "tunnels": {"active_count": 1},
            "mail": {"unread_count": 2},
            "webhooks": {"event_count": 4},
        },
    }


def test_get_summary_all_subsystems_fail_returns_safe_defaults(dashboard_manager, mock_api):
    """Test get_summary returns safe zero/empty defaults when every subsystem raises or returns errors."""
    mock_api.port_manager.get_listening_ports.return_value = {"status": "error"}
    mock_api.ssl.is_ca_installed.side_effect = OSError("certutil failed")
    mock_api.project.get_projects.side_effect = ValueError("corrupt projects")
    mock_api.tunnels.get_zrok_status.side_effect = RuntimeError("zrok down")
    mock_api.tunnels.get_cloudflare_status.side_effect = RuntimeError("cf down")
    mock_api.mail_sandbox.get_status.side_effect = RuntimeError("mail down")
    mock_api.webhook_inspector.get_status.return_value = None

    res = dashboard_manager.get_summary()

    assert res == {
        "status": "success",
        "data": {
            "ports": {"total_listening": 0, "conflicts": []},
            "ssl": {"ca_installed": False},
            "projects_count": 0,
            "tunnels": {"active_count": 0},
            "mail": {"unread_count": 0},
            "webhooks": {"event_count": 0},
        },
    }


@pytest.fixture
def patched_api():
    from core.api import Api
    with patch('core.api.PhpManager'), \
         patch('core.api.ApacheManager'), \
         patch('core.api.ProjectManager'), \
         patch('core.api.SslManager'), \
         patch('core.api.DashboardManager'), \
         patch('core.api.DatabaseManager'), \
         patch('core.api.RuntimesManager'), \
         patch('core.api.GitManager'), \
         patch('core.api.GitLabManager'), \
         patch('core.api.SettingsManager'), \
         patch('core.api.HealthManager'):
        yield Api()


def test_api_get_dashboard_summary_delegates(patched_api):
    """Test Api.get_dashboard_summary delegates to DashboardManager.get_summary."""
    expected = {"status": "success", "data": {"projects_count": 2}}
    patched_api.dashboard.get_summary.return_value = expected

    res = patched_api.get_dashboard_summary()

    patched_api.dashboard.get_summary.assert_called_once_with()
    assert res == expected


@patch('core.api.get_project_root', return_value='/fake/root')
@patch('core.api.psutil')
def test_api_get_all_services_status_extended_hardware_metrics(mock_psutil, mock_root, patched_api):
    """Test Api.get_all_services_status includes RAM GB and disk usage metrics."""
    gb = 1024 ** 3
    mock_psutil.cpu_percent.return_value = 33.6
    mock_psutil.virtual_memory.return_value = MagicMock(
        percent=50.0,
        used=8 * gb,
        total=16 * gb,
    )
    mock_psutil.disk_usage.return_value = MagicMock(
        percent=62.5,
        free=75 * gb,
        total=200 * gb,
    )
    patched_api.apache.check_is_running.return_value = True
    patched_api.php.check_is_running.return_value = False
    patched_api.database.check_is_running.return_value = True

    res = patched_api.get_all_services_status()

    mock_psutil.disk_usage.assert_called_once_with('/fake/root')
    assert res["apache"] is True
    assert res["php"] is False
    assert res["database"] is True
    assert res["cpu_load"] == 34
    assert res["ram_usage"] == 50.0
    assert res["ram_used_gb"] == 8.0
    assert res["ram_total_gb"] == 16.0
    assert res["disk_usage"] == 62.5
    assert res["disk_free_gb"] == 75.0
    assert res["disk_total_gb"] == 200.0
    assert isinstance(res["ram_used_gb"], float)
    assert isinstance(res["disk_usage"], float)


@patch('core.api.get_project_root', return_value='/fake/root')
@patch('core.api.psutil')
def test_api_get_all_services_status_disk_usage_failure_fallback(mock_psutil, mock_root, patched_api):
    """Test Api.get_all_services_status falls back to 0.0 when psutil.disk_usage fails."""
    gb = 1024 ** 3
    mock_psutil.cpu_percent.return_value = 10.0
    mock_psutil.virtual_memory.return_value = MagicMock(
        percent=25.0,
        used=4 * gb,
        total=16 * gb,
    )
    mock_psutil.disk_usage.side_effect = OSError("disk unavailable")
    patched_api.apache.check_is_running.return_value = False
    patched_api.php.check_is_running.return_value = False
    patched_api.database.check_is_running.return_value = False

    res = patched_api.get_all_services_status()

    assert res["ram_used_gb"] == 4.0
    assert res["ram_total_gb"] == 16.0
    assert res["disk_usage"] == 0.0
    assert res["disk_free_gb"] == 0.0
    assert res["disk_total_gb"] == 0.0


def test_get_summary_deduplicates_and_normalizes_port_conflicts(dashboard_manager, mock_api):
    """Test _collect_port_summary deduplicates conflicts by (port, process_name) and normalizes entries."""
    mock_api.port_manager.get_listening_ports.return_value = {
        "status": "success",
        "data": [
            {"port": 80, "protocol": "TCP", "pid": 100, "process_name": "nginx.exe", "is_vylo_managed": False},
            {"port": 80, "protocol": "TCP6", "pid": 101, "process_name": "nginx.exe", "is_vylo_managed": False},
            {"port": 80, "protocol": "TCP", "pid": 102, "process_name": "caddy.exe", "is_vylo_managed": False},
            {"port": 443, "protocol": "TCP", "pid": 103, "is_vylo_managed": False},
        ],
    }

    port_summary = dashboard_manager._collect_port_summary()

    assert port_summary == {
        "total_listening": 4,
        "conflicts": [
            {"port": 80, "process_name": "nginx.exe"},
            {"port": 80, "process_name": "caddy.exe"},
            {"port": 443, "process_name": ""},
        ],
    }


def test_get_summary_prefers_get_active_tunnel_count(dashboard_manager, mock_api):
    """Test _collect_tunnels_count uses get_active_tunnel_count without invoking CLI status subprocesses."""
    mock_api.tunnels.get_active_tunnel_count.return_value = 3

    count = dashboard_manager._collect_tunnels_count()

    assert count == 3
    mock_api.tunnels.get_active_tunnel_count.assert_called_once_with()
    mock_api.tunnels.get_zrok_status.assert_not_called()
    mock_api.tunnels.get_cloudflare_status.assert_not_called()


def test_tunnels_manager_get_active_tunnel_count_and_missing_attrs():
    """Test TunnelsManager.get_active_tunnel_count counts both maps and tolerates missing attributes."""
    from core.services.tunnels import TunnelsManager

    instance = TunnelsManager.__new__(TunnelsManager)
    assert instance.get_active_tunnel_count() == 0

    instance.active_shares = {"z1": {"url": "https://a"}, "z2": {"url": "https://b"}}
    instance.active_cloudflare_shares = {"c1": {"url": "https://c"}}
    assert instance.get_active_tunnel_count() == 3


@patch('core.services.dashboard.time.monotonic')
def test_collect_ssl_summary_uses_60s_ttl_cache(mock_monotonic, dashboard_manager, mock_api):
    """Test _collect_ssl_summary caches CA status for 60 seconds and refreshes after expiry."""
    mock_api.ssl.is_ca_installed.side_effect = [True, False]
    mock_monotonic.side_effect = [100.0, 130.0, 160.0]

    assert dashboard_manager._collect_ssl_summary() == {"ca_installed": True}
    assert dashboard_manager._collect_ssl_summary() == {"ca_installed": True}
    assert mock_api.ssl.is_ca_installed.call_count == 1

    assert dashboard_manager._collect_ssl_summary() == {"ca_installed": False}
    assert mock_api.ssl.is_ca_installed.call_count == 2


@patch('core.api.get_project_root', return_value='/fake/root')
@patch('core.api.psutil')
def test_api_get_all_services_status_clamps_out_of_range_and_guards_errors(mock_psutil, mock_root, patched_api):
    """Test Api.get_all_services_status clamps ram_usage/disk_usage/cpu_load and handles psutil failures."""
    mock_psutil.cpu_percent.return_value = 142.0
    mock_psutil.virtual_memory.return_value = MagicMock(percent=125.5, used=0, total=0)
    mock_psutil.disk_usage.return_value = MagicMock(percent=-12.3, free=0, total=0)
    patched_api.apache.check_is_running.return_value = False
    patched_api.php.check_is_running.return_value = False
    patched_api.database.check_is_running.return_value = False

    res = patched_api.get_all_services_status()
    assert res["cpu_load"] == 100
    assert res["ram_usage"] == 100.0
    assert res["disk_usage"] == 0.0

    patched_api._last_cpu_ts = 0.0
    mock_psutil.cpu_percent.side_effect = RuntimeError("cpu fail")
    mock_psutil.virtual_memory.side_effect = RuntimeError("vm fail")
    mock_psutil.disk_usage.return_value = MagicMock(percent=float('nan'), free=0, total=0)

    res_err = patched_api.get_all_services_status()
    assert res_err["cpu_load"] == 0
    assert res_err["ram_usage"] == 0.0
    assert res_err["disk_usage"] == 0.0
