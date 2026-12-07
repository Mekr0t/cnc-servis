"""Errors raised by services; app.main turns them into {"detail": ...} responses.

Services stay free of HTTP: they raise these, the API layer maps the status.
"""

from __future__ import annotations


class ServiceError(Exception):
    status_code = 500


class UnauthorizedError(ServiceError):
    """Not signed in (401)."""

    status_code = 401


class ForbiddenError(ServiceError):
    """Signed in, but not allowed (403)."""

    status_code = 403


class NotFoundError(ServiceError):
    """Unknown id (404)."""

    status_code = 404


class ConflictError(ServiceError):
    """Not allowed in the current status (409)."""

    status_code = 409


class TooManyRequestsError(ServiceError):
    """Too many requests: the sign-in limit or a rate-limited upstream service (429)."""

    status_code = 429


class UnavailableError(ServiceError):
    """A dependency is missing, e.g. no model is loaded (503)."""

    status_code = 503


class UpstreamError(ServiceError):
    """The upstream service failed, timed out or answered nonsense (502)."""

    status_code = 502


class InvalidValueError(ServiceError):
    """A request field refers to something that does not exist (422); the API
    answers with FastAPI's validation detail for ``field``."""

    status_code = 422

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
