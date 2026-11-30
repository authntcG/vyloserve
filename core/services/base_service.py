from typing import Any, Optional


class BaseService:
    """Base class untuk service manager backend dengan emitter log & progress terpadu."""

    def __init__(self, api: Any = None):
        self.api = api

    def _log(self, msg: str, level: str = "info", args: Optional[dict] = None) -> None:
        api = getattr(self, "api", None)
        if api and hasattr(api, "emit_log"):
            api.emit_log(msg, level, args)

    def _progress(self, percent: int, msg: str = "", args: Optional[dict] = None) -> None:
        api = getattr(self, "api", None)
        if api and hasattr(api, "emit_progress"):
            api.emit_progress(percent, msg, args)
