import os
import sys
import json
import pytest
from unittest.mock import MagicMock, patch

from core.services.health_manager import HealthManager


@pytest.fixture
def fake_root(tmp_path):
    root = tmp_path / "vyloserve"
    root.mkdir()
    (root / "bin").mkdir()
    (root / "data").mkdir()
    return str(root)


@pytest.fixture
def mock_api(fake_root):
    api = MagicMock()
    api.apache = MagicMock()
    api.php = MagicMock()
    api.database = MagicMock()
    api.runtimes_manager = MagicMock()
    api.project = MagicMock()
    return api


@pytest.fixture
def health_mgr(fake_root, mock_api):
    with patch("core.services.health_manager.get_project_root", return_value=fake_root):
        mgr = HealthManager(mock_api)
        return mgr


def test_cleanup_orphan_temp_files(health_mgr, fake_root):
    # Setup orphan temp folder and temp file
    bin_dir = os.path.join(fake_root, "bin")
    temp_folder = os.path.join(bin_dir, "apache", "temp_2.4.62")
    os.makedirs(temp_folder, exist_ok=True)
    with open(os.path.join(temp_folder, "partial.txt"), "w") as f:
        f.write("test")

    temp_file = os.path.join(bin_dir, "download.tmp")
    with open(temp_file, "w") as f:
        f.write("downloading")

    cleaned = health_mgr._cleanup_orphan_temp_files()
    assert cleaned >= 2
    assert not os.path.exists(temp_folder)
    assert not os.path.exists(temp_file)


def test_apache_health_check_happy_path(health_mgr, fake_root):
    apache_dir = os.path.join(fake_root, "bin", "apache", "2.4.62")
    bin_sub = os.path.join(apache_dir, "bin")
    conf_sub = os.path.join(apache_dir, "conf")
    os.makedirs(bin_sub, exist_ok=True)
    os.makedirs(conf_sub, exist_ok=True)

    exe_name = "httpd.exe" if sys.platform == 'win32' else "httpd"
    with open(os.path.join(bin_sub, exe_name), "w") as f:
        f.write("fake-binary")
    with open(os.path.join(conf_sub, "httpd.conf"), "w") as f:
        f.write("Listen 80")

    health_mgr.api.apache._get_installed_folders.return_value = {"2.4.62": "2.4.62"}

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_apache(is_online=True, result=result)

    assert result["healthy_count"] == 1
    assert len(result["recovered"]) == 0
    assert len(result["purged"]) == 0


def test_apache_health_check_config_restored(health_mgr, fake_root):
    apache_dir = os.path.join(fake_root, "bin", "apache", "2.4.62")
    bin_sub = os.path.join(apache_dir, "bin")
    conf_sub = os.path.join(apache_dir, "conf")
    os.makedirs(bin_sub, exist_ok=True)
    os.makedirs(conf_sub, exist_ok=True)

    exe_name = "httpd.exe" if sys.platform == 'win32' else "httpd"
    with open(os.path.join(bin_sub, exe_name), "w") as f:
        f.write("fake-binary")
    # httpd.conf is missing!

    health_mgr.api.apache._get_installed_folders.return_value = {"2.4.62": "2.4.62"}
    health_mgr.api.apache.restore_httpd_conf.return_value = True

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_apache(is_online=True, result=result)

    assert len(result["recovered"]) == 1
    assert result["recovered"][0]["type"] == "config_repaired"


def test_apache_health_check_binary_missing_deferred_offline(health_mgr, fake_root):
    apache_dir = os.path.join(fake_root, "bin", "apache", "2.4.62")
    os.makedirs(apache_dir, exist_ok=True)
    # Binary missing!

    health_mgr.api.apache._get_installed_folders.return_value = {"2.4.62": "2.4.62"}

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_apache(is_online=False, result=result)

    assert len(result["deferred_offline"]) == 1
    assert "2.4.62" in result["deferred_offline"][0]["module"]
    assert os.path.exists(apache_dir)  # Must NOT be deleted when offline!


def test_apache_health_check_binary_missing_online_recovery_success(health_mgr, fake_root):
    apache_dir = os.path.join(fake_root, "bin", "apache", "2.4.62")
    os.makedirs(apache_dir, exist_ok=True)

    health_mgr.api.apache._get_installed_folders.return_value = {"2.4.62": "2.4.62"}
    health_mgr.api.apache.get_available_versions.return_value = {
        "status": "success",
        "data": [{"version": "2.4.62", "url": "https://example.com/httpd.zip"}]
    }
    health_mgr.api.apache.install_version.return_value = {"status": "success"}

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_apache(is_online=True, result=result)

    assert len(result["recovered"]) == 1
    assert result["recovered"][0]["type"] == "binary_reinstalled"


