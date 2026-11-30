from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.services.base_service import BaseService


def test_base_service_log_forwards_args_and_defaults():
    mock_api = MagicMock()
    service = BaseService(mock_api)

    service._log("backend.test.info")
    mock_api.emit_log.assert_called_once_with("backend.test.info", "info", None)

    mock_api.emit_log.reset_mock()
    service._log("backend.test.error", "error", {"e": "boom"})
    mock_api.emit_log.assert_called_once_with("backend.test.error", "error", {"e": "boom"})


def test_base_service_progress_forwards_args_and_defaults():
    mock_api = MagicMock()
    service = BaseService(api=mock_api)

    service._progress(55, "backend.test.working", {"step": 2})
    mock_api.emit_progress.assert_called_once_with(55, "backend.test.working", {"step": 2})

    mock_api.emit_progress.reset_mock()
    service._progress(100)
    mock_api.emit_progress.assert_called_once_with(100, "", None)


def test_base_service_handles_missing_or_incomplete_api_safely():
    svc_none = BaseService()
    svc_none._log("backend.test.none")
    svc_none._progress(10, "backend.test.none")

    svc_no_attr = BaseService.__new__(BaseService)
    svc_no_attr._log("backend.test.no_attr")
    svc_no_attr._progress(20, "backend.test.no_attr")

    svc_partial_api = BaseService(SimpleNamespace())
    svc_partial_api._log("backend.test.partial")
    svc_partial_api._progress(30, "backend.test.partial")


@pytest.mark.parametrize(
    "module_path,class_name",
    [
        ("core.services.apache", "ApacheManager"),
        ("core.services.php", "PhpManager"),
        ("core.services.database", "DatabaseManager"),
        ("core.services.project", "ProjectManager"),
        ("core.services.runtimes_manager", "RuntimesManager"),
        ("core.services.git_manager", "GitManager"),
        ("core.services.gitlab_manager", "GitLabManager"),
        ("core.services.tunnels", "TunnelsManager"),
        ("core.services.updater", "UpdaterManager"),
        ("core.services.crypto_tools", "CryptoTools"),
        ("core.services.mail_sandbox", "MailSandboxManager"),
        ("core.services.port_manager", "PortManager"),
        ("core.services.terminal", "TerminalManager"),
        ("core.services.webhook_inspector", "WebhookInspectorManager"),
    ],
)
def test_services_inherit_base_service(module_path, class_name):
    import importlib

    mod = importlib.import_module(module_path)
    cls = getattr(mod, class_name)
    assert issubclass(cls, BaseService)
    assert callable(getattr(cls, "_log", None))
    assert callable(getattr(cls, "_progress", None))
