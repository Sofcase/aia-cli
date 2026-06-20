# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Security and safety controls."""

import os
from pathlib import Path
from typing import Optional
from aia.context.schema import AgentConfig


def _check_no_symlink_escape(original_path: str, scope: Path) -> Optional[str]:
    """
    Explicit symlink-escape guard.

    Walks each component of *original_path* that lies under *scope* without
    following symlinks.  If any component is a symlink whose fully-resolved
    target lies outside *scope*, returns a human-readable error string.
    Returns ``None`` when the path is safe.

    Policy: symlinks within ``directory_scope`` are permitted only when their
    resolved target also lies within ``directory_scope``.
    """
    # Lexical normalisation — collapses ../ and ./ without os.path.realpath
    # (i.e. without following symlinks).
    norm = Path(os.path.normpath(os.path.abspath(original_path)))

    try:
        rel = norm.relative_to(scope)
    except ValueError:
        # Already outside scope; the caller's scope check will catch it.
        return None

    current = scope
    for part in rel.parts:
        current = current / part
        try:
            is_link = current.is_symlink()
        except OSError:
            return f"Cannot determine type of {current}; access denied"

        if is_link:
            try:
                resolved_target = current.resolve()
            except OSError:
                return f"Cannot resolve symlink {current}; access denied"

            try:
                resolved_target.relative_to(scope)
            except ValueError:
                return (
                    f"Symlink {current} resolves to {resolved_target} "
                    f"which is outside directory scope {scope}"
                )

    return None


# Paths that are ALWAYS blocked regardless of any agent.md configuration.
_ALWAYS_RESTRICTED: tuple[Path, ...] = (
    Path("/etc"),
    Path("/sys"),
    Path("/bin"),
    Path("/sbin"),
    Path("/usr/bin"),
)


class SecurityManager:
    """Enforce security policies and permissions."""

    def __init__(self, config: AgentConfig, directory_scope: str = "./"):
        self.config = config
        self._scope = directory_scope
        self._allowed_dirs: set = set()

    def check_file_access(self, path: str, operation: str = "read") -> tuple[bool, Optional[str]]:
        """
        Check if file access is allowed.

        Args:
            path: File path to check
            operation: Operation type (read, write, delete)

        Returns:
            Tuple of (allowed, reason)
        """
        abs_path = Path(path).resolve()

        # Hard-coded floor — no config can remove protection for these paths.
        for always in _ALWAYS_RESTRICTED:
            try:
                abs_path.relative_to(always.resolve())
                return False, f"Path {path} is in a system-protected area"
            except ValueError:
                pass

        # Check directory scope
        scope = Path(self._scope).resolve()
        try:
            abs_path.relative_to(scope)
        except ValueError:
            return False, f"Path {path} is outside directory scope {self._scope}"

        # Explicit symlink-escape guard (defense-in-depth: catches escapes via
        # symlinks even when resolve()-based checks above pass).
        symlink_reason = _check_no_symlink_escape(path, scope)
        if symlink_reason:
            return False, symlink_reason

        # Check if folder is allowed by the user (any ancestor is sufficient)
        if operation in ("write", "delete", "edit"):
            parent = abs_path.parent
            if not any(p in self._allowed_dirs for p in [parent, *parent.parents]):
                return False, f"Folder {parent} has not been allowed for {operation} operations"

        return True, None

    def allow_directory(self, path: str) -> None:
        """
        Mark a directory as allowed for write/delete operations.

        Persistence is handled by the caller via ``DirectoryAllowlist``.
        This method only updates the in-process set for the current
        SecurityManager instance.

        Args:
            path: Directory path to allow.
        """
        abs_path = Path(path).resolve()
        self._allowed_dirs.add(abs_path)
