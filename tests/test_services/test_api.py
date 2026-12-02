import json
import sys
import pytest
from unittest.mock import MagicMock, patch
from core.api import Api

@pytest.fixture
def api_instance():
    # Patch all the manager instantiations in Api.__init__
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
        api = Api()
        yield api

def test_api_manager_aliases(api_instance):
    """Memastikan alias property pada Api instance mereferensikan instance manager yang benar."""
    assert api_instance.settings_manager is api_instance.settings
    assert api_instance.runtimes is api_instance.runtimes_manager
    assert api_instance.git is api_instance.git_manager
    assert api_instance.mail is api_instance.mail_sandbox
    assert api_instance.webhook is api_instance.webhook_inspector

def test_set_notification_icon_stores_the_path(api_instance):
    api_instance.set_notification_icon("C:\\fake\\icons-nobg.png")
    assert api_instance._notification_icon_path == "C:\\fake\\icons-nobg.png"

def test_set_window_and_emitters(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)
    assert api_instance._window == mock_window
    
    api_instance.emit_log("test log", "info")
    mock_window.evaluate_js.assert_called_once()
    assert "test log" in mock_window.evaluate_js.call_args[0][0]
    
    api_instance.emit_progress(50, "test progress")
    assert mock_window.evaluate_js.call_count == 2
    assert "test progress" in mock_window.evaluate_js.call_args[0][0]

def test_emit_log_source_override_bypasses_auto_detection(api_instance):
    """
    source_override dipakai pemanggil (mis. ApacheManager.tail_new_logs()) yang perlu
    label kategori BERBEDA dari nama class-nya sendiri, supaya baris dari file log bisa
    difilter terpisah dari pesan sistem biasa di modal "System Logs".
    """
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    class FakeApacheManager:
        def __init__(self, api):
            self.api = api

        def do_tail(self):
            self.api.emit_log("[error] boom", "error", {}, source_override='ApacheFileLog')

    FakeApacheManager(api_instance).do_tail()

    payload = mock_window.evaluate_js.call_args[0][0]
    assert '"source": "ApacheFileLog"' in payload

def test_emit_events_include_caller_source(api_instance):
    """
    emit_log()/emit_progress() harus otomatis menyertakan nama class pemanggil
    sebagai field 'source' di payload JSON, agar frontend bisa memfilter event
    'vylo_progress'/'vylo_log' per modul dan tidak "bocor" ke halaman lain yang
    kebetulan mounted bersamaan (lihat docs/known_bugs.md #7).
    """
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    class FakeApacheManager:
        """Meniru pola nyata: service memanggil self.api.emit_progress(...)."""
        def __init__(self, api):
            self.api = api

        def do_install_step(self):
            self.api.emit_progress(50, "working")

    FakeApacheManager(api_instance).do_install_step()

    payload = mock_window.evaluate_js.call_args[0][0]
    assert '"source": "FakeApacheManager"' in payload

def test_emit_events_source_is_null_when_called_without_wrapping_class(api_instance):
    """Panggilan langsung (bukan dari dalam method sebuah class) tidak boleh crash; source jadi null."""
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance.emit_log("pesan langsung")

    payload = mock_window.evaluate_js.call_args[0][0]
    assert '"source": null' in payload

def test_emit_events_suppressed_when_shutting_down(api_instance):
    """
    Saat aplikasi sedang shutdown (_is_shutting_down=True), emit_log, emit_progress,
    emit_window_state, dan emit_ai_chunk tidak boleh memanggil evaluate_js (mencegah deadlock).
    """
    mock_window = MagicMock()
    api_instance.set_window(mock_window)
    api_instance.set_shutting_down()
    assert api_instance._is_shutting_down is True

    api_instance.emit_log("some message")
    api_instance.emit_progress(50, "some progress")
    api_instance.emit_window_state(hidden=True)
    api_instance.emit_ai_chunk(chunk="test", is_done=True)

    mock_window.evaluate_js.assert_not_called()

def test_project_endpoints_fallback_when_project_module_not_loaded(api_instance):
    """
    Regression test: PROJECT_NOT_LOADED_MSG sebelumnya direferensikan di beberapa
    fallback branch tapi tidak pernah didefinisikan (NameError laten jika
    self.project pernah tidak ter-set). Lihat docs/known_bugs.md #11.
    """
    from core.api import PROJECT_NOT_LOADED_MSG
    del api_instance.project

    expected = {"status": "error", "message": PROJECT_NOT_LOADED_MSG}
    assert api_instance.get_projects() == expected
    assert api_instance.delete_project("id") == expected
    assert api_instance.retry_sync_host("id") == expected
    assert api_instance.open_in_explorer("path") == expected
    assert api_instance.update_project({"id": "1"}) == expected
    assert api_instance.send_project_cli_input("data") == expected
    assert api_instance.resize_project_cli(80, 24) == expected
    assert api_instance.cancel_project_install() == expected

def test_test_connection(api_instance):
    res = api_instance.test_connection("ping")
    assert res['status'] == "success"

def test_start_stop_service(api_instance):
    api_instance.start_service("apache")
    api_instance.apache.start_server.assert_called_once()
    
    api_instance.start_service("php")
    api_instance.php.start_all.assert_called_once()
    
    api_instance.start_service("database")
    api_instance.database.start_all.assert_called_once()
    
    api_instance.stop_service("apache")
    api_instance.apache.stop_server.assert_called_once()
    
    api_instance.stop_service("php")
    api_instance.php.stop_all.assert_called_once()
    
    api_instance.stop_service("database")
    api_instance.database.stop_all.assert_called_once()

# ==========================================
# start_log_watcher / stop_log_watcher (System Logs auto-tail file log Apache/Database)
# ==========================================

@patch('core.api.threading.Thread')
def test_start_log_watcher_starts_a_daemon_thread(mock_thread_cls, api_instance):
    mock_thread_instance = MagicMock()
    mock_thread_cls.return_value = mock_thread_instance

    api_instance.start_log_watcher(interval=2.0)

    mock_thread_cls.assert_called_once()
    assert mock_thread_cls.call_args.kwargs.get('daemon') is True
    mock_thread_instance.start.assert_called_once()

