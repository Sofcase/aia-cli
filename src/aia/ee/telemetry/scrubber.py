# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE_EE file in the project root.
# Licensed under the AIA Commercial & Enterprise License. See LICENSE_EE.md.
"""Event scrubbing — applies redaction/hashing policy before any sink sees the event."""

from __future__ import annotations

import hashlib
from typing import Optional

from aia.ee.telemetry.config import ScrubbingConfig

_REDACTED = "<redacted>"
_HASH_PREFIX = "sha256:"


def _hash_value(value: str) -> str:
    return _HASH_PREFIX + hashlib.sha256(value.encode()).hexdigest()[:16]


class EventScrubber:
    """Applies the enterprise scrubbing policy to a copy of each event dict.

    Contract: absent policy (None) → field is DROPPED from the event entirely.
    This is intentional — you cannot accidentally log a sensitive field by
    omitting its policy; you must explicitly set it to "allow".
    """

    def __init__(self, config: ScrubbingConfig):
        self._cfg = config

    def scrub(self, event: dict) -> dict:
        """Return a scrubbed copy of the event. The original is not modified."""
        out = dict(event)
        self._scrub_paths(out)
        self._scrub_user(out)
        self._scrub_text_field(out, "task", self._cfg.task_content)
        self._scrub_text_field(out, "plan_text", self._cfg.plan_text)
        self._scrub_text_field(out, "llm_response", self._cfg.llm_response)
        self._scrub_tool_args(out)
        return out

    # ------------------------------------------------------------------
    # Field-specific scrubbers
    # ------------------------------------------------------------------

    def _scrub_paths(self, event: dict) -> None:
        policy = self._cfg.paths
        if "path" not in event:
            return
        if policy is None:
            event.pop("path")
            return
        path = str(event["path"])
        for prefix in self._cfg.path_allowlist_prefixes:
            if path.startswith(prefix):
                return  # allowlisted — pass through regardless of policy
        if policy == "hash":
            event["path"] = _hash_value(path)
        elif policy == "redact":
            event["path"] = _REDACTED
        # "allow" → no change

    def _scrub_user(self, event: dict) -> None:
        policy = self._cfg.user_identity
        if "user" not in event:
            return
        if policy is None:
            event.pop("user")
            return
        if policy == "hash":
            event["user"] = _hash_value(str(event["user"]))
        elif policy == "redact":
            event["user"] = _REDACTED
        # "allow" → no change

    def _scrub_tool_args(self, event: dict) -> None:
        policy = self._cfg.tool_args
        if "tool_args" not in event:
            return
        if policy is None or policy == "structural_only":
            event.pop("tool_args")
        elif policy == "redact":
            event["tool_args"] = _REDACTED
        # "allow" → no change

    @staticmethod
    def _scrub_text_field(event: dict, key: str, policy: Optional[str]) -> None:
        if key not in event:
            return
        if policy is None:
            event.pop(key)
        elif policy == "redact":
            event[key] = _REDACTED
        # "allow" → no change
