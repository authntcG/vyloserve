import os
import sys
import pytest
from unittest.mock import patch, MagicMock

from core.services.ssl_manager import SslManager

@pytest.fixture
def ssl_manager(mock_api, tmp_path):
    with patch('core.services.ssl_manager.get_project_root', return_value=str(tmp_path)):
        # Setup mock api dependencies
        mock_api.apache = MagicMock()
        mock_api.apache.get_status.return_value = {
            "installed": True,
            "path": os.path.join(str(tmp_path), "bin", "apache")
        }
        return SslManager(mock_api)

def test_get_openssl_paths(ssl_manager):
    """Test retrieving OpenSSL paths from Apache installation on Windows."""
    with patch('sys.platform', 'win32'):
        exe, cnf = ssl_manager._get_openssl_paths()
        assert "openssl.exe" in exe
        assert "openssl" in cnf
    
    # Test exception
    ssl_manager.api.apache.get_status.return_value = {"installed": False}
    with pytest.raises(RuntimeError, match="Apache belum terinstal"):
        ssl_manager._get_openssl_paths()


def test_get_openssl_paths_linux_local(ssl_manager):
    """Test retrieving OpenSSL paths on Linux with portable/local Apache."""
    ssl_manager.api.apache.get_status.return_value = {
        "installed": True,
        "path": "/opt/vyloserve/bin/apache",
        "system": False
    }
    with patch('sys.platform', 'linux'):
        with patch('core.services.ssl_manager.os.path.exists', return_value=True):
            exe, cnf = ssl_manager._get_openssl_paths()
            assert exe.endswith("openssl")
            assert not exe.endswith(".exe")

def test_get_openssl_paths_linux_system(ssl_manager):
    """Test retrieving OpenSSL paths on Linux with system Apache."""
    ssl_manager.api.apache.get_status.return_value = {
        "installed": True,
        "path": "/usr/sbin/apache2",
        "system": True
    }
    with patch('sys.platform', 'linux'):
        with patch('shutil.which', return_value="/usr/bin/openssl"):
            with patch('core.services.ssl_manager.os.path.exists', return_value=True):
                exe, cnf = ssl_manager._get_openssl_paths()
                assert exe == "/usr/bin/openssl"
                assert "openssl.cnf" in cnf

@patch('sys.platform', 'win32')
@patch.object(SslManager, '_run_elevated_certutil_windows', return_value=True)
@patch.object(SslManager, 'is_ca_installed', return_value=True)
@patch('core.services.ssl_manager.run_silent_command')
def test_setup_root_ca(mock_run, mock_is_installed, mock_elevated, ssl_manager):
    """Test generating Root CA on Windows synchronously."""
    mock_run.return_value = MagicMock(returncode=0)

    with patch('core.services.ssl_manager.os.path.exists', return_value=False):
        res = ssl_manager.setup_root_ca()
        assert res is True
        assert mock_elevated.called

@patch('sys.platform', 'win32')
@patch.object(SslManager, '_run_elevated_certutil_windows', return_value=False)
@patch.object(SslManager, 'is_ca_installed', return_value=False)
@patch('core.services.ssl_manager.run_silent_command')
def test_setup_root_ca_failure(mock_run, mock_is_installed, mock_elevated, ssl_manager):
    """Test Root CA generation failure when UAC denied."""
    mock_run.return_value = MagicMock(returncode=0)

    with patch('core.services.ssl_manager.os.path.exists', return_value=False):
        res = ssl_manager.setup_root_ca()
        assert res is False

    # Test exception handling
    mock_run.side_effect = Exception("OpenSSL error")
    with patch('core.services.ssl_manager.os.path.exists', return_value=False):
        res = ssl_manager.setup_root_ca()
        assert res is False

def test_is_ca_installed_multi_store(ssl_manager):
    with patch('sys.platform', 'win32'):
        # 1. Found in machine store
        mock_mach = MagicMock(returncode=0, stdout='VyloServe Local Root CA')
        with patch('core.services.ssl_manager.run_silent_command', return_value=mock_mach):
            assert ssl_manager.is_ca_installed() is True

        # 2. Found in user store (not in machine store)
        mock_mach_fail = MagicMock(returncode=1, stdout='')
        mock_user = MagicMock(returncode=0, stdout='VyloServe Local Root CA')
        with patch('core.services.ssl_manager.run_silent_command', side_effect=[mock_mach_fail, mock_user]):
            assert ssl_manager.is_ca_installed() is True

        # 3. Found via certutil -verify
        mock_verify = MagicMock(returncode=0, stdout='CertUtil: -verify command completed successfully.')
        with patch('core.services.ssl_manager.run_silent_command', side_effect=[mock_mach_fail, mock_mach_fail, mock_verify]):
            with patch('core.services.ssl_manager.os.path.exists', return_value=True):
                assert ssl_manager.is_ca_installed() is True

        # 4. Not found anywhere
        mock_verify_fail = MagicMock(returncode=1, stdout='Error')
        with patch('core.services.ssl_manager.run_silent_command', side_effect=[mock_mach_fail, mock_mach_fail, mock_verify_fail]):
            with patch('core.services.ssl_manager.os.path.exists', return_value=True):
                assert ssl_manager.is_ca_installed() is False