@patch('core.api.threading.Thread')
def test_start_log_watcher_does_not_start_a_second_thread_when_already_running(mock_thread_cls, api_instance):
    mock_thread_instance = MagicMock()
    mock_thread_instance.is_alive.return_value = True
    mock_thread_cls.return_value = mock_thread_instance

    api_instance.start_log_watcher()
    api_instance.start_log_watcher()

    mock_thread_cls.assert_called_once()

@patch('core.api.threading.Thread')
def test_log_watcher_loop_polls_apache_and_database_once_per_iteration(mock_thread_cls, api_instance):
    api_instance.start_log_watcher(interval=5)
    loop_fn = mock_thread_cls.call_args.kwargs['target']

    # Jalankan body loop persis SEKALI dengan mengontrol is_set() secara manual,
    # tanpa perlu threading/sleep sungguhan agar test deterministik.
    with patch.object(api_instance._log_watcher_stop, 'is_set', side_effect=[False, True]):
        with patch.object(api_instance._log_watcher_stop, 'wait') as mock_wait:
            loop_fn()

    api_instance.apache.tail_new_logs.assert_called_once()
    api_instance.database.tail_new_logs.assert_called_once()
    mock_wait.assert_called_once_with(5)

@patch('core.api.threading.Thread')
def test_log_watcher_loop_still_polls_database_even_if_apache_tail_raises(mock_thread_cls, api_instance):
    """Error di satu service tidak boleh menghentikan polling service lainnya."""
    api_instance.apache.tail_new_logs.side_effect = RuntimeError("boom")
    api_instance.start_log_watcher(interval=1)
    loop_fn = mock_thread_cls.call_args.kwargs['target']

    with patch.object(api_instance._log_watcher_stop, 'is_set', side_effect=[False, True]):
        with patch.object(api_instance._log_watcher_stop, 'wait'):
            loop_fn()  # tidak boleh raise

    api_instance.database.tail_new_logs.assert_called_once()

def test_stop_log_watcher_sets_the_stop_event(api_instance):
    api_instance._log_watcher_stop.clear()

    api_instance.stop_log_watcher()

    assert api_instance._log_watcher_stop.is_set()

@patch('core.api.psutil')
def test_get_all_services_status(mock_psutil, api_instance):
    mock_psutil.cpu_percent.return_value = 25.5
    mock_psutil.virtual_memory.return_value.percent = 60.0
    
    api_instance.apache.check_is_running.return_value = True
    api_instance.php.check_is_running.return_value = False
    api_instance.database.check_is_running.return_value = True
    
    res = api_instance.get_all_services_status()
    assert res["apache"] is True
    assert res["php"] is False
    assert res["database"] is True
    assert res["cpu_load"] == 26
    assert res["ram_usage"] == 60.0

@patch('core.api.psutil')
def test_get_all_services_status_uses_nonblocking_cpu_percent(mock_psutil, api_instance):
    mock_psutil.cpu_percent.return_value = 12.4
    mock_psutil.virtual_memory.return_value.percent = 55.0

    api_instance.apache.check_is_running.return_value = False
    api_instance.php.check_is_running.return_value = False
    api_instance.database.check_is_running.return_value = False

    res = api_instance.get_all_services_status()
    mock_psutil.cpu_percent.assert_called_once_with(interval=None)
    assert res["cpu_load"] == 12
    assert res["ram_usage"] == 55.0

@patch('core.api.time')
@patch('core.api.psutil')
def test_get_all_services_status_computes_disk_io_mbps_and_caches_rapid_cpu(mock_psutil, mock_time, api_instance):
    api_instance._last_cpu_ts = 0.0
    api_instance._last_cpu_load = 0
    api_instance._last_disk_io = None
    api_instance._last_disk_io_mbps = (0.0, 0.0)

    mock_time.monotonic.side_effect = [100.0, 100.0, 102.0, 102.0, 102.1, 102.1]
    mock_psutil.cpu_percent.side_effect = [22.0, 35.0]
    mock_psutil.virtual_memory.return_value.percent = 50.0
    mock_psutil.disk_io_counters.side_effect = [
        MagicMock(read_bytes=10 * 1024 * 1024, write_bytes=4 * 1024 * 1024),
        MagicMock(read_bytes=20 * 1024 * 1024, write_bytes=8 * 1024 * 1024),
        MagicMock(read_bytes=21 * 1024 * 1024, write_bytes=9 * 1024 * 1024),
    ]

    first = api_instance.get_all_services_status()
    assert first["cpu_load"] == 22
    assert first["disk_read_mbps"] == 0.0
    assert first["disk_write_mbps"] == 0.0

    second = api_instance.get_all_services_status()
    assert second["cpu_load"] == 35
    assert second["disk_read_mbps"] == 5.0
    assert second["disk_write_mbps"] == 2.0

    # Rapid call (< 0.5s CPU window, < 0.25s Disk I/O window) reuses cached readings without resetting psutil
    third = api_instance.get_all_services_status()
    assert third["cpu_load"] == 35
    assert third["disk_read_mbps"] == 5.0
    assert third["disk_write_mbps"] == 2.0
    assert mock_psutil.cpu_percent.call_count == 2

def test_php_endpoints(api_instance):
    api_instance.get_php_versions()
    api_instance.php.get_versions.assert_called_once()
    
    api_instance.install_php("8.1", "php.zip", 9000)
    api_instance.php.install_version.assert_called_once_with("8.1", "php.zip", 9000)
    
    api_instance.get_installed_php()
    api_instance.php.get_installed_instances.assert_called_once()
    
    api_instance.get_php_config("8.1")
    api_instance.php.get_config.assert_called_once_with("8.1")
    
    api_instance.save_php_config("8.1", {}, [])
    api_instance.php.save_config.assert_called_once_with("8.1", {}, [])
    
    api_instance.open_php_ini("8.1")
    api_instance.php.open_path.assert_called_with("8.1", is_file=True)
    
    api_instance.open_php_dir("8.1")
    api_instance.php.open_path.assert_called_with("8.1", is_file=False)
    
    api_instance.uninstall_php("8.1")
    api_instance.php.uninstall_version.assert_called_once_with("8.1")
    
    api_instance.start_php("8.1")
    api_instance.php.start_php.assert_called_once_with("8.1")
    
    api_instance.stop_php("8.1")
    api_instance.php.stop_php.assert_called_once_with("8.1")

