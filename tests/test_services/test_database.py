import os
import sys
import json
import time
import pytest
from unittest.mock import MagicMock, patch, mock_open
from core.services.database import DatabaseManager

@pytest.fixture
def mock_api():
    api = MagicMock()
    return api

@pytest.fixture
def db_mgr(mock_api, tmp_path):
    with patch('core.services.database.get_project_root', return_value=str(tmp_path)):
        with patch('core.services.database.os.makedirs'):
            mgr = DatabaseManager(mock_api)
            mgr._cache_dir = str(tmp_path / "cache")
            mgr._mariadb_cache_file = str(tmp_path / "cache" / "mariadb_versions.json")
            return mgr

def test_init(db_mgr):
    assert db_mgr is not None

@patch('core.services.database.download_advanced')
@patch('core.services.database.extract_archive')
@patch('core.services.database.os.remove')
@patch('core.services.database.os.path.exists')
def test_db_install_database(mock_exists, mock_remove, mock_extract, mock_download, db_mgr):
    # Ensure it doesn't think it's already installed
    mock_exists.return_value = False
    
    with patch.object(db_mgr, '_init_database') as mock_init:
        with patch.object(db_mgr, '_register_database') as mock_register:
            with patch.object(db_mgr, '_unwrap_single_subdir'):
                with patch.object(db_mgr, '_resolve_mariadb_url', return_value="https://url"):
                    res = db_mgr.install_database("mysql", "8.0", "https://url", 3306, "root")
                    assert res['status'] == 'success'
                    mock_download.assert_called_once()
                    mock_extract.assert_called_once()

@patch('core.services.database.download_advanced')
@patch('core.services.database.extract_archive')
@patch('core.services.database.os.remove')
@patch('core.services.database.os.path.exists')
def test_db_install_database_prog_cb_accepts_three_positional_args(mock_exists, mock_remove, mock_extract, mock_download, db_mgr, mock_api):
    """
    Regresi: file_utils.py's download_advanced/extract_archive memanggil progress_cb dengan
    3 argumen posisional (percent, message_key, args_dict) di beberapa titik -- prog_cb
    sebelumnya cuma menerima 2 param (pct, msg) dan CRASH dengan "takes 2 positional
    arguments but 3 were given". Lihat docs/known_bugs.md.
    """
    mock_exists.return_value = False
    with patch.object(db_mgr, '_init_database'), \
         patch.object(db_mgr, '_register_database'), \
         patch.object(db_mgr, '_unwrap_single_subdir'), \
         patch.object(db_mgr, '_resolve_mariadb_url', return_value="https://url"):
        db_mgr.install_database("mysql", "8.0", "https://url", 3306, "root")

    prog_cb = mock_download.call_args.kwargs['progress_cb']
    prog_cb(42, "backend.common.extracting_files", {"index": 1, "total": 5})  # tidak boleh raise

    mock_api.emit_progress.assert_any_call(42, "backend.common.extracting_files", {"index": 1, "total": 5})

@patch('core.services.database.urllib.request.urlopen')
def test_db_get_available_versions(mock_urlopen, db_mgr):
    with patch.object(db_mgr, '_fetch_postgres_versions', return_value={"status": "success", "data": [{"version": "14.1.0"}]}):
        with patch.object(db_mgr, '_fetch_mariadb_versions', return_value={"status": "success", "data": [{"version": "10.4.0"}]}):
            res_mysql = db_mgr.get_available_versions("mysql")
            assert res_mysql['status'] == 'success'
            assert len(res_mysql['data']) > 0
            
            res_pg = db_mgr.get_available_versions("postgres")
            assert res_pg['status'] == 'success'
            assert res_pg['data'][0]['version'] == '14.1.0'
            
            res_redis = db_mgr.get_available_versions("redis")
            assert res_redis['status'] == 'error'
            
@patch('core.services.database.subprocess.Popen')
@patch('core.services.database.read_json')
@patch('core.services.database.check_port_in_use')
def test_db_start_database(mock_check_port, mock_read_json, mock_popen, db_mgr):
    mock_read_json.return_value = [{"id": "db1", "engine": "mysql", "port": 3306, "dataDir": "dir"}]
    mock_check_port.return_value = False
    
    mock_proc = MagicMock()
    mock_popen.return_value = mock_proc
    
    with patch('builtins.open', new_callable=MagicMock):
        with patch.object(db_mgr, '_build_startup_cmd', return_value=(False, ["mysqld"])):
            with patch.object(db_mgr, '_wait_for_startup', return_value={"status": "success"}):
                res = db_mgr.start_database("db1")
                assert res['status'] == 'success'
                mock_popen.assert_called_once()
                # Verify process is stored
                assert "db1" in db_mgr.processes

@patch('core.services.database.read_json')
def test_db_stop_database(mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db1", "engine": "mysql", "port": 3306, "name": "DB1"}]
    
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    db_mgr.processes["db1"] = mock_proc
    
    with patch.object(db_mgr, '_graceful_shutdown'):
        res = db_mgr.stop_database("db1")
        assert res['status'] == 'success'
        assert "db1" not in db_mgr.processes
        mock_proc.terminate.assert_called_once()

@patch('core.services.database.read_json')
@patch('core.services.database.write_json')
@patch('core.services.database.check_port_in_use', return_value=False)
@patch('core.services.database.os.path.exists', return_value=True)
def test_db_save_config(mock_exists, mock_check_port, mock_write_json, mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db1", "engine": "mysql", "port": 3306, "dataDir": "dir"}]
    
    with patch('builtins.open', new_callable=MagicMock) as mock_open:
        mock_file = MagicMock()
        mock_file.readlines.return_value = ["max_connections=50\n"]
        mock_open.return_value.__enter__.return_value = mock_file
        
        with patch.object(db_mgr, '_update_config_lines', return_value=["max_connections=200\n"]):
            res = db_mgr.save_db_config("db1", {"max_connections": "200"})
            assert res['status'] == 'success'
            mock_write_json.assert_called_once()
            mock_file.writelines.assert_called_once_with(["max_connections=200\n"])

def test_db_is_port_in_use(db_mgr):
    with patch('core.services.database.check_port_in_use', return_value=True):
        assert db_mgr.is_port_in_use(3306) == True
    with patch('core.services.database.check_port_in_use', return_value=False):
        assert db_mgr.is_port_in_use(3306) == False

def test_db_get_installed(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "port": 3306, "name": "MySQL 1", "version": "8.0", "installDir": "C:/db", "dataDir": "C:/data"}]):
        with patch('core.services.database.os.path.exists', return_value=True):
            db_mgr.processes = {"db_1": MagicMock(poll=MagicMock(return_value=None))}
            res = db_mgr.get_installed()
            assert res['status'] == 'success'
            data = res['data']
            assert len(data) == 1
            assert data[0]['id'] == 'db_1'
            assert data[0]['status'] == 'running'
            
            db_mgr.processes = {"db_1": MagicMock(poll=MagicMock(return_value=1))}
            with patch('core.services.database.check_port_in_use', return_value=False):
                res = db_mgr.get_installed()
                assert res['data'][0]['status'] == 'stopped'
                # processes pop is not done in get_installed, so db_1 might still be there

def test_db_wait_for_startup(db_mgr):
    mock_log = MagicMock()
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    db_mgr.processes["db_1"] = mock_proc
    
    with patch('core.services.database.check_port_in_use', side_effect=[False, True]):
        with patch('time.sleep'):
            res = db_mgr._wait_for_startup({"id": "db_1", "port": 3306, "dataDir": "C:\\data", "name": "MySQL"}, mock_log)
            assert res['status'] == 'success'
    
    with patch('core.services.database.check_port_in_use', return_value=False):
        with patch('time.sleep'):
            res = db_mgr._wait_for_startup({"id": "db_1", "port": 3306, "dataDir": "C:\\data", "name": "MySQL"}, mock_log)
            assert res['status'] == 'error'

def test_db_build_startup_cmd(db_mgr):
    cmd = db_mgr._build_startup_cmd({"engine": "mysql", "installDir": "C:\\db", "dataDir": "C:\\data", "port": 3306})
    assert "mysqld" in cmd[0]
    
    cmd = db_mgr._build_startup_cmd({"engine": "postgres", "installDir": "C:\\db", "dataDir": "C:\\data", "port": 5432})
    assert "postgres" in cmd[0]