@patch('sys.platform', 'win32')
@patch.object(SslManager, '_run_elevated_certutil_windows', return_value=True)
@patch.object(SslManager, 'is_ca_installed', return_value=True)
@patch('core.services.ssl_manager.run_silent_command')
def test_install_ca_cert_success(mock_run, mock_is_installed, mock_elevated, ssl_manager):
    with patch('core.services.ssl_manager.os.path.exists', return_value=True):
        res = ssl_manager.install_ca_cert()
        assert res["status"] == "success"
        assert res["message"] == "backend.ssl.ca_trusted_success"

@patch('sys.platform', 'win32')
@patch.object(SslManager, '_run_elevated_certutil_windows', return_value=False)
@patch.object(SslManager, 'is_ca_installed', return_value=False)
@patch('core.services.ssl_manager.run_silent_command')
def test_install_ca_cert_uac_denied(mock_run, mock_is_installed, mock_elevated, ssl_manager):
    with patch('core.services.ssl_manager.os.path.exists', return_value=True):
        res = ssl_manager.install_ca_cert()
        assert res["status"] == "error"
        assert res["message"] == "backend.ssl.ca_uac_denied"

def test_run_elevated_certutil_windows_mock(ssl_manager):
    def fake_shell(p_sei):
        p_sei._obj.hProcess = 1234
        return True

    with patch('ctypes.windll.shell32.ShellExecuteExW', side_effect=fake_shell):
        with patch('ctypes.windll.kernel32.WaitForSingleObject'):
            with patch('ctypes.windll.kernel32.GetExitCodeProcess'):
                with patch('ctypes.windll.kernel32.CloseHandle'):
                    res = ssl_manager._run_elevated_certutil_windows("C:/fake/ca.crt")
                    assert res is True

    # Test failure when ShellExecuteExW returns False
    with patch('ctypes.windll.shell32.ShellExecuteExW', return_value=False):
        res = ssl_manager._run_elevated_certutil_windows("C:/fake/ca.crt")
        assert res is False

@patch('core.services.ssl_manager.run_silent_command')
@patch.object(SslManager, 'setup_root_ca', return_value=True)
def test_generate_domain_cert(mock_setup, mock_run, ssl_manager, tmp_path):
    mock_run.return_value = MagicMock(returncode=0)
    # create fake ssl dir so we don't hit path errors
    os.makedirs(ssl_manager.ssl_dir, exist_ok=True)
    
    # 1. When it already exists
    with patch('core.services.ssl_manager.os.path.exists', return_value=True):
        crt, key = ssl_manager.generate_domain_cert("test.local")
        assert crt.endswith("test.local.crt")
        assert key.endswith("test.local.key")
        
    # 2. When it does not exist (generate it)
    with patch('core.services.ssl_manager.os.path.exists', return_value=False):
        from unittest.mock import mock_open as unittest_mock_open
        with patch('builtins.open', unittest_mock_open()) as mock_file:
            crt, key = ssl_manager.generate_domain_cert("new.local")
            assert crt.endswith("new.local.crt")
            assert key.endswith("new.local.key")
            assert mock_run.call_count == 3
            mock_file().write.assert_called_once()
            
    # 3. Test exception handling
    mock_run.side_effect = Exception("SSL Generation failed")
    with patch('core.services.ssl_manager.os.path.exists', return_value=False):
        with pytest.raises(Exception, match="SSL Generation failed"):
            ssl_manager.generate_domain_cert("error.local")

def test_delete_domain_cert(ssl_manager):
    with patch('core.services.ssl_manager.os.path.exists', return_value=True):
        with patch('core.services.ssl_manager.os.remove') as mock_remove:
            ssl_manager.delete_domain_cert("delete.local")
            assert mock_remove.call_count == 4
            
    with patch('core.services.ssl_manager.os.path.exists', return_value=True):
        with patch('core.services.ssl_manager.os.remove', side_effect=Exception("Locked")):
            # Should not raise exception
            ssl_manager.delete_domain_cert("delete.local")


