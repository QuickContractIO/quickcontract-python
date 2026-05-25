"""Anonymous content-hash verification.

Anyone — including non-customers — can verify the integrity of a signed
contract by its SHA-256 content hash. No API key is sent on this
endpoint.

Run:
    python examples/verify_hash.py <content_hash>
"""

from __future__ import annotations

import sys

from quickcontract import Client


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: verify_hash.py <content_hash>", file=sys.stderr)
        return 2
    content_hash = argv[1].strip()
    # `api_key` is required for construction but never sent on anonymous calls.
    with Client(api_key="qc_anonymous") as qc:
        result = qc.verify.hash(content_hash)
    print(f"found: {result.found}")
    if result.found:
        print(f"contract: {result.contract_name}")
        print(f"polygon:  {result.polygon_tx_id or '—'}")
        print(f"signers:  {len(result.signed_by or [])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
