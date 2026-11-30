import socket
import urllib.error
from unittest.mock import patch, MagicMock
from core.utils.network_utils import (
    check_internet_connection,
    is_network_error,
    build_offline_error_response,
    check_host_reachability,
    probe_hosts_reachability,
    MSG_NO_INTERNET,
)


def test_check_internet_connection_returns_true_on_first_successful_probe():
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    with patch("core.utils.network_utils.socket.create_connection", return_value=mock_conn) as mock_create:
        assert check_internet_connection(timeout=1.5) is True
        mock_create.assert_called_once_with(("1.1.1.1", 53), timeout=1.5)


def test_check_internet_connection_falls_back_to_next_probe_when_first_fails():
    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    with patch(
        "core.utils.network_utils.socket.create_connection",
        side_effect=[OSError("probe 1 down"), mock_conn],
    ) as mock_create:
        assert check_internet_connection(timeout=1.0) is True
        assert mock_create.call_count == 2


def test_check_internet_connection_returns_false_when_all_probes_fail():
    with patch(
        "core.utils.network_utils.socket.create_connection",
        side_effect=OSError("network unreachable"),
    ) as mock_create:
        assert check_internet_connection(timeout=0.5, probes=(("1.1.1.1", 53), ("8.8.8.8", 53))) is False
        assert mock_create.call_count == 2


def test_is_network_error_identifies_network_exceptions():
    assert is_network_error(None) is False
    assert is_network_error(urllib.error.URLError("getaddrinfo failed")) is True
    assert is_network_error(socket.gaierror(11001, "getaddrinfo failed")) is True
    assert is_network_error(socket.timeout("timed out")) is True
    assert is_network_error(TimeoutError("timed out")) is True
    assert is_network_error(ConnectionResetError("reset")) is True
    assert is_network_error(RuntimeError("[Errno 11001] getaddrinfo failed")) is True
    assert is_network_error(RuntimeError("WinError 10060 connection timed out")) is True


def test_is_network_error_returns_false_for_http_error_and_logic_errors():
    http_err = urllib.error.HTTPError(
        url="https://api.github.com",
        code=404,
        msg="Not Found",
        hdrs=None,
        fp=None,
    )
    assert is_network_error(http_err) is False
    assert is_network_error(ValueError("invalid json")) is False


def test_build_offline_error_response():
    res = build_offline_error_response()
    assert res == {
        "status": "error",
        "message": MSG_NO_INTERNET,
        "is_offline": True,
    }

    res_with_args = build_offline_error_response("backend.custom.offline", {"service": "apache"})
    assert res_with_args == {
        "status": "error",
        "message": "backend.custom.offline",
        "is_offline": True,
        "args": {"service": "apache"},
    }


def test_probe_hosts_reachability_deduplicates_and_handles_errors():
    assert probe_hosts_reachability([]) == {}
    assert probe_hosts_reachability(["", ""]) == {}

    calls = []

    def fake_probe(host, timeout=1.0):
        calls.append((host, timeout))
        if host == "down.local":
            raise OSError("timeout")
        return {"reachable": host == "up.local"}

    res = probe_hosts_reachability(
        ["up.local", "up.local", "down.local", "non_dict.local"],
        probe_fn=fake_probe,
        timeout=1.5,
        max_workers=8,
    )
    assert res == {"up.local": True, "down.local": False, "non_dict.local": False}
    assert len(calls) == 3
    assert all(t == 1.5 for _, t in calls)


def test_check_host_reachability_all_branches():
    assert check_host_reachability("") == {
        "reachable": False,
        "host": "",
        "port": 443,
        "error": "Empty host",
    }
    assert check_host_reachability("https://:8443/path") == {
        "reachable": False,
        "host": "",
        "port": 8443,
        "error": "Invalid host",
    }

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn
    with patch("core.utils.network_utils.socket.create_connection", return_value=mock_conn) as mock_create:
        res = check_host_reachability("https://git.internal:8443/api/v4", timeout=2.0)
        assert res == {"reachable": True, "host": "git.internal", "port": 8443, "error": None}
        mock_create.assert_called_once_with(("git.internal", 8443), timeout=2.0)

    with patch("core.utils.network_utils.socket.create_connection", side_effect=OSError("refused")) as mock_create:
        res = check_host_reachability("git.internal:badport", default_port=22, timeout=1.0)
        assert res == {"reachable": False, "host": "git.internal", "port": 22, "error": "refused"}
        mock_create.assert_called_once_with(("git.internal", 22), timeout=1.0)


def test_probe_hosts_reachability_handles_future_exception():
    class FailingFuture:
        def result(self):
            raise RuntimeError("executor failure")

    class FakeExecutor:
        def __init__(self, max_workers=8):
            self.max_workers = max_workers

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def submit(self, fn, *args, **kwargs):
            return FailingFuture()

    with patch("core.utils.network_utils.concurrent.futures.as_completed", side_effect=lambda futs: list(futs)):
        res = probe_hosts_reachability(["broken.local"], executor_cls=FakeExecutor)
        assert res == {"broken.local": False}
