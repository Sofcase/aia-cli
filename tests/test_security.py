# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for security.py — symlink-escape guard and path validation."""

from aia.core.security import SecurityManager, _check_no_symlink_escape
from aia.context.schema import AgentConfig


def _make_config() -> AgentConfig:
    return AgentConfig(
        allowed_tools=["read_file_tool", "write_file_tool", "list_directory_tool"],
    )


def _make_sm(scope: str) -> SecurityManager:
    return SecurityManager(_make_config(), directory_scope=scope)


# ---------------------------------------------------------------------------
# _check_no_symlink_escape — unit tests
# ---------------------------------------------------------------------------


class TestCheckNoSymlinkEscape:
    """Direct unit tests for the symlink-escape helper."""

    def test_regular_file_returns_none(self, tmp_path):
        target = tmp_path / "file.txt"
        target.write_text("hello")
        assert _check_no_symlink_escape(str(target), tmp_path.resolve()) is None

    def test_nonexistent_file_returns_none(self, tmp_path):
        """Write targets that don't exist yet should not be blocked by the symlink guard."""
        target = tmp_path / "new_file.txt"
        assert _check_no_symlink_escape(str(target), tmp_path.resolve()) is None

    def test_symlink_within_scope_returns_none(self, tmp_path):
        real_file = tmp_path / "real.txt"
        real_file.write_text("data")
        link = tmp_path / "link.txt"
        link.symlink_to(real_file)
        assert _check_no_symlink_escape(str(link), tmp_path.resolve()) is None

    def test_absolute_symlink_within_scope_returns_none(self, tmp_path):
        real_file = tmp_path / "real.txt"
        real_file.write_text("data")
        link = tmp_path / "abs_link.txt"
        link.symlink_to(real_file.resolve())  # absolute target, still inside scope
        assert _check_no_symlink_escape(str(link), tmp_path.resolve()) is None

    def test_symlink_pointing_outside_scope_returns_error(self, tmp_path):
        outside_dir = tmp_path.parent / "outside_escape"
        outside_dir.mkdir(exist_ok=True)
        outside_file = outside_dir / "secret.txt"
        outside_file.write_text("secret")

        link = tmp_path / "escape.txt"
        link.symlink_to(outside_file)

        result = _check_no_symlink_escape(str(link), tmp_path.resolve())
        assert result is not None
        assert "outside" in result.lower() or "scope" in result.lower()

    def test_dir_symlink_pointing_outside_scope_returns_error(self, tmp_path):
        outside_dir = tmp_path.parent / "outside_dir_esc"
        outside_dir.mkdir(exist_ok=True)

        link_dir = tmp_path / "escaped_dir"
        link_dir.symlink_to(outside_dir)

        # Request a file through the escaped dir
        result = _check_no_symlink_escape(
            str(tmp_path / "escaped_dir" / "config.yaml"), tmp_path.resolve()
        )
        assert result is not None

    def test_chained_symlinks_within_scope_returns_none(self, tmp_path):
        real_file = tmp_path / "real.txt"
        real_file.write_text("data")
        link1 = tmp_path / "link1.txt"
        link1.symlink_to(real_file)
        link2 = tmp_path / "link2.txt"
        link2.symlink_to(link1)

        # The chain: link2 → link1 → real.txt — all inside scope
        assert _check_no_symlink_escape(str(link2), tmp_path.resolve()) is None

    def test_symlink_chain_that_escapes_returns_error(self, tmp_path):
        outside_dir = tmp_path.parent / "outside_chain_esc"
        outside_dir.mkdir(exist_ok=True)
        (outside_dir / "file.txt").write_text("sensitive")

        # link1 inside scope pointing outside
        link1 = tmp_path / "link1"
        link1.symlink_to(outside_dir)

        result = _check_no_symlink_escape(str(tmp_path / "link1" / "file.txt"), tmp_path.resolve())
        assert result is not None

    def test_path_already_outside_scope_returns_none(self, tmp_path):
        """Path outside scope is not this guard's concern — caller handles it."""
        outside_file = tmp_path.parent / "outside.txt"
        result = _check_no_symlink_escape(str(outside_file), tmp_path.resolve())
        # Guard defers to the scope check; returns None (no symlink found under scope)
        assert result is None

    def test_dotdot_traversal_within_scope_returns_none(self, tmp_path):
        """../ traversal that stays within scope is fine for the symlink guard."""
        sub = tmp_path / "sub"
        sub.mkdir()
        (tmp_path / "file.txt").write_text("data")
        # /tmp/.../sub/../file.txt  — still inside scope
        traversal = str(sub / ".." / "file.txt")
        assert _check_no_symlink_escape(traversal, tmp_path.resolve()) is None


# ---------------------------------------------------------------------------
# SecurityManager.check_file_access — integration tests
# ---------------------------------------------------------------------------


