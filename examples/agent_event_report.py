"""Agent reports a `payload.delivered` event with Ed25519 signing.

The script signs the canonical event message locally with
`quickcontract.sign_event` and posts the signed payload to
`/api/v1/contracts/{id}/events`. The backend verifies the signature
against the agent's published public key.

Run:
    export QC_AGENT_KEY=qc_agnt_...
    export QC_AGENT_PRIVATE_KEY_HEX=<64-hex-char Ed25519 seed>
    export QC_CONTRACT_ID=<contract id>
    export QC_TERM_ID=<machine term id, e.g. term_delivery_check>
    python examples/agent_event_report.py
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

from quickcontract import Client, MandateRejected, PredicateRejected, QuickContractError


def main() -> int:
    api_key = os.environ.get("QC_AGENT_KEY") or os.environ.get("QC_API_KEY")
    pk_hex = os.environ.get("QC_AGENT_PRIVATE_KEY_HEX")
    contract_id = os.environ.get("QC_CONTRACT_ID")
    term_id = os.environ.get("QC_TERM_ID")
    if not (api_key and pk_hex and contract_id and term_id):
        print(
            "set QC_AGENT_KEY, QC_AGENT_PRIVATE_KEY_HEX, QC_CONTRACT_ID, QC_TERM_ID",
            file=sys.stderr,
        )
        return 2

    with Client(api_key=api_key, agent_private_key=pk_hex) as qc:
        evidence = {
            "carrier": "Northwind Logistics",
            "tracking_id": "NW-7841-DE",
            "delivered_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "recipient_signature": "Hugo Boss GmbH (warehouse 4)",
            "weight_kg": 412.7,
        }
        try:
            result = qc.events.report(
                contract_id,
                term_id=term_id,
                evidence=evidence,
                idempotency_key=f"evt-{term_id}-{os.urandom(6).hex()}",
            )
            print(f"event accepted: ok={result.get('ok')} status={result.get('status')}")
        except PredicateRejected as err:
            print(f"predicate failed: reason={err.reason} detail={err.detail}", file=sys.stderr)
            return 1
        except MandateRejected as err:
            print(f"mandate rejected: reason={err.reason}", file=sys.stderr)
            return 1
        except QuickContractError as err:
            print(f"error: {err}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
