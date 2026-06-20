# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for DirectoryAllowlist and ensure_directory_allowed."""

import json
from io import StringIO
from unittest.mock import patch

from rich.console import Console

from aia.core.directory_allowlist import DirectoryAllowlist
from aia.cli.headless import ensure_directory_allowed

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _console():
    buf = StringIO()
    return Console(file=buf, highlight=False, markup=False), buf


# ---------------------------------------------------------------------------
# DirectoryAllowlist — is_allowed
# ---------------------------------------------------------------------------


class TestDirectoryAllowlist:
    def test_new_allowlist_is_empty(self, tmp_path, monkeypatch):
        """A fresh allowlist with no persisted file allows nothing."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        al = DirectoryAllowlist()
        assert al.is_allowed(tmp_path) is False

    def test_session_allow_is_recognized(self, tmp_path, monkeypatch):
        """allow(persist=False) makes the path allowed in-memory."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        al = DirectoryAllowlist()
        al.allow(tmp_path, persist=False)
        assert al.is_allowed(tmp_path) is True

    def test_persistent_allow_is_written_and_reloaded(self, tmp_path, monkeypatch):
        """allow(persist=True) writes to disk and a new instance reads it back."""
        allowlist_file = tmp_path / "allowed.json"
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", allowlist_file)

        al = DirectoryAllowlist()
        al.allow(tmp_path, persist=True)

        # New instance should load from disk
        al2 = DirectoryAllowlist()
        assert al2.is_allowed(tmp_path) is True

    def test_persistent_allow_file_contains_correct_path(self, tmp_path, monkeypatch):
        """The persisted JSON file contains the resolved absolute path."""
        allowlist_file = tmp_path / "allowed.json"
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", allowlist_file)

        al = DirectoryAllowlist()
        al.allow(tmp_path, persist=True)

        data = json.loads(allowlist_file.read_text())
        assert str(tmp_path.resolve()) in data

    def test_session_allow_does_not_write_to_disk(self, tmp_path, monkeypatch):
        """Session-only allow must not create or modify the allowlist file."""
        allowlist_file = tmp_path / "allowed.json"
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", allowlist_file)

        al = DirectoryAllowlist()
        al.allow(tmp_path, persist=False)

        assert not allowlist_file.exists()

    def test_unallowed_path_returns_false(self, tmp_path, monkeypatch):
        """A path not in any list is rejected."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        al = DirectoryAllowlist()
        al.allow(tmp_path / "subdir", persist=False)
        assert al.is_allowed(tmp_path / "other") is False

    def test_allows_resolves_path(self, tmp_path, monkeypatch):
        """is_allowed resolves symlinks/relative refs before comparing."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        al = DirectoryAllowlist()
        al.allow(tmp_path, persist=False)
        # Pass the same path via str to exercise Path(path).resolve()
        assert al.is_allowed(str(tmp_path)) is True

    def test_corrupt_allowlist_file_is_ignored(self, tmp_path, monkeypatch):
        """A corrupt JSON file on disk should not crash construction."""
        allowlist_file = tmp_path / "bad.json"
        allowlist_file.write_text("not valid json [[[")
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", allowlist_file)
        # Should not raise
        al = DirectoryAllowlist()
        assert al.is_allowed(tmp_path) is False


# ---------------------------------------------------------------------------
# ensure_directory_allowed
# ---------------------------------------------------------------------------


class TestEnsureDirectoryAllowed:
    def test_already_allowed_returns_true_without_prompt(self, tmp_path, monkeypatch):
        """No prompt is issued when the directory is already in the allowlist."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        allowlist = DirectoryAllowlist()
        allowlist.allow(tmp_path, persist=False)

        console, _ = _console()
        with patch("aia.cli.headless.prompt_allow_directory") as mock_prompt:
            result = ensure_directory_allowed(str(tmp_path), allowlist, console)

        assert result is True
        mock_prompt.assert_not_called()

    def test_no_tty_returns_false_and_prints_message(self, tmp_path, monkeypatch):
        """When prompt_allow_directory returns None (no TTY), return False."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        allowlist = DirectoryAllowlist()

        console, buf = _console()
        with patch("aia.cli.headless.prompt_allow_directory", return_value=None):
            result = ensure_directory_allowed(str(tmp_path), allowlist, console)

        assert result is False
        assert "Directory access required" in buf.getvalue()

    def test_user_allows_session_returns_true(self, tmp_path, monkeypatch):
        """Decision "yes" grants session access and returns True."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        allowlist = DirectoryAllowlist()

        console, _ = _console()
        with patch("aia.cli.headless.prompt_allow_directory", return_value="yes"):
            result = ensure_directory_allowed(str(tmp_path), allowlist, console)

        assert result is True
        assert allowlist.is_allowed(tmp_path) is True

    def test_user_allows_persistent_returns_true(self, tmp_path, monkeypatch):
        """Decision "remember" grants persistent access and returns True."""
        allowlist_file = tmp_path / "allowed.json"
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", allowlist_file)
        allowlist = DirectoryAllowlist()

        console, _ = _console()
        with patch("aia.cli.headless.prompt_allow_directory", return_value="remember"):
            result = ensure_directory_allowed(str(tmp_path), allowlist, console)

        assert result is True
        assert allowlist_file.exists()

    def test_user_declines_returns_false(self, tmp_path, monkeypatch):
        """Any decline decision returns False."""
        monkeypatch.setattr("aia.core.directory_allowlist._ALLOWLIST_FILE", tmp_path / "none.json")
        allowlist = DirectoryAllowlist()

        console, buf = _console()
        with patch("aia.cli.headless.prompt_allow_directory", return_value="no"):
            result = ensure_directory_allowed(str(tmp_path), allowlist, console)

        assert result is False
        assert allowlist.is_allowed(tmp_path) is False