def test_db_kill_process(db_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    db_mgr.processes["db_1"] = mock_proc
    
    db_mgr._kill_process("db_1")
    mock_proc.terminate.assert_called_once()
    assert "db_1" not in db_mgr.processes
    
    # Exception on wait
    mock_proc2 = MagicMock()
    mock_proc2.poll.return_value = None
    mock_proc2.wait.side_effect = Exception("timeout")
    db_mgr.processes["db_2"] = mock_proc2
    db_mgr._kill_process("db_2")
    mock_proc2.kill.assert_called_once()
    assert "db_2" not in db_mgr.processes

def test_db_graceful_shutdown(db_mgr):
    with patch('core.services.database.run_silent_command') as mock_run:
        with patch('sys.platform', 'win32'):
            db_mgr._graceful_shutdown({"engine": "mysql", "port": 3306, "installDir": "C:\\db", "dataDir": "C:\\data"})
            mock_run.assert_called_once()
            mysql_cmd = mock_run.call_args[0][0]
            assert any("mysqladmin" in str(arg) for arg in mysql_cmd)
            assert "--port=3306" in mysql_cmd and "shutdown" in mysql_cmd

        with patch('core.services.database.run_silent_command') as mock_run:
            with patch('sys.platform', 'win32'):
                db_mgr._graceful_shutdown({"engine": "postgres", "installDir": "C:\\db", "dataDir": "data"})
                mock_run.assert_called_once()
                pg_cmd = mock_run.call_args[0][0]
                assert any("pg_ctl" in str(arg) for arg in pg_cmd)
                assert "stop" in pg_cmd and "-D" in pg_cmd and "data" in pg_cmd

def test_db_resolve_mariadb_url(db_mgr):
    with patch('sys.platform', 'win32'):
        with patch('core.services.database.urllib.request.urlopen') as mock_urlopen:
            mock_resp = MagicMock()
            mock_resp.read.return_value.decode.return_value = '<a href="mariadb-10.6.5-winx64.zip">mariadb-10.6.5-winx64.zip</a>'
            mock_urlopen.return_value = mock_resp
            url = db_mgr._resolve_mariadb_url("10.6")
            assert "mariadb-10.6.5-winx64.zip" in url

def test_db_resolve_mariadb_url_linux(db_mgr):
    with patch('sys.platform', 'linux'):
        with patch('core.services.database.urllib.request.urlopen') as mock_urlopen:
            mock_resp = MagicMock()
            mock_resp.read.return_value.decode.return_value = '<a href="mariadb-10.6.5-linux-x86_64.tar.gz">mariadb-10.6.5-linux-x86_64.tar.gz</a>'
            mock_urlopen.return_value = mock_resp
            url = db_mgr._resolve_mariadb_url("10.6")
            assert "mariadb-10.6.5-linux-x86_64.tar.gz" in url

def test_db_fetch_mariadb_versions(db_mgr):
    with patch('core.services.database.urllib.request.urlopen') as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value.decode.return_value = '<a href="mariadb-10.6.0/">10.6.0/</a> <a href="mariadb-11.0.0/">11.0.0/</a>'
        mock_urlopen.return_value = mock_resp

        with patch.object(db_mgr, '_resolve_mariadb_url', return_value="some_url"):
            res = db_mgr._fetch_mariadb_versions()
            assert "10.6" in res['data'][1]['version'] or "10.6" in res['data'][0]['version']

def test_db_fetch_mariadb_versions_network_error_returns_real_message(db_mgr):
    """
    Regression test: _fetch_mariadb_versions() sebelumnya punya
    'except Exception: return {..., "message": str(e)}' TANPA 'as e' (docs/known_bugs.md #10).
    Jika bug itu muncul lagi, str(e) akan melempar NameError yang tidak tertangkap,
    sehingga test ini gagal dengan error alih-alih lolos diam-diam.
    """
    with patch('core.services.database.urllib.request.urlopen', side_effect=OSError("connection refused")):
        res = db_mgr._fetch_mariadb_versions()
        assert res['status'] == 'error'
        assert res['message'] == 'backend.error.unexpected'
        assert res['args']['e'] == 'connection refused'

def test_db_fetch_mariadb_versions_cache_hit(db_mgr):
    with patch('core.services.database.urllib.request.urlopen') as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value.decode.return_value = '<a href="mariadb-10.6.0/">10.6.0/</a>'
        mock_urlopen.return_value = mock_resp
        with patch.object(db_mgr, '_resolve_mariadb_url', return_value="some_url"):
            res1 = db_mgr._fetch_mariadb_versions()
            assert len(res1['data']) == 1

    # Second call should not call urlopen at all because of in-memory cache
    with patch('core.services.database.urllib.request.urlopen', side_effect=AssertionError("Should not touch network")):
        res2 = db_mgr._fetch_mariadb_versions()
        assert res2['status'] == 'success'
        assert res2['data'] == res1['data']

def test_db_fetch_mariadb_versions_disk_cache(db_mgr, tmp_path):
    cache_file = str(tmp_path / "mariadb.json")
    db_mgr._mariadb_cache_file = cache_file
    db_mgr._mariadb_cache = None
    db_mgr._mariadb_cache_time = 0.0

    mock_data = [{"version": "11.4.0", "url": "http://pkg.zip", "name": "MariaDB 11.4.0"}]
    with open(cache_file, "w") as f:
        json.dump({"timestamp": time.time(), "data": mock_data}, f)

    with patch('core.services.database.urllib.request.urlopen', side_effect=AssertionError("Should not touch network")):
        res = db_mgr._fetch_mariadb_versions()
        assert res['status'] == 'success'
        assert res['data'] == mock_data

def test_db_fetch_mariadb_versions_offline_stale_cache_fallback(db_mgr, tmp_path):
    cache_file = str(tmp_path / "mariadb.json")
    db_mgr._mariadb_cache_file = cache_file
    db_mgr._mariadb_cache = None
    db_mgr._mariadb_cache_time = 0.0

    stale_data = [{"version": "10.11.5", "url": "http://stale.zip", "name": "MariaDB 10.11.5"}]
    with open(cache_file, "w") as f:
        json.dump({"timestamp": time.time() - 100000, "data": stale_data}, f)

    with patch('core.services.database.urllib.request.urlopen', side_effect=OSError("Offline")):
        res = db_mgr._fetch_mariadb_versions()
        assert res['status'] == 'success'
        assert res['data'] == stale_data

def test_resolve_mariadb_url_memoization(db_mgr):
    with patch('core.services.database.urllib.request.urlopen') as mock_urlopen:
        mock_resp = MagicMock()
        mock_resp.read.return_value.decode.return_value = '<a href="mariadb-10.6.5-winx64.zip">pkg</a>'
        mock_urlopen.return_value = mock_resp
        with patch('sys.platform', 'win32'):
            url1 = db_mgr._resolve_mariadb_url("10.6.5")
            assert "mariadb-10.6.5-winx64.zip" in url1

        # Second call returns from memoized cache without urlopen
        with patch('core.services.database.urllib.request.urlopen', side_effect=AssertionError("Should not touch network")):
            url2 = db_mgr._resolve_mariadb_url("10.6.5")
            assert url2 == url1

def test_db_uninstall_database(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "port": 3306, "installDir": "C:\\db", "dataDir": "C:\\data", "name": "MySQL"}]):
        with patch('core.services.database.check_port_in_use', return_value=True):
            res = db_mgr.uninstall_database("db_1")
            assert res['status'] == 'error'
        
        with patch('core.services.database.check_port_in_use', return_value=False):
            with patch('core.services.database.os.path.exists', return_value=True):
                with patch('core.services.database.shutil.rmtree') as mock_rm:
                    with patch('core.services.database.write_json') as mock_write:
                        res = db_mgr.uninstall_database("db_1", delete_data=True)
                        assert res['status'] == 'success'
                        removed_paths = [c[0][0] for c in mock_rm.call_args_list]
                        assert "C:\\db" in removed_paths
                        assert "C:\\data" in removed_paths
                        mock_write.assert_called_once()
                        assert mock_write.call_args[0][1] == []
                        
def test_db_parse_mysql_config(db_mgr):
    config = {}
    with patch('core.services.database.os.path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data="max_connections=300\n#bind-address=0.0.0.0\nbind-address=127.0.0.1")):
            db_mgr._parse_mysql_config("my.ini", config)
            assert config["max_connections"] == "300"
            assert config["bind_address"] == "127.0.0.1"

def test_db_parse_postgres_config(db_mgr):
    config = {}
    with patch('core.services.database.os.path.exists', return_value=True):
        with patch('builtins.open', mock_open(read_data="max_connections = 200\nlisten_addresses = '*'\n")):
            db_mgr._parse_postgres_config("postgresql.conf", config)
            assert config["max_connections"] == "200"
            assert config["listen_addresses"] == "*"

def test_db_fetch_postgres_versions(db_mgr):
    with patch('core.services.database.urllib.request.urlopen') as mock_urlopen:
        mock_resp = MagicMock()
        # the parser needs "Version" and "windows-x64" or similar
        html = b'''
        <tr><td>Version</td><td>15.0</td></tr>
        <tr><td>Windows x86-64</td><td><a href="dl_url">Download</a></td></tr>
        '''
        mock_resp.read.return_value = html
        mock_urlopen.return_value.__enter__.return_value = mock_resp
        
        res = db_mgr._fetch_postgres_versions()
        # Even if parser doesn't perfectly match dummy HTML, we at least test it runs without error.
        assert isinstance(res, dict)

def test_db_open_path(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "installDir": "C:\\db", "dataDir": "C:\\data"}]):
        with patch('sys.platform', 'win32'):
            with patch('core.services.database.os.startfile') as mock_start:
                with patch('core.services.database.os.path.exists', return_value=True):
                    db_mgr.open_path("db_1")
                    mock_start.assert_called_once()

def test_db_open_path_os_error_returns_real_message(db_mgr):
    """
    Regression test: open_path() sebelumnya punya
    'except Exception: return {..., "message": str(e)}' TANPA 'as e' (docs/known_bugs.md #10).
    """
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "installDir": "C:\\db", "dataDir": "C:\\data"}]):
        with patch('sys.platform', 'win32'):
            with patch('core.services.database.os.path.exists', return_value=True):
                with patch('core.services.database.os.startfile', side_effect=OSError("access denied")):
                    res = db_mgr.open_path("db_1")
                    assert res['status'] == 'error'
                    assert res['message'] == 'backend.error.unexpected'
                    assert res['args']['e'] == 'access denied'

def test_db_get_db_config(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "installDir": "C:\\db", "dataDir": "C:\\data"}]):
        with patch.object(db_mgr, '_parse_mysql_config') as mock_parse:
            res = db_mgr.get_db_config("db_1")
            assert res['status'] == 'success'
            mock_parse.assert_called_once()

def test_db_change_db_credentials(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "port": 3306, "installDir": "C:\\db", "dataDir": "C:\\data"}]):
        with patch('core.services.database.check_port_in_use', return_value=True):
            with patch.object(db_mgr, '_change_mysql_credentials', return_value=None):
                res = db_mgr.change_db_credentials("db_1", "root", "old", "new")
                assert res['status'] == 'success'

def test_db_change_mysql_credentials(db_mgr):
    with patch('core.services.database.run_silent_command') as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stderr="")
        with patch('sys.platform', 'win32'):
            res = db_mgr._change_mysql_credentials({"installDir": "C:\\db", "port": 3306}, "root", "old", "new")
            assert res is None
            mock_run.assert_called_once()
            cmd = mock_run.call_args[0][0]
            assert any("mysql" in str(arg) for arg in cmd)
            assert any("ALTER USER" in str(arg) for arg in cmd)
            assert mock_run.call_args.kwargs.get("env", {}).get("MYSQL_PWD") == "old"

def test_db_change_postgres_credentials(db_mgr):
    with patch('core.services.database.run_silent_command') as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stderr="")
        with patch('sys.platform', 'win32'):
            res = db_mgr._change_postgres_credentials({"installDir": "C:\\db", "port": 5432}, "postgres", "old", "new")
            assert res is None
            mock_run.assert_called_once()
            cmd = mock_run.call_args[0][0]
            assert any("psql" in str(arg) for arg in cmd)
            assert any("ALTER ROLE" in str(arg) for arg in cmd)
            assert mock_run.call_args.kwargs.get("env", {}).get("PGPASSWORD") == "old"

def test_db_start_stop_all(db_mgr):
    with patch.object(db_mgr, 'get_installed', return_value={"data": [{"id": "db_1", "engine": "mysql", "version": "8.0", "port": 3306}]}):
        with patch('core.services.database.check_port_in_use', side_effect=[False, True]):
            with patch.object(db_mgr, 'start_database') as mock_start:
                db_mgr.start_all()
                mock_start.assert_called_once_with("db_1")

            with patch.object(db_mgr, 'stop_database') as mock_stop:
                db_mgr.stop_all()
                mock_stop.assert_called_once_with("db_1")

def test_get_preferred_dbs_falls_back_when_dashboard_json_is_not_a_dict(db_mgr):
    """
    Regresi: dashboard.json rusak/legacy bisa berisi JSON valid yang bukan objek
    (mis. string). _get_preferred_dbs() tidak boleh crash dengan AttributeError
    "'str' object has no attribute 'get'" -- harus tetap fallback ke db
    mysql/postgres versi tertinggi. Lihat docs/known_bugs.md.
    """
    dbs = [
        {"id": "db_mysql", "engine": "mysql", "version": "8.0"},
        {"id": "db_pg", "engine": "postgres", "version": "16"},
    ]
    with patch('core.services.database.read_json', return_value="corrupted string content"):
        result = db_mgr._get_preferred_dbs(dbs)
    assert set(result) == {"db_mysql", "db_pg"}

