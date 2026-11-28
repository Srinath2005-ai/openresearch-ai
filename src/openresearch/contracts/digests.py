"""Canonical JSON hashing helpers shared by the executor and approval service."""

import hashlib
import json
from typing import Any

from pydantic import BaseModel


def canonical_json_sha256(value: Any) -> str:
    """Hash a value using stable UTF-8 JSON serialization.

    Pydantic models are serialized in JSON mode first. Non-JSON values and NaN/
    infinity are rejected instead of receiving a misleading provenance hash.
    """
    payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
