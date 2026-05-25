"""Agent-as-buyer procurement flow.

A NorthwindBot agent creates a procurement contract from a template,
invites the supplier as the counterparty, and signs as party B. The
script prints the resulting permalink so a human can audit it.

Run:
    export QC_AGENT_KEY=qc_agnt_...
    python examples/agent_procurement.py
"""

from __future__ import annotations

import os
import sys

from quickcontract import Client, MandateRejected, PlanGateError, QuickContractError


def main() -> int:
    api_key = os.environ.get("QC_AGENT_KEY") or os.environ.get("QC_API_KEY")
    if not api_key:
        print("set QC_AGENT_KEY to a qc_agnt_* API key", file=sys.stderr)
        return 2

    template_id = os.environ.get("QC_TEMPLATE_ID", "procurement_purchase_order_v1")
    supplier_email = os.environ.get("QC_SUPPLIER_EMAIL", "supplier@example.com")

    with Client(api_key=api_key) as qc:
        agent = qc.agents.self()
        print(f"signing as {agent.agent.name} ({agent.did})")

        contract = qc.contracts.create(
            template_id,
            contract_name=f"PO-{os.urandom(3).hex().upper()} — Q2 Widgets",
            fields={
                "buyer_name": agent.agent.name,
                "buyer_did": agent.did or "",
                "supplier_email": supplier_email,
                "amount_eur": "12,500.00",
                "delivery_days": "30",
            },
            currency="EUR",
            idempotency_key=f"po-create-{os.urandom(8).hex()}",
        )
        print(f"contract created: {contract.id} status={contract.status}")

        qc.contracts.send(
            contract.id,
            recipient_email=supplier_email,
            recipient_name="Northwind Supplier",
            party="B",
            role="signer",
            idempotency_key=f"po-send-{contract.id}",
        )

        try:
            signed = qc.contracts.sign_as_agent(
                contract.id,
                party="A",
                idempotency_key=f"po-sign-{contract.id}",
            )
            print(f"signed: {signed.id} status={signed.status}")
            permalink = qc.contracts.permalink(contract.id)
            print(f"permalink: {permalink.get('url') or permalink.get('permalink')}")
        except MandateRejected as err:
            print(f"mandate rejected: reason={err.reason} detail={err.detail}", file=sys.stderr)
            return 1
        except PlanGateError as err:
            print(
                f"plan gate: feature={err.feature} upgradeTo={err.upgrade_to} — {err}",
                file=sys.stderr,
            )
            return 1
        except QuickContractError as err:
            print(f"error: {err}", file=sys.stderr)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
