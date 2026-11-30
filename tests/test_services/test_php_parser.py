import pytest
from unittest.mock import MagicMock, patch
import sys
from core.services.php import PhpManager

@pytest.fixture
def php_manager(mock_api, tmp_path):
    with patch('core.services.php.get_project_root', return_value=str(tmp_path)):
        return PhpManager(mock_api)

def test_php_process_ini_line(php_manager):
    """Test line processing for php.ini."""
    new_config = {
        "port": 9005,
        "memory_limit": "512M",
        "max_execution_time": "120"
    }
    ckeys = ['memory_limit', 'max_execution_time', 'upload_max_filesize', 'post_max_size']
    found_keys = set()
    
    # Port configuration
    line = "; vyloserve_port = 9000\n"
    res = php_manager._process_ini_line(line, new_config, ckeys, found_keys)
    assert res == "; vyloserve_port = 9005\n"
    
    # Memory limit configuration
    line2 = "memory_limit = 128M\n"
    res2 = php_manager._process_ini_line(line2, new_config, ckeys, found_keys)
    assert res2 == "memory_limit = 512M\n"
    assert "memory_limit" in found_keys
    
    # Extensions should be stripped out (returned as None)
    line3 = ";extension=curl\n"
    res3 = php_manager._process_ini_line(line3, new_config, ckeys, found_keys)
    assert res3 is None
    
    # Unrelated config
    line4 = "display_errors = On\n"
    res4 = php_manager._process_ini_line(line4, new_config, ckeys, found_keys)
    assert res4 == "display_errors = On\n"

def test_php_update_ini_lines(php_manager):
    """Test full ini lines update and extension appending."""
    lines = [
        "[PHP]\n",
        "; vyloserve_port = 9000\n",
        "memory_limit = 128M\n",
        "extension=mbstring\n",
        ";extension=pdo_mysql\n"
    ]
    
    new_config = {
        "port": 9000,
        "memory_limit": "256M",
        "post_max_size": "50M" # New key not in original lines
    }
    
    active_extensions = ["curl", "pdo_pgsql"]
    
    new_lines = php_manager._update_ini_lines(lines, new_config, active_extensions)
    
    content = "".join(new_lines)
    
    # Check basic modifications
    assert "memory_limit = 256M" in content
    assert "; vyloserve_port = 9000" in content
    
    # Check injected new keys
    assert "post_max_size = 50M" in content
    
    # Check extensions
    assert "extension=mbstring" not in content # Replaced by the new active_extensions list
    assert "extension=curl\n" in content
    assert "extension=pdo_pgsql\n" in content
    
    # Check extension dir for Windows
    if sys.platform == 'win32':
        assert 'extension_dir = "ext"\n' in content


def test_parse_php_ini_info_handles_malformed_lines(php_manager, tmp_path):
    """Malformed php.ini lines (missing '=' or non-int port) must not crash and must preserve valid directives."""
    ini_file = tmp_path / "php.ini"
    ini_file.write_text(
        "[PHP]\n"
        "memory_limit\n"
        "; vyloserve_port\n"
        "; vyloserve_port = not_a_number\n"
        "memory_limit = 512M\n"
        "; vyloserve_port = 9007\n",
        encoding="utf-8",
    )

    port, memory_limit = php_manager._parse_php_ini_info(str(ini_file))
    assert port == 9007
    assert memory_limit == "512M"

    # When port is only malformed (non-int or missing '='), default port 9000 must remain intact
    ini_bad_port = tmp_path / "php_bad_port.ini"
    ini_bad_port.write_text(
        "memory_limit =\n"
        "; vyloserve_port = abc\n"
        "memory_limit = 256M\n",
        encoding="utf-8",
    )
    port2, memory_limit2 = php_manager._parse_php_ini_info(str(ini_bad_port))
    assert port2 == 9000
    assert memory_limit2 == "256M"


def test_parse_config_file_handles_malformed_lines(php_manager, tmp_path):
    """Malformed php.ini directives must not raise IndexError or ValueError in _parse_config_file."""
    ini_file = tmp_path / "php.ini"
    ini_file.write_text(
        "; vyloserve_port\n"
        "; vyloserve_port = invalid_int\n"
        "memory_limit\n"
        "max_execution_time\n"
        "upload_max_filesize\n"
        "post_max_size\n"
        "extension\n"
        "memory_limit = 1024M\n"
        "max_execution_time = 180\n"
        "upload_max_filesize = 128M\n"
        "post_max_size = 128M\n"
        "extension=curl\n"
        ";extension=mysqli\n",
        encoding="utf-8",
    )
    config = {
        "port": 9000,
        "memory_limit": "512M",
        "max_execution_time": "120",
        "upload_max_filesize": "64M",
        "post_max_size": "64M",
    }
    active_exts = set()

    php_manager._parse_config_file(str(ini_file), config, active_exts)

    assert config == {
        "port": 9000,
        "memory_limit": "1024M",
        "max_execution_time": "180",
        "upload_max_filesize": "128M",
        "post_max_size": "128M",
    }
    assert active_exts == {"curl"}
