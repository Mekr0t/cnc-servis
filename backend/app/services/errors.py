"""Errors raised by services; app.main turns them into {"detail": ...} responses.

Services stay free of HTTP: they raise these, the API layer maps the status.
"""

from __future__ import annotations


class ServiceError(Exception):
    status_code = 500


class NotFoundError(ServiceError):
    """Unknown id (404)."""

    status_code = 404


class ConflictError(ServiceError):
    """Not allowed in the current status (409)."""

    status_code = 409


class UnavailableError(ServiceError):
    """A dependency is missing, e.g. no model is loaded (503)."""

    status_code = 503


class RateLimitError(ServiceError):
    """The upstream service refused the request, too many of them (429)."""

    status_code = 429


class UpstreamError(ServiceError):
    """The upstream service failed, timed out or answered nonsense (502)."""

    status_code = 502
