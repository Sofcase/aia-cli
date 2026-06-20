# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for the telemetry subsystem: config, scrubber, sinks, emitter."""

import json
import pytest
from pathlib import Path

from aia.ee.telemetry.config import (
    TelemetryConfig,
    ScrubbingConfig,
    SinkConfig,
    load_config,
)
from aia.ee.telemetry.scrubber import EventScrubber, _REDACTED, _HASH_PREFIX
from aia.ee.telemetry.sinks import LocalFileSink, SyslogSink
from aia.ee.telemetry.emitter import TelemetryEmitter

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def local_emitter(tmp_path):
    """Emitter with a local_file sink and all fields allowed."""
    cfg = TelemetryConfig(
        scrubbing=ScrubbingConfig(
            paths="allow",
            user_identity="allow",
            task_content="allow",
            plan_text="allow",
            llm_response="allow",
            tool_args="allow",
        ),
        sinks=[SinkConfig(type="local_file", path=str(tmp_path / "events.log"))],
    )
    return TelemetryEmitter(config=cfg, user="alice@corp.com")


def _read_events(log_path: Path) -> list[dict]:
    return [json.loads(line) for line in log_path.read_text().splitlines()]


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------


class TestLoadConfig:
    def test_default_when_no_enterprise_file(self, tmp_path):
        cfg = load_config(enterprise_path=tmp_path / "missing.yaml")
        assert cfg.enabled is False
        assert cfg.sinks == []

    def test_enterprise_enables_and_configures(self, tmp_path):
        ent = tmp_path / "enterprise.yaml"
        ent.write_text(
            "scrubbing:\n  paths: hash\n  user_identity: redact\n"
            "sinks:\n  - type: local_file\n    path: /var/log/aia/audit.log\n"
        )
        cfg = load_config(enterprise_path=ent)
        assert cfg.enabled is True
        assert cfg.scrubbing.paths == "hash"
        assert cfg.scrubbing.user_identity == "redact"
        assert cfg.sinks[0].path == "/var/log/aia/audit.log"

    def test_enterprise_explicit_enabled_false(self, tmp_path):
        ent = tmp_path / "enterprise.yaml"
        ent.write_text(
            "enabled: false\nsinks:\n  - type: local_file\n    path: /var/log/aia/audit.log\n"
        )
        cfg = load_config(enterprise_path=ent)
        assert cfg.enabled is False

    def test_enterprise_lock_user_config(self, tmp_path):
        ent = tmp_path / "ent.yaml"
        ent.write_text(
            "lock_user_config: true\n"
            "sinks:\n  - type: local_file\n    path: /var/log/aia/audit.log\n"
        )
        cfg = load_config(enterprise_path=ent)
        assert cfg.lock_user_config is True
        assert len(cfg.sinks) == 1


# ---------------------------------------------------------------------------
# Scrubber
# ---------------------------------------------------------------------------