def test_apache_endpoints(api_instance):
    api_instance.get_available_apache()
    api_instance.apache.get_available_versions.assert_called_once()
    
    api_instance.install_apache("2.4", "url", 80)
    api_instance.apache.install_version.assert_called_once_with("2.4", "url", 80)
    
    api_instance.get_apache_status()
    api_instance.apache.get_status.assert_called_once()
    
    api_instance.uninstall_apache()
    api_instance.apache.uninstall.assert_called_once()
    
    api_instance.open_apache_directory()
    api_instance.apache.open_directory.assert_called_once()
    
    api_instance.open_apache_config()
    api_instance.apache.open_config.assert_called_once()
    
    api_instance.get_apache_installed_versions()
    api_instance.apache.get_installed_versions.assert_called_once()
    
    api_instance.set_apache_active_version("2.4")
    api_instance.apache.set_active_version.assert_called_once_with("2.4")
    
    api_instance.open_apache_file("logs")
    api_instance.apache.open_apache_file.assert_called_once_with("logs")
    
    api_instance.start_apache_server()
    api_instance.apache.start_server.assert_called_once()
    
    api_instance.stop_apache_server()
    api_instance.apache.stop_server.assert_called_once()

def test_project_endpoints(api_instance):
    mock_window = MagicMock()
    mock_file = MagicMock()
    mock_file.replace.return_value = "d:/test"
    mock_window.create_file_dialog.return_value = [mock_file]
    api_instance.set_window(mock_window)
    assert api_instance.browse_directory() == "d:/test"
    assert api_instance.browse_open_file() == "d:/test"
    assert api_instance.browse_save_file("backup.sql") == "d:/test"
    
    with patch('webbrowser.open'):
        assert api_instance.open_browser("http://example.com")["status"] == "success"
    with patch('webbrowser.open', side_effect=Exception("error")):
        assert api_instance.open_browser("http://example.com")["status"] == "error"
        
    api_instance.detect_framework("dir")
    api_instance.project.detect_framework.assert_called_once_with("dir")
    
    api_instance.create_project({"domain": "test"})
    api_instance.project.create_project.assert_called_once_with({"domain": "test"})
    
    api_instance.get_projects()
    api_instance.project.get_projects.assert_called_once()
    
    api_instance.delete_project("id", True)
    api_instance.project.delete_project.assert_called_once_with("id", True)
    
    api_instance.retry_sync_host("id")
    api_instance.project.retry_sync_host.assert_called_once_with("id")
    
    api_instance.open_in_explorer("path")
    api_instance.project.open_in_explorer.assert_called_once_with("path")
    
    api_instance.update_project({"id": "1"})
    api_instance.project.update_project.assert_called_once_with({"id": "1"})

    api_instance.send_project_cli_input("hello")
    api_instance.project.send_project_cli_input.assert_called_once_with("hello")

    api_instance.resize_project_cli(80, 24)
    api_instance.project.resize_project_cli.assert_called_once_with(80, 24)

    api_instance.cancel_project_install()
    api_instance.project.cancel_project_install.assert_called_once()