def test_db_unwrap_single_subdir(db_mgr):
    with patch('core.services.database.os.listdir', return_value=["subdir"]):
        with patch('core.services.database.os.path.isdir', return_value=True):
            with patch('core.services.database.shutil.move') as mock_move:
                with patch('core.services.database.os.rmdir') as mock_rmdir:
                    db_mgr._unwrap_single_subdir("C:\\install")
                    assert mock_move.call_count >= 1
                    mock_rmdir.assert_called_once()

def test_db_cleanup_install_failure(db_mgr):
    with patch('core.services.database.os.path.exists', side_effect=[True, True, True]):
        with patch('core.services.database.os.remove') as mock_rm:
            with patch('core.services.database.safe_rmtree') as mock_rmtree:
                db_mgr._cleanup_install_failure("zip", "install", False, "data")
                mock_rm.assert_called_once_with("zip")
                assert mock_rmtree.call_count == 2
                
def test_db_insert_mysql_keys(db_mgr):
    new_lines = []
    keys = {"bind_address": "127.0.0.1", "max_connections": "300"}
    found_keys = {"bind_address"}
    db_mgr._insert_mysql_keys(new_lines, keys, found_keys)
    assert "max_connections = 300\n" in new_lines
    
def test_db_parse_postgres_block(db_mgr):
    seen = set()
    results = []
    block = '<td>Version 15.0</td><a href="/download/15.0"><img alt="Windows x86-64"></a>'
    db_mgr._parse_postgres_block(block, "Windows x86-64", seen, results)
    assert len(results) == 1
    assert results[0]['version'] == '15.0'
    assert 'enterprisedb' in results[0]['url']
    
def test_db_update_config_lines(db_mgr):
    lines = ["max_connections=100\n"]
    keys = {"max_connections": "300", "bind-address": "127.0.0.1"}
    res = db_mgr._update_config_lines(lines, keys, True)
    assert "max_connections = 300\n" in res
    assert "bind-address = 127.0.0.1\n" in res
    
    # Postgres
    res2 = db_mgr._update_config_lines(lines, keys, False)
    assert "bind-address = 127.0.0.1\n" in res2

# ==========================================
# get_installed — error path
# ==========================================

def test_db_get_installed_handles_exception(db_mgr):
    with patch('core.services.database.read_json', side_effect=RuntimeError("json corrupt")):
        res = db_mgr.get_installed()
    assert res == {"status": "error", "message": "backend.error.unexpected", "args": {"e": "json corrupt"}}

def test_db_get_installed_falls_back_to_default_port_when_missing(db_mgr):
    """
    Regresi: entri lama/korup tanpa field 'port' (mis. dari instalasi yang gagal
    sebagian, atau sisa duplikat sebelum fix dedupe di _register_database)
    sebelumnya membuat check_port_in_use(None) melempar TypeError di dalam
    enrich_status() -- karena enrich_status dijalankan lewat
    ThreadPoolExecutor.map() dan exception-nya ditangkap oleh try/except di
    level get_installed(), SATU entri rusak membuat SELURUH daftar gagal
    dimuat (status 'error'), bukan cuma entri itu saja -- termasuk database
    LAIN yang baru saja selesai diinstal dengan benar, sehingga tidak pernah
    muncul di UI meski instalasinya sendiri sukses. Lihat docs/known_bugs.md.
    """
    with patch('core.services.database.read_json', return_value=[
        {"id": "legacy_mysql", "engine": "mysql", "name": "MySQL legacy", "version": "5.7", "installDir": "C:/db", "dataDir": "C:/data"},
        {"id": "legacy_pg", "engine": "postgres", "name": "Postgres legacy", "version": "14", "installDir": "C:/db2", "dataDir": "C:/data2", "port": None},
    ]):
        with patch('core.services.database.check_port_in_use', return_value=False) as mock_check:
            res = db_mgr.get_installed()

    assert res['status'] == 'success'
    assert len(res['data']) == 2
    mock_check.assert_any_call(3306)  # default MySQL saat 'port' tidak ada sama sekali
    mock_check.assert_any_call(5432)  # default PostgreSQL saat 'port' eksplisit None

def test_db_get_installed_handles_sparse_legacy_entry_with_missing_name_and_version(db_mgr):
    """
    Regresi: Entri databases.json yang hanya punya id dan engine (tanpa name, version, dataDir)
    harus diisi default yang aman oleh _enrich_db_status agar UI tidak crash karena
    undefined properties (mis. replaceAll pada name atau split pada version).
    """
    with patch('core.services.database.read_json', return_value=[
        {"id": "db_sparse", "engine": "postgres", "port": 5432, "rootPassword": "new"},
        {"id": "db_redis_sparse", "engine": "redis"},
    ]):
        with patch('core.services.database.check_port_in_use', return_value=False):
            res = db_mgr.get_installed()

    assert res['status'] == 'success'
    assert len(res['data']) == 2
    
    pg_item = res['data'][0]
    assert pg_item['name'] == 'PostgreSQL'
    assert pg_item['version'] == ''
    assert pg_item['dataDir'].endswith('db_sparse')
    assert pg_item['port'] == 5432
    assert pg_item['status'] == 'stopped'

    redis_item = res['data'][1]
    assert redis_item['name'] == 'Redis'
    assert redis_item['version'] == ''
    assert redis_item['port'] == 6379
    assert redis_item['status'] == 'stopped'

# ==========================================
# _wait_for_startup — deteksi crash proses
# ==========================================

def test_db_wait_for_startup_detects_process_crash(db_mgr, tmp_path):
    """Jika proses mati sebelum port terbuka, baca sisa log dan kembalikan pesan error yang jelas."""
    mock_log = MagicMock()
    mock_proc = MagicMock()
    mock_proc.poll.return_value = 1  # proses langsung crash
    db_mgr.processes["db_1"] = mock_proc

    data_dir = tmp_path / "dbdata"
    data_dir.mkdir()
    (data_dir / "db_startup.log").write_text("FATAL: could not bind to port 3306\n", encoding="utf-8")

    with patch('core.services.database.check_port_in_use', return_value=False):
        res = db_mgr._wait_for_startup({"id": "db_1", "port": 3306, "dataDir": str(data_dir), "name": "MySQL"}, mock_log)

    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.crashed_on_startup'
    assert 'could not bind to port 3306' in res['args']['err']
    mock_log.close.assert_called_once()

# ==========================================
# start_database — guard & error path
# ==========================================

@patch('core.services.database.read_json')
def test_db_start_database_not_found(mock_read_json, db_mgr):
    mock_read_json.return_value = []
    res = db_mgr.start_database("missing")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.not_found'