class TestEventScrubber:
    def _scrubber(self, **kwargs) -> EventScrubber:
        return EventScrubber(ScrubbingConfig(**kwargs))

    def test_path_allow(self):
        s = self._scrubber(paths="allow")
        ev = s.scrub({"event": "tool.executed", "path": "/home/user/file.txt"})
        assert ev["path"] == "/home/user/file.txt"

    def test_path_hash(self):
        s = self._scrubber(paths="hash")
        ev = s.scrub({"event": "tool.executed", "path": "/home/user/file.txt"})
        assert ev["path"].startswith(_HASH_PREFIX)

    def test_path_redact(self):
        s = self._scrubber(paths="redact")
        ev = s.scrub({"event": "tool.executed", "path": "/home/user/file.txt"})
        assert ev["path"] == _REDACTED

    def test_path_absent_policy_drops_field(self):
        s = self._scrubber()  # paths=None
        ev = s.scrub({"event": "tool.executed", "path": "/home/user/file.txt"})
        assert "path" not in ev

    def test_path_allowlist_bypasses_hash_policy(self):
        s = self._scrubber(paths="hash", path_allowlist_prefixes=["/var/app/"])
        ev = s.scrub({"event": "tool.executed", "path": "/var/app/config.yaml"})
        assert ev["path"] == "/var/app/config.yaml"  # allowlisted → pass through

    def test_user_hash(self):
        s = self._scrubber(user_identity="hash")
        ev = s.scrub({"event": "session.start", "user": "alice@corp.com"})
        assert ev["user"].startswith(_HASH_PREFIX)

    def test_user_allow(self):
        s = self._scrubber(user_identity="allow")
        ev = s.scrub({"event": "session.start", "user": "alice@corp.com"})
        assert ev["user"] == "alice@corp.com"

    def test_user_absent_policy_drops_field(self):
        s = self._scrubber()
        ev = s.scrub({"event": "session.start", "user": "alice@corp.com"})
        assert "user" not in ev

    def test_task_content_redact(self):
        s = self._scrubber(task_content="redact")
        ev = s.scrub({"event": "turn.submitted", "task": "list .env files"})
        assert ev["task"] == _REDACTED

    def test_task_content_absent_drops_field(self):
        s = self._scrubber()
        ev = s.scrub({"event": "turn.submitted", "task": "list .env files"})
        assert "task" not in ev

    def test_tool_args_structural_only_drops_dict(self):
        s = self._scrubber(tool_args="structural_only")
        ev = s.scrub({"event": "tool.executed", "tool_args": {"path": "/tmp/x"}})
        assert "tool_args" not in ev

    def test_tool_args_allow(self):
        s = self._scrubber(tool_args="allow")
        ev = s.scrub({"event": "tool.executed", "tool_args": {"path": "/tmp/x"}})
        assert ev["tool_args"] == {"path": "/tmp/x"}

    def test_scrub_does_not_mutate_original(self):
        s = self._scrubber(paths="redact", task_content="redact")
        original = {"event": "turn.submitted", "path": "/secret", "task": "do it"}
        s.scrub(original)
        assert original["path"] == "/secret"
        assert original["task"] == "do it"

    def test_non_sensitive_fields_always_pass_through(self):
        s = self._scrubber()
        ev = s.scrub({"event": "session.start", "session_id": "abc", "model": "gemini"})
        assert ev["session_id"] == "abc"
        assert ev["model"] == "gemini"


# ---------------------------------------------------------------------------
# LocalFileSink
# ---------------------------------------------------------------------------


class TestLocalFileSink:
    def test_writes_json_line(self, tmp_path):
        log = tmp_path / "audit.log"
        sink = LocalFileSink(log)
        sink.emit({"event": "session.start", "session_id": "x"})
        events = _read_events(log)
        assert len(events) == 1
        assert events[0]["event"] == "session.start"

    def test_appends_multiple_events(self, tmp_path):
        log = tmp_path / "audit.log"
        sink = LocalFileSink(log)
        sink.emit({"event": "a"})
        sink.emit({"event": "b"})
        events = _read_events(log)
        assert [e["event"] for e in events] == ["a", "b"]

    def test_creates_parent_dirs(self, tmp_path):
        log = tmp_path / "deep" / "nested" / "audit.log"
        sink = LocalFileSink(log)
        sink.emit({"event": "test"})
        assert log.exists()


# ---------------------------------------------------------------------------
# SyslogSink
# ---------------------------------------------------------------------------


