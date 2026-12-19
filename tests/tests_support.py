"""Helpers shared by the test modules."""

import hashlib

from taslab.environment import canonical


def rechain(records):
    """Journal bytes for ``records`` with a valid hash chain, as a careful forger would write them."""
    head, lines = "0" * 64, []
    for number, record in enumerate(records):
        record = dict(record, seq=number, prev=head)
        lines.append(canonical(record))
        head = hashlib.sha256(lines[-1]).hexdigest()
    return b"\n".join(lines) + b"\n"