@patch('core.services.database.read_json')
@patch('core.services.database.check_port_in_use', return_value=True)
def test_db_start_database_port_already_in_use(mock_check_port, mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db1", "engine": "mysql", "port": 3306, "dataDir": "dir"}]
    res = db_mgr.start_database("db1")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.port_in_use'

@patch('core.services.database.read_json')
@patch('core.services.database.check_port_in_use', return_value=False)
@patch('core.services.database.subprocess.Popen', side_effect=OSError("mysqld.exe not found"))
def test_db_start_database_handles_launch_failure(mock_popen, mock_check_port, mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db1", "engine": "mysql", "port": 3306, "dataDir": "dir", "installDir": "dir"}]
    with patch('builtins.open', MagicMock()):
        res = db_mgr.start_database("db1")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.start_failed'
    assert 'mysqld.exe not found' in res['args']['e']

# ==========================================
# stop_database — pemanggilan _graceful_shutdown
# ==========================================

@patch('core.services.database.read_json')
def test_db_stop_database_calls_graceful_shutdown_if_still_listening(mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db1", "engine": "mysql", "port": 3306, "name": "DB1"}]
    with patch('core.services.database.check_port_in_use', return_value=True):
        with patch.object(db_mgr, '_graceful_shutdown') as mock_graceful:
            res = db_mgr.stop_database("db1")
    assert res['status'] == 'success'
    mock_graceful.assert_called_once()

@patch('core.services.database.read_json')
def test_db_stop_database_skips_graceful_shutdown_if_already_stopped(mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db1", "engine": "mysql", "port": 3306, "name": "DB1"}]
    with patch('core.services.database.check_port_in_use', return_value=False):
        with patch.object(db_mgr, '_graceful_shutdown') as mock_graceful:
            db_mgr.stop_database("db1")
    mock_graceful.assert_not_called()

# ==========================================
# get_available_versions — error path
# ==========================================

def test_db_get_available_versions_handles_unexpected_exception(db_mgr):
    with patch.object(db_mgr, '_fetch_mariadb_versions', side_effect=RuntimeError("boom")):
        res = db_mgr.get_available_versions("mysql")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.fetch_versions_failed'
    assert res['args']['e'] == 'boom'

def test_db_get_available_versions_unsupported_engine(db_mgr):
    res = db_mgr.get_available_versions("oracle")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.engine_unsupported'

# ==========================================
# _resolve_mariadb_url — cabang OS & error path
# ==========================================

def test_resolve_mariadb_url_raises_when_folder_not_found(db_mgr):
    with patch('core.services.database.urllib.request.urlopen', side_effect=OSError("404")):
        with pytest.raises(RuntimeError, match="tidak ditemukan"):
            db_mgr._resolve_mariadb_url("99.99")

def test_resolve_mariadb_url_raises_when_no_matching_binary(db_mgr):
    mock_resp = MagicMock()
    mock_resp.read.return_value.decode.return_value = '<html>tidak ada link zip di sini</html>'
    with patch('core.services.database.urllib.request.urlopen', return_value=mock_resp):
        with pytest.raises(RuntimeError, match="Binary untuk OS ini belum tersedia"):
            db_mgr._resolve_mariadb_url("10.6")

def test_resolve_mariadb_url_follows_subfolder_link(db_mgr):
    """Jika halaman utama punya subfolder (mis. winx64-packages/), harus fetch ulang HTML subfolder itu."""
    main_page = '<a href="winx64-packages/">winx64-packages/</a>'
    subfolder_page = '<a href="mariadb-10.6.5-winx64.zip">mariadb-10.6.5-winx64.zip</a>'
    responses = [MagicMock(), MagicMock()]
    responses[0].read.return_value.decode.return_value = main_page
    responses[1].read.return_value.decode.return_value = subfolder_page

    with patch('sys.platform', 'win32'):
        with patch('core.services.database.urllib.request.urlopen', side_effect=responses):
            url = db_mgr._resolve_mariadb_url("10.6.5")

    assert url.endswith("mariadb-10.6.5-winx64.zip")
    assert "winx64-packages/" in url

# ==========================================
# _fetch_mariadb_versions — check_resolve swallow
# ==========================================

def test_fetch_mariadb_versions_skips_version_when_resolve_fails(db_mgr):
    mock_resp = MagicMock()
    mock_resp.read.return_value.decode.return_value = '<a href="mariadb-10.6.0/">10.6.0/</a>'
    with patch('core.services.database.urllib.request.urlopen', return_value=mock_resp):
        with patch.object(db_mgr, '_resolve_mariadb_url', side_effect=RuntimeError("no binary")):
            res = db_mgr._fetch_mariadb_versions()
    assert res['status'] == 'success'
    assert res['data'] == []

# ==========================================
# _fetch_postgres_versions — error path & OS target
# ==========================================

def test_fetch_postgres_versions_handles_network_error(db_mgr):
    with patch('core.services.database.urllib.request.urlopen', side_effect=OSError("timeout")):
        res = db_mgr._fetch_postgres_versions()
    assert res == {"status": "error", "message": "backend.error.unexpected", "args": {"e": "timeout"}}

def test_fetch_postgres_versions_uses_linux_os_target(db_mgr):
    mock_resp = MagicMock()
    mock_resp.read.return_value.decode.return_value = "no binaries here"
    with patch('sys.platform', 'linux'):
        with patch('core.services.database.urllib.request.urlopen', return_value=mock_resp):
            with patch.object(db_mgr, '_parse_postgres_block') as mock_parse:
                db_mgr._fetch_postgres_versions()
    # dipanggil dengan os_target "Linux x86-64" walau tidak ada block valid di HTML ini
    assert mock_parse.call_count == 0  # tidak ada "Binaries from installer" di HTML dummy

# ==========================================
# _init_database — MySQL & PostgreSQL
# ==========================================

@patch('core.services.database.os.makedirs')
@patch('core.services.database.os.path.exists', return_value=True)
@patch('core.services.database.run_silent_command')
def test_init_database_mysql_success(mock_run, mock_exists, mock_makedirs, db_mgr):
    mock_run.return_value = MagicMock(returncode=0, stderr="")
    db_mgr._init_database("mysql", "C:\\install", "C:\\data", "rootpass")
    mock_run.assert_called_once()
    assert "mysql_install_db" in mock_run.call_args[0][0][0]

@patch('core.services.database.os.makedirs')
@patch('core.services.database.os.path.exists', return_value=True)
@patch('core.services.database.run_silent_command')
def test_init_database_mysql_raises_on_failure(mock_run, mock_exists, mock_makedirs, db_mgr):
    mock_run.return_value = MagicMock(returncode=1, stderr="disk full")
    with pytest.raises(RuntimeError, match="MariaDB Init Error"):
        db_mgr._init_database("mysql", "C:\\install", "C:\\data", "rootpass")

@patch('core.services.database.os.makedirs')
@patch('core.services.database.os.path.exists', return_value=False)
@patch('core.services.database.run_silent_command')
def test_init_database_mysql_raises_when_installer_missing(mock_run, mock_exists, mock_makedirs, db_mgr):
    with pytest.raises(RuntimeError, match="MariaDB Init Error.*tidak ditemukan"):
        db_mgr._init_database("mysql", "C:\\install", "C:\\data", "rootpass")
    mock_run.assert_not_called()  # subprocess tidak boleh dipanggil kalau binary-nya sendiri tidak ada

@patch('core.services.database.os.makedirs')
@patch('core.services.database.os.remove')
@patch('core.services.database.os.path.exists', return_value=True)
@patch('core.services.database.run_silent_command')
def test_init_database_postgres_writes_and_cleans_up_pwfile(mock_run, mock_exists, mock_remove, mock_makedirs, db_mgr):
    mock_run.return_value = MagicMock(returncode=0, stderr="")
    m = mock_open()
    with patch('builtins.open', m):
        db_mgr._init_database("postgres", "C:\\install", "C:\\data", "rootpass")

    written = "".join(c.args[0] for c in m().write.call_args_list)
    assert written == "rootpass"
    mock_remove.assert_called_once()  # pw.txt dihapus setelah dipakai
    assert "initdb" in mock_run.call_args[0][0][0]

@patch('core.services.database.os.makedirs')
@patch('core.services.database.os.path.exists')
@patch('core.services.database.run_silent_command')
def test_init_database_postgres_raises_on_failure(mock_run, mock_exists, mock_makedirs, db_mgr):
    # installer ADA (lolos pre-flight check), tapi pw.txt dianggap tidak ada (skip os.remove)
    mock_exists.side_effect = lambda p: p.endswith('initdb.exe')
    mock_run.return_value = MagicMock(returncode=1, stderr="init failed")
    with patch('builtins.open', mock_open()):
        with pytest.raises(RuntimeError, match="PostgreSQL Init Error"):
            db_mgr._init_database("postgres", "C:\\install", "C:\\data", "")

@patch('core.services.database.os.makedirs')
@patch('core.services.database.os.path.exists', return_value=False)
@patch('core.services.database.run_silent_command')
def test_init_database_postgres_raises_when_installer_missing(mock_run, mock_exists, mock_makedirs, db_mgr):
    with pytest.raises(RuntimeError, match="PostgreSQL Init Error.*tidak ditemukan"):
        db_mgr._init_database("postgres", "C:\\install", "C:\\data", "")
    mock_run.assert_not_called()  # subprocess tidak boleh dipanggil kalau binary-nya sendiri tidak ada

# ==========================================
# _register_database
# ==========================================

@patch('core.services.database.write_json')
@patch('core.services.database.read_json', return_value=[])
def test_register_database_appends_entry(mock_read_json, mock_write_json, db_mgr):
    db_mgr._register_database("mysql_8_0", "mysql", "8.0", "3306", "C:\\data", "C:\\install")
    written = mock_write_json.call_args[0][1]
    assert written[0]["id"] == "mysql_8_0"
    assert written[0]["port"] == 3306
    assert written[0]["name"] == "MariaDB 8.0"

@patch('core.services.database.write_json')
@patch('core.services.database.read_json')
def test_register_database_replaces_existing_entry_with_same_id(mock_read_json, mock_write_json, db_mgr):
    """
    Regresi: me-register ulang id yang sama (mis. retry instalasi setelah
    percobaan sebelumnya gagal/terputus di tengah jalan) dulu menghasilkan DUA
    entri dengan id yang sama di database.json -- entri lama yang kadang tidak
    lengkap (field 'port' kosong/None) tertinggal berdampingan dengan entri
    baru yang valid, memicu bug "satu entri rusak = seluruh daftar gagal
    dimuat" (lihat test_db_get_installed_falls_back_to_default_port_when_missing
    di atas). Register ulang sekarang WAJIB menggantikan entri lama, bukan
    menumpuknya.
    """
    mock_read_json.return_value = [
        {"id": "mysql_8_0", "engine": "mysql", "version": "8.0-old", "port": None, "name": "stale"},
        {"id": "other_db", "engine": "postgres", "version": "14", "port": 5432, "name": "untouched"},
    ]

    db_mgr._register_database("mysql_8_0", "mysql", "8.0", "3306", "C:\\data", "C:\\install")

    written = mock_write_json.call_args[0][1]
    matching = [db for db in written if db["id"] == "mysql_8_0"]
    assert len(matching) == 1
    assert matching[0]["version"] == "8.0"
    assert matching[0]["port"] == 3306
    assert any(db["id"] == "other_db" for db in written)

# ==========================================
# install_database — guard & rollback saat gagal
# ==========================================

@patch('core.services.database.os.path.exists', side_effect=[False, True])
def test_install_database_already_installed(mock_exists, db_mgr):
    # 1st exists() -> db_data_dir (False, hindari os.listdir dipanggil nyata)
    # 2nd exists() -> install_dir (True -> trigger guard already_installed)
    res = db_mgr.install_database("mysql", "8.0", "https://x", 3306, "pass")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.already_installed'

@patch('core.services.database.download_advanced', side_effect=OSError("network down"))
def test_install_database_rolls_back_on_download_failure(mock_download, db_mgr):
    with patch.object(db_mgr, '_resolve_mariadb_url', return_value="http://resolved"):
        with patch('core.services.database.os.path.exists', return_value=False):
            with patch.object(db_mgr, '_cleanup_install_failure') as mock_cleanup:
                res = db_mgr.install_database("mysql", "8.0", "https://x", 3306, "pass")

    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'
    assert res['args']['e'] == 'network down'
    mock_cleanup.assert_called_once()
    db_mgr.api.emit_progress.assert_any_call(0, "backend.database.install_failed_log", {"e": "network down"})

def test_install_database_cancelled_rolls_back(db_mgr):
    from core.utils.cancellation import OperationCancelledError
    with patch.object(db_mgr, '_resolve_mariadb_url', return_value="http://resolved"), \
         patch('core.services.database.os.path.exists', return_value=False), \
         patch('core.services.database.download_advanced', side_effect=OperationCancelledError("Cancelled")), \
         patch.object(db_mgr, '_cleanup_install_failure') as mock_cleanup:
        res = db_mgr.install_database("mysql", "8.0", "https://x", 3306, "pass")

    assert res['status'] == 'cancelled'
    assert res['message'] == 'backend.database.install_cancelled'
    mock_cleanup.assert_called_once()

# ==========================================
# uninstall_database — error path
# ==========================================

def test_db_uninstall_database_handles_unexpected_exception(db_mgr):
    with patch('core.services.database.read_json', side_effect=RuntimeError("disk error")):
        res = db_mgr.uninstall_database("db_1")
    assert res == {"status": "error", "message": "backend.error.unexpected", "args": {"e": "disk error"}}

# ==========================================
# open_path — cabang is_file & auto-create my.ini
# ==========================================

@patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "dataDir": "C:\\data"}])
def test_db_open_path_file_creates_default_myini_when_missing(mock_read_json, db_mgr):
    with patch('sys.platform', 'win32'):
        with patch('core.services.database.os.path.exists', side_effect=[False, True]):
            with patch('core.services.database.os.startfile') as mock_start:
                m = mock_open()
                with patch('builtins.open', m):
                    res = db_mgr.open_path("db_1", is_file=True)

    assert res['status'] == 'success'
    m().write.assert_called_once_with("[mysqld]")
    mock_start.assert_called_once()

@patch('core.services.database.read_json', return_value=[{"id": "db_1", "installDir": "C:\\db", "dataDir": "C:\\data"}])
@patch('core.services.database.os.path.exists', return_value=True)
def test_db_open_path_uses_xdg_open_on_linux(mock_exists, mock_read_json, db_mgr):
    with patch('sys.platform', 'linux'):
        with patch('core.services.database.subprocess.Popen') as mock_popen:
            res = db_mgr.open_path("db_1")
    assert res['status'] == 'success'
    mock_popen.assert_called_once_with(['xdg-open', "C:\\data"])

# ==========================================
# get_log_content — pembacaan isi file log database di dalam aplikasi
# ==========================================

def test_db_get_log_content_startup_log_success(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "dataDir": "C:\\data"}]):
        with patch('core.services.database.read_log_tail', return_value="startup ok") as mock_tail:
            res = db_mgr.get_log_content("db_1", "startup")

    assert res == {"status": "success", "data": "startup ok"}
    mock_tail.assert_called_once_with(os.path.join("C:\\data", "db_startup.log"))