class TestCheckFileAccessSymlinks:
    """check_file_access must block symlink-escape paths end-to-end."""

    def test_regular_file_inside_scope_allowed(self, tmp_path):
        target = tmp_path / "file.txt"
        target.write_text("hello")
        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(target))
        assert allowed is True
        assert reason is None

    def test_symlink_inside_scope_to_inside_scope_allowed(self, tmp_path):
        real_file = tmp_path / "real.txt"
        real_file.write_text("data")
        link = tmp_path / "link.txt"
        link.symlink_to(real_file)

        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(link))
        assert allowed is True

    def test_symlink_escaping_scope_blocked(self, tmp_path):
        outside_dir = tmp_path.parent / "outside_cfa"
        outside_dir.mkdir(exist_ok=True)
        (outside_dir / "secret.txt").write_text("secret")

        link = tmp_path / "escape.txt"
        link.symlink_to(outside_dir / "secret.txt")

        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(link))
        assert allowed is False
        assert reason is not None

    def test_intermediate_dir_symlink_escaping_scope_blocked(self, tmp_path):
        """The canonical attack: LLM creates dir symlink, then reads through it."""
        outside_dir = tmp_path.parent / "outside_int"
        outside_dir.mkdir(exist_ok=True)
        (outside_dir / "passwd").write_text("root:x:0")

        evil_dir = tmp_path / "assets"
        evil_dir.symlink_to(outside_dir)

        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(evil_dir / "passwd"))
        assert allowed is False
        assert reason is not None

    def test_symlink_to_always_restricted_path_blocked(self, tmp_path):
        link = tmp_path / "bin_link"
        link.symlink_to("/bin")

        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(link))
        assert allowed is False

    def test_symlink_to_user_restricted_path_blocked(self, tmp_path):
        secret_dir = tmp_path.parent / "secret_restricted"
        secret_dir.mkdir(exist_ok=True)

        link = tmp_path / "secret_link"
        link.symlink_to(secret_dir)

        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(link))
        assert allowed is False

    def test_write_through_escaping_symlink_blocked(self, tmp_path):
        """Write operation through an escaping symlink must be blocked."""
        outside_dir = tmp_path.parent / "outside_write"
        outside_dir.mkdir(exist_ok=True)

        evil_dir = tmp_path / "writable"
        evil_dir.symlink_to(outside_dir)

        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(evil_dir / "output.txt"), operation="write")
        assert allowed is False

    def test_nonexistent_write_target_no_symlinks_allowed(self, tmp_path):
        """New file write target with no symlinks in the path — allowed."""
        new_file = tmp_path / "new_output.txt"
        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(new_file), operation="write")
        assert allowed is True

    def test_dotdot_escape_blocked_by_scope_check(self, tmp_path):
        """Classic ../ traversal outside scope is caught by scope check."""
        victim_dir = tmp_path.parent / "victim_dotdot"
        victim_dir.mkdir(exist_ok=True)
        (victim_dir / "secret.txt").write_text("secret")

        traversal = str(tmp_path / ".." / "victim_dotdot" / "secret.txt")
        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(traversal)
        assert allowed is False


# ---------------------------------------------------------------------------
# Regression — pre-existing path and scope checks still pass
# ---------------------------------------------------------------------------


class TestCheckFileAccessRegression:
    def test_always_restricted_etc_blocked(self, tmp_path):
        sm = _make_sm(str(tmp_path))
        allowed, reason = sm.check_file_access("/etc/passwd")
        assert allowed is False

    def test_user_configured_restricted_path_blocked(self, tmp_path):
        restricted_dir = tmp_path.parent / "my_restricted"
        restricted_dir.mkdir(exist_ok=True)
        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        # Path is outside the directory scope — blocked by scope check
        allowed, reason = sm.check_file_access(str(restricted_dir / "data.txt"))
        assert allowed is False

    def test_path_outside_scope_blocked(self, tmp_path):
        other = tmp_path.parent / "other_scope"
        other.mkdir(exist_ok=True)
        sm = _make_sm(str(tmp_path))
        allowed, reason = sm.check_file_access(str(other / "file.txt"))
        assert allowed is False
        assert "outside" in reason.lower() or "scope" in reason.lower()

    def test_untrusted_folder_write_blocked(self, tmp_path):
        target = tmp_path / "file.txt"
        sm = _make_sm(str(tmp_path))
        # No allow_directory() call — write must be blocked
        allowed, reason = sm.check_file_access(str(target), operation="write")
        assert allowed is False
        assert "not been allowed" in reason.lower()

    def test_trusted_folder_write_allowed(self, tmp_path):
        target = tmp_path / "file.txt"
        target.write_text("x")
        sm = _make_sm(str(tmp_path))
        sm.allow_directory(str(tmp_path))
        allowed, reason = sm.check_file_access(str(target), operation="write")
        assert allowed is True
