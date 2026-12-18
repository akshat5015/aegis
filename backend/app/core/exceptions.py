"""Domain exceptions for AEGIS."""

from __future__ import annotations


class AegisError(Exception):
    """Base exception for domain errors."""

    def __init__(self, message: str, status_code: int = 400, code: str = "aegis_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class NotFoundError(AegisError):
    def __init__(self, message: str = "Resource not found") -> None:
        super().__init__(message, status_code=404, code="not_found")


class PermissionDeniedError(AegisError):
    def __init__(self, message: str = "Permission denied") -> None:
        super().__init__(message, status_code=403, code="permission_denied")


class AuthenticationError(AegisError):
    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message, status_code=401, code="authentication_failed")


class ConflictError(AegisError):
    def __init__(self, message: str = "Resource conflict") -> None:
        super().__init__(message, status_code=409, code="conflict")


class ToolExecutionError(AegisError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=500, code="tool_execution_error")


class ProviderUnavailableError(AegisError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503, code="provider_unavailable")