def test_apache_health_check_binary_missing_unrecoverable_purge(health_mgr, fake_root):
    apache_dir = os.path.join(fake_root, "bin", "apache", "2.4.62")
    os.makedirs(apache_dir, exist_ok=True)

    health_mgr.api.apache._get_installed_folders.return_value = {"2.4.62": "2.4.62"}
    health_mgr.api.apache.get_available_versions.return_value = {
        "status": "success",
        "data": [{"version": "2.4.68", "url": "https://example.com/httpd-68.zip"}]  # 2.4.62 not available online!
    }

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_apache(is_online=True, result=result)

    assert len(result["purged"]) == 1
    assert not os.path.exists(apache_dir)  # Purged safely


def test_php_health_check_config_restored(health_mgr, fake_root):
    php_dir = os.path.join(fake_root, "bin", "php", "8.3.1")
    os.makedirs(php_dir, exist_ok=True)
    exe_name = "php-cgi.exe" if sys.platform == 'win32' else "php"
    with open(os.path.join(php_dir, exe_name), "w") as f:
        f.write("fake-php")
    # php.ini missing

    health_mgr.api.php._parse_php_ini_info.return_value = (9000, "128M")

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_php(is_online=True, result=result)

    assert len(result["recovered"]) == 1
    assert result["recovered"][0]["type"] == "config_repaired"
    health_mgr.api.php._write_default_php_ini.assert_called_once()


def test_database_health_check_preserves_data_on_purge(health_mgr, fake_root):
    # Setup database with installDir and dataDir
    install_dir = os.path.join(fake_root, "bin", "database", "mariadb-11.4")
    data_dir = os.path.join(fake_root, "bin", "database", "db_my_site")
    os.makedirs(install_dir, exist_ok=True)
    os.makedirs(data_dir, exist_ok=True)

    # Put a valuable sql file in dataDir
    with open(os.path.join(data_dir, "ibdata1"), "w") as f:
        f.write("user table data")

    db_json = os.path.join(fake_root, "data", "databases.json")
    with open(db_json, "w") as f:
        json.dump([{
            "id": "mariadb_1",
            "name": "MariaDB 11.4",
            "engine": "mysql",
            "version": "11.4.1",
            "installDir": install_dir,
            "dataDir": data_dir,
            "port": 3306
        }], f)

    # Binary in installDir is missing!
    health_mgr.api.database.get_available_versions.return_value = {
        "status": "success",
        "data": [{"version": "11.5.0"}]  # 11.4.1 not available!
    }

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_databases(is_online=True, result=result)

    assert len(result["purged"]) == 1
    assert result["purged"][0]["preserved_data_path"] == data_dir
    # CRITICAL: dataDir MUST NOT be deleted!
    assert os.path.exists(data_dir)
    assert os.path.exists(os.path.join(data_dir, "ibdata1"))
    # installDir is purged
    assert not os.path.exists(install_dir)


def test_database_config_restored_in_datadir(health_mgr, fake_root):
    data_dir = os.path.join(fake_root, "bin", "database", "db_1")
    os.makedirs(data_dir, exist_ok=True)

    db_json = os.path.join(fake_root, "data", "databases.json")
    with open(db_json, "w") as f:
        json.dump([{
            "id": "mariadb_1",
            "name": "MariaDB 11.4",
            "engine": "mysql",
            "version": "11.4.1",
            "installDir": "",
            "dataDir": data_dir,
            "port": 3306
        }], f)

    health_mgr.api.database.ensure_instance_config.return_value = True

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_databases(is_online=False, result=result)

    assert any(r["type"] == "config_repaired" for r in result["recovered"])


