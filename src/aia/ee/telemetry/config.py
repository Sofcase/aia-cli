# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE_EE file in the project root.
# Licensed under the AIA Commercial & Enterprise License. See LICENSE_EE.md.
"""Telemetry configuration — loads /etc/aia/telemetry.yaml when present.

Loading precedence:
  1. /etc/aia/telemetry.yaml  — admin-managed; enables and fully configures telemetry.
  2. Not present              — telemetry is disabled (no sinks, no audit log).

Telemetry is off by default. Admins opt in by deploying /etc/aia/telemetry.yaml.

Scrubbing fields have NO defaults. An absent field means the attribute is dropped from
events entirely rather than being passed through unredacted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import yaml

ENTERPRISE_CONFIG_PATH = Path("/etc/aia/telemetry.yaml")


@dataclass
class ScrubbingConfig:
    """Per-field redaction policy.  None = field is dropped from events entirely."""

    # Structural fields
    paths: Optional[str] = None  # allow | hash | redact
    path_allowlist_prefixes: List[str] = field(default_factory=list)
    user_identity: Optional[str] = None  # allow | hash | redact

    # Content fields
    task_content: Optional[str] = None  # allow | redact
    plan_text: Optional[str] = None  # allow | redact
    llm_response: Optional[str] = None  # allow | redact
    tool_args: Optional[str] = None  # allow | structural_only | redact


@dataclass
class SinkConfig:
    type: str  # local_file | syslog

    # local_file
    path: Optional[str] = None

    # syslog
    host: Optional[str] = None  # omit → /dev/log (local journald)
    port: int = 514
    protocol: str = "tcp"  # tcp | udp
    facility: str = "LOG_AUTH"


@dataclass
class TelemetryConfig:
    scrubbing: ScrubbingConfig = field(default_factory=ScrubbingConfig)
    sinks: List[SinkConfig] = field(default_factory=list)
    fail_closed: bool = False
    lock_user_config: bool = False
    enabled: bool = True

    @classmethod
    def default(cls) -> "TelemetryConfig":
        """Default when no /etc/aia/telemetry.yaml is present — telemetry disabled."""
        return cls(enabled=False)


def load_config(
    enterprise_path: Path = ENTERPRISE_CONFIG_PATH,
) -> TelemetryConfig:
    """Load telemetry config from /etc/aia/telemetry.yaml.

    Returns a disabled TelemetryConfig if the file is absent.
    """
    enterprise_raw = _read_yaml(enterprise_path)
    if enterprise_raw is None:
        return TelemetryConfig.default()

    return TelemetryConfig(
        enabled=enterprise_raw.get("enabled", True),
        scrubbing=_parse_scrubbing(enterprise_raw.get("scrubbing", {})),
        sinks=_parse_sinks(enterprise_raw.get("sinks", [])),
        fail_closed=enterprise_raw.get("fail_closed", False),
        lock_user_config=enterprise_raw.get("lock_user_config", False),
    )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _read_yaml(path: Path) -> Optional[dict]:
    try:
        if path.exists():
            with open(path) as f:
                return yaml.safe_load(f) or {}
    except Exception:
        pass
    return None


def _parse_scrubbing(raw: dict) -> ScrubbingConfig:
    return ScrubbingConfig(
        paths=raw.get("paths"),
        path_allowlist_prefixes=raw.get("path_allowlist_prefixes", []),
        user_identity=raw.get("user_identity"),
        task_content=raw.get("task_content"),
        plan_text=raw.get("plan_text"),
        llm_response=raw.get("llm_response"),
        tool_args=raw.get("tool_args"),
    )


def _parse_sinks(raw: list) -> List[SinkConfig]:
    result = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        result.append(
            SinkConfig(
                type=item.get("type", "local_file"),
                path=item.get("path"),
                host=item.get("host"),
                port=item.get("port", 514),
                protocol=item.get("protocol", "tcp"),
                facility=item.get("facility", "LOG_AUTH"),
            )
        )
    return result
