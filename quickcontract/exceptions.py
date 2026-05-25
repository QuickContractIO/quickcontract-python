"""Typed exception hierarchy for the QuickContract SDK.

Every API failure surfaces as a `QuickContractError` (or subclass). The
parsed response body is preserved on `.body` so callers can route on
machine-readable fields like `feature`, `reason`, `upgradeTo`, `code`,
`agentId` without re-parsing the wire format.
"""

from __future__ import annotations

from typing import Any, Optional


class QuickContractError(Exception):
    """Base exception for all SDK errors."""

    def __init__(
        self,
        message: str,
        *,
        status_code: Optional[int] = None,
        body: Optional[Any] = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.body = body
        self.request_id = request_id

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(status={self.status_code!r}, "
            f"message={self.message!r}, request_id={self.request_id!r})"
        )


class PlanGateError(QuickContractError):
    """Raised on a 402 response from a feature plan-gate.

    Body shape: `{ ok: false, feature, reason, upgradeTo, message }`.
    """

    def __init__(
        self,
        message: str,
        *,
        feature: Optional[str] = None,
        reason: Optional[str] = None,
        upgrade_to: Optional[str] = None,
        body: Optional[Any] = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=402, body=body, request_id=request_id)
        self.feature = feature
        self.reason = reason
        self.upgrade_to = upgrade_to


class MandateRejected(QuickContractError):
    """Raised when the backend rejects an agent action under its mandate.

    Body shape: `{ error: 'mandate_rejected', reason, code, detail, agentId }`.
    """

    def __init__(
        self,
        message: str,
        *,
        reason: Optional[str] = None,
        code: Optional[str] = None,
        detail: Optional[Any] = None,
        agent_id: Optional[str] = None,
        body: Optional[Any] = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=403, body=body, request_id=request_id)
        self.reason = reason
        self.code = code
        self.detail = detail
        self.agent_id = agent_id


class PredicateRejected(QuickContractError):
    """Raised on 422 when a machine-term event fails its predicate check.

    Body shape: `{ ok: false, reason, detail, status }`.
    """

    def __init__(
        self,
        message: str,
        *,
        reason: Optional[str] = None,
        detail: Optional[Any] = None,
        body: Optional[Any] = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=422, body=body, request_id=request_id)
        self.reason = reason
        self.detail = detail


class RateLimitExceeded(QuickContractError):
    """Raised on 429. `retry_after` is parsed from the Retry-After header
    when the server provides one (seconds)."""

    def __init__(
        self,
        message: str = "Rate limit exceeded.",
        *,
        retry_after: Optional[float] = None,
        body: Optional[Any] = None,
        request_id: Optional[str] = None,
    ) -> None:
        super().__init__(message, status_code=429, body=body, request_id=request_id)
        self.retry_after = retry_after


class AuthenticationError(QuickContractError):
    """Raised on 401 — missing or invalid API key."""


class PermissionDenied(QuickContractError):
    """Raised on 403 when the cause is permission/scope (not a mandate)."""


class NotFoundError(QuickContractError):
    """Raised on 404."""


class ConflictError(QuickContractError):
    """Raised on 409 — typically state-machine conflicts (e.g. already signed)."""


class ValidationError(QuickContractError):
    """Raised on 400 — malformed request body or invalid arguments."""


class ServerError(QuickContractError):
    """Raised on 5xx responses."""


__all__ = [
    "QuickContractError",
    "PlanGateError",
    "MandateRejected",
    "PredicateRejected",
    "RateLimitExceeded",
    "AuthenticationError",
    "PermissionDenied",
    "NotFoundError",
    "ConflictError",
    "ValidationError",
    "ServerError",
]
