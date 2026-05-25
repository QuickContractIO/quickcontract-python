"""Shared HTTP infrastructure for the sync and async clients.

`_HttpBase` is transport-agnostic: it owns the configuration (api key,
base URL, default headers), the request preparation (URL join, headers,
JSON body), and the response-to-exception mapping. The actual call into
`httpx.Client` / `httpx.AsyncClient` is the only thing the sync/async
clients implement themselves.
"""

from __future__ import annotations

import os
import secrets
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import urljoin

import httpx

from .exceptions import (
    AuthenticationError,
    ConflictError,
    MandateRejected,
    NotFoundError,
    PermissionDenied,
    PlanGateError,
    PredicateRejected,
    QuickContractError,
    RateLimitExceeded,
    ServerError,
    ValidationError,
)

DEFAULT_BASE_URL = "https://quickcontract.io"
DEFAULT_TIMEOUT = 30.0
SDK_VERSION = "0.1.0"
USER_AGENT = f"quickcontract-python/{SDK_VERSION}"


class _HttpBase:
    """Transport-agnostic HTTP base used by both sync and async clients."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        agent_private_key: Optional[str] = None,
        default_headers: Optional[Mapping[str, str]] = None,
    ) -> None:
        resolved_key = api_key or os.environ.get("QC_API_KEY")
        if not resolved_key:
            raise ValueError(
                "QuickContract API key is required. Pass `api_key=` or set the "
                "QC_API_KEY environment variable."
            )
        self.api_key: str = resolved_key
        self.base_url: str = (base_url or os.environ.get("QC_BASE_URL") or DEFAULT_BASE_URL).rstrip(
            "/"
        )
        self.timeout: float = timeout
        self.agent_private_key: Optional[str] = agent_private_key or os.environ.get(
            "QC_AGENT_PRIVATE_KEY_HEX"
        )
        self._extra_headers: Dict[str, str] = dict(default_headers or {})

    # ─── URL + headers ────────────────────────────────────────────────

    def _absolute_url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if not path.startswith("/"):
            path = "/" + path
        return urljoin(self.base_url + "/", path.lstrip("/"))

    def _default_headers(
        self,
        *,
        anonymous: bool = False,
        idempotency_key: Optional[str] = None,
        extra: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, str]:
        headers: Dict[str, str] = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "X-Request-Id": secrets.token_hex(8),
        }
        if not anonymous:
            headers["x-api-key"] = self.api_key
            headers["Authorization"] = f"Bearer {self.api_key}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        headers.update(self._extra_headers)
        if extra:
            headers.update(extra)
        return headers

    # ─── Response handling ────────────────────────────────────────────

    def _handle_response(self, response: httpx.Response) -> Any:
        """Map a raw httpx response to either a parsed body or a typed error.

        Returns the parsed JSON body on success (or `None` on 204). Raises
        one of the typed `QuickContract*` exceptions on any non-2xx.
        """
        request_id = response.headers.get("x-request-id") or response.headers.get("X-Request-Id")
        body: Any
        if response.status_code == 204 or not response.content:
            body = None
        else:
            content_type = response.headers.get("content-type", "")
            if "application/json" in content_type:
                try:
                    body = response.json()
                except ValueError:
                    body = response.text
            elif content_type.startswith("application/pdf") or content_type.startswith(
                "application/vnd.openxmlformats"
            ):
                # Binary payloads — return the raw bytes for export endpoints.
                body = response.content
            else:
                body = response.text or None

        if response.is_success:
            return body

        # Error path — map by status code + body shape.
        status = response.status_code
        message = self._extract_error_message(body) or f"HTTP {status}"

        if status == 400:
            raise ValidationError(message, status_code=status, body=body, request_id=request_id)
        if status == 401:
            raise AuthenticationError(
                message, status_code=status, body=body, request_id=request_id
            )
        if status == 402:
            feature, reason, upgrade_to = self._extract_plan_gate(body)
            raise PlanGateError(
                message,
                feature=feature,
                reason=reason,
                upgrade_to=upgrade_to,
                body=body,
                request_id=request_id,
            )
        if status == 403:
            if isinstance(body, dict) and body.get("error") == "mandate_rejected":
                raise MandateRejected(
                    message,
                    reason=body.get("reason"),
                    code=body.get("code"),
                    detail=body.get("detail"),
                    agent_id=body.get("agentId"),
                    body=body,
                    request_id=request_id,
                )
            raise PermissionDenied(message, status_code=status, body=body, request_id=request_id)
        if status == 404:
            raise NotFoundError(message, status_code=status, body=body, request_id=request_id)
        if status == 409:
            raise ConflictError(message, status_code=status, body=body, request_id=request_id)
        if status == 422:
            reason, detail = self._extract_predicate_failure(body)
            raise PredicateRejected(
                message,
                reason=reason,
                detail=detail,
                body=body,
                request_id=request_id,
            )
        if status == 429:
            retry_after = self._parse_retry_after(response.headers.get("Retry-After"))
            raise RateLimitExceeded(
                message,
                retry_after=retry_after,
                body=body,
                request_id=request_id,
            )
        if 500 <= status < 600:
            raise ServerError(message, status_code=status, body=body, request_id=request_id)
        raise QuickContractError(message, status_code=status, body=body, request_id=request_id)

    @staticmethod
    def _extract_error_message(body: Any) -> Optional[str]:
        if isinstance(body, dict):
            for key in ("message", "error", "detail"):
                value = body.get(key)
                if isinstance(value, str) and value:
                    return value
        if isinstance(body, str) and body:
            return body
        return None

    @staticmethod
    def _extract_plan_gate(body: Any) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        if isinstance(body, dict):
            return body.get("feature"), body.get("reason"), body.get("upgradeTo")
        return None, None, None

    @staticmethod
    def _extract_predicate_failure(body: Any) -> Tuple[Optional[str], Any]:
        if isinstance(body, dict):
            return body.get("reason"), body.get("detail")
        return None, None

    @staticmethod
    def _parse_retry_after(value: Optional[str]) -> Optional[float]:
        if not value:
            return None
        try:
            return float(value)
        except ValueError:
            return None


def build_query_params(**raw: Any) -> Dict[str, Any]:
    """Strip None values from a kwargs dict before passing to httpx params."""
    return {k: v for k, v in raw.items() if v is not None}


__all__ = [
    "_HttpBase",
    "DEFAULT_BASE_URL",
    "DEFAULT_TIMEOUT",
    "SDK_VERSION",
    "USER_AGENT",
    "build_query_params",
]