def test_runtimes_health_check_reconcile_active_version(health_mgr, fake_root):
    node_dir = os.path.join(fake_root, "bin", "node", "20.11.0")
    os.makedirs(node_dir, exist_ok=True)
    exe_name = "node.exe" if sys.platform == 'win32' else "bin/node"
    if "/" in exe_name:
        os.makedirs(os.path.join(node_dir, "bin"), exist_ok=True)
    with open(os.path.join(node_dir, exe_name), "w") as f:
        f.write("fake-node")

    rt_config = {
        "active_versions": {"node": "18.0.0"},  # points to missing 18.0.0!
        "path_enabled": {"node": True}
    }
    health_mgr.api.runtimes_manager._get_config.return_value = rt_config

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_runtimes(is_online=True, result=result)

    assert result["healthy_count"] == 1
    health_mgr.api.runtimes_manager._save_config.assert_called_once()
    saved_cfg = health_mgr.api.runtimes_manager._save_config.call_args[0][0]
    assert saved_cfg["active_versions"]["node"] == "20.11.0"


def test_run_startup_health_check_full_flow(health_mgr):
    with patch("core.services.health_manager.check_internet_connection", return_value=True):
        res = health_mgr.run_startup_health_check()
        assert res["status"] == "success"
        assert "healthy_count" in res
        assert "recovered" in res
        assert "purged" in res
        assert "deferred_offline" in res
        # Check that bootstrap status was emitted
    assert health_mgr.api.emit_bootstrap_status.call_count >= 6


def test_tools_health_check_empty_glab_dir_does_not_purge(health_mgr, fake_root):
    glab_dir = os.path.join(fake_root, "bin", "glab")
    os.makedirs(glab_dir, exist_ok=True)

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_tools(_is_online=True, result=result)

    assert result["purged"] == []
    assert result["healthy_count"] == 0
    assert not os.path.exists(glab_dir)


def test_tools_health_check_corrupted_glab_purges(health_mgr, fake_root):
    glab_dir = os.path.join(fake_root, "bin", "glab")
    os.makedirs(glab_dir, exist_ok=True)
    with open(os.path.join(glab_dir, "corrupted.tmp"), "w") as f:
        f.write("corrupted data")

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_tools(_is_online=True, result=result)

    assert len(result["purged"]) == 1
    assert result["purged"][0]["module"] == "GitLab CLI (glab)"
    assert not os.path.exists(glab_dir)


def test_tools_health_check_healthy_glab(health_mgr, fake_root):
    glab_dir = os.path.join(fake_root, "bin", "glab")
    os.makedirs(glab_dir, exist_ok=True)
    exe_name = "glab.exe" if sys.platform == "win32" else "glab"
    with open(os.path.join(glab_dir, exe_name), "w") as f:
        f.write("mock-glab")

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_tools(_is_online=True, result=result)

    assert result["purged"] == []
    assert result["healthy_count"] == 1
    assert os.path.exists(glab_dir)


def test_tools_health_check_empty_git_dir_does_not_purge(health_mgr, fake_root):
    git_dir = os.path.join(fake_root, "bin", "git")
    os.makedirs(git_dir, exist_ok=True)

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_tools(_is_online=True, result=result)

    assert result["purged"] == []
    assert result["healthy_count"] == 0
    assert not os.path.exists(git_dir)


def test_tools_health_check_corrupted_git_purges(health_mgr, fake_root):
    git_dir = os.path.join(fake_root, "bin", "git")
    os.makedirs(git_dir, exist_ok=True)
    with open(os.path.join(git_dir, "damaged.txt"), "w") as f:
        f.write("damaged git")

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_tools(_is_online=True, result=result)

    assert len(result["purged"]) == 1
    assert result["purged"][0]["module"] == "Portable Git"
    assert not os.path.exists(git_dir)


def test_tools_health_check_healthy_git(health_mgr, fake_root):
    git_dir = os.path.join(fake_root, "bin", "git")
    cmd_dir = os.path.join(git_dir, "cmd")
    os.makedirs(cmd_dir, exist_ok=True)
    exe_name = "git.exe" if sys.platform == "win32" else "git"
    with open(os.path.join(cmd_dir, exe_name), "w") as f:
        f.write("mock-git")

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr._check_and_heal_tools(_is_online=True, result=result)

    assert result["purged"] == []
    assert result["healthy_count"] == 1
    assert os.path.exists(git_dir)


def test_is_config_file_empty_evaluates_correctly(tmp_path):
    from core.services.health_manager import HealthManager
    missing_file = os.path.join(str(tmp_path), "missing.json")
    assert HealthManager._is_config_file_empty(missing_file) is True

    empty_file = os.path.join(str(tmp_path), "empty.json")
    with open(empty_file, "w") as f:
        f.write("")
    assert HealthManager._is_config_file_empty(empty_file) is True

    empty_list_file = os.path.join(str(tmp_path), "empty_list.json")
    with open(empty_list_file, "w") as f:
        f.write("[]")
    assert HealthManager._is_config_file_empty(empty_list_file) is True

    empty_dict_file = os.path.join(str(tmp_path), "empty_dict.json")
    with open(empty_dict_file, "w") as f:
        f.write("   {}   ")
    assert HealthManager._is_config_file_empty(empty_dict_file) is True

    valid_file = os.path.join(str(tmp_path), "valid.json")
    with open(valid_file, "w") as f:
        f.write('[{"id": "p1"}]')
    assert HealthManager._is_config_file_empty(valid_file) is False


