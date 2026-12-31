"""Parse authenticated GCE guest host-key attributes; no network or auth calls."""

import base64
import struct

ALGORITHMS = frozenset({"ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256"})


def host_keys(response):
    """Return algorithm/blob lines; the algorithm is the attribute key, not value.

    The caller must bind the authenticated API response to the exact helper ID.
    This validates transport shape only. Native ssh-keygen checks the resulting
    known-hosts file before strict SSH use; this is not key validation itself.
    """
    result = {}
    for item in response.get("queryValue", {}).get("items", []):
        algorithm = item.get("key")
        if item.get("namespace") != "hostkeys" or algorithm not in ALGORITHMS:
            continue
        blob = item.get("value")
        if not isinstance(blob, str) or not 8 <= len(blob) <= 16384:
            raise ValueError("Bounded host-key blob required")
        try:
            raw = base64.b64decode(blob, validate=True)
        except ValueError as error:
            raise ValueError("Malformed host-key blob") from error
        if len(raw) < 4:
            raise ValueError("Missing SSH key type header")
        size = struct.unpack("!I", raw[:4])[0]
        if (
            size > 128
            or raw[4 : 4 + size] != algorithm.encode()
            or len(raw) <= 4 + size
        ):
            raise ValueError("Host-key algorithm and wire type disagree")
        if algorithm in result:
            raise ValueError("Duplicate host-key algorithm")
        result[algorithm] = algorithm + " " + blob
    return [result[k] for k in sorted(result)]