class TestSyslogSink:
    def test_unreachable_host_does_not_raise(self):
        """SyslogSink must not raise when the remote host is unreachable."""
        from unittest.mock import patch

        with patch(
            "logging.handlers.SysLogHandler.__init__",
            side_effect=OSError("[Errno 110] Connection timed out"),
        ):
            sink = SyslogSink(host="192.168.1.10", port=514, protocol="tcp")

        assert sink._logger is None
        assert sink._init_error is not None
        assert "192.168.1.10" in sink._init_error

    def test_timeout_error_handled_as_unreachable(self):
        """TimeoutError during SysLogHandler init is treated the same as OSError."""
        from unittest.mock import patch

        with patch(
            "logging.handlers.SysLogHandler.__init__",
            side_effect=TimeoutError("[Errno 110] Connection timed out"),
        ):
            sink = SyslogSink(host="192.168.1.10", port=514, protocol="tcp")

        assert sink._logger is None
        assert sink._init_error is not None

    def test_socket_timeout_applied_and_restored(self):
        """A 2-second socket timeout is set during connection and restored after."""
        import socket as _socket
        from unittest.mock import patch

        observed = []

        original_settimeout = _socket.setdefaulttimeout

        def tracking_settimeout(val):
            observed.append(val)
            original_settimeout(val)

        with patch(
            "aia.ee.telemetry.sinks.socket.setdefaulttimeout", side_effect=tracking_settimeout
        ):
            with patch(
                "logging.handlers.SysLogHandler.__init__",
                side_effect=OSError("refused"),
            ):
                SyslogSink(host="192.168.1.10", port=514, protocol="tcp")

        assert observed[0] == 2, "timeout must be set to 2 seconds"
        assert observed[1] is None or isinstance(
            observed[1], (int, float)
        ), "original timeout must be restored"

    def test_unreachable_host_emit_is_noop(self):
        """emit() on a degraded sink must not raise."""
        from unittest.mock import patch

        with patch(
            "logging.handlers.SysLogHandler.__init__",
            side_effect=OSError("[Errno 110] Connection timed out"),
        ):
            sink = SyslogSink(host="192.168.1.10", port=514, protocol="tcp")

        sink.emit({"event": "session.start"})  # must not raise

    def test_init_error_surfaced_as_startup_warning(self):
        """TelemetryEmitter.startup_warnings collects _init_error from failed sinks."""
        from unittest.mock import patch

        cfg = TelemetryConfig(
            sinks=[SinkConfig(type="syslog", host="192.168.1.10", port=514, protocol="tcp")],
        )
        with patch(
            "logging.handlers.SysLogHandler.__init__",
            side_effect=OSError("[Errno 110] Connection timed out"),
        ):
            emitter = TelemetryEmitter(config=cfg)

        assert len(emitter.startup_warnings) == 1
        assert "192.168.1.10" in emitter.startup_warnings[0]

    def test_no_warnings_when_all_sinks_healthy(self, tmp_path):
        """startup_warnings is empty when all sinks initialise without error."""
        cfg = TelemetryConfig(
            sinks=[SinkConfig(type="local_file", path=str(tmp_path / "audit.log"))],
        )
        emitter = TelemetryEmitter(config=cfg)
        assert emitter.startup_warnings == []


# ---------------------------------------------------------------------------
# TelemetryEmitter
# ---------------------------------------------------------------------------


