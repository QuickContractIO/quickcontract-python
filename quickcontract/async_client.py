"""Asynchronous QuickContract client.

Mirrors `client.Client` exactly, using `httpx.AsyncClient` for transport.
Every method is `async def`. Exception mapping is identical.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional, Union

import httpx

from ._http import _HttpBase, build_query_params
from .client import _camelize_patch, _isoformat
from .exceptions import MandateRejected, QuickContractError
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


class AsyncClient(_HttpBase):
    """Async client. Use as an async context manager."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        timeout: float = 30.0,
        agent_private_key: Optional[str] = None,
        default_headers: Optional[Mapping[str, str]] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        super().__init__(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            agent_private_key=agent_private_key,
            default_headers=default_headers,
        )
        self._http = httpx.AsyncClient(timeout=self.timeout, transport=transport)

        self.contracts = AsyncContractsResource(self)
        self.events = AsyncEventsResource(self)
        self.escrow = AsyncEscrowResource(self)
        self.intelligence = AsyncIntelligenceResource(self)
        self.templates = AsyncTemplatesResource(self)
        self.folders = AsyncFoldersResource(self)
        self.agents = AsyncAgentsResource(self)
        self.verify = AsyncVerifyResource(self)
        self.organization = AsyncOrganizationResource(self)
        self.openapi = AsyncOpenApiResource(self)

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncClient":
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def request(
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
        response = await self._http.request(
            method,
            url,
            params=params,
            json=json,
            headers=headers,
            timeout=timeout if timeout is not None else self.timeout,
        )
        return self._handle_response(response)


class _AsyncResource:
    def __init__(self, client: AsyncClient) -> None:
        self._client = client


class AsyncContractsResource(_AsyncResource):
    async def list(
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
        body = await self._client.request("GET", "/api/v1/contracts", params=params, timeout=timeout)
        return PaginatedContracts.model_validate(body)

    async def get(self, contract_id: str, *, timeout: Optional[float] = None) -> Contract:
        body = await self._client.request(
            "GET", f"/api/v1/contracts/{contract_id}", timeout=timeout
        )
        return Contract.model_validate(body)

    async def create(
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
        body = await self._client.request(
            "POST",
            "/api/v1/contracts",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    async def update(
        self,
        contract_id: str,
        *,
        timeout: Optional[float] = None,
        **patch: Any,
    ) -> Contract:
        mapped = _camelize_patch(patch)
        body = await self._client.request(
            "PATCH",
            f"/api/v1/contracts/{contract_id}",
            json=mapped,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    async def delete(self, contract_id: str, *, timeout: Optional[float] = None) -> None:
        await self._client.request("DELETE", f"/api/v1/contracts/{contract_id}", timeout=timeout)

    async def send(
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
        payload: Dict[str, Any] = {"email": recipient_email, "role": role}
        if recipient_name is not None:
            payload["name"] = recipient_name
        if party:
            payload["party"] = f"party_{party.lower()}"
        body = await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/send",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    async def sign(
        self,
        contract_id: str,
        *,
        actor: str = "human",
        party: str = "A",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Contract:
        body = await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/sign",
            json={"actor": actor, "party": party},
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Contract.model_validate(body)

    async def sign_as_agent(
        self,
        contract_id: str,
        *,
        party: str = "B",
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Contract:
        try:
            return await self.sign(
                contract_id,
                actor="agent",
                party=party,
                idempotency_key=idempotency_key,
                timeout=timeout,
            )
        except MandateRejected:
            raise

    async def status(self, contract_id: str, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return await self._client.request(
            "GET", f"/api/v1/contracts/{contract_id}/status", timeout=timeout
        )

    async def permalink(
        self, contract_id: str, *, timeout: Optional[float] = None
    ) -> Dict[str, Any]:
        return await self._client.request(
            "GET", f"/api/v1/contracts/{contract_id}/permalink", timeout=timeout
        )

    async def export(
        self,
        contract_id: str,
        *,
        format: str = "pdf",
        timeout: Optional[float] = None,
    ) -> bytes:
        body = await self._client.request(
            "GET",
            f"/api/v1/contracts/{contract_id}/export",
            params={"format": format},
            timeout=timeout,
        )
        if not isinstance(body, (bytes, bytearray)):
            raise QuickContractError("export: expected binary response", body=body)
        return bytes(body)

    async def audit(
        self, contract_id: str, *, timeout: Optional[float] = None
    ) -> List[AuditEvent]:
        body = await self._client.request(
            "GET", f"/api/v1/contracts/{contract_id}/audit", timeout=timeout
        )
        events = body.get("events", []) if isinstance(body, dict) else []
        return [AuditEvent.model_validate(e) for e in events]

    async def add_term(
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
        body = await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/terms",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        term_body = body.get("term", body) if isinstance(body, dict) else body
        return MachineTerm.model_validate(term_body)

    async def list_recipients(
        self, contract_id: str, *, timeout: Optional[float] = None
    ) -> List[Recipient]:
        body = await self._client.request(
            "GET", f"/api/v1/contracts/{contract_id}/recipients", timeout=timeout
        )
        recipients = body.get("recipients", []) if isinstance(body, dict) else []
        return [Recipient.model_validate(r) for r in recipients]

    async def add_recipient(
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
        body = await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/recipients",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )
        return Recipient.model_validate(body)


class AsyncEventsResource(_AsyncResource):
    async def report(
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
        return await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/events",
            json=payload,
            idempotency_key=idempotency_key,
            timeout=timeout,
        )


class AsyncEscrowResource(_AsyncResource):
    async def release(
        self,
        contract_id: str,
        milestone_id: str,
        *,
        idempotency_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        return await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/escrow/release",
            json={"milestoneId": milestone_id},
            idempotency_key=idempotency_key,
            timeout=timeout,
        )


class AsyncIntelligenceResource(_AsyncResource):
    async def analyze(self, contract_id: str, *, timeout: Optional[float] = None) -> Analysis:
        body = await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/analyze",
            json={},
            timeout=timeout,
        )
        return Analysis.model_validate(body)

    async def get_analysis(
        self, contract_id: str, *, timeout: Optional[float] = None
    ) -> Analysis:
        body = await self._client.request(
            "GET", f"/api/v1/contracts/{contract_id}/analysis", timeout=timeout
        )
        return Analysis.model_validate(body)

    async def semantic_diff(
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
        return await self._client.request(
            "POST",
            f"/api/v1/contracts/{contract_id}/semantic-diff",
            json=payload,
            timeout=timeout,
        )

    async def obligations(
        self,
        contract_id: str,
        *,
        force: bool = False,
        timeout: Optional[float] = None,
    ) -> List[Obligation]:
        if force:
            body = await self._client.request(
                "POST",
                f"/api/v1/contracts/{contract_id}/obligations",
                json={"force": True},
                timeout=timeout,
            )
        else:
            body = await self._client.request(
                "GET",
                f"/api/v1/contracts/{contract_id}/obligations",
                timeout=timeout,
            )
        raw = body.get("obligations", []) if isinstance(body, dict) else []
        return [Obligation.model_validate(o) for o in raw]


class AsyncTemplatesResource(_AsyncResource):
    async def list(
        self,
        *,
        category: Optional[str] = None,
        locale: Optional[str] = None,
        page: int = 1,
        limit: int = 50,
        timeout: Optional[float] = None,
    ) -> PaginatedTemplates:
        params = build_query_params(category=category, locale=locale, page=page, limit=limit)
        body = await self._client.request(
            "GET", "/api/v1/templates", params=params, timeout=timeout
        )
        return PaginatedTemplates.model_validate(body)

    async def get(self, template_id: str, *, timeout: Optional[float] = None) -> Template:
        body = await self._client.request(
            "GET", f"/api/v1/templates/{template_id}", timeout=timeout
        )
        return Template.model_validate(body)


class AsyncFoldersResource(_AsyncResource):
    async def list(self, *, timeout: Optional[float] = None) -> List[Folder]:
        body = await self._client.request("GET", "/api/v1/folders", timeout=timeout)
        raw = body.get("folders", body) if isinstance(body, dict) else body
        if not isinstance(raw, list):
            raw = []
        return [Folder.model_validate(f) for f in raw]

    async def create(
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
        body = await self._client.request(
            "POST", "/api/v1/folders", json=payload, timeout=timeout
        )
        return Folder.model_validate(body)


class AsyncAgentsResource(_AsyncResource):
    async def self(self, *, timeout: Optional[float] = None) -> AgentSelf:
        try:
            body = await self._client.request("GET", "/api/agents/self", timeout=timeout)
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


class AsyncVerifyResource(_AsyncResource):
    async def hash(
        self, content_hash: str, *, timeout: Optional[float] = None
    ) -> VerificationResult:
        body = await self._client.request(
            "GET",
            f"/api/v1/verify/{content_hash}",
            anonymous=True,
            timeout=timeout,
        )
        return VerificationResult.model_validate(body)


class AsyncOrganizationResource(_AsyncResource):
    async def get(self, *, timeout: Optional[float] = None) -> Dict[str, Any]:
        return await self._client.request("GET", "/api/v1/organization", timeout=timeout)

    async def members(self, *, timeout: Optional[float] = None) -> List[Dict[str, Any]]:
        body = await self._client.request(
            "GET", "/api/v1/organization/members", timeout=timeout
        )
        return body.get("members", []) if isinstance(body, dict) else []


class AsyncOpenApiResource(_AsyncResource):
    async def get(
        self, *, anonymous: bool = False, timeout: Optional[float] = None
    ) -> OpenApiSpec:
        body = await self._client.request(
            "GET",
            "/api/v1/openapi.json",
            anonymous=anonymous,
            timeout=timeout,
        )
        return OpenApiSpec.model_validate(body)


__all__ = [
    "AsyncClient",
    "AsyncContractsResource",
    "AsyncEventsResource",
    "AsyncEscrowResource",
    "AsyncIntelligenceResource",
    "AsyncTemplatesResource",
    "AsyncFoldersResource",
    "AsyncAgentsResource",
    "AsyncVerifyResource",
    "AsyncOrganizationResource",
    "AsyncOpenApiResource",
]