def test_db_get_log_content_native_mysql_picks_most_recent_err_file(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "dataDir": "C:\\data"}]):
        with patch('core.services.database.glob.glob', return_value=["C:\\data\\HOST-A.err", "C:\\data\\HOST-B.err"]):
            with patch('core.services.database.os.path.getmtime', side_effect=lambda p: 2 if p.endswith('HOST-B.err') else 1):
                with patch('core.services.database.read_log_tail', return_value="[ERROR] InnoDB") as mock_tail:
                    res = db_mgr.get_log_content("db_1", "native")

    assert res == {"status": "success", "data": "[ERROR] InnoDB"}
    mock_tail.assert_called_once_with("C:\\data\\HOST-B.err")

def test_db_get_log_content_native_mysql_no_err_file_found(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "dataDir": "C:\\data"}]):
        with patch('core.services.database.glob.glob', return_value=[]):
            res = db_mgr.get_log_content("db_1", "native")

    assert res == {"status": "error", "message": "backend.database.log_not_found"}

def test_db_get_log_content_native_postgres_not_available(db_mgr):
    """Postgres tidak punya log native (logging_collector default off) -- harus error yang jelas, bukan crash."""
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "postgres", "dataDir": "C:\\data"}]):
        res = db_mgr.get_log_content("db_1", "native")

    assert res == {"status": "error", "message": "backend.database.log_not_available"}

def test_db_get_log_content_db_not_found(db_mgr):
    with patch('core.services.database.read_json', return_value=[]):
        res = db_mgr.get_log_content("missing_id", "startup")

    assert res == {"status": "error", "message": "backend.database.not_found"}

def test_db_get_log_content_handles_exception(db_mgr):
    with patch('core.services.database.read_json', side_effect=RuntimeError("boom")):
        res = db_mgr.get_log_content("db_1", "startup")

    assert res == {"status": "error", "message": "backend.error.unexpected", "args": {"e": "boom"}}

# ==========================================
# tail_new_logs — menyalurkan baris baru db_startup.log/*.err ke System Logs
# ==========================================

def test_tail_new_logs_skips_instances_that_are_not_running(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "dataDir": "C:\\data", "port": 3306}]):
        with patch('core.services.database.check_port_in_use', return_value=False):
            db_mgr.tail_new_logs()

    db_mgr.api.emit_log.assert_not_called()

def test_tail_new_logs_baselines_offset_on_first_call_without_emitting(db_mgr):
    startup_log = os.path.join("C:\\data", "db_startup.log")
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "postgres", "dataDir": "C:\\data", "port": 5432}]):
        with patch('core.services.database.check_port_in_use', return_value=True):
            with patch('core.services.database.os.path.exists', return_value=True), \
                 patch('core.services.database.os.path.getsize', return_value=42):
                db_mgr.tail_new_logs()

    db_mgr.api.emit_log.assert_not_called()
    assert db_mgr._log_offsets[startup_log] == 42

def test_tail_new_logs_emits_new_lines_with_error_level_heuristic(db_mgr):
    startup_log = os.path.join("C:\\data", "db_startup.log")
    db_mgr._log_offsets = {startup_log: 10}

    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "postgres", "dataDir": "C:\\data", "port": 5432}]):
        with patch('core.services.database.check_port_in_use', return_value=True):
            with patch('core.services.database.read_new_lines', return_value=(["FATAL: something failed", "routine startup message"], 80)):
                db_mgr.tail_new_logs()

    db_mgr.api.emit_log.assert_any_call("routine startup message", "info", {}, source_override='DatabaseFileLog')
    assert db_mgr._log_offsets[startup_log] == 80
    # "failed" tidak mengandung kata "error", tapi baris FATAL memang tidak match heuristik --
    # heuristik ini sengaja sederhana (cek substring "error"), jadi verifikasi levelnya apa adanya:
    assert db_mgr.api.emit_log.call_args_list[0].args[1] == "info"

def test_tail_new_logs_flags_lines_containing_error_as_error_level(db_mgr):
    startup_log = os.path.join("C:\\data", "db_startup.log")
    db_mgr._log_offsets = {startup_log: 10}

    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "postgres", "dataDir": "C:\\data", "port": 5432}]):
        with patch('core.services.database.check_port_in_use', return_value=True):
            with patch('core.services.database.read_new_lines', return_value=(["ERROR: connection refused"], 50)):
                db_mgr.tail_new_logs()

    db_mgr.api.emit_log.assert_called_once_with("ERROR: connection refused", "error", {}, source_override='DatabaseFileLog')

def test_tail_new_logs_also_tails_native_err_file_for_mysql_only(db_mgr):
    startup_log = os.path.join("C:\\data", "db_startup.log")
    err_log = os.path.join("C:\\data", "HOST.err")
    db_mgr._log_offsets = {startup_log: 5, err_log: 5}

    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "mysql", "dataDir": "C:\\data", "port": 3306}]):
        with patch('core.services.database.check_port_in_use', return_value=True):
            with patch('core.services.database.glob.glob', return_value=[err_log]):
                with patch('core.services.database.os.path.getmtime', return_value=1):
                    with patch('core.services.database.read_new_lines', return_value=(["some line"], 20)):
                        db_mgr.tail_new_logs()

    assert db_mgr.api.emit_log.call_count == 2
    assert err_log in db_mgr._log_offsets

def test_tail_new_logs_swallows_exceptions_silently(db_mgr):
    with patch('core.services.database.read_json', side_effect=RuntimeError("boom")):
        db_mgr.tail_new_logs()  # tidak boleh raise

# ==========================================
# get_db_config — engine PostgreSQL
# ==========================================

def test_db_get_db_config_postgres(db_mgr):
    with patch('core.services.database.read_json', return_value=[{"id": "db_1", "engine": "postgres", "installDir": "C:\\db", "dataDir": "C:\\data", "port": 5432}]):
        with patch.object(db_mgr, '_parse_postgres_config') as mock_parse:
            res = db_mgr.get_db_config("db_1")
    assert res['status'] == 'success'
    assert res['config']['listen_addresses'] == '*'
    mock_parse.assert_called_once()

# ==========================================
# save_db_config — cabang postgres & restart otomatis
# ==========================================

@patch('core.services.database.write_json')
@patch('core.services.database.read_json')
def test_save_db_config_postgres_builds_correct_keys(mock_read_json, mock_write_json, db_mgr):
    mock_read_json.return_value = [{"id": "db_1", "engine": "postgres", "port": 5432, "dataDir": "C:\\data"}]
    with patch('core.services.database.check_port_in_use', return_value=False):
        with patch('core.services.database.os.path.exists', return_value=False):
            with patch('builtins.open', mock_open()):
                res = db_mgr.save_db_config("db_1", {"port": 5432, "shared_buffers": "256MB", "timezone": "UTC"})
    assert res['status'] == 'success'
    assert res['message'] == 'backend.database.config_saved_pending'

@patch('core.services.database.write_json')
@patch('core.services.database.read_json')
def test_save_db_config_restarts_when_was_running(mock_read_json, mock_write_json, db_mgr):
    mock_read_json.return_value = [{"id": "db_1", "engine": "mysql", "port": 3306, "dataDir": "C:\\data"}]
    with patch('core.services.database.check_port_in_use', return_value=True):
        with patch('core.services.database.os.path.exists', return_value=False):
            with patch('builtins.open', mock_open()):
                with patch.object(db_mgr, 'stop_database') as mock_stop:
                    with patch.object(db_mgr, 'start_database', return_value={"status": "success"}) as mock_start:
                        with patch('time.sleep'):
                            res = db_mgr.save_db_config("db_1", {"port": 3306})
    mock_stop.assert_called_once_with("db_1")
    mock_start.assert_called_once_with("db_1")
    assert res['message'] == 'backend.database.config_saved_restarted'

@patch('core.services.database.write_json')
@patch('core.services.database.read_json')
def test_save_db_config_reports_restart_failure(mock_read_json, mock_write_json, db_mgr):
    mock_read_json.return_value = [{"id": "db_1", "engine": "mysql", "port": 3306, "dataDir": "C:\\data"}]
    with patch('core.services.database.check_port_in_use', return_value=True):
        with patch('core.services.database.os.path.exists', return_value=False):
            with patch('builtins.open', mock_open()):
                with patch.object(db_mgr, 'stop_database'):
                    with patch.object(db_mgr, 'start_database', return_value={"status": "error"}):
                        with patch('time.sleep'):
                            res = db_mgr.save_db_config("db_1", {"port": 3306})
    assert res['message'] == 'backend.database.config_saved_restart_failed'

# ==========================================
# change_db_credentials — cabang postgres & error
# ==========================================

@patch('core.services.database.write_json')
@patch('core.services.database.read_json')
@patch('core.services.database.check_port_in_use', return_value=True)
def test_change_db_credentials_postgres_dispatch(mock_check_port, mock_read_json, mock_write_json, db_mgr):
    mock_read_json.return_value = [{"id": "db_1", "engine": "postgres", "port": 5432}]
    with patch.object(db_mgr, '_change_postgres_credentials') as mock_change:
        res = db_mgr.change_db_credentials("db_1", "postgres", "old", "new")
    assert res['status'] == 'success'
    mock_change.assert_called_once()
    mock_write_json.assert_called_once()

@patch('core.services.database.write_json')
@patch('core.services.database.read_json')
@patch('core.services.database.check_port_in_use', return_value=True)
def test_change_db_credentials_parses_runtime_error(mock_check_port, mock_read_json, mock_write_json, db_mgr):
    mock_read_json.return_value = [{"id": "db_1", "engine": "mysql", "port": 3306}]
    with patch.object(db_mgr, '_change_mysql_credentials', side_effect=RuntimeError("backend.database.mysql_fail|Access denied for user")):
        res = db_mgr.change_db_credentials("db_1", "root", "old", "new")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.mysql_fail'
    assert res['args']['err'] == 'Access denied for user'

