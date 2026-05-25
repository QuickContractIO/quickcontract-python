"""Pydantic v2 response models.

Every model sets `extra = "allow"` so backend additions never break
clients. Treat these as ergonomic type hints over an open `dict` shape —
unknown fields remain accessible via attribute access on the model.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class _Open(BaseModel):
    """Base model with forward-compatible field forgiveness.

    `protected_namespaces=()` disables pydantic v2's `model_` prefix
    reservation — necessary because the backend ships fields like
    `modelUsed` (mapped here to `model_used`).
    """

    model_config = ConfigDict(
        extra="allow",
        populate_by_name=True,
        protected_namespaces=(),
    )


# ─── Contracts ─────────────────────────────────────────────────────────────


class Signature(_Open):
    image: Optional[str] = None
    timestamp: Optional[datetime] = None
    ip: Optional[str] = None
    email: Optional[str] = None
    name: Optional[str] = None
    confirmed: Optional[bool] = None
    method: Optional[str] = None
    content_hash_at_signing: Optional[str] = Field(default=None, alias="contentHashAtSigning")
    agent_signature: Optional[Dict[str, Any]] = Field(default=None, alias="agentSignature")


class Signatures(_Open):
    party_a: Optional[Signature] = Field(default=None, alias="partyA")
    party_b: Optional[Signature] = Field(default=None, alias="partyB")


class Recipient(_Open):
    id: Optional[str] = Field(default=None, alias="_id")
    email: Optional[str] = None
    name: Optional[str] = None
    role: Optional[str] = None
    party: Optional[str] = None
    status: Optional[str] = None
    invited_at: Optional[datetime] = Field(default=None, alias="invitedAt")
    linked_at: Optional[datetime] = Field(default=None, alias="linkedAt")
    revoked_at: Optional[datetime] = Field(default=None, alias="revokedAt")
    review_submitted_at: Optional[datetime] = Field(default=None, alias="reviewSubmittedAt")
    agent_id: Optional[str] = Field(default=None, alias="agentId")
    agent_did: Optional[str] = Field(default=None, alias="agentDid")


class AuditActor(_Open):
    kind: Optional[str] = None
    user_id: Optional[str] = Field(default=None, alias="userId")
    agent_id: Optional[str] = Field(default=None, alias="agentId")
    agent_did: Optional[str] = Field(default=None, alias="agentDid")
    name: Optional[str] = None


class AuditEvent(_Open):
    type: Optional[str] = None
    occurred_at: Optional[datetime] = Field(default=None, alias="occurredAt")
    actor: Optional[AuditActor] = None
    metadata: Optional[Dict[str, Any]] = None


class MachineTermWhen(_Open):
    event: str


class MachineTermThen(_Open):
    action: str
    args: Optional[Dict[str, Any]] = None


class MachineTerm(_Open):
    id: str
    label: Optional[str] = None
    when: MachineTermWhen
    condition: Optional[Dict[str, Any]] = None
    then: MachineTermThen
    status: Optional[str] = None
    fired_at: Optional[datetime] = Field(default=None, alias="firedAt")
    evidence_hash: Optional[str] = Field(default=None, alias="evidenceHash")
    failure_reason: Optional[str] = Field(default=None, alias="failureReason")
    created_at: Optional[datetime] = Field(default=None, alias="createdAt")
    created_by: Optional[Dict[str, Any]] = Field(default=None, alias="createdBy")


class ContractListItem(_Open):
    id: str = Field(alias="_id")
    contract_name: Optional[str] = Field(default=None, alias="contractName")
    status: Optional[str] = None
    version: Optional[int] = None
    permalink: Optional[str] = None
    content_hash: Optional[str] = Field(default=None, alias="contentHash")
    polygon_tx_id: Optional[str] = Field(default=None, alias="polygonTxId")
    folder_id: Optional[str] = Field(default=None, alias="folderId")
    created_at: Optional[datetime] = Field(default=None, alias="createdAt")
    updated_at: Optional[datetime] = Field(default=None, alias="updatedAt")


class Contract(_Open):
    id: str = Field(alias="_id")
    contract_name: Optional[str] = Field(default=None, alias="contractName")
    status: Optional[str] = None
    permalink: Optional[str] = None
    content_hash: Optional[str] = Field(default=None, alias="contentHash")
    polygon_tx_id: Optional[str] = Field(default=None, alias="polygonTxId")
    polygon_anchored_at: Optional[datetime] = Field(default=None, alias="polygonAnchoredAt")
    template_id: Optional[Any] = Field(default=None, alias="templateId")
    folder_id: Optional[str] = Field(default=None, alias="folderId")
    locale: Optional[str] = None
    currency: Optional[str] = None
    user_perspective: Optional[str] = Field(default=None, alias="userPerspective")
    filled_fields: Optional[Dict[str, Any]] = Field(default=None, alias="filledFields")
    edited_sections: Optional[List[Dict[str, Any]]] = Field(default=None, alias="editedSections")
    signatures: Optional[Signatures] = None
    recipients: Optional[List[Recipient]] = None
    machine_terms: Optional[List[MachineTerm]] = Field(default=None, alias="machineTerms")
    audit_events: Optional[List[AuditEvent]] = Field(default=None, alias="auditEvents")
    escrow: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = Field(default=None, alias="createdAt")
    updated_at: Optional[datetime] = Field(default=None, alias="updatedAt")


class PaginatedContracts(_Open):
    data: List[ContractListItem]
    total: int
    page: int
    limit: int
    has_more: bool = Field(alias="hasMore")


# ─── Templates ─────────────────────────────────────────────────────────────


class Template(_Open):
    id: str = Field(alias="_id")
    name: str
    category: Optional[str] = None
    description: Optional[str] = None
    locale: Optional[str] = None
    jurisdiction: Optional[str] = None
    fields: Optional[List[Dict[str, Any]]] = None
    sections: Optional[List[Dict[str, Any]]] = None


class PaginatedTemplates(_Open):
    data: List[Template]
    total: int
    page: int
    limit: int
    has_more: bool = Field(alias="hasMore")


# ─── Folders ───────────────────────────────────────────────────────────────


class Folder(_Open):
    id: str = Field(alias="_id")
    name: str
    color: Optional[str] = None
    icon: Optional[str] = None
    created_at: Optional[datetime] = Field(default=None, alias="createdAt")


# ─── Agents / mandate ──────────────────────────────────────────────────────


class MandateLimits(_Open):
    contracts_per_day: Optional[int] = Field(default=None, alias="contractsPerDay")
    contracts_per_month: Optional[int] = Field(default=None, alias="contractsPerMonth")
    value_cents_per_contract: Optional[int] = Field(default=None, alias="valueCentsPerContract")
    value_cents_per_month: Optional[int] = Field(default=None, alias="valueCentsPerMonth")
    template_allowlist: Optional[List[str]] = Field(default=None, alias="templateAllowlist")
    jurisdiction_allowlist: Optional[List[str]] = Field(default=None, alias="jurisdictionAllowlist")


class AgentMandate(_Open):
    capabilities: Optional[List[str]] = None
    limits: Optional[MandateLimits] = None
    granted_at: Optional[datetime] = Field(default=None, alias="grantedAt")
    granted_by: Optional[str] = Field(default=None, alias="grantedBy")
    revoked_at: Optional[datetime] = Field(default=None, alias="revokedAt")


class AgentInfo(_Open):
    id: str = Field(alias="_id")
    name: str
    description: Optional[str] = None
    organization_id: Optional[str] = Field(default=None, alias="organizationId")
    did_identifier: Optional[str] = Field(default=None, alias="didIdentifier")
    mandate: Optional[AgentMandate] = None
    keypair: Optional[Dict[str, Any]] = None


class AgentSelf(_Open):
    agent: AgentInfo
    did: Optional[str] = None
    did_document_url: Optional[str] = Field(default=None, alias="didDocumentUrl")


# ─── OpenAPI ───────────────────────────────────────────────────────────────


class OpenApiSpec(_Open):
    openapi: Optional[str] = None
    info: Optional[Dict[str, Any]] = None
    servers: Optional[List[Dict[str, Any]]] = None
    paths: Optional[Dict[str, Any]] = None
    components: Optional[Dict[str, Any]] = None


# ─── Verification ──────────────────────────────────────────────────────────


class VerificationSigner(_Open):
    party: Optional[str] = None
    kind: Optional[str] = None
    name: Optional[str] = None
    timestamp: Optional[datetime] = None
    method: Optional[str] = None
    agent_did: Optional[str] = Field(default=None, alias="agentDid")
    agent_signature: Optional[Dict[str, Any]] = Field(default=None, alias="agentSignature")


class VerificationResult(_Open):
    found: bool
    contract_name: Optional[str] = Field(default=None, alias="contractName")
    status: Optional[str] = None
    permalink: Optional[str] = None
    polygon_verified: Optional[bool] = Field(default=None, alias="polygonVerified")
    polygon_tx_id: Optional[str] = Field(default=None, alias="polygonTxId")
    polygon_anchored_at: Optional[datetime] = Field(default=None, alias="polygonAnchoredAt")
    content_hash: Optional[str] = Field(default=None, alias="contentHash")
    signed_by: Optional[List[VerificationSigner]] = Field(default=None, alias="signedBy")


# ─── Escrow ────────────────────────────────────────────────────────────────


class EscrowMilestone(_Open):
    id: Optional[str] = None
    label: Optional[str] = None
    amount_cents: Optional[int] = Field(default=None, alias="amountCents")
    status: Optional[str] = None
    delivered_at: Optional[datetime] = Field(default=None, alias="deliveredAt")
    approved_at: Optional[datetime] = Field(default=None, alias="approvedAt")
    released_at: Optional[datetime] = Field(default=None, alias="releasedAt")


class EscrowState(_Open):
    mode: Optional[str] = None
    status: Optional[str] = None
    currency: Optional[str] = None
    total_amount_cents: Optional[int] = Field(default=None, alias="totalAmountCents")
    funded_amount_cents: Optional[int] = Field(default=None, alias="fundedAmountCents")
    released_amount_cents: Optional[int] = Field(default=None, alias="releasedAmountCents")
    milestones: Optional[List[EscrowMilestone]] = None


# ─── Intelligence / analysis ───────────────────────────────────────────────


class Analysis(_Open):
    id: Optional[str] = None
    contract_id: Optional[str] = Field(default=None, alias="contractId")
    result: Optional[Dict[str, Any]] = None
    tokens_used: Optional[int] = Field(default=None, alias="tokensUsed")
    model_used: Optional[str] = Field(default=None, alias="modelUsed")
    processing_time_ms: Optional[int] = Field(default=None, alias="processingTimeMs")
    created_at: Optional[datetime] = Field(default=None, alias="createdAt")


class Obligation(_Open):
    id: Optional[str] = None
    description: Optional[str] = None
    party: Optional[str] = None
    due_date: Optional[datetime] = Field(default=None, alias="dueDate")
    status: Optional[str] = None
    category: Optional[str] = None


__all__ = [
    "Signature",
    "Signatures",
    "Recipient",
    "AuditActor",
    "AuditEvent",
    "MachineTermWhen",
    "MachineTermThen",
    "MachineTerm",
    "ContractListItem",
    "Contract",
    "PaginatedContracts",
    "Template",
    "PaginatedTemplates",
    "Folder",
    "MandateLimits",
    "AgentMandate",
    "AgentInfo",
    "AgentSelf",
    "OpenApiSpec",
    "VerificationSigner",
    "VerificationResult",
    "EscrowMilestone",
    "EscrowState",
    "Analysis",
    "Obligation",
]