def test_find_valid_backup_zip_skips_empty_or_corrupted(tmp_path):
    import zipfile
    from core.services.health_manager import HealthManager

    corrupted_zip = os.path.join(str(tmp_path), "corrupted.zip")
    with open(corrupted_zip, "wb") as f:
        f.write(b"not-a-zip-file")

    empty_22b_zip = os.path.join(str(tmp_path), "empty_22b.zip")
    with zipfile.ZipFile(empty_22b_zip, "w") as zf:
        pass  # 22 bytes zip

    valid_zip = os.path.join(str(tmp_path), "valid.zip")
    with zipfile.ZipFile(valid_zip, "w") as zf:
        zf.writestr("test.txt", "content")

    candidates = [corrupted_zip, empty_22b_zip, valid_zip]
    chosen = HealthManager._find_valid_backup_zip(candidates)
    assert chosen == valid_zip


def test_data_retention_recovery_multiple_config_files(health_mgr, fake_root, tmp_path):
    import zipfile
    backup_dir = os.path.join(str(tmp_path), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    zip_path = os.path.join(backup_dir, "latest_pre_update.zip")

    # Cadangan memuat beberapa file konfigurasi
    with zipfile.ZipFile(zip_path, 'w') as zf:
        zf.writestr('projects.json', '[{"id": "p1", "name": "Web 1"}]')
        zf.writestr('settings.json', '{"theme": "nord", "language": "id"}')
        zf.writestr('git_accounts.json', '{"accounts": [{"username": "alice"}]}')
        zf.writestr('mail_sandbox.json', '[{"subject": "Welcome"}]')

    # Data di disk dalam keadaan kosong (tertimpa installer 2-byte)
    for cfg in ('projects.json', 'mail_sandbox.json'):
        with open(os.path.join(fake_root, 'data', cfg), 'w') as f:
            f.write('[]')
    for cfg in ('settings.json', 'git_accounts.json'):
        with open(os.path.join(fake_root, 'data', cfg), 'w') as f:
            f.write('{}')

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    with patch('core.services.health_manager.get_backup_dir', return_value=backup_dir):
        health_mgr._check_and_heal_data_retention(result)

    assert len(result["recovered"]) == 1
    assert result["recovered"][0]["reason_key"] == "backend.health.recovered_pre_update_data"

    from core.utils.file_utils import read_json
    assert len(read_json(os.path.join(fake_root, 'data', 'projects.json'), default_type=list)) == 1
    assert read_json(os.path.join(fake_root, 'data', 'settings.json'), default_type=dict)["theme"] == "nord"
    assert len(read_json(os.path.join(fake_root, 'data', 'mail_sandbox.json'), default_type=list)) == 1


def test_data_retention_recovery_from_installer_dir_backup(health_mgr, fake_root, tmp_path):
    backup_dir = os.path.join(str(tmp_path), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    inst_dir = os.path.join(backup_dir, "installer_pre_update_20261117_100000")
    os.makedirs(inst_dir, exist_ok=True)

    with open(os.path.join(inst_dir, "projects.json"), "w") as f:
        f.write('[{"id": "from_installer_backup"}]')

    with open(os.path.join(fake_root, 'data', 'projects.json'), 'w') as f:
        f.write('[]')

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    with patch('core.services.health_manager.get_backup_dir', return_value=backup_dir):
        health_mgr._check_and_heal_data_retention(result)

    assert len(result["recovered"]) == 1
    from core.utils.file_utils import read_json
    projects = read_json(os.path.join(fake_root, 'data', 'projects.json'), default_type=list)
    assert len(projects) == 1
    assert projects[0]["id"] == "from_installer_backup"


def test_heal_projects_fallback_when_projects_file_empty(health_mgr, fake_root, tmp_path):
    projects_file = os.path.join(fake_root, 'data', 'projects.json')
    with open(projects_file, 'w') as f:
        f.write('[]')

    fake_home = tmp_path / "home"
    vylo_home = fake_home / ".vyloserve"
    vylo_home.mkdir(parents=True)
    with open(vylo_home / "projects.json", 'w') as f:
        f.write('[{"id": "rescued_project", "name": "Rescued"}]')

    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    with patch('core.services.health_manager.get_backup_dir', return_value=os.path.join(str(tmp_path), "nobackup")), \
         patch('core.services.health_manager.os.path.expanduser', return_value=str(fake_home)):
        health_mgr._check_and_heal_data_retention(result)

    from core.utils.file_utils import read_json
    projs = read_json(projects_file, default_type=list)
    assert len(projs) == 1
    assert projs[0]["id"] == "rescued_project"
    assert len(result["recovered"]) == 1
    assert result["recovered"][0]["reason_key"] == "backend.health.recovered_pre_update_data"


def test_heal_projects_fallback_uses_user_home_only(health_mgr, fake_root, tmp_path):
    projects_file = os.path.join(fake_root, 'data', 'projects.json')
    with open(projects_file, 'w') as f:
        f.write('[]')

    fake_home = tmp_path / "home_only"
    vylo_home = fake_home / ".vyloserve"
    vylo_home.mkdir(parents=True)
    home_projects = vylo_home / "projects.json"
    with open(home_projects, 'w') as f:
        f.write('[{"id": "home_project", "name": "From Home"}]')

    probed_paths = []
    orig_exists = os.path.exists

    def track_exists(path):
        probed_paths.append(str(path))
        return orig_exists(path)

    with patch('core.services.health_manager.os.path.expanduser', return_value=str(fake_home)), \
         patch('core.services.health_manager.os.path.exists', side_effect=track_exists):
        recovered = health_mgr._heal_projects_fallback(projects_file)

    assert recovered is True
    assert not any("d:\\projects" in p.lower() or "d:/projects" in p.lower() for p in probed_paths)
    assert str(home_projects) in probed_paths

    from core.utils.file_utils import read_json
    projs = read_json(projects_file, default_type=list)
    assert len(projs) == 1
    assert projs[0]["id"] == "home_project"


def test_heal_data_retention_blocks_sibling_prefix_zip_slip(health_mgr, fake_root, tmp_path):
    import zipfile
    backup_dir = os.path.join(str(tmp_path), "backups")
    os.makedirs(backup_dir, exist_ok=True)
    zip_path = os.path.join(backup_dir, "latest_pre_update.zip")

    with zipfile.ZipFile(zip_path, 'w') as zf:
        zf.writestr('../data_evil/payload.json', '{"evil": true}')
        zf.writestr('settings.json', '{"theme": "dracula"}')

    with open(os.path.join(fake_root, 'data', 'settings.json'), 'w') as f:
        f.write('{}')

    evil_target = os.path.join(fake_root, 'data_evil', 'payload.json')
    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    with patch('core.services.health_manager.get_backup_dir', return_value=backup_dir):
        health_mgr._check_and_heal_data_retention(result)

    assert not os.path.exists(evil_target)
    from core.utils.file_utils import read_json
    assert read_json(os.path.join(fake_root, 'data', 'settings.json'), default_type=dict)["theme"] == "dracula"


def test_heal_runtime_version_purges_and_records_when_active_version_unrecoverable(health_mgr, fake_root):
    engine_dir = os.path.join(fake_root, "bin", "node")
    ver_dir = os.path.join(engine_dir, "20.11.0")
    fallback_dir = os.path.join(engine_dir, "18.19.0")
    os.makedirs(ver_dir, exist_ok=True)
    os.makedirs(fallback_dir, exist_ok=True)

    exe_path = os.path.join(ver_dir, "node.exe" if sys.platform == 'win32' else "bin/node")
    active_versions = {"node": "20.11.0"}
    result = {"healthy_count": 0, "recovered": [], "purged": [], "deferred_offline": []}
    health_mgr.api.runtimes_manager.install_runtime.return_value = {"status": "error"}

    changed = health_mgr._heal_runtime_version(
        health_mgr.api.runtimes_manager,
        "node",
        "20.11.0",
        ver_dir,
        exe_path,
        True,
        result,
        engine_dir,
        active_versions,
    )

    assert changed is True
    assert not os.path.exists(ver_dir)
    assert active_versions["node"] == "18.19.0"
    assert len(result["purged"]) == 1
    assert result["purged"][0]["module"] == "Node 20.11.0"