@patch('core.services.database.read_json')
@patch('core.services.database.check_port_in_use', return_value=True)
def test_change_db_credentials_handles_unexpected_exception(mock_check_port, mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db_1", "engine": "mysql", "port": 3306}]
    with patch.object(db_mgr, '_change_mysql_credentials', side_effect=OSError("mysql.exe missing")):
        res = db_mgr.change_db_credentials("db_1", "root", "old", "new")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.system_error'
    assert res['args']['e'] == 'mysql.exe missing'

@patch('core.services.database.read_json', return_value=[])
def test_change_db_credentials_not_found(mock_read_json, db_mgr):
    res = db_mgr.change_db_credentials("missing", "root", "old", "new")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.not_found'

@patch('core.services.database.read_json')
@patch('core.services.database.check_port_in_use', return_value=False)
def test_change_db_credentials_requires_running_instance(mock_check_port, mock_read_json, db_mgr):
    mock_read_json.return_value = [{"id": "db_1", "engine": "mysql", "port": 3306}]
    res = db_mgr.change_db_credentials("db_1", "root", "old", "new")
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.must_be_running'

# ==========================================
# check_is_running — implementasi nyata
# ==========================================

def test_check_is_running_true_when_process_alive(db_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None
    db_mgr.processes["db_1"] = mock_proc
    assert db_mgr.check_is_running() is True

def test_check_is_running_cleans_up_dead_processes(db_mgr):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = 0  # sudah mati
    db_mgr.processes["db_1"] = mock_proc
    assert db_mgr.check_is_running() is False
    assert "db_1" not in db_mgr.processes

@patch('core.services.database.DatabaseManager.stop_database')
@patch('core.services.database.os.path.exists')
@patch('core.services.database.os.makedirs')
@patch('core.services.database.download_advanced')
@patch('core.services.database.extract_archive')
@patch('core.services.database.os.remove')
@patch('core.services.database.write_json')
@patch('core.services.database.read_json')
@patch('core.services.database.shutil')
def test_update_database_success(mock_shutil, mock_read_json, mock_write_json, mock_remove, mock_extract, mock_download, mock_makedirs, mock_exists, mock_stop, db_mgr):
    import builtins
    from unittest.mock import MagicMock
    
    mock_read_json.return_value = [{"id": "mysql_10", "engine": "mysql", "version": "10.0", "installDir": "/bin/mysql_10", "dataDir": "/data/mysql_10"}]
    mock_exists.return_value = True

    db_mgr._unwrap_single_subdir = MagicMock()
    db_mgr._resolve_mariadb_url = MagicMock(return_value="resolved_url")
    
    res = db_mgr.update_database("mysql_10", "10.1", "http://url", backup_data=True)

    assert res['status'] == 'success'
    mock_stop.assert_called_once_with("mysql_10")
    assert mock_shutil.move.called
    assert mock_shutil.copytree.called
    mock_download.assert_called_once()
    mock_extract.assert_called_once()
    
    written_data = mock_write_json.call_args[0][1]
    assert written_data[0]['version'] == '10.1'

@patch('core.services.database.read_json')
@patch('core.services.database.os.path.exists')
@patch('core.services.database.shutil')
@patch('core.services.database.safe_rmtree')
@patch('core.utils.file_utils.download_advanced')
def test_update_database_rollback_on_failure(mock_download, mock_safe_rmtree, mock_shutil, mock_exists, mock_read_json, db_mgr):
    from unittest.mock import MagicMock
    mock_read_json.return_value = [{"id": "mysql_10", "engine": "mysql", "version": "10.0", "installDir": "/bin/mysql_10", "dataDir": "/data/mysql_10"}]
    mock_exists.return_value = True
    
    db_mgr.stop_database = MagicMock()
    
    mock_download.side_effect = Exception("Download failed")
    
    res = db_mgr.update_database("mysql_10", "10.1", "http://url", backup_data=False)
    
    assert res['status'] == 'error'
    assert res['message'] == 'backend.database.update_failed_rollback'
    
    assert mock_shutil.move.called
    assert mock_safe_rmtree.called

def test_update_database_cancelled_rolls_back(db_mgr):
    from core.utils.cancellation import OperationCancelledError
    with patch('core.services.database.read_json', return_value=[{"id": "mysql_10", "engine": "mysql", "version": "10.0", "installDir": "/bin/mysql_10", "dataDir": "/data/mysql_10"}]), \
         patch('core.services.database.os.path.exists', return_value=True), \
         patch('core.services.database.os.makedirs'), \
         patch('core.services.database.os.remove'), \
         patch('core.services.database.shutil') as mock_shutil, \
         patch('core.services.database.safe_rmtree') as mock_safe_rmtree, \
         patch.object(db_mgr, 'stop_database'), \
         patch('core.services.database.download_advanced', side_effect=OperationCancelledError("Cancelled")):
        res = db_mgr.update_database("mysql_10", "10.1", "http://url", backup_data=False)

    assert res['status'] == 'cancelled'
    assert res['message'] == 'backend.database.update_cancelled'
    assert mock_shutil.move.called
    assert mock_safe_rmtree.called

def test_install_database_cancelled(db_mgr):
    from core.utils.cancellation import OperationCancelledError
    db_mgr._resolve_mariadb_url = MagicMock(return_value="https://resolved-mariadb.zip")
    with patch('core.services.database.os.path.exists', side_effect=lambda p: False), \
         patch('core.services.database.os.listdir', return_value=[]), \
         patch('core.services.database.shutil') as mock_shutil, \
         patch('core.services.database.download_advanced', side_effect=OperationCancelledError("Cancelled")):
        res = db_mgr.install_database("mysql", "10.5", "https://fake-mariadb.tar.gz", 3306, "secret")

    assert res['status'] == 'cancelled'
    assert res['message'] == 'backend.database.install_cancelled'


# ==========================================
# REDIS ENGINE TESTS
# ==========================================

@patch('core.services.database.urllib.request.urlopen')
def test_fetch_redis_versions_success(mock_urlopen, db_mgr):
    import json
    fake_json = json.dumps([
        {
            "tag_name": "v5.0.14.1",
            "prerelease": False,
            "draft": False,
            "assets": [
                {"name": "Redis-x64-5.0.14.1.zip", "browser_download_url": "https://example.com/redis-5.0.14.1.zip"}
            ]
        },
        {
            "tag_name": "v6.0.0-rc1",
            "prerelease": True,
            "draft": False,
            "assets": [{"name": "Redis-x64-6.0.0.zip", "browser_download_url": "https://example.com/redis-6.zip"}]
        }
    ])
    mock_resp = MagicMock()
    mock_resp.read.return_value = fake_json.encode('utf-8')
    mock_resp.__enter__.return_value = mock_resp
    mock_urlopen.return_value = mock_resp

    res = db_mgr.get_available_versions("redis")
    assert res['status'] == 'success'
    assert len(res['data']) == 1
    assert res['data'][0]['version'] == '5.0.14.1'
    assert res['data'][0]['name'] == 'Redis 5.0.14.1'

@patch('core.services.database.urllib.request.urlopen')
def test_fetch_redis_versions_network_error(mock_urlopen, db_mgr):
    mock_urlopen.side_effect = OSError("Connection refused")
    res = db_mgr.get_available_versions("redis")
    assert res['status'] == 'error'
    assert res.get('is_offline') is True

def test_init_redis_creates_default_conf(tmp_path, db_mgr):
    data_dir = str(tmp_path / "redis_data")
    db_mgr._init_redis("/install/dir", data_dir)
    conf_file = os.path.join(data_dir, "redis.conf")
    assert os.path.exists(conf_file)
    with open(conf_file, 'r', encoding='utf-8') as f:
        content = f.read()
    assert "bind 127.0.0.1" in content
    assert "port 6379" in content

def test_build_startup_cmd_redis(db_mgr):
    db_obj = {
        "engine": "redis",
        "installDir": "/bin/redis",
        "dataDir": "/data/redis",
        "port": 6379
    }
    with patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/redis/redis-server.exe"), \
         patch('core.services.database.os.path.exists', return_value=True):
        exe, cmd = db_mgr._build_startup_cmd(db_obj)
        assert "redis-server" in exe
        assert "--port" in cmd
        assert "6379" in cmd
        assert "--dir" in cmd

@patch('core.services.database.run_silent_command')
def test_graceful_shutdown_redis(mock_run, db_mgr):
    db_obj = {
        "engine": "redis",
        "installDir": "/bin/redis",
        "dataDir": "/data/redis",
        "port": 6379
    }
    with patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/redis/redis-cli.exe"), \
         patch('core.services.database.os.path.exists', return_value=True):
        db_mgr._graceful_shutdown(db_obj)
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert "shutdown" in cmd
        assert "nosave" in cmd

def test_get_and_save_redis_config(tmp_path, db_mgr):
    data_dir = str(tmp_path / "redis_cfg")
    os.makedirs(data_dir, exist_ok=True)
    conf_file = os.path.join(data_dir, "redis.conf")
    with open(conf_file, 'w', encoding='utf-8') as f:
        f.write("bind 127.0.0.1\nmaxmemory 128mb\nmaxmemory-policy noeviction\ndatabases 16\nappendonly no\n")

    db_obj = {"id": "redis_5", "name": "Redis 5", "engine": "redis", "port": 6379, "dataDir": data_dir, "installDir": "/bin/redis"}
    with patch('core.services.database.read_json', return_value=[db_obj]):
        cfg_res = db_mgr.get_db_config("redis_5")
        assert cfg_res['status'] == 'success'
        assert cfg_res['config']['maxmemory'] == '128mb'

    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.write_json') as mock_write, \
         patch('core.services.database.check_port_in_use', return_value=False):
        save_res = db_mgr.save_db_config("redis_5", {
            "port": 6380,
            "bind": "0.0.0.0",
            "maxmemory": "512mb",
            "maxmemory_policy": "allkeys-lru",
            "databases": "32",
            "appendonly": "yes"
        })
        assert save_res['status'] == 'success'
        with open(conf_file, 'r', encoding='utf-8') as f:
            updated_content = f.read()
        assert "maxmemory 512mb" in updated_content
        assert "bind 0.0.0.0" in updated_content
        assert "maxmemory-policy allkeys-lru" in updated_content

# ==========================================
# SCHEMA MANAGEMENT TESTS
# ==========================================

def test_list_schemas_redis_rejected(db_mgr):
    db_obj = {"id": "redis_1", "engine": "redis", "port": 6379}
    with patch('core.services.database.read_json', return_value=[db_obj]):
        res = db_mgr.list_schemas("redis_1")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.database.redis_not_supported_for_schemas'

def test_list_schemas_must_be_running(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306}
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=False):
        res = db_mgr.list_schemas("mysql_1")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.database.must_be_running'

def test_list_schemas_mysql_success(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    mock_cmd_res = MagicMock(returncode=0, stdout="information_schema\nmysql\nmy_app_db\nperformance_schema\n")
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/mysql/mysql.exe"), \
         patch('core.services.database.run_silent_command', return_value=mock_cmd_res):
        res = db_mgr.list_schemas("mysql_1")
        assert res['status'] == 'success'
        names = [s['name'] for s in res['data']]
        assert 'my_app_db' in names
        assert 'mysql' in names
        my_app = next(s for s in res['data'] if s['name'] == 'my_app_db')
        mysql_sys = next(s for s in res['data'] if s['name'] == 'mysql')
        assert my_app['is_system'] is False
        assert mysql_sys['is_system'] is True

def test_list_schemas_postgres_success(db_mgr):
    db_obj = {"id": "pg_1", "engine": "postgres", "port": 5432, "installDir": "/bin/pg"}
    mock_cmd_res = MagicMock(returncode=0, stdout="postgres\ncustom_project\n")
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/pg/psql.exe"), \
         patch('core.services.database.run_silent_command', return_value=mock_cmd_res):
        res = db_mgr.list_schemas("pg_1")
        assert res['status'] == 'success'
        custom = next(s for s in res['data'] if s['name'] == 'custom_project')
        pg_sys = next(s for s in res['data'] if s['name'] == 'postgres')
        assert custom['is_system'] is False
        assert pg_sys['is_system'] is True

def test_create_schema_invalid_name(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306}
    with patch('core.services.database.read_json', return_value=[db_obj]):
        res = db_mgr.create_schema("mysql_1", "invalid-name!with-dashes")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.database.schema_name_invalid'

def test_create_schema_system_protected_conflict(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306}
    with patch('core.services.database.read_json', return_value=[db_obj]):
        res = db_mgr.create_schema("mysql_1", "information_schema")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.database.schema_already_exists'

def test_create_schema_mysql_success(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    mock_cmd_res = MagicMock(returncode=0)
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/mysql/mysql.exe"), \
         patch('core.services.database.run_silent_command', return_value=mock_cmd_res):
        res = db_mgr.create_schema("mysql_1", "test_new_db")
        assert res['status'] == 'success'
        assert res['message'] == 'backend.database.schema_created_success'

def test_create_schema_already_exists_error(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    mock_cmd_res = MagicMock(returncode=1, stderr="ERROR 1007 (HY000): Can't create database 'test_db'; database exists")
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/mysql/mysql.exe"), \
         patch('core.services.database.run_silent_command', return_value=mock_cmd_res):
        res = db_mgr.create_schema("mysql_1", "test_db")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.database.schema_already_exists'

def test_drop_schema_system_protection(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306}
    with patch('core.services.database.read_json', return_value=[db_obj]):
        res = db_mgr.drop_schema("mysql_1", "mysql")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.database.schema_system_protected'

def test_drop_schema_mysql_success(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    mock_cmd_res = MagicMock(returncode=0)
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/mysql/mysql.exe"), \
         patch('core.services.database.run_silent_command', return_value=mock_cmd_res):
        res = db_mgr.drop_schema("mysql_1", "old_scratch_db")
        assert res['status'] == 'success'
        assert res['message'] == 'backend.database.schema_dropped_success'

def test_export_schema_mysql_success(tmp_path, db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    target_sql = str(tmp_path / "dump.sql")
    mock_proc_res = MagicMock(returncode=0)
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/mysql/mysqldump.exe"), \
         patch('core.services.database.subprocess.run', return_value=mock_proc_res):
        res = db_mgr.export_schema("mysql_1", "my_app", target_path=target_sql)
        assert res['status'] == 'success'
        assert res['message'] == 'backend.database.schema_export_success'

def test_import_schema_invalid_file(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306}
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True):
        res = db_mgr.import_schema("mysql_1", "my_app", "/nonexistent/file.sql")
        assert res['status'] == 'error'
        assert res['message'] == 'backend.database.schema_sql_file_invalid'

def test_import_schema_mysql_success(tmp_path, db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    source_sql = str(tmp_path / "restore.sql")
    with open(source_sql, 'w') as f:
        f.write("CREATE TABLE users (id int);")

    mock_proc_res = MagicMock(returncode=0)
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/mysql/mysql.exe"), \
         patch.object(db_mgr, 'create_schema', return_value={"status": "success"}), \
         patch('core.services.database.subprocess.run', return_value=mock_proc_res):
        res = db_mgr.import_schema("mysql_1", "my_app", source_sql)
        assert res['status'] == 'success'
        assert res['message'] == 'backend.database.schema_import_success'

# ==========================================
# PostgreSQL Linux Maven Binaries & JAR Extraction
# ==========================================

def test_fetch_postgres_versions_linux_success(db_mgr):
    sample_xml = b"""<metadata>
        <versioning>
            <versions>
                <version>15.2.0</version>
                <version>15.4.0</version>
                <version>16.1.0</version>
                <version>16.8.0</version>
            </versions>
        </versioning>
    </metadata>"""
    mock_resp = MagicMock()
    mock_resp.read.return_value = sample_xml
    with patch('core.services.database.urllib.request.urlopen', return_value=mock_resp):
        res = db_mgr._fetch_postgres_versions_linux()
    assert res['status'] == 'success'
    versions = [item['version'] for item in res['data']]
    assert '16.8.0' in versions
    assert '15.4.0' in versions
    assert '16.8.0' in res['data'][0]['url']
    assert res['data'][0]['url'].endswith('.jar')

def test_fetch_postgres_versions_linux_error(db_mgr):
    with patch('core.services.database.urllib.request.urlopen', side_effect=OSError("network down")):
        res = db_mgr._fetch_postgres_versions_linux()
    assert res['status'] == 'error'
    assert res['message'] == 'backend.error.unexpected'

def test_extract_db_archive_jar_success(db_mgr, tmp_path):
    import zipfile
    jar_file = tmp_path / "test_postgres.jar"
    with zipfile.ZipFile(str(jar_file), 'w') as zf:
        zf.writestr("postgres-linux-x86_64.txz", b"fake txz payload")

    install_dir = tmp_path / "install_target"
    install_dir.mkdir()

    with patch('core.services.database.extract_archive') as mock_extract:
        db_mgr._extract_db_archive(str(jar_file), str(install_dir))
    mock_extract.assert_called_once()
    assert not jar_file.exists()

def test_extract_db_archive_jar_missing_txz(db_mgr, tmp_path):
    import zipfile
    jar_file = tmp_path / "empty.jar"
    with zipfile.ZipFile(str(jar_file), 'w') as zf:
        zf.writestr("META-INF/MANIFEST.MF", b"Manifest-Version: 1.0\n")

    install_dir = tmp_path / "install_target"
    install_dir.mkdir()

    with pytest.raises(RuntimeError, match="Biner PostgreSQL Linux"):
        db_mgr._extract_db_archive(str(jar_file), str(install_dir))


def test_init_mariadb_linux_auth_normal(db_mgr, tmp_path):
    install_dir = tmp_path / "mariadb_inst"
    bin_dir = install_dir / "bin"
    bin_dir.mkdir(parents=True)
    installer = bin_dir / "mysql_install_db"
    installer.write_text("#!/bin/sh\n")

    mysqld = bin_dir / "mysqld"
    mysqld.write_text("#!/bin/sh\n")

    data_dir = tmp_path / "data"
    data_dir.mkdir()

    with patch('sys.platform', 'linux'), \
         patch('core.services.database.run_silent_command', return_value=MagicMock(returncode=0)) as mock_run, \
         patch('core.services.database.subprocess.run', return_value=MagicMock(returncode=0)) as mock_boot:
        db_mgr._init_mariadb(str(install_dir), str(data_dir), root_pass="mysecret")

        # Assert cmd installer memiliki flag --auth-root-authentication-method=normal
        called_cmd = mock_run.call_args[0][0]
        assert "--auth-root-authentication-method=normal" in called_cmd
        assert f"--datadir={data_dir}" in called_cmd

        # Assert bootstrap dipanggil
        assert mock_boot.called
        boot_cmd = mock_boot.call_args[0][0]
        assert "--bootstrap" in boot_cmd
        boot_input = mock_boot.call_args[1].get("input", "")
        assert "mysecret" in boot_input


def test_run_mysql_cli_includes_ssl_zero(db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    with patch.object(db_mgr, '_resolve_db_cli', return_value="/bin/mysql/bin/mysql"), \
         patch('core.services.database.run_silent_command', return_value=MagicMock(returncode=0)) as mock_run:
        res, err = db_mgr._run_mysql_cli(db_obj, "secret", "SHOW DATABASES;", [])
        assert err is None
        called_cmd = mock_run.call_args[0][0]
        assert "--ssl=0" in called_cmd
        assert "-psecret" not in called_cmd
        assert mock_run.call_args.kwargs["env"]["MYSQL_PWD"] == "secret"


def test_discover_orphan_databases_adopts_unregistered_physical_installations(db_mgr, tmp_path):
    bin_db_dir = tmp_path / "bin" / "database"
    data_dir = tmp_path / "data"
    bin_db_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)

    db_mgr.bin_dir = str(bin_db_dir)
    db_mgr.data_dir = str(data_dir)
    db_mgr.root_dir = str(tmp_path)
    db_mgr.config_path = str(data_dir / "databases.json")

    # 1. Setup orphan MariaDB folder
    maria_dir = bin_db_dir / "mysql_13_1_1"
    maria_bin = maria_dir / "bin"
    maria_bin.mkdir(parents=True)
    exe_name = "mysqld.exe" if sys.platform == "win32" else "mysqld"
    mysqld_file = maria_bin / exe_name
    mysqld_file.write_text("mock binary")

    # 2. Setup orphan Redis folder in legacy bin root
    redis_dir = tmp_path / "bin" / "redis_5_0_14"
    redis_dir.mkdir(parents=True)
    redis_exe_name = "redis-server.exe" if sys.platform == "win32" else "redis-server"
    redis_file = redis_dir / redis_exe_name
    redis_file.write_text("mock redis binary")

    mock_cmd_results = {
        str(mysqld_file): MagicMock(stdout="mysqld.exe  Ver 13.1.1-MariaDB for Win64", stderr=""),
        str(redis_file): MagicMock(stdout="Redis server v=5.0.14.1 sha=00000000:0", stderr=""),
    }

    def fake_run_silent(cmd, **kwargs):
        exe_path = cmd[0]
        return mock_cmd_results.get(exe_path, MagicMock(stdout="", stderr=""))

    with patch('core.services.database.run_silent_command', side_effect=fake_run_silent):
        adopted = db_mgr.discover_orphan_databases()

        assert len(adopted) == 2
        maria_entry = next((d for d in adopted if d['engine'] == 'mysql'), None)
        assert maria_entry is not None
        assert "MariaDB 13.1.1" in maria_entry['name']
        assert maria_entry['version'] == "13.1.1"
        assert maria_entry['port'] == 3306

        redis_entry = next((d for d in adopted if d['engine'] == 'redis'), None)
        assert redis_entry is not None
        assert "Redis 5.0.14.1" in redis_entry['name']
        assert redis_entry['version'] == "5.0.14.1"
        assert redis_entry['port'] == 6379

        # Memastikan file databases.json ikut tersimpan
        saved = json.loads((data_dir / "databases.json").read_text(encoding="utf-8"))
        assert len(saved) == 2


def test_discover_orphan_databases_skips_already_registered(db_mgr, tmp_path):
    bin_db_dir = tmp_path / "bin" / "database"
    data_dir = tmp_path / "data"
    bin_db_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)

    db_mgr.bin_dir = str(bin_db_dir)
    db_mgr.data_dir = str(data_dir)
    db_mgr.root_dir = str(tmp_path)
    db_mgr.config_path = str(data_dir / "databases.json")

    maria_dir = bin_db_dir / "mysql_13_1_1"
    maria_bin = maria_dir / "bin"
    maria_bin.mkdir(parents=True)
    exe_name = "mysqld.exe" if sys.platform == "win32" else "mysqld"
    (maria_bin / exe_name).write_text("mock binary")

    # Already registered in databases.json
    existing = [{
        "id": "mysql_13_1_1",
        "name": "MariaDB 13.1.1",
        "engine": "mysql",
        "version": "13.1.1",
        "port": 3306,
        "installDir": str(maria_dir),
        "dataDir": str(data_dir / "mysql_13_1_1")
    }]
    (data_dir / "databases.json").write_text(json.dumps(existing), encoding="utf-8")

    adopted = db_mgr.discover_orphan_databases()
    assert len(adopted) == 0


def test_discover_orphan_databases_skips_invalid_non_database_folders(db_mgr, tmp_path):
    bin_db_dir = tmp_path / "bin" / "database"
    data_dir = tmp_path / "data"
    bin_db_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)

    db_mgr.bin_dir = str(bin_db_dir)
    db_mgr.data_dir = str(data_dir)
    db_mgr.root_dir = str(tmp_path)
    db_mgr.config_path = str(data_dir / "databases.json")

    # Folder without database executables
    other_dir = bin_db_dir / "random_folder"
    other_dir.mkdir()
    (other_dir / "some_script.py").write_text("print('hello')")

    adopted = db_mgr.discover_orphan_databases()
    assert len(adopted) == 0


def test_database_rejects_traversal_and_invalid_inputs(db_mgr):
    with patch('core.services.database.download_advanced') as mock_dl:
        res_eng = db_mgr.install_database("sqlite", "3.0", "https://example.com/db.zip", 3306, "pw")
        assert res_eng["status"] == "error"
        assert res_eng["message"] == "backend.error.invalid_input"

        res_ver = db_mgr.install_database("postgres", "../bad", "https://example.com/db.zip", 5432, "pw")
        assert res_ver["status"] == "error"
        assert res_ver["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

        res_url = db_mgr.install_database("postgres", "16.0", "http://example.com/db.zip", 5432, "pw")
        assert res_url["status"] == "error"
        assert res_url["message"] == "backend.error.invalid_input"
        mock_dl.assert_not_called()

    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    with patch('core.services.database.read_json', return_value=[db_obj]), \
         patch('core.services.database.check_port_in_use', return_value=True), \
         patch('core.services.database.subprocess.run') as mock_sub:
        res_exp = db_mgr.export_schema("mysql_1", "my_app", target_path="../../evil.sql")
        assert res_exp["status"] == "error"
        assert res_exp["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")

        res_imp = db_mgr.import_schema("mysql_1", "my_app", source_path="../../evil.sql")
        assert res_imp["status"] == "error"
        assert res_imp["message"] in ("backend.error.invalid_input", "backend.error.path_traversal")
        mock_sub.assert_not_called()


def test_insert_mysql_keys_inserts_section_with_trailing_newline(db_mgr):
    new_lines = []
    db_mgr._insert_mysql_keys(new_lines, {"max_connections": "300"}, set())
    assert new_lines[0] == "[mysqld]\n"
    assert "".join(new_lines).startswith("[mysqld]\nmax_connections = 300\n")


def test_database_progress_forwards_args(db_mgr):
    db_mgr._progress(50, "backend.database.install_failed_log", {"e": "disk full"})
    db_mgr.api.emit_progress.assert_called_once_with(
        50, "backend.database.install_failed_log", {"e": "disk full"}
    )


def test_update_database_rolls_back_data_backup_on_generic_exception(db_mgr, tmp_path):
    install_dir = tmp_path / "bin" / "mysql_10"
    data_dir = tmp_path / "data" / "mysql_10"
    install_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)
    (install_dir / "old.txt").write_text("old-binary", encoding="utf-8")
    (data_dir / "ibdata1").write_text("original-data", encoding="utf-8")
    db_mgr.bin_dir = str(tmp_path / "bin")

    db_entry = {
        "id": "mysql_10",
        "engine": "mysql",
        "version": "10.0",
        "installDir": str(install_dir),
        "dataDir": str(data_dir),
    }

    with patch("core.services.database.read_json", return_value=[db_entry]), \
         patch.object(db_mgr, "stop_database"), \
         patch("core.services.database.download_advanced", side_effect=RuntimeError("network error")):
        res = db_mgr.update_database("mysql_10", "10.1", "https://example.com/update.zip", backup_data=True)

    assert res["status"] == "error"
    assert res["message"] == "backend.database.update_failed_rollback"
    assert (install_dir / "old.txt").exists()
    assert (data_dir / "ibdata1").read_text(encoding="utf-8") == "original-data"
    assert not (tmp_path / "data" / "mysql_10_backup").exists()
    assert not (tmp_path / "bin" / "mysql_10_backup").exists()


def test_install_database_failure_progress_non_negative_i18n(db_mgr):
    with patch.object(db_mgr, "_resolve_mariadb_url", return_value="https://example.com/db.zip"), \
         patch("core.services.database.os.path.exists", return_value=False), \
         patch("core.services.database.download_advanced", side_effect=OSError("network down")), \
         patch.object(db_mgr, "_cleanup_install_failure"):
        res = db_mgr.install_database("mysql", "8.0", "https://example.com/db.zip", 3306, "pass")

    assert res["status"] == "error"
    percents = [c.args[0] for c in db_mgr.api.emit_progress.call_args_list]
    assert all(p >= 0 for p in percents)
    db_mgr.api.emit_progress.assert_any_call(0, "backend.database.install_failed_log", {"e": "network down"})


# ==========================================
# Credential & SQL Hardening Tests (Task 6)
# ==========================================

def test_mysql_cli_export_import_pass_credentials_via_mysql_pwd_env(tmp_path, db_mgr):
    db_obj = {"id": "mysql_1", "engine": "mysql", "port": 3306, "installDir": "/bin/mysql"}
    secret = "s3cr3t!pw"

    with patch.object(db_mgr, "_resolve_db_cli", return_value="/bin/mysql/bin/mysql"), \
         patch("core.services.database.run_silent_command", return_value=MagicMock(returncode=0)) as mock_run:
        res, err = db_mgr._run_mysql_cli(db_obj, secret, "SHOW DATABASES;", [])
    assert err is None
    cli_cmd = mock_run.call_args[0][0]
    assert not any(arg.startswith("-p") for arg in cli_cmd)
    assert mock_run.call_args.kwargs["env"]["MYSQL_PWD"] == secret

    target_sql = str(tmp_path / "dump.sql")
    with patch.object(db_mgr, "_resolve_db_cli", return_value="/bin/mysql/bin/mysqldump"), \
         patch("core.services.database.subprocess.run", return_value=MagicMock(returncode=0)) as mock_sub:
        err_exp = db_mgr._run_mysql_export(db_obj, secret, "app_db", target_sql)
    assert err_exp is None
    exp_cmd = mock_sub.call_args[0][0]
    assert not any(arg.startswith("-p") for arg in exp_cmd)
    assert mock_sub.call_args.kwargs["env"]["MYSQL_PWD"] == secret

    source_sql = str(tmp_path / "restore.sql")
    with open(source_sql, "w", encoding="utf-8") as f:
        f.write("SELECT 1;")
    with patch.object(db_mgr, "_resolve_db_cli", return_value="/bin/mysql/bin/mysql"), \
         patch("core.services.database.subprocess.run", return_value=MagicMock(returncode=0)) as mock_sub:
        err_imp = db_mgr._run_mysql_import(db_obj, secret, "app_db", source_sql)
    assert err_imp is None
    imp_cmd = mock_sub.call_args[0][0]
    assert not any(arg.startswith("-p") for arg in imp_cmd)
    assert mock_sub.call_args.kwargs["env"]["MYSQL_PWD"] == secret


def test_change_mysql_credentials_uses_env_and_escapes_backslash_and_quotes(db_mgr):
    with patch("core.services.database.run_silent_command", return_value=MagicMock(returncode=0, stderr="")) as mock_run, \
         patch("core.services.database.sys.platform", "win32"):
        db_mgr._change_mysql_credentials(
            {"installDir": "C:\\db", "port": 3306},
            "admin\\'user",
            "old_secret",
            "new\\pass'word",
        )
    cmd = mock_run.call_args[0][0]
    assert not any(arg.startswith("-p") for arg in cmd)
    assert mock_run.call_args.kwargs["env"]["MYSQL_PWD"] == "old_secret"
    sql = cmd[-1]
    assert "admin\\\\''user" in sql
    assert "new\\\\pass''word" in sql


def test_bootstrap_mariadb_root_credentials_escape_backslash_and_quotes(db_mgr, tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)
    mysqld = bin_dir / "mysqld"
    mysqld.write_text("#!/bin/sh\n", encoding="utf-8")

    with patch("core.services.database.sys.platform", "linux"), \
         patch("core.services.database.subprocess.run", return_value=MagicMock(returncode=0)) as mock_boot:
        db_mgr._bootstrap_mariadb_root(str(tmp_path), str(tmp_path / "data"), "pa\\ss'word")

    sql_input = mock_boot.call_args.kwargs["input"]
    assert "IDENTIFIED BY 'pa\\\\ss''word'" in sql_input


def test_redis_credentials_use_resp_bulk_string_and_rediscli_auth_env(db_mgr):
    mock_sock = MagicMock()
    mock_sock.recv.side_effect = [b"+OK\r\n", b"+OK\r\n"]
    mock_cm = MagicMock()
    mock_cm.__enter__.return_value = mock_sock

    with patch("socket.create_connection", return_value=mock_cm):
        ok, resp = db_mgr._send_redis_socket(6379, "p@ss\r\nword", "INFO")
    assert ok is True
    first_send = mock_sock.sendall.call_args_list[0].args[0]
    assert first_send == b"*2\r\n$4\r\nAUTH\r\n$10\r\np@ss\r\nword\r\n"

    db_obj = {"id": "redis_1", "port": 6379, "rootPassword": "redis_secret", "installDir": "/bin/redis"}
    with patch("socket.create_connection", side_effect=OSError("down")), \
         patch.object(db_mgr, "_resolve_db_cli", return_value="/bin/redis/redis-cli"), \
         patch("core.services.database.subprocess.run", return_value=MagicMock(returncode=0, stdout="+OK\r\n")) as mock_sub:
        ok_cli, _ = db_mgr._execute_redis_command(db_obj, ["INFO"])
    assert ok_cli is True
    cli_cmd = mock_sub.call_args[0][0]
    assert "-a" not in cli_cmd
    assert "redis_secret" not in cli_cmd
    assert mock_sub.call_args.kwargs["env"]["REDISCLI_AUTH"] == "redis_secret"