def test_ssl_rejects_traversal_and_empty_domain(ssl_manager):
    with patch('core.services.ssl_manager.os.remove') as mock_remove, \
         patch.object(ssl_manager, 'setup_root_ca') as mock_setup, \
         patch('core.services.ssl_manager.run_silent_command') as mock_run:
        for bad_domain in ("", "../ca", "..\\ca", "evil/domain"):
            assert ssl_manager.delete_domain_cert(bad_domain) is False
            with pytest.raises(ValueError):
                ssl_manager.generate_domain_cert(bad_domain)

        mock_remove.assert_not_called()
        mock_setup.assert_not_called()
        mock_run.assert_not_called()


def test_setup_root_ca_returns_error_on_nonzero_returncode(ssl_manager):
    with patch("core.services.ssl_manager.os.path.exists", return_value=False), \
         patch("core.services.ssl_manager.run_silent_command", return_value=MagicMock(returncode=1, stderr="genrsa failed", stdout="")), \
         patch.object(ssl_manager, "_trust_ca_in_system_store") as mock_trust:
        assert ssl_manager.setup_root_ca() is False
        mock_trust.assert_not_called()

    with patch.object(ssl_manager, "setup_root_ca", return_value=False):
        with patch("core.services.ssl_manager.os.path.exists", return_value=False):
            res = ssl_manager.install_ca_cert()
            assert res["status"] == "error"
            assert res["message"] == "backend.ssl.ca_generate_failed"


def test_generate_domain_cert_raises_on_nonzero_returncode(ssl_manager):
    with patch.object(ssl_manager, "setup_root_ca", return_value=True), \
         patch("core.services.ssl_manager.os.path.exists", return_value=False), \
         patch("core.services.ssl_manager.run_silent_command", return_value=MagicMock(returncode=1, stderr="openssl x509 error", stdout="")):
        with pytest.raises(RuntimeError, match="openssl x509 error"):
            ssl_manager.generate_domain_cert("broken.local")



@pytest.mark.skipif(sys.platform != "win32", reason="Windows ctypes.windll only")
def test_run_elevated_certutil_windows_checks_exit_code_and_shellexecute_args(ssl_manager):
    import ctypes

    captured = {}

    def make_fake_shell_execute(exit_code_value: int, succeed: bool = True):
        def _fake_shell_execute(sei_ptr):
            sei = ctypes.cast(sei_ptr, ctypes.POINTER(ctypes.c_byte * 128))  # keep ptr valid
            _ = sei
            # Read fields directly via ctypes.Structure instance passed to byref()
            captured["sei"] = sei_ptr._obj
            if succeed:
                sei_ptr._obj.hProcess = 1234
            return 1 if succeed else 0

        def _fake_get_exit_code(_handle, exit_ptr):
            exit_ptr._obj.value = exit_code_value
            return 1

        return _fake_shell_execute, _fake_get_exit_code

    fake_shell, fake_exit = make_fake_shell_execute(exit_code_value=5, succeed=True)
    with patch.object(ctypes.windll.shell32, "ShellExecuteExW", side_effect=fake_shell) as mock_exec, \
         patch.object(ctypes.windll.kernel32, "WaitForSingleObject") as mock_wait, \
         patch.object(ctypes.windll.kernel32, "GetExitCodeProcess", side_effect=fake_exit), \
         patch.object(ctypes.windll.kernel32, "CloseHandle") as mock_close:
        assert ssl_manager._run_elevated_certutil_windows("C:\\certs\\rootCA.crt") is False
        mock_exec.assert_called_once()
        mock_wait.assert_called_once_with(1234, 0xFFFFFFFF)
        mock_close.assert_called_once_with(1234)
        assert captured["sei"].lpVerb == "runas"
        assert captured["sei"].lpFile == "certutil.exe"
        assert captured["sei"].lpParameters == '-addstore -f "Root" "C:\\certs\\rootCA.crt"'

    fake_shell_ok, fake_exit_ok = make_fake_shell_execute(exit_code_value=0, succeed=True)
    with patch.object(ctypes.windll.shell32, "ShellExecuteExW", side_effect=fake_shell_ok), \
         patch.object(ctypes.windll.kernel32, "WaitForSingleObject"), \
         patch.object(ctypes.windll.kernel32, "GetExitCodeProcess", side_effect=fake_exit_ok), \
         patch.object(ctypes.windll.kernel32, "CloseHandle"):
        assert ssl_manager._run_elevated_certutil_windows("C:\\certs\\rootCA.crt") is True
