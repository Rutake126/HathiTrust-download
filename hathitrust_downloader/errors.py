"""Application exception types and API error mapping."""
from __future__ import annotations

class AppError(Exception):
    code = "APP_ERROR"
    status = 400

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.__class__.__name__)


class ValidationAppError(AppError):
    code = "VALIDATION_ERROR"


class ManifestAppError(AppError):
    code = "MANIFEST_ERROR"


class ProxyAppError(AppError):
    code = "PROXY_UNAVAILABLE"


class DiskAppError(AppError):
    code = "DISK_UNAVAILABLE"


class BrowserAppError(AppError):
    code = "BROWSER_UNAVAILABLE"


def error_code_for(exc: Exception) -> str:
    if isinstance(exc, AppError):
        return exc.code
    if isinstance(exc, FileNotFoundError):
        return "NOT_FOUND"
    if isinstance(exc, PermissionError):
        return "PERMISSION_DENIED"
    if isinstance(exc, OSError):
        return "OS_ERROR"
    if isinstance(exc, ValueError):
        return "VALIDATION_ERROR"
    if isinstance(exc, RuntimeError):
        return "RUNTIME_ERROR"
    return "UNKNOWN_ERROR"
