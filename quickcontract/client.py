"""Synchronous QuickContract client.

Built on `httpx.Client`. Resource accessors (`client.contracts`,
`client.events`, etc.) are lightweight namespaces — they hold a reference
to the client and expose typed methods.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional, Union

import httpx

from ._http import _HttpBase, build_query_params
from .exceptions import (
    MandateRejected,
    QuickContractError,
)
from .models import (
    AgentSelf,
    Analysis,
    AuditEvent,
    Contract,
    Folder,
    MachineTerm,
    Obligation,
    OpenApiSpec,
    PaginatedContracts,
    PaginatedTemplates,
    Recipient,
    Template,
    VerificationResult,
)
from .signing import sign_event


class Client(_HttpBase):
    """Sync client. Use as a context manager to close the underlying
    connection pool deterministically, or call `.close()`."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        agent_private_key: Optional[str] = None,
        default_headers: Optional[Mapping[str, str]] = None,
        transport: Optional[httpx.BaseTransport] = None,
    ) -> None:
        super().__init__(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            agent_private_key=agent_private_key,
            default_headers=default_headers,
        )
        self._http = httpx.Client(timeout=self.timeout, transport=transport)

        # Resource namespaces.
        self.contracts = ContractsResource(self)
        self.events = EventsResource(self)
        self.escrow = EscrowResource(self)
        self.intelligence = IntelligenceResource(self)
        self.templates = TemplatesResource(self)
        self.folders = FoldersResource(self)
        self.agents = AgentsResource(self)
        self.verify = VerifyResource(self)
        self.organization = OrganizationResource(self)
        self.openapi = OpenApiResource(self)

    # ─── Lifecycle ────────────────────────────────────────────────────

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    # ─── Low-level request ────────────────────────────────────────────

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        json: Any = None,
        idempotency_key: Optional[str] = None,
        anonymous: bool = False,
        timeout: Optional[float] = None,
        extra_headers: Optional[Mapping[str, str]] = None,
    ) -> Any:
        url = self._absolute_url(path)
        headers = self._default_headers(
            anonymous=anonymous,
            idempotency_key=idempotency_key,
            extra=extra_headers,
        )
        response = self._http.request(
            method,
            url,
            params=params,
            json=json,
            headers=headers,
            timeout=timeout if timeout is not None else self.timeout,
        )
        return self._handle_response(response)


# ─── Resources ────────────────────────────────────────────────────────────


class _Resource:
    def __init__(self, client: Client) -> None:
        self._client = client


