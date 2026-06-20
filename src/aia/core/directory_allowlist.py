# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Persistent allowlist of directories the user has opted in to allow AIA to operate in."""

import json
from pathlib import Path

from aia.config.defaults import AIA_HOME
from aia.log import get_logger

_log = get_logger("core.directory_allowlist")

_ALLOWLIST_FILE = AIA_HOME / "allowed_directories.json"


class DirectoryAllowlist:
    """
    Tracks which directories the user has explicitly allowed AIA to operate in.

    Two tiers of allowance:
    - Session: in-memory only, lost when the process exits.
    - Persistent: written to ``~/.aia/allowed_directories.json`` and reloaded
      on every subsequent invocation.
    """

    def __init__(self) -> None:
        self._session: set[Path] = set()
        self._persistent: set[Path] = self._load()

    def is_allowed(self, path: str | Path) -> bool:
        """Return True if *path* (or any of its parents) has been allowed."""
        abs_path = Path(path).resolve()
        return any(
            p in self._session or p in self._persistent for p in [abs_path, *abs_path.parents]
        )

    def allow(self, path: str | Path, persist: bool = False) -> None:
        """
        Mark *path* as allowed.

        Args:
            path: Directory to allow.
            persist: When True, write the decision to disk so it survives
                     future sessions.
        """
        abs_path = Path(path).resolve()
        self._session.add(abs_path)
        if persist:
            self._persistent.add(abs_path)
            self._save()
            _log.debug("Persisted allowed directory: %s", abs_path)
        else:
            _log.debug("Session-allowed directory: %s", abs_path)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load(self) -> set[Path]:
        try:
            if _ALLOWLIST_FILE.exists():
                data = json.loads(_ALLOWLIST_FILE.read_text())
                return {Path(p) for p in data if isinstance(p, str)}
        except Exception:
            _log.debug("Could not load %s", _ALLOWLIST_FILE, exc_info=True)
        return set()

    def _save(self) -> None:
        try:
            _ALLOWLIST_FILE.parent.mkdir(parents=True, exist_ok=True)
            _ALLOWLIST_FILE.write_text(
                json.dumps(sorted(str(p) for p in self._persistent), indent=2)
            )
        except Exception:
            _log.debug("Could not save %s", _ALLOWLIST_FILE, exc_info=True)
