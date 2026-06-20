# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE_EE file in the project root.
# Licensed under the AIA Commercial & Enterprise License. See LICENSE_EE.md.
"""Telemetry sink implementations.

Sinks receive already-scrubbed event dicts from TelemetryEmitter.
They are responsible only for serialisation and transport.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import socket
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

from aia.ee.telemetry.config import SinkConfig
from aia.log import get_logger

_log = get_logger("telemetry.sinks")

_SYSLOG_FACILITIES: dict[str, int] = {
    "LOG_AUTH": logging.handlers.SysLogHandler.LOG_AUTH,
    "LOG_DAEMON": logging.handlers.SysLogHandler.LOG_DAEMON,
    "LOG_USER": logging.handlers.SysLogHandler.LOG_USER,
    "LOG_SYSLOG": logging.handlers.SysLogHandler.LOG_SYSLOG,
    "LOG_LOCAL0": logging.handlers.SysLogHandler.LOG_LOCAL0,
    "LOG_LOCAL1": logging.handlers.SysLogHandler.LOG_LOCAL1,
    "LOG_LOCAL2": logging.handlers.SysLogHandler.LOG_LOCAL2,
    "LOG_LOCAL3": logging.handlers.SysLogHandler.LOG_LOCAL3,
    "LOG_LOCAL4": logging.handlers.SysLogHandler.LOG_LOCAL4,
    "LOG_LOCAL5": logging.handlers.SysLogHandler.LOG_LOCAL5,
    "LOG_LOCAL6": logging.handlers.SysLogHandler.LOG_LOCAL6,
    "LOG_LOCAL7": logging.handlers.SysLogHandler.LOG_LOCAL7,
}


class Sink(ABC):
    @abstractmethod
    def emit(self, event: dict) -> None: ...

    @classmethod
    def from_config(cls, cfg: SinkConfig) -> "Sink":
        if cfg.type == "local_file":
            return LocalFileSink(Path(cfg.path) if cfg.path else None)
        if cfg.type == "syslog":
            return SyslogSink(
                host=cfg.host,
                port=cfg.port,
                protocol=cfg.protocol,
                facility=cfg.facility,
            )
        raise ValueError(f"Unknown sink type: {cfg.type!r}")


class LocalFileSink(Sink):
    """Appends one JSON line per event to a local file."""

    def __init__(self, path: Optional[Path] = None):
        if path is None:
            from aia.config.defaults import AUDIT_LOG_PATH

            path = AUDIT_LOG_PATH
        self._path = path

    def emit(self, event: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(event, default=str) + "\n"
        with open(self._path, "a") as fh:
            fh.write(line)


class SyslogSink(Sink):
    """Emits JSON-serialised events to syslog via stdlib SysLogHandler.

    host=None  →  /dev/log  (local journald on any systemd Linux host).
    host=str   →  TCP or UDP to host:port.

    If the remote host is unreachable at construction time the sink degrades
    gracefully: ``_init_error`` is populated, ``emit()`` becomes a no-op, and
    the caller can surface ``_init_error`` as a user-visible warning.
    """

    def __init__(
        self,
        host: Optional[str] = None,
        port: int = 514,
        protocol: str = "tcp",
        facility: str = "LOG_AUTH",
    ):
        self._logger: Optional[logging.Logger] = None
        self._init_error: Optional[str] = None

        facility_code = _SYSLOG_FACILITIES.get(facility, logging.handlers.SysLogHandler.LOG_AUTH)

        if host:
            socktype = socket.SOCK_STREAM if protocol == "tcp" else socket.SOCK_DGRAM
            _orig_timeout = socket.getdefaulttimeout()
            socket.setdefaulttimeout(2)
            try:
                handler = logging.handlers.SysLogHandler(
                    address=(host, port),
                    facility=facility_code,
                    socktype=socktype,
                )
            except (OSError, TimeoutError) as exc:
                _log.warning(
                    "syslog sink unavailable — could not connect to %s:%s: %s",
                    host,
                    port,
                    exc,
                )
                self._init_error = (
                    f"A telemetry location is configured but the host {host}:{port} could not "
                    "be reached. Audit events will not be forwarded to location until the "
                    "connection is restored. Check your telemetry configuration."
                )
                return
            finally:
                socket.setdefaulttimeout(_orig_timeout)
        else:
            # Local socket — falls back gracefully if /dev/log absent
            try:
                handler = logging.handlers.SysLogHandler(
                    address="/dev/log",
                    facility=facility_code,
                )
            except (OSError, ConnectionRefusedError):
                handler = logging.handlers.SysLogHandler(
                    address=("localhost", 514),
                    facility=facility_code,
                    socktype=socket.SOCK_DGRAM,
                )

        logger = logging.getLogger(f"aia.telemetry.syslog.{id(self)}")
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        self._logger = logger

    def emit(self, event: dict) -> None:
        if self._logger is None:
            return
        self._logger.info(json.dumps(event, default=str))