class ContractsResource(_Resource):
    """CRUD + lifecycle on /api/v1/contracts."""

    def list(
        self,
        *,
        page: int = 1,
        limit: int = 25,
        status: Optional[Union[str, List[str]]] = None,
        q: Optional[str] = None,
        recipient: Optional[str] = None,
        from_date: Optional[Union[str, datetime]] = None,
        to_date: Optional[Union[str, datetime]] = None,
        folder_id: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> PaginatedContracts:
        params = build_query_params(
            page=page,
            limit=limit,
            status=",".join(status) if isinstance(status, list) else status,
            q=q,
            recipient=recipient,
            **{
                "from": _isoformat(from_date),
                "to": _isoformat(to_date),
            },
            folderId=folder_id,
        )
        body = self._client.request("GET", "/api/v1/contracts", params=params, timeout=timeout)
        return PaginatedContracts.model_validate(body)

    def get(self, contract_id: str, *, timeout: Optional[float] = None) -> Contract:
        body = self._client.request("GET", f"/api/v1/contracts/{contract_id}", timeout=timeout)
        return Contract.model_validate(body)

    def create(
        self,
        template_id: str,
        *,
        contract_name: Optional[str] = None,
        fields: Optional[Dict[str, Any]] = None,
        currency: Optional[str] = None,
        locale: Optional[str] = None,
        folder_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Contract:
        payload: Dict[str, Any] = {"templateId": template_id}
        if contract_name is not None:
            payload["contractName"] = contract_name
        if fields is not None:
            payload["filledFields"] = fields
        if currency is not None:
            payload["currency"] = currency
        if locale is not None:
            payload["locale"] = locale
        if folder_id is not None:
            payload["folderId"] = folder_id
        body = self._client.request(
            "POST",
            "/api/v1/contracts",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    def update(
        self,
        contract_id: str,
        *,
        timeout: Optional[float] = None,
        **patch: Any,
    ) -> Contract:
        # Map snake_case → camelCase for the canonical mutable fields.
        mapped = _camelize_patch(patch)
        body = self._client.request(
            "PATCH",
            f"/api/v1/contracts/{contract_id}",
            json=mapped,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    def delete(self, contract_id: str, *, timeout: Optional[float] = None) -> None:
        self._client.request("DELETE", f"/api/v1/contracts/{contract_id}", timeout=timeout)

    def send(
        self,
        contract_id: str,
        *,
        recipient_email: str,
        recipient_name: Optional[str] = None,
        party: str = "B",
        role: str = "signer",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Contract:
        # The backend payload uses `email` + `name`; `party` defaults to
        # party_b because the canonical "send for review" flow always
        # invites the counterparty as party B.
        payload: Dict[str, Any] = {"email": recipient_email, "role": role}
        if recipient_name is not None:
            payload["name"] = recipient_name
        if party:
            payload["party"] = f"party_{party.lower()}"
        body = self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/send",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    def sign(
        self,
        contract_id: str,
        *,
        actor: str = "human",
        party: str = "A",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Contract:
        payload = {"actor": actor, "party": party}
        body = self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/sign",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    def sign_as_agent(
        self,
        contract_id: str,
        *,
        party: str = "B",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Contract:
        """Convenience wrapper for `actor='agent'`. Bubbles
        `MandateRejected` unchanged so callers can surface mandate
        diagnostics to the human-in-the-loop."""
        try:
            return self.sign(
                contract_id,
                actor="agent",
                party=party,
                idempotency_key=idempotency_key,
                timeout=timeout,
            )
        except MandateRejected:
            # Re-raise verbatim — typed exception carries reason/code/agentId.
            raise

    def status(self, contract_id: str, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self._client.request("GET", f"/api/v1/contracts/{contract_id}/status", timeout=timeout)

    def permalink(self, contract_id: str, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self._client.request(
            "GET",
            f"/api/v1/contracts/{contract_id}/permalink",
            timeout=timeout,
        )

    def export(
        self,
        contract_id: str,
        *,
        format: str = "pdf",
        timeout: Optional[float] = None,
    ) -> bytes:
        """Download a contract as bytes. Format is 'pdf' or 'word'."""
        body = self._client.request(
            "GET",
            f"/api/v1/contracts/{contract_id}/export",
            params={"format": format},
            timeout=timeout,
        )
        if not isinstance(body, (bytes, bytearray)):
            raise QuickContractError("export: expected binary response", body=body)
        return bytes(body)

    def audit(self, contract_id: str, *, timeout: Optional[float] = None) -> List[AuditEvent]:
        body = self._client.request(
            "GET",
            f"/api/v1/contracts/{contract_id}/audit",
            timeout=timeout,
        )
        events = body.get("events", []) if isinstance(body, dict) else []
        return [AuditEvent.model_validate(e) for e in events]

    def add_term(
        self,
        contract_id: str,
        *,
        term_id: Optional[str] = None,
        label: Optional[str] = None,
        when_event: str,
        condition: Optional[Dict[str, Any]] = None,
        then_action: str,
        then_args: Optional[Dict[str, Any]] = None,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> MachineTerm:
        payload: Dict[str, Any] = {
            "when": {"event": when_event},
            "then": {"action": then_action, "args": then_args or {}},
            "condition": condition or {},
        }
        if term_id is not None:
            payload["id"] = term_id
        if label is not None:
            payload["label"] = label
        body = self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/terms",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        term_body = body.get("term", body) if isinstance(body, dict) else body
        return MachineTerm.model_validate(term_body)

    # ─── Recipients (CRUD on the contract subdoc) ─────────────────────

    def list_recipients(
        self,
        contract_id: str,
        *,
        timeout: Optional[float] = None,
    ) -> List[Recipient]:
        body = self._client.request(
            "GET",
            f"/api/v1/contracts/{contract_id}/recipients",
            timeout=timeout,
        )
        recipients = body.get("recipients", []) if isinstance(body, dict) else []
        return [Recipient.model_validate(r) for r in recipients]

    def add_recipient(
        self,
        contract_id: str,
        *,
        email: str,
        name: Optional[str] = None,
        role: str = "reviewer",
        party: str = "party_b",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Recipient:
        payload: Dict[str, Any] = {"email": email, "role": role, "party": party}
        if name is not None:
            payload["name"] = name
        body = self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/recipients",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Recipient.model_validate(body)


class EventsResource(_Resource):
    """POST /api/v1/contracts/{id}/events — agent-only event ingress."""

    def report(
        self,
        contract_id: str,
        *,
        term_id: str,
        evidence: Dict[str, Any],
        signature: Optional[str] = None,
        timestamp: Optional[Union[str, datetime]] = None,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        iso = _isoformat(timestamp) or datetime.utcnow().isoformat() + "Z"
        if signature is None and self._client.agent_private_key:
            signature = sign_event(
                term_id=term_id,
                evidence=evidence,
                timestamp=iso,
                private_key_hex=self._client.agent_private_key,
            )
        payload: Dict[str, Any] = {
            "termId": term_id,
            "evidence": evidence,
            "timestamp": iso,
        }
        if signature is not None:
            payload["signature"] = signature
        return self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/events",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )


class EscrowResource(_Resource):
    """POST /api/v1/contracts/{id}/escrow/release — release a milestone."""

    def release(
        self,
        contract_id: str,
        milestone_id: str,
        *,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        return self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/escrow/release",
            json={"milestoneId": milestone_id},
            idempotency_key=idempotency_key,
            timeout=timeout,
        )


class IntelligenceResource(_Resource):
    """AI surfaces: analyze, semantic-diff, obligations."""

    def analyze(self, contract_id: str, *, timeout: Optional[float] = None) -> Analysis:
        body = self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/analyze",
            json={},
            timeout=timeout,
        )
        return Analysis.model_validate(body)

    def get_analysis(self, contract_id: str, *, timeout: Optional[float] = None) -> Analysis:
        body = self._client.request(
            "GET",
            f"/api/v1/contracts/{contract_id}/analysis",
            timeout=timeout,
        )
        return Analysis.model_validate(body)

    def semantic_diff(
        self,
        contract_id: str,
        *,
        proposed_sections: Optional[List[Dict[str, Any]]] = None,
        proposed_filled_fields: Optional[Dict[str, Any]] = None,
        owner_role: str = "party_a",
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"ownerRole": owner_role}
        if proposed_sections is not None:
            payload["proposedSections"] = proposed_sections
        if proposed_filled_fields is not None:
            payload["proposedFilledFields"] = proposed_filled_fields
        return self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/semantic-diff",
            json=payload,
            timeout=timeout,
        )

    def obligations(
        self,
        contract_id: str,
        *,
        force: bool = False,
        timeout: Optional[float] = None,
    ) -> List[Obligation]:
        # Use GET for the persisted list (cheap), POST when forcing
        # re-extraction (expensive — Team+ gate fires here).
        if force:
            body = self._client.request(
                "POST",
                f"/api/v1/contracts/{contract_id}/obligations",
                json={"force": True},
                timeout=timeout,
            )
        else:
            body = self._client.request(
                "GET",
                f"/api/v1/contracts/{contract_id}/obligations",
                timeout=timeout,
            )
        raw = body.get("obligations", []) if isinstance(body, dict) else []
        return [Obligation.model_validate(o) for o in raw]


class TemplatesResource(_Resource):
    """GET /api/v1/templates."""

    def list(
        self,
        *,
        category: Optional[str] = None,
        locale: Optional[str] = None,
        page: int = 1,
        limit: int = 50,
        timeout: Optional[float] = None,
    ) -> PaginatedTemplates:
        params = build_query_params(category=category, locale=locale, page=page, limit=limit)
        body = self._client.request("GET", "/api/v1/templates", params=params, timeout=timeout)
        return PaginatedTemplates.model_validate(body)

    def get(self, template_id: str, *, timeout: Optional[float] = None) -> Template:
        body = self._client.request("GET", f"/api/v1/templates/{template_id}", timeout=timeout)
        return Template.model_validate(body)


class FoldersResource(_Resource):
    """GET/POST /api/v1/folders."""

    def list(self, *, timeout: Optional[float] = None) -> List[Folder]:
        body = self._client.request("GET", "/api/v1/folders", timeout=timeout)
        raw = body.get("folders", body) if isinstance(body, dict) else body
        if not isinstance(raw, list):
            raw = []
        return [Folder.model_validate(f) for f in raw]

    def create(
        self,
        *,
        name: str,
        color: Optional[str] = None,
        icon: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Folder:
        payload: Dict[str, Any] = {"name": name}
        if color is not None:
            payload["color"] = color
        if icon is not None:
            payload["icon"] = icon
        body = self._client.request("POST", "/api/v1/folders", json=payload, timeout=timeout)
        return Folder.model_validate(body)


class AgentsResource(_Resource):
    """Agent-side surfaces (key must be qc_agnt_*)."""

    def self(self, *, timeout: Optional[float] = None) -> AgentSelf:
        """GET /api/agents/self — the agent's own mandate.

        Hard-fails with a descriptive error when the key is not bound to
        an agent (the backend returns 404 with `code: 'not_an_agent_key'`).
        """
        try:
            body = self._client.request("GET", "/api/agents/self", timeout=timeout)
        except QuickContractError as err:
            if isinstance(err.body, dict) and err.body.get("code") == "not_an_agent_key":
                raise QuickContractError(
                    "This API key is not bound to an agent. Create one in "
                    "Settings · Agents (Team+) and use the resulting qc_agnt_ key.",
                    status_code=err.status_code,
                    body=err.body,
                    request_id=err.request_id,
                ) from err
            raise
        return AgentSelf.model_validate(body)


class VerifyResource(_Resource):
    """Public, anonymous hash verification."""

    def hash(self, content_hash: str, *, timeout: Optional[float] = None) -> VerificationResult:
        body = self._client.request(
            "GET",
            f"/api/v1/verify/{content_hash}",
            anonymous=True,
            timeout=timeout,
        )
        return VerificationResult.model_validate(body)


class OrganizationResource(_Resource):
    """Read-only org / plan / usage info."""

    def get(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return self._client.request("GET", "/api/v1/organization", timeout=timeout)

    def members(self, *, timeout: Optional[float] = None) -> List[Dict[str, Any]]:
        body = self._client.request("GET", "/api/v1/organization/members", timeout=timeout)
        return body.get("members", []) if isinstance(body, dict) else []


class OpenApiResource(_Resource):
    """Fetch the OpenAPI spec scoped to the calling key's tier."""

    def get(self, *, anonymous: bool = False, timeout: Optional[float] = None) -> OpenApiSpec:
        body = self._client.request(
            "GET",
            "/api/v1/openapi.json",
            anonymous=anonymous,
            timeout=timeout,
        )
        return OpenApiSpec.model_validate(body)


# ─── Helpers ──────────────────────────────────────────────────────────────


def _isoformat(value: Union[str, datetime, None]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _camelize_patch(patch: Mapping[str, Any]) -> Dict[str, Any]:
    """Map snake_case kwargs to the API's camelCase mutable fields."""
    rename = {
        "contract_name": "contractName",
        "expiration_date": "expirationDate",
        "filled_fields": "filledFields",
        "edited_sections": "editedSections",
        "folder_id": "folderId",
    }
    out: Dict[str, Any] = {}
    for key, value in patch.items():
        out[rename.get(key, key)] = value
    return out


__all__ = [
    "Client",
    "ContractsResource",
    "EventsResource",
    "EscrowResource",
    "IntelligenceResource",
    "TemplatesResource",
    "FoldersResource",
    "AgentsResource",
    "VerifyResource",
    "OrganizationResource",
    "OpenApiResource",
]