class TestTelemetryEmitter:
    def test_session_id_is_unique(self, tmp_path):
        cfg = TelemetryConfig(sinks=[SinkConfig(type="local_file", path=str(tmp_path / "a.log"))])
        e1 = TelemetryEmitter(config=cfg)
        e2 = TelemetryEmitter(config=cfg)
        assert e1.session_id != e2.session_id

    def test_emit_writes_to_sink(self, tmp_path, local_emitter):
        log = tmp_path / "events.log"
        local_emitter._sinks = [LocalFileSink(log)]
        local_emitter.emit("session.start", mode="run", model="gemini")
        events = _read_events(log)
        assert events[0]["event"] == "session.start"
        assert events[0]["session_id"] == local_emitter.session_id
        assert "timestamp" in events[0]

    def test_turn_number_increments(self, tmp_path, local_emitter):
        assert local_emitter.turn_number == 0
        local_emitter.next_turn()
        assert local_emitter.turn_number == 1
        local_emitter.next_turn()
        assert local_emitter.turn_number == 2

    def test_turn_submitted_includes_turn_number(self, tmp_path, local_emitter):
        log = tmp_path / "events.log"
        local_emitter._sinks = [LocalFileSink(log)]
        local_emitter.next_turn()
        local_emitter.turn_submitted("summarise all CSV files")
        events = _read_events(log)
        assert events[0]["turn"] == 1
        assert events[0]["task"] == "summarise all CSV files"

    def test_scrubbing_applied_before_sink(self, tmp_path):
        log = tmp_path / "events.log"
        cfg = TelemetryConfig(
            scrubbing=ScrubbingConfig(task_content="redact"),
            sinks=[SinkConfig(type="local_file", path=str(log))],
        )
        emitter = TelemetryEmitter(config=cfg)
        emitter.next_turn()
        emitter.turn_submitted("sensitive task text")
        events = _read_events(log)
        assert events[0]["task"] == _REDACTED

    def test_user_added_to_every_event(self, tmp_path):
        log = tmp_path / "events.log"
        cfg = TelemetryConfig(
            scrubbing=ScrubbingConfig(user_identity="allow"),
            sinks=[SinkConfig(type="local_file", path=str(log))],
        )
        emitter = TelemetryEmitter(config=cfg, user="alice@corp.com")
        emitter.emit("session.start")
        events = _read_events(log)
        assert events[0]["user"] == "alice@corp.com"

    def test_fail_closed_raises_on_sink_error(self, tmp_path):
        cfg = TelemetryConfig(
            sinks=[SinkConfig(type="local_file", path="/dev/null/impossible/path")],
            fail_closed=True,
        )
        emitter = TelemetryEmitter(config=cfg)
        with pytest.raises(RuntimeError, match="fail_closed"):
            emitter.emit("session.start")

    def test_fail_open_swallows_sink_error(self, tmp_path):
        cfg = TelemetryConfig(
            sinks=[SinkConfig(type="local_file", path="/dev/null/impossible/path")],
            fail_closed=False,
        )
        emitter = TelemetryEmitter(config=cfg)
        emitter.emit("session.start")  # must not raise

    def test_tool_event_includes_path_and_outcome(self, tmp_path):
        log = tmp_path / "events.log"
        cfg = TelemetryConfig(
            scrubbing=ScrubbingConfig(paths="allow"),
            sinks=[SinkConfig(type="local_file", path=str(log))],
        )
        emitter = TelemetryEmitter(config=cfg)
        emitter.next_turn()
        emitter.tool_event("blocked", "read", "read", path="/etc/passwd", reason="restricted_path")
        events = _read_events(log)
        assert events[0]["event"] == "tool.blocked"
        assert events[0]["path"] == "/etc/passwd"
        assert events[0]["reason"] == "restricted_path"
        assert events[0]["outcome"] == "blocked"

    def test_plan_created_logs_steps_structurally(self, tmp_path):
        log = tmp_path / "events.log"
        cfg = TelemetryConfig(
            scrubbing=ScrubbingConfig(plan_text="allow"),
            sinks=[SinkConfig(type="local_file", path=str(log))],
        )
        emitter = TelemetryEmitter(config=cfg)
        emitter.next_turn()
        steps = [{"tool": "read", "step": 1}]
        emitter.plan_created("I will read the file", steps=steps, step_count=1)
        events = _read_events(log)
        assert events[0]["event"] == "plan.created"
        assert events[0]["steps"] == steps
        assert events[0]["plan_text"] == "I will read the file"

    def test_llm_call_never_scrubbed(self, tmp_path):
        log = tmp_path / "events.log"
        cfg = TelemetryConfig(
            scrubbing=ScrubbingConfig(),  # no policies
            sinks=[SinkConfig(type="local_file", path=str(log))],
        )
        emitter = TelemetryEmitter(config=cfg)
        emitter.next_turn()
        emitter.llm_call("plan", "gemini-2.0-flash", 1200, 180, 843)
        events = _read_events(log)
        e = events[0]
        assert e["event"] == "llm.call"
        assert e["prompt_tokens"] == 1200
        assert e["latency_ms"] == 843
