"""The official Python SDK for QuickContract — the new standard for
contracts. For humans and AI agents.

    from quickcontract import Client, AsyncClient, sign_event

The package re-exports the two top-level clients, every typed exception,
all Pydantic response models, and the cryptographic helpers needed for
event signing and webhook verification.
"""

from __future__ import annotations

from ._http import DEFAULT_BASE_URL, SDK_VERSION, USER_AGENT
from .async_client import AsyncClient
from .client import Client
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
from .models import (
    AgentInfo,
    AgentMandate,
    AgentSelf,
    Analysis,
    AuditActor,
    AuditEvent,
    Contract,
    ContractListItem,
    EscrowMilestone,
    EscrowState,
    Folder,
    MachineTerm,
    MachineTermThen,
    MachineTermWhen,
    MandateLimits,
    Obligation,
    OpenApiSpec,
    PaginatedContracts,
    PaginatedTemplates,
    Recipient,
    Signature,
    Signatures,
    Template,
    VerificationResult,
    VerificationSigner,
)
from .signing import (
    build_event_message,
    canonical_json,
    sign_event,
    verify_event_signature,
    verify_webhook_signature,
)

__version__ = SDK_VERSION

__all__ = [
    # Version + constants
    "__version__",
    "DEFAULT_BASE_URL",
    "SDK_VERSION",
    "USER_AGENT",
    # Clients
    "Client",
    "AsyncClient",
    # Exceptions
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
    # Models
    "Contract",
    "ContractListItem",
    "Recipient",
    "Signature",
    "Signatures",
    "Template",
    "PaginatedTemplates",
    "PaginatedContracts",
    "Folder",
    "MachineTerm",
    "MachineTermWhen",
    "MachineTermThen",
    "AuditEvent",
    "AuditActor",
    "AgentInfo",
    "AgentMandate",
    "AgentSelf",
    "MandateLimits",
    "OpenApiSpec",
    "VerificationResult",
    "VerificationSigner",
    "EscrowState",
    "EscrowMilestone",
    "Analysis",
    "Obligation",
    # Helpers
    "sign_event",
    "build_event_message",
    "verify_event_signature",
    "verify_webhook_signature",
    "canonical_json",
]