def test_emit_cli_events(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance.emit_cli_output("some output")
    assert mock_window.evaluate_js.called

    api_instance.emit_cli_state(True, "prompt line")
    assert mock_window.evaluate_js.call_count == 2

@patch('core.api.os._exit')
def test_close_app(mock_exit, api_instance):
    api_instance.close_app()
    mock_exit.assert_called_once_with(0)
    
    cb = MagicMock()
    api_instance.quit_callback = cb
    api_instance.close_app()
    cb.assert_called_once()

def test_dashboard_settings_endpoints(api_instance):
    api_instance.get_dashboard_config()
    api_instance.dashboard.get_config.assert_called_once()
    
    api_instance.save_dashboard_config({})
    api_instance.dashboard.save_config.assert_called_once_with({})
    
    api_instance.get_app_settings()
    api_instance.settings.get_settings.assert_called_once()
    
    api_instance.save_app_settings({})
    api_instance.settings.save_settings.assert_called_once_with({})

def test_database_endpoints(api_instance):
    api_instance.get_installed_databases()
    api_instance.database.get_installed.assert_called_once()

    api_instance.discover_orphan_databases()
    api_instance.database.discover_orphan_databases.assert_called_once()
    
    api_instance.check_port_in_use(3306)
    api_instance.database.is_port_in_use.assert_called_once_with(3306)
    
    api_instance.get_available_databases("mysql")
    api_instance.database.get_available_versions.assert_called_once_with("mysql")
    
    api_instance.install_database("mysql", "8.0", "url", 3306, "pass")
    api_instance.database.install_database.assert_called_once_with("mysql", "8.0", "url", 3306, "pass")
    
    api_instance.uninstall_database("id", True)
    api_instance.database.uninstall_database.assert_called_once_with("id", True)
    
    api_instance.open_db_config_file("id")
    api_instance.database.open_path.assert_called_once_with("id", is_file=True)
    
    api_instance.open_db_dir("id")
    api_instance.database.open_path.assert_called_with("id", is_file=False)
    
    api_instance.get_db_config("id")
    api_instance.database.get_db_config.assert_called_once_with("id")
    
    api_instance.save_db_config("id", {})
    api_instance.database.save_db_config.assert_called_once_with("id", {})
    
    api_instance.start_database("id")
    api_instance.database.start_database.assert_called_once_with("id")
    
    api_instance.stop_database("id")
    api_instance.database.stop_database.assert_called_once_with("id")
    
    api_instance.change_db_credentials("id", "user", "old", "new")
    api_instance.database.change_db_credentials.assert_called_once_with("id", "user", "old", "new")

    api_instance.list_database_schemas("id", "pass")
    api_instance.database.list_schemas.assert_called_once_with("id", "pass")

    api_instance.create_database_schema("id", "new_db", "pass")
    api_instance.database.create_schema.assert_called_once_with("id", "new_db", "pass")

    api_instance.drop_database_schema("id", "old_db", "pass")
    api_instance.database.drop_schema.assert_called_once_with("id", "old_db", "pass")

    api_instance.export_database_schema("id", "my_db", "/path.sql", "pass")
    api_instance.database.export_schema.assert_called_once_with("id", "my_db", "/path.sql", "pass")

    api_instance.import_database_schema("id", "my_db", "/path.sql", "pass")
    api_instance.database.import_schema.assert_called_once_with("id", "my_db", "/path.sql", "pass")

def test_runtimes_endpoints(api_instance):
    api_instance.get_node_status()
    api_instance.runtimes_manager.get_node_status.assert_called_once()
    
    api_instance.install_node("latest", True)
    api_instance.runtimes_manager.install_node.assert_called_once_with("latest", True, set_as_active=True)
    
    api_instance.uninstall_node()
    api_instance.runtimes_manager.uninstall_node.assert_called_once()
    
    api_instance.get_available_node_versions()
    api_instance.runtimes_manager.get_available_node_versions.assert_called_once()
    
    api_instance.get_python_status()
    api_instance.runtimes_manager.get_python_status.assert_called_once()
    
    api_instance.install_python("3.10", True)
    api_instance.runtimes_manager.install_python.assert_called_once_with("3.10", True, set_as_active=True)
    
    api_instance.uninstall_python()
    api_instance.runtimes_manager.uninstall_python.assert_called_once()
    
    api_instance.get_available_python_versions()
    api_instance.runtimes_manager.get_available_python_versions.assert_called_once()
    
    api_instance.get_java_status()
    api_instance.runtimes_manager.get_java_status.assert_called_once()
    
    api_instance.install_java("17")
    api_instance.runtimes_manager.install_java.assert_called_once_with("17", set_as_active=True)
    
    api_instance.uninstall_java()
    api_instance.runtimes_manager.uninstall_java.assert_called_once()
    
    api_instance.get_available_java_versions()
    api_instance.runtimes_manager.get_available_java_versions.assert_called_once()
    
    api_instance.get_go_status()
    api_instance.runtimes_manager.get_go_status.assert_called_once()
    
    api_instance.get_available_go_versions()
    api_instance.runtimes_manager.get_available_go_versions.assert_called_once()
    
    api_instance.install_go("1.21")
    api_instance.runtimes_manager.install_go.assert_called_once_with("1.21", set_as_active=True)
    
    api_instance.uninstall_go()
    api_instance.runtimes_manager.uninstall_go.assert_called_once()
    
    api_instance.toggle_global_path("node", True)
    api_instance.runtimes_manager.toggle_user_path.assert_called_once_with("node", True)

    api_instance.get_engine_versions("node")
    api_instance.runtimes_manager.get_engine_versions.assert_called_once_with("node")

    api_instance.set_active_runtime_version("node", "20.10.0")
    api_instance.runtimes_manager.set_active_version.assert_called_once_with("node", "20.10.0")

    api_instance.deactivate_runtime_version("node")
    api_instance.runtimes_manager.deactivate_active_version.assert_called_once_with("node")

    api_instance.uninstall_runtime_version("node", "20.10.0")
    api_instance.runtimes_manager.uninstall_engine_version.assert_called_once_with("node", "20.10.0")

def test_git_endpoints(api_instance):
    api_instance.get_git_status()
    api_instance.git_manager.get_git_status.assert_called_once()
    
    api_instance.get_available_git_versions()
    api_instance.git_manager.get_available_git_versions.assert_called_once()
    
    api_instance.install_git("url", "file", "version")
    api_instance.git_manager.install_git.assert_called_once_with("url", "file", "version")
    
    api_instance.uninstall_git()
    api_instance.git_manager.uninstall_git.assert_called_once()
    
    api_instance.toggle_git_path(True)
    api_instance.git_manager.toggle_user_path.assert_called_once_with(True)
    
    api_instance.get_git_config()
    api_instance.git_manager.get_git_config.assert_called_once()
    
    api_instance.set_git_config("name", "email")
    api_instance.git_manager.set_git_config.assert_called_once_with("name", "email")

    api_instance.list_local_git_repos()
    api_instance.git_manager.list_local_git_repos.assert_called_once()

    api_instance.get_repo_git_config("D:/www/app")
    api_instance.git_manager.get_repo_git_config.assert_called_once_with("D:/www/app")

    api_instance.set_repo_git_config("D:/www/app", "Alice", "alice@example.com")
    api_instance.git_manager.set_repo_git_config.assert_called_once_with("D:/www/app", "Alice", "alice@example.com")

    api_instance.reset_repo_git_config("D:/www/app")
    api_instance.git_manager.reset_repo_git_config.assert_called_once_with("D:/www/app")

    api_instance.add_custom_git_repo("D:/other/repo")
    api_instance.git_manager.add_custom_git_repo.assert_called_once_with("D:/other/repo")

    api_instance.remove_custom_git_repo("D:/other/repo")
    api_instance.git_manager.remove_custom_git_repo.assert_called_once_with("D:/other/repo")


# ==========================================
# emit_window_state / show_native_notification -- fitur histori toast + notifikasi native Windows
# ==========================================

def test_emit_window_state_sends_only_the_provided_fields(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance.emit_window_state(minimized=True)

    payload = mock_window.evaluate_js.call_args[0][0]
    assert "vylo_window_state" in payload
    assert '"minimized": true' in payload
    assert "hidden" not in payload

def test_emit_window_state_sends_both_fields_when_both_provided(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance.emit_window_state(minimized=False, hidden=True)

    payload = mock_window.evaluate_js.call_args[0][0]
    assert '"minimized": false' in payload
    assert '"hidden": true' in payload

def test_emit_window_state_is_a_no_op_when_no_field_provided(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance.emit_window_state()

    mock_window.evaluate_js.assert_not_called()

def test_emit_window_state_does_not_crash_without_a_window(api_instance):
    """Dipanggil sebelum window sempat di-set (mis. gagal di tengah startup) -> tidak boleh crash."""
    api_instance.emit_window_state(minimized=True)  # tidak boleh raise

@patch('core.api.threading.Thread')
def test_safe_eval_js_dispatches_via_daemon_thread_on_real_window(mock_thread_cls, api_instance):
    """
    Pada window nyata (bukan MagicMock), _safe_eval_js harus selalu mendispatch eksekusi
    melalui daemon thread terpisah agar UI message pump WinForms (.NET STA thread) tidak deadlock
    akibat semaphore.acquire() di pywebview.
    """
    class RealWindow:
        def __init__(self):
            self.uid = "test-uid"
        def evaluate_js(self, script):
            pass

    real_window = RealWindow()
    api_instance.set_window(real_window)

    mock_thread_instance = MagicMock()
    mock_thread_cls.return_value = mock_thread_instance

    api_instance._safe_eval_js("console.log(1)")

    mock_thread_cls.assert_called_once()
    assert mock_thread_cls.call_args.kwargs.get('daemon') is True
    mock_thread_instance.start.assert_called_once()

@patch('core.api.threading.Thread')
def test_show_native_notification_runs_in_a_background_thread(mock_thread_cls, api_instance):
    """Konsisten pola daemon thread pystray di main.py -- win11toast/winrt butuh event loop sendiri."""
    mock_thread_instance = MagicMock()
    mock_thread_cls.return_value = mock_thread_instance

    result = api_instance.show_native_notification("Build selesai", "success")

    assert result == {"status": "success"}
    mock_thread_cls.assert_called_once()
    assert mock_thread_cls.call_args.kwargs.get('daemon') is True
    mock_thread_instance.start.assert_called_once()

@patch('core.api.threading.Thread')
@patch('win11toast.toast')
def test_show_native_notification_calls_win11toast_with_message_and_click_handler(mock_toast, mock_thread_cls, api_instance):
    mock_thread_cls.return_value = MagicMock()
    api_instance.set_notification_icon("C:\\fake\\icons-nobg.png")

    api_instance.show_native_notification("Build selesai", "success")
    run_fn = mock_thread_cls.call_args.kwargs['target']
    run_fn()

    args, kwargs = mock_toast.call_args
    assert args[0] == "VyloServe"
    assert args[1] == "Build selesai"
    assert kwargs.get('duration') == 'short'
    assert kwargs.get('on_click') == api_instance._restore_window_from_notification
    assert "notify-success.png" in kwargs.get("icon")

@patch('core.api.threading.Thread')
@patch('win11toast.toast')
def test_show_native_notification_frozen_mode_resolves_via_meipass(mock_toast, mock_thread_cls, api_instance, monkeypatch):
    """Dalam mode frozen (PyInstaller), path icon harus berasal dari sys._MEIPASS."""
    monkeypatch.setattr(sys, '_MEIPASS', r'C:\fake\frozen\meipass', raising=False)
    mock_thread_cls.return_value = MagicMock()

    with patch('core.api.os.path.exists', return_value=True):
        api_instance.show_native_notification("Gagal koneksi", "error")
        run_fn = mock_thread_cls.call_args.kwargs['target']
        run_fn()

    args, kwargs = mock_toast.call_args
    assert args[0] == "VyloServe"
    assert args[1] == "Gagal koneksi"
    assert kwargs.get('duration') == 'long'
    assert r'C:\fake\frozen\meipass' in kwargs.get("icon")
    assert "notify-error.png" in kwargs.get("icon")

@patch('core.api.threading.Thread')
@patch('win11toast.toast')
def test_show_native_notification_passes_none_icon_when_not_set(mock_toast, mock_thread_cls, api_instance):
    """set_notification_icon() belum dipanggil (mis. gagal di tengah startup) -> tidak boleh crash, icon=None (win11toast menangani ini dengan baik)."""
    mock_thread_cls.return_value = MagicMock()

    api_instance.show_native_notification("oops", "unknown_type")
    mock_thread_cls.call_args.kwargs['target']()

    assert mock_toast.call_args.kwargs.get('icon') is None

@patch('core.api.threading.Thread')
@patch('win11toast.toast')
def test_show_native_notification_uses_long_duration_for_error_and_warning(mock_toast, mock_thread_cls, api_instance):
    """Notifikasi error/warning tidak boleh auto-dismiss secepat notifikasi biasa -- lebih penting untuk tidak terlewat."""
    mock_thread_cls.return_value = MagicMock()

    for toast_type in ('error', 'warning'):
        api_instance.show_native_notification("oops", toast_type)
        mock_thread_cls.call_args.kwargs['target']()

    assert all(call.kwargs.get('duration') == 'long' for call in mock_toast.call_args_list)

@patch('core.api.threading.Thread')
@patch('win11toast.toast', side_effect=RuntimeError("winrt unavailable"))
def test_show_native_notification_swallows_toast_failure(mock_toast, mock_thread_cls, api_instance):
    """Kegagalan win11toast (mis. OS tidak mendukung WinRT) tidak boleh membuat thread crash tak tertangani."""
    mock_thread_cls.return_value = MagicMock()
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance.show_native_notification("oops", "error")
    mock_thread_cls.call_args.kwargs['target']()  # tidak boleh raise

    mock_window.evaluate_js.assert_called_once()
    assert "vylo_log" in mock_window.evaluate_js.call_args[0][0]

def test_restore_window_from_notification_shows_restores_and_pushes_state(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance._restore_window_from_notification()

    mock_window.show.assert_called_once()
    mock_window.restore.assert_called_once()
    payload = mock_window.evaluate_js.call_args[0][0]
    assert '"hidden": false' in payload
    assert '"minimized": false' in payload

def test_restore_window_from_notification_does_not_crash_without_a_window(api_instance):
    api_instance._restore_window_from_notification()  # tidak boleh raise


# ==========================================
# TITLEBAR THEME DWM SYNC TESTS
# ==========================================

def test_apply_titlebar_theme_without_window_returns_false(api_instance):
    """Tanpa window terpasang, apply_titlebar_theme harus mengembalikan False."""
    assert api_instance.apply_titlebar_theme("nord-dark") is False


def test_apply_titlebar_theme_with_explicit_theme(api_instance):
    """Memanggil apply_titlebar_theme dengan nama tema eksplisit."""
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    with patch('core.utils.system_utils.apply_window_titlebar_theme', return_value=True) as mock_apply:
        res = api_instance.apply_titlebar_theme("nord-dark")
        assert res is True
        mock_apply.assert_called_once_with(mock_window, "nord-dark")


def test_apply_titlebar_theme_defaults_to_saved_settings(api_instance):
    """Jika theme_name tidak dioper, ambil dari pengaturan tersimpan."""
    mock_window = MagicMock()
    api_instance.set_window(mock_window)
    api_instance.settings.get_settings.return_value = {
        "status": "success",
        "data": {"theme": "dracula-dark"}
    }

    with patch('core.utils.system_utils.apply_window_titlebar_theme', return_value=True) as mock_apply:
        res = api_instance.apply_titlebar_theme()
        assert res is True
        mock_apply.assert_called_once_with(mock_window, "dracula-dark")


def test_save_app_settings_triggers_apply_titlebar_theme_when_theme_updated(api_instance):
    """Menyimpan settings yang memuat key 'theme' harus memicu pembaruan titlebar."""
    mock_window = MagicMock()
    api_instance.set_window(mock_window)
    api_instance.settings.save_settings.return_value = {"status": "success"}

    with patch.object(api_instance, 'apply_titlebar_theme') as mock_apply_theme:
        res = api_instance.save_app_settings({"theme": "monokai-dark", "language": "en"})
        assert res == {"status": "success"}
        mock_apply_theme.assert_called_once_with("monokai-dark")


def test_save_app_settings_does_not_trigger_titlebar_theme_when_theme_not_in_payload(api_instance):
    """Menyimpan settings tanpa key 'theme' tidak boleh memicu apply_titlebar_theme."""
    api_instance.settings.save_settings.return_value = {"status": "success"}

    with patch.object(api_instance, 'apply_titlebar_theme') as mock_apply_theme:
        res = api_instance.save_app_settings({"language": "id"})
        assert res == {"status": "success"}
        mock_apply_theme.assert_not_called()


def test_ai_facade_endpoints(api_instance):
    """Memastikan semua facade method AI mendelegasikan panggilan ke ai manager."""
    api_instance.ai = MagicMock()

    api_instance.ai_send_message("prompt", "context", "model", "provider")
    api_instance.ai.send_message.assert_called_once_with("prompt", "context", "model", "provider")

    api_instance.ai_abort_generation()
    api_instance.ai.abort_generation.assert_called_once()

    api_instance.ai_test_connection("gemini", "key", "model", "url")
    api_instance.ai.test_connection.assert_called_once_with("gemini", "key", "model", "url")

    api_instance.ai_get_chat_history()
    api_instance.ai.get_chat_history.assert_called_once()

    api_instance.ai_save_chat_history([{"role": "user", "content": "hi"}])
    api_instance.ai.save_chat_history.assert_called_once_with([{"role": "user", "content": "hi"}])

    api_instance.ai_clear_chat_history()
    api_instance.ai.clear_chat_history.assert_called_once()

    api_instance.ai_get_server_context("apache", True)
    api_instance.ai.get_server_context.assert_called_once_with("apache", True)

    api_instance.ai_get_available_models("gemini", "key", "url", "pro")
    api_instance.ai.get_available_models.assert_called_once_with("gemini", "key", "url", "pro")

    api_instance.ai_detect_account_tier("gemini", "key", "url")
    api_instance.ai.detect_account_tier.assert_called_once_with("gemini", "key", "url")

    api_instance.ai_get_action_states()
    api_instance.ai.get_action_states.assert_called_once()

    api_instance.ai_save_action_states({"msg_1:0": "success"})
    api_instance.ai.save_action_states.assert_called_once_with({"msg_1:0": "success"})

    api_instance.ai_get_usage_stats("gemini")
    api_instance.ai.get_usage_stats.assert_called_once_with("gemini")

    api_instance.ai_reset_usage_stats()
    api_instance.ai.reset_usage_stats.assert_called_once()


def test_emit_ai_chunk_evaluates_js(api_instance):
    """Memastikan emit_ai_chunk mengevaluasi event vylo_ai_chunk ke window."""
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    api_instance.emit_ai_chunk(
        chunk="Hello",
        is_done=True,
        error="",
        message_id="msg_1",
        sources=[{"type": "system", "label": "Environment"}],
        usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    )

    mock_window.evaluate_js.assert_called_once()
    evaluated_js = mock_window.evaluate_js.call_args[0][0]
    assert "vylo_ai_chunk" in evaluated_js
    assert "Hello" in evaluated_js
    assert "msg_1" in evaluated_js
    assert "prompt_tokens" in evaluated_js
    assert "Environment" in evaluated_js


@patch("core.api._check_internet_connection", return_value=True)
def test_check_internet_connection_endpoint(mock_probe, api_instance):
    res = api_instance.check_internet_connection()
    assert res == {"status": "success", "online": True}
    mock_probe.assert_called_once()


def test_cancel_installation_endpoints(api_instance):
    # Invalid module
    assert api_instance.cancel_installation("invalid_mod") == {
        "status": "error", "message": "backend.error.invalid_input"
    }
    assert api_instance.cancel_installation(123) == { # type: ignore
        "status": "error", "message": "backend.error.invalid_input"
    }

    # Project delegation
    api_instance.project.cancel_project_install.return_value = {"status": "success", "message": "cancelled"}
    res = api_instance.cancel_installation("project")
    assert res == {"status": "success", "message": "cancelled"}
    api_instance.project.cancel_project_install.assert_called_once()

    # Active module cancellation via InstallationManager
    with patch("core.utils.cancellation.InstallationManager.cancel", return_value=True) as mock_cancel:
        res = api_instance.cancel_installation("apache")
        assert res == {"status": "success", "message": "backend.apache.cancelling"}
        mock_cancel.assert_called_once_with("apache")

    # Inactive module cancellation
    with patch("core.utils.cancellation.InstallationManager.cancel", return_value=False) as mock_cancel:
        res = api_instance.cancel_installation("database")
        assert res == {"status": "error", "message": "backend.common.no_active_installation"}
        mock_cancel.assert_called_once_with("database")

    # Save base64 without window & reinstall_root_ca without ssl manager return dedicated keys
    api_instance._window = None
    assert api_instance.save_base64_file("out.txt", "aGk=") == {
        "status": "error", "message": "backend.api.no_window"
    }
    api_instance.ssl = None
    assert api_instance.reinstall_root_ca() == {
        "status": "error", "message": "backend.ssl.manager_unavailable"
    }


def test_mail_sandbox_api_facades(api_instance):
    api_instance.mail_sandbox = MagicMock()
    api_instance.get_mail_sandbox_status()
    api_instance.mail_sandbox.get_status.assert_called_once()

    api_instance.start_mail_sandbox(1025)
    api_instance.mail_sandbox.start_server.assert_called_once_with(1025)

    api_instance.stop_mail_sandbox()
    api_instance.mail_sandbox.stop_server.assert_called_once()

    api_instance.get_mail_sandbox_messages()
    api_instance.mail_sandbox.get_messages.assert_called_once()

    api_instance.get_mail_sandbox_message_detail("m1")
    api_instance.mail_sandbox.get_message_detail.assert_called_once_with("m1")

    api_instance.delete_mail_sandbox_message("m1")
    api_instance.mail_sandbox.delete_message.assert_called_once_with("m1")

    api_instance.clear_mail_sandbox_messages()
    api_instance.mail_sandbox.clear_messages.assert_called_once()

    api_instance.send_test_mail()
    api_instance.mail_sandbox.send_test_email.assert_called_once()


def test_webhook_inspector_api_facades(api_instance):
    api_instance.webhook_inspector = MagicMock()
    api_instance.get_webhook_inspector_status()
    api_instance.webhook_inspector.get_status.assert_called_once()

    api_instance.start_webhook_listener(8787)
    api_instance.webhook_inspector.start_listener.assert_called_once_with(8787)

    api_instance.stop_webhook_listener()
    api_instance.webhook_inspector.stop_listener.assert_called_once()

    api_instance.start_webhook_public_tunnel()
    api_instance.webhook_inspector.start_public_tunnel.assert_called_once()

    api_instance.stop_webhook_public_tunnel()
    api_instance.webhook_inspector.stop_public_tunnel.assert_called_once()

    api_instance.get_webhook_history()
    api_instance.webhook_inspector.get_history.assert_called_once()

    api_instance.get_webhook_detail("w1")
    api_instance.webhook_inspector.get_webhook_detail.assert_called_once_with("w1")

    api_instance.clear_webhook_history()
    api_instance.webhook_inspector.clear_history.assert_called_once()

    api_instance.set_webhook_response_config(200, "application/json", "{}")
    api_instance.webhook_inspector.set_response_config.assert_called_once_with(200, "application/json", "{}")

    api_instance.get_webhook_response_config()
    api_instance.webhook_inspector.get_response_config.assert_called_once()

    api_instance.send_sample_webhook()
    api_instance.webhook_inspector.send_sample_webhook.assert_called_once()

    api_instance.send_http_request("POST", "http://test", {"H": "1"}, "{}", 10)
    api_instance.webhook_inspector.send_http_request.assert_called_once_with("POST", "http://test", {"H": "1"}, "{}", 10)


def test_bootstrap_listener_and_health_report(api_instance):
    listener = MagicMock()
    api_instance.set_bootstrap_listener(listener)
    assert api_instance._bootstrap_listener == listener

    # emit_bootstrap_status calls listener
    api_instance.emit_bootstrap_status(35, "backend.health.checking_php", {"ver": "8.3"}, is_recovering=True)
    listener.assert_called_once_with(35, "backend.health.checking_php", {"ver": "8.3"}, True)

    # run_startup_health_check caches report
    mock_report = {"status": "success", "recovered": [], "purged": []}
    api_instance.health.run_startup_health_check.return_value = mock_report

    res1 = api_instance.run_startup_health_check()
    assert res1 == mock_report
    assert api_instance._startup_health_report == mock_report
    api_instance.health.run_startup_health_check.assert_called_once()

    # get_startup_health_report returns cached report without re-running
    res2 = api_instance.get_startup_health_report()
    assert res2 == mock_report
    api_instance.health.run_startup_health_check.assert_called_once()  # still called once


def test_gitlab_endpoints(api_instance):
    mock_status = {"installed": True, "version": "1.130.0"}
    api_instance.gitlab_manager.get_glab_status.return_value = mock_status

    # Panggilan tanpa argumen
    res_default = api_instance.get_gitlab_status()
    assert res_default == mock_status
    api_instance.gitlab_manager.get_glab_status.assert_called_with(silent=False)

    # Panggilan dengan boolean argumen dari frontend (silent=True)
    res_silent = api_instance.get_gitlab_status(True)
    assert res_silent == mock_status
    api_instance.gitlab_manager.get_glab_status.assert_called_with(silent=True)

    # Panggilan dengan keyword argumen
    res_kw = api_instance.get_gitlab_status(silent=True)
    assert res_kw == mock_status

    api_instance.get_available_gitlab_versions()
    api_instance.gitlab_manager.get_available_gitlab_versions.assert_called_once()

    api_instance.install_gitlab_cli("1.130.0")
    api_instance.gitlab_manager.install_glab.assert_called_once_with(version="1.130.0")

    api_instance.cancel_gitlab_install()
    api_instance.gitlab_manager.cancel_glab_install.assert_called_once()

    api_instance.uninstall_gitlab_cli()
    api_instance.gitlab_manager.uninstall_glab.assert_called_once()

    api_instance.toggle_gitlab_path(True)
    api_instance.gitlab_manager.toggle_user_path.assert_called_once_with(True)


def test_emit_mail_received_uses_safe_eval_js_and_sanitizes(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    payload = {
        "id": "mail_1",
        "subject": "Hello 'World' </script>",
        "sender": "dev@example.com",
        "timestamp": 1700000000,
        "size_bytes": 128,
    }
    with patch.object(api_instance, "_safe_eval_js", wraps=api_instance._safe_eval_js) as spy_safe:
        api_instance.emit_mail_received(payload)

    spy_safe.assert_called_once()
    mock_window.evaluate_js.assert_called_once()
    script = mock_window.evaluate_js.call_args[0][0]
    assert "vylo_mail_received" in script
    assert json.dumps(payload) in script

    # Suppressed when shutting down
    mock_window.evaluate_js.reset_mock()
    api_instance.set_shutting_down()
    api_instance.emit_mail_received(payload)
    mock_window.evaluate_js.assert_not_called()


def test_emit_webhook_received_uses_safe_eval_js_and_sanitizes(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    payload = {
        "id": "wh_1",
        "method": "POST",
        "path": "/hook?x='1'",
        "timestamp": 1700000000,
        "size_bytes": 64,
    }
    with patch.object(api_instance, "_safe_eval_js", wraps=api_instance._safe_eval_js) as spy_safe:
        api_instance.emit_webhook_received(payload)

    spy_safe.assert_called_once()
    mock_window.evaluate_js.assert_called_once()
    script = mock_window.evaluate_js.call_args[0][0]
    assert "vylo_webhook_received" in script
    assert json.dumps(payload) in script

    # Suppressed when window is None
    mock_window.evaluate_js.reset_mock()
    api_instance._window = None
    api_instance.emit_webhook_received(payload)
    mock_window.evaluate_js.assert_not_called()


def test_emit_update_ready_uses_safe_eval_js_and_sanitizes(api_instance):
    mock_window = MagicMock()
    api_instance.set_window(mock_window)

    version = "v1.2.3-alpha'\""
    with patch.object(api_instance, "_safe_eval_js", wraps=api_instance._safe_eval_js) as spy_safe:
        api_instance.emit_update_ready(version)

    spy_safe.assert_called_once()
    mock_window.evaluate_js.assert_called_once()
    script = mock_window.evaluate_js.call_args[0][0]
    assert "vylo_update_ready" in script
    assert json.dumps({"version": version}) in script

    # Suppressed when shutting down
    mock_window.evaluate_js.reset_mock()
    api_instance.set_shutting_down()
    api_instance.emit_update_ready("v1.2.3")
    mock_window.evaluate_js.assert_not_called()


def test_close_app_stops_mail_webhook_and_tunnels(api_instance):
    api_instance.mail_sandbox = MagicMock()
    api_instance.webhook_inspector = MagicMock()
    api_instance.tunnels = MagicMock()
    api_instance.tunnels.active_shares = {"z1": {}}
    api_instance.tunnels.active_cloudflare_shares = {"c1": {}}
    api_instance.quit_callback = MagicMock()

    res = api_instance.close_app()

    assert res == {"status": "success"}
    api_instance.mail_sandbox.stop_server.assert_called_once()
    api_instance.webhook_inspector.stop_listener.assert_called_once()
    api_instance.tunnels.stop_zrok_share.assert_called_once_with("z1")
    api_instance.tunnels.stop_cloudflare_share.assert_called_once_with("c1")


# ==========================================
# VYLOSERVE_TEST_MODE=1 isolation
# ==========================================

def test_is_test_mode_disabled_when_frozen(monkeypatch):
    """VYLOSERVE_TEST_MODE=1 harus ditolak (fail-closed) jika sys.frozen=True."""
    from core.utils.system_utils import is_test_mode

    monkeypatch.setenv("VYLOSERVE_TEST_MODE", "1")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert is_test_mode() is False

    monkeypatch.setattr(sys, "frozen", False, raising=False)
    assert is_test_mode() is True


def test_get_data_dir_uses_realpath_in_test_mode(monkeypatch, tmp_path):
    """Saat VYLOSERVE_TEST_MODE=1, get_data_dir() menormalisasi VYLOSERVE_TEST_DATA_DIR via os.path.realpath()."""
    import os
    from core.utils.system_utils import get_data_dir

    nested = tmp_path / "a" / ".." / "isolated_data"
    monkeypatch.setenv("VYLOSERVE_TEST_MODE", "1")
    monkeypatch.setenv("VYLOSERVE_TEST_DATA_DIR", str(nested))
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    assert get_data_dir() == os.path.realpath(str(nested))


def test_run_startup_health_check_bypassed_in_test_mode(monkeypatch, api_instance):
    """Saat VYLOSERVE_TEST_MODE=1, run_startup_health_check() mengembalikan laporan no-op tanpa memanggil HealthManager."""
    monkeypatch.setenv("VYLOSERVE_TEST_MODE", "1")
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    res = api_instance.run_startup_health_check()

    assert res == {"status": "success", "test_mode": True, "healed": [], "issues": []}
    assert api_instance._startup_health_report == res
    api_instance.health.run_startup_health_check.assert_not_called()


def test_get_data_dir_fallback_to_temp_when_env_empty_in_test_mode(monkeypatch):
    """Jika VYLOSERVE_TEST_MODE=1 namun VYLOSERVE_TEST_DATA_DIR kosong, fallback ke temp dir agar tidak menulis ke data/ repo."""
    import os
    import tempfile
    from core.utils.system_utils import get_data_dir

    monkeypatch.setenv("VYLOSERVE_TEST_MODE", "1")
    monkeypatch.setenv("VYLOSERVE_TEST_DATA_DIR", "   ")
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    expected = os.path.realpath(os.path.join(tempfile.gettempdir(), "vyloserve_test_data"))
    assert get_data_dir() == expected


def test_updater_check_for_updates_bypassed_in_test_mode(monkeypatch):
    """Saat VYLOSERVE_TEST_MODE=1, UpdaterManager.check_for_updates() tidak melakukan request network."""
    from core.services.updater import UpdaterManager

    monkeypatch.setenv("VYLOSERVE_TEST_MODE", "1")
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    mock_api = MagicMock()
    updater = UpdaterManager(mock_api)
    with patch.object(updater, "_fetch_releases") as mock_fetch:
        res = updater.check_for_updates()

    mock_fetch.assert_not_called()
    assert res["status"] == "success"
    assert res["is_update_available"] is False
    assert res["test_mode"] is True


def test_settings_manager_uses_isolated_data_dir_in_test_mode(monkeypatch, tmp_path):
    """SettingsManager.__init__ harus mengarahkan data_dir dan config_path ke get_data_dir() saat test mode."""
    import os
    from core.services.settings import SettingsManager

    isolated = tmp_path / "isolated_settings"
    monkeypatch.setenv("VYLOSERVE_TEST_MODE", "1")
    monkeypatch.setenv("VYLOSERVE_TEST_DATA_DIR", str(isolated))
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    mgr = SettingsManager(MagicMock())
    assert mgr.data_dir == os.path.realpath(str(isolated))
    assert mgr.config_path == os.path.join(os.path.realpath(str(isolated)), "settings.json")











