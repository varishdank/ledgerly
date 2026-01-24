from __future__ import annotations

from typing import Any

ErrorDetail = dict[str, str]


class DomainError(Exception):
    status_code = 400
    default_code = "bad_request"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: list[ErrorDetail] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.status_code = status_code or self.status_code
        self.details = details
        self.headers = headers

    def to_payload(self, request_id: str) -> dict[str, Any]:
        error: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "request_id": request_id,
        }
        if self.details:
            error["details"] = self.details
        return {"error": error}


class BadRequest(DomainError):
    status_code = 400
    default_code = "bad_request"


class Unauthorized(DomainError):
    status_code = 401
    default_code = "invalid_token"


class Forbidden(DomainError):
    status_code = 403
    default_code = "forbidden"


class NotFound(DomainError):
    status_code = 404
    default_code = "not_found"


class Conflict(DomainError):
    status_code = 409
    default_code = "state_conflict"


class Unprocessable(DomainError):
    status_code = 422
    default_code = "validation_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)


class PayloadTooLarge(DomainError):
    status_code = 413
    default_code = "payload_too_large"


class UnsupportedMediaType(DomainError):
    status_code = 415
    default_code = "unsupported_media_type"


class RateLimited(DomainError):
    status_code = 429
    default_code = "rate_limited"

    def __init__(self, retry_after: int) -> None:
        super().__init__(
            "Too many requests. Try again shortly.",
            headers={"Retry-After": str(retry_after)},
        )
        self.retry_after = retry_after


class ServiceUnavailable(DomainError):
    status_code = 503
    default_code = "service_unavailable"


class InvalidCredentials(Unauthorized):
    default_code = "invalid_credentials"

    def __init__(self) -> None:
        super().__init__("Email or password is incorrect.")
