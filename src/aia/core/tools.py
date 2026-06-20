# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import concurrent.futures
import datetime
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, List, Literal, Optional
import shutil
from langchain_core.tools import tool
from send2trash import send2trash
from aia.log import get_logger

_log = get_logger("core.tools")


class ToolCategory(str, Enum):
    """Internal grouping for tools — not exposed in agent frontmatter."""

    FILESYSTEM = "filesystem"
    SKILL = "skill"
    AGENT = "agent"


@dataclass
class ToolDef:
    """
    Metadata + implementation for a single agent tool.

    Attributes:
        name:       Matches the @tool function name (used as registry key).
        fn:         The callable LangChain tool.
        label:      Human-readable label template. Supports {name} (filename),
                    {path} (full path), and {pattern} (glob pattern).
        category:   ToolCategory used by the executor for domain-level gating.
        operation:  Telemetry label (e.g. "read", "write", "edit", "trash").
        destructive: When True, the executor always prompts for confirmation (bypassed by --yolo).
        path_param: Which key in input_params holds the file/dir path.
        confirm:    When True, the executor emits ToolCallRequested and waits
                    for a ToolCallDecision before running the tool. Can be
                    bypassed with --yolo.
        default_path: Fallback path used for scope validation when the tool's
                    path argument is omitted from the call. Set this for any
                    tool whose parameter default would bypass the scope check
                    (e.g. glob defaults to "/").
    """

    name: str
    fn: Any
    label: str
    category: ToolCategory = ToolCategory.FILESYSTEM
    operation: str = "read"
    destructive: bool = False
    path_param: str = "path"
    confirm: bool = False
    default_path: Optional[str] = None

    def describe(self, params: dict) -> str:
        """Return a human-friendly description using the label template."""
        raw_path = params.get(self.path_param, "")
        name = Path(raw_path).name if raw_path else ""
        pattern = params.get("pattern", "")
        try:
            return self.label.format(name=name, path=raw_path or ".", pattern=pattern)
        except KeyError:
            return self.label


@tool("list_directory")
def list_directory_tool(path: str = ".") -> str:
    """List the contents of a directory. Returns file and folder names.

    Args:
        path: Directory to list (defaults to current directory).
    """
    try:
        items = []
        for item in Path(path).iterdir():
            if item.is_dir():
                items.append(f"\U0001f4c1 {item.name}/")
            else:
                items.append(f"\U0001f4c4 {item.name}")
        return "\n".join(sorted(items))
    except Exception as e:
        return f"Error listing directory: {str(e)}"


@tool("file_tree")
def file_tree_tool(path: str = ".", max_depth: int = 2) -> str:
    """Show a recursive directory tree up to max_depth levels deep.

    Args:
        path: Root directory to start from (defaults to current directory).
        max_depth: Maximum depth to recurse (defaults to 2).
    """
    try:

        def _build(dir_path: Path, depth: int, prefix: str) -> list[str]:
            if depth > max_depth:
                return []
            lines = []
            entries = sorted(dir_path.iterdir(), key=lambda p: (p.is_file(), p.name))
            for i, entry in enumerate(entries):
                connector = (
                    "\u2514\u2500\u2500 " if i == len(entries) - 1 else "\u251c\u2500\u2500 "
                )
                lines.append(f"{prefix}{connector}{entry.name}{'/' if entry.is_dir() else ''}")
                if entry.is_dir():
                    extension = "    " if i == len(entries) - 1 else "\u2502   "
                    lines.extend(_build(entry, depth + 1, prefix + extension))
            return lines

        root = Path(path).resolve()
        return "\n".join([str(root)] + _build(root, 1, ""))
    except Exception as e:
        return f"Error building file tree: {str(e)}"


@tool("write")
def write_file_tool(path: str, content: str) -> str:
    """Write text content to a file, creating parent directories as needed.

    Args:
        path: Destination file path.
        content: Text content to write.
    """
    try:
        file_path = Path(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content)
        return f"Successfully wrote to {path}"
    except Exception as e:
        return f"Error writing file: {str(e)}"


@tool("append")
def append_file_tool(path: str, content: str) -> str:
    """Append text content to the end of an existing file, or create it if it does not exist.

    Args:
        path: Destination file path.
        content: Text content to append.
    """
    try:
        file_path = Path(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with file_path.open("a", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully appended to {path}"
    except Exception as e:
        return f"Error appending to file: {str(e)}"


@tool("make_directory")
def make_directory_tool(path: str) -> str:
    """Create a directory, including missing parent directories.

    Args:
        path: Directory path to create.
    """
    try:
        dir_path = Path(path)
        if dir_path.exists() and not dir_path.is_dir():
            return f"Error: path exists and is not a directory: {path}"
        dir_path.mkdir(parents=True, exist_ok=True)
        return f"Successfully created directory {path}"
    except Exception as e:
        return f"Error creating directory: {str(e)}"


@tool("read")
def read_file_tool(path: str) -> str:
    """Read and return the full text content of a file.

    Args:
        path: Path to the file to read.
    """
    try:
        return Path(path).read_text()
    except Exception as e:
        return f"Error reading file: {str(e)}"


@tool("glob")
def glob_tool(pattern: str, path: str = "/") -> str:
    """Recursively find files matching a glob pattern under a directory.

    Directories are excluded from results. Returns sorted file paths with
    size and last-modified metadata. Enforces a 20-second timeout to guard
    against expensive patterns.

    Args:
        pattern: Glob pattern (e.g. "**/*.py", "*.txt").
        path: Root directory to search under (defaults to filesystem root).
    """

    def _run() -> str:
        root = Path(path).resolve()
        if not root.exists():
            return f"Error: path does not exist: {root}"
        if not root.is_dir():
            return f"Error: path is not a directory: {root}"
        matches = sorted(
            (p for p in root.glob(pattern) if p.is_file()),
            key=lambda p: str(p),
        )
        if not matches:
            return "No files found matching pattern"
        lines = []
        for p in matches:
            stat = p.stat()
            size_bytes = stat.st_size
            if size_bytes >= 1_048_576:
                size_str = f"{size_bytes / 1_048_576:.1f} MB"
            elif size_bytes >= 1_024:
                size_str = f"{size_bytes / 1_024:.1f} KB"
            else:
                size_str = f"{size_bytes} B"
            modified = datetime.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
            lines.append(f"{p}  ({size_str}, modified {modified})")
        return "\n".join(lines)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_run)
        try:
            return future.result(timeout=20)
        except concurrent.futures.TimeoutError:
            return "Error: glob timed out after 20 seconds — try a more specific pattern or path"
        except Exception as e:
            return f"Error running glob: {str(e)}"


@tool("edit")
def edit_file_tool(
    file_path: str,
    old_string: str,
    new_string: str,
    replace_all: bool = False,
) -> str:
    """Perform exact string replacement in an existing file.

    By default requires old_string to appear exactly once — errors if 0 or 2+
    matches. With replace_all=True, replaces every occurrence (still errors if
    old_string is not found at all).

    Args:
        file_path: Path to the file to edit.
        old_string: Exact text to search for.
        new_string: Replacement text.
        replace_all: When True, replace all occurrences instead of exactly one.
    """
    try:
        path = Path(file_path)
        if not path.exists():
            return f"Error: file not found: {file_path}"
        content = path.read_text()
        count = content.count(old_string)
        if count == 0:
            return f"Error: old_string not found in {file_path}"
        if not replace_all and count > 1:
            return (
                f"Error: old_string matches {count} locations in {file_path}. "
                "Use replace_all=True to replace all occurrences, or make "
                "old_string more specific."
            )
        updated = (
            content.replace(old_string, new_string)
            if replace_all
            else content.replace(old_string, new_string, 1)
        )
        path.write_text(updated)
        replaced = count if replace_all else 1
        return f"Successfully replaced {replaced} occurrence(s) in {file_path}"
    except Exception as e:
        return f"Error editing file: {str(e)}"


@tool("move_to_trash")
def move_to_trash_tool(path: str) -> str:
    """
    Move a file or directory to the system trash (recoverable).

    This is a destructive tool — the executor will always prompt for confirmation
    unless --yolo is active.
    config. The executor harness always requires user confirmation before
    invoking this, regardless of agent configuration, and writes an audit log
    entry.

    Args:
        path: Path to the file or directory to trash.

    Returns:
        Success message with the resolved absolute path, or an error message.
    """
    if not path:
        return "Error: 'path' argument is required"
    try:
        resolved = Path(path).resolve()
        if not resolved.exists():
            return f"Error: path does not exist: {resolved}"
        send2trash(str(resolved))
        return f"Moved to trash: {resolved}"
    except Exception as e:
        return f"Error moving to trash: {str(e)}"


@tool("grep")
def grep_tool(
    pattern: str,
    path: str = ".",
    glob: Optional[str] = None,
    output_mode: Literal["files_with_matches", "content", "count"] = "files_with_matches",
) -> str:
    """Search for a literal string across files under a directory.

    Searches file contents for an exact literal string (not a regex). Binary
    files are silently skipped. Enforces a 20-second timeout.

    Args:
        pattern: Literal string to search for.
        path: Root directory to search under (defaults to current directory).
        glob: Optional glob pattern to restrict which files are searched
              (e.g. "*.py", "*.txt").
        output_mode: One of:
            - "files_with_matches" (default) — paths of files containing a match
            - "content" — matching lines as path:lineno: text
            - "count" — number of matches per file
    """

    def _run() -> str:
        root = Path(path).resolve()
        if not root.exists():
            return f"Error: path does not exist: {root}"
        if not root.is_dir():
            return f"Error: path is not a directory: {root}"

        escaped = re.escape(pattern)
        files = sorted(
            (p for p in root.rglob(glob or "**/*") if p.is_file()),
            key=lambda p: str(p),
        )

        if output_mode == "files_with_matches":
            matched_paths = []
            for f in files:
                try:
                    text = f.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                if re.search(escaped, text):
                    matched_paths.append(str(f))
            if not matched_paths:
                return "No matches found"
            return "\n".join(matched_paths)

        elif output_mode == "content":
            lines_out = []
            for f in files:
                try:
                    text = f.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                for lineno, line in enumerate(text.splitlines(), start=1):
                    if re.search(escaped, line):
                        lines_out.append(f"{f}:{lineno}: {line}")
            if not lines_out:
                return "No matches found"
            return "\n".join(lines_out)

        else:  # count
            count_lines = []
            for f in files:
                try:
                    text = f.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                n = len(re.findall(escaped, text))
                if n > 0:
                    count_lines.append(f"{f}: {n} match{'es' if n != 1 else ''}")
            if not count_lines:
                return "No matches found"
            return "\n".join(count_lines)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(_run)
        try:
            return future.result(timeout=20)
        except concurrent.futures.TimeoutError:
            return "Error: grep timed out after 20 seconds — try a more specific path or glob"
        except Exception as e:
            return f"Error running grep: {str(e)}"


@tool("copy")
def copy_file_tool(source: str, destination: str) -> str:
    """Copy a file or directory to a new destination.

    The destination must not already exist — this tool never overwrites existing
    data. For files, uses shutil.copy2 to preserve metadata. For directories,
    uses shutil.copytree. The source is never modified.

    Args:
        source: Path to the file or directory to copy.
        destination: Path where the copy will be created.
    """
    try:
        src = Path(source).resolve()
        dst = Path(destination).resolve()

        if not src.exists():
            return f"Error: source does not exist: {src}"
        if dst.exists():
            return f"Error: destination already exists: {dst}"

        dst.parent.mkdir(parents=True, exist_ok=True)

        if src.is_dir():
            shutil.copytree(str(src), str(dst))
        else:
            shutil.copy2(str(src), str(dst))

        kind = "directory" if src.is_dir() else "file"
        return f"Copied {kind} to {dst}"
    except Exception as e:
        return f"Error copying: {str(e)}"


def get_filesystem_tools() -> List[Any]:
    """Get all filesystem-related tools."""
    names = [
        "read",
        "write",
        "append",
        "make_directory",
        "edit",
        "list_directory",
        "file_tree",
        "glob",
        "grep",
        "copy",
    ]
    return [TOOL_REGISTRY[n].fn for n in names]


def get_destructive_tools() -> List[Any]:
    """Get all tools marked as destructive."""
    return [td.fn for td in TOOL_REGISTRY.values() if td.destructive]


def get_all_tools() -> List[Any]:
    """Get all available tools."""
    return get_filesystem_tools() + get_destructive_tools()


def get_tools_for_config(config: Any) -> tuple[List[Any], List[str]]:
    """Return tools permitted by the given AgentConfig.

    Returns:
        A tuple of (tools, unknown_slugs) where unknown_slugs lists any
        tool names in config.allowed_tools that are not registered.
    """
    known_slugs = set(TOOL_REGISTRY.keys())
    result = []
    unknown: List[str] = []
    for slug in config.allowed_tools:
        if slug in known_slugs:
            result.append(TOOL_REGISTRY[slug].fn)
        else:
            unknown.append(slug)
            _log.warning("agent config references unknown tool '%s' — it will be ignored", slug)
    return result, unknown


@tool("use_skill")
def use_skill_tool(name: str) -> str:
    """Load domain-specific guidance for a named skill into the current task context.

    Call this when you need detailed instructions for a skill listed in the
    available skills section of your context. The skill's full guidance is
    returned and should inform the rest of your response.

    Args:
        name: Slug of the skill to load (e.g. 'pep8', 'docstring').
    """
    from aia.context.loader import load_named_skill

    try:
        skill = load_named_skill(name)
    except ValueError as exc:
        return f"Skill not found: {exc}"

    if not skill.source_file:
        return f"Skill '{name}' has no source file."

    try:
        raw = Path(skill.source_file).read_text()
        if raw.startswith("---"):
            parts = raw.split("---", 2)
            return parts[2].strip() if len(parts) >= 3 else raw
        return raw
    except Exception as exc:
        return f"Error loading skill '{name}': {exc}"


def make_spawn_tool(creds: Any, depth: int, bus: Any = None) -> Any:
    """Factory: return a spawn_agent @tool closed over creds and current depth."""

    @tool
    def spawn_agent(agent_name: str, task: str) -> str:
        """Delegate a task to a named sub-agent and return its text output.

        Args:
            agent_name: Slug of the agent to spawn (e.g. 'legal', 'reviewer').
            task: The task description to delegate.
        """
        from aia.core.dispatcher import AgentDispatcher, SubAgentDepthError

        try:
            session = AgentDispatcher.create(
                creds, agent_name=agent_name, _depth=depth + 1, bus=bus
            )
            result = session.run(task)
            return result.get("final_output") or "(sub-agent produced no output)"
        except SubAgentDepthError as exc:
            return f"Cannot spawn sub-agent: {exc}"
        except ValueError as exc:
            return f"Agent not found: {exc}"
        except Exception as exc:
            return f"Sub-agent error: {exc}"

    return spawn_agent


TOOL_REGISTRY: dict[str, ToolDef] = {
    "read": ToolDef(
        name="read",
        fn=read_file_tool,
        label="Reading {name}",
        category=ToolCategory.FILESYSTEM,
        operation="read",
    ),
    "append": ToolDef(
        name="append",
        fn=append_file_tool,
        label="Appending to {name}",
        category=ToolCategory.FILESYSTEM,
        operation="edit",
        confirm=True,
    ),
    "write": ToolDef(
        name="write",
        fn=write_file_tool,
        label="Writing to {name}",
        category=ToolCategory.FILESYSTEM,
        operation="write",
        confirm=True,
    ),
    "make_directory": ToolDef(
        name="make_directory",
        fn=make_directory_tool,
        label="Creating directory {path}",
        category=ToolCategory.FILESYSTEM,
        operation="write",
        path_param="path",
    ),
    "edit": ToolDef(
        name="edit",
        fn=edit_file_tool,
        label="Editing {name}",
        category=ToolCategory.FILESYSTEM,
        operation="edit",
        path_param="file_path",
        confirm=True,
    ),
    "list_directory": ToolDef(
        name="list_directory",
        fn=list_directory_tool,
        label="Listing {path}",
        category=ToolCategory.FILESYSTEM,
        operation="read",
    ),
    "file_tree": ToolDef(
        name="file_tree",
        fn=file_tree_tool,
        label="Exploring tree at {path}",
        category=ToolCategory.FILESYSTEM,
        operation="read",
    ),
    "glob": ToolDef(
        name="glob",
        fn=glob_tool,
        label="Globbing {pattern} in {path}",
        category=ToolCategory.FILESYSTEM,
        operation="read",
        path_param="path",
        default_path="/",  # tool default — must be validated even when arg is omitted
    ),
    "grep": ToolDef(
        name="grep",
        fn=grep_tool,
        label="Grepping '{pattern}' in {path}",
        category=ToolCategory.FILESYSTEM,
        operation="read",
        path_param="path",
    ),
    "copy": ToolDef(
        name="copy",
        fn=copy_file_tool,
        label="Copying {name} to {path}",
        category=ToolCategory.FILESYSTEM,
        operation="write",
        path_param="source",
        confirm=True,
    ),
    "move_to_trash": ToolDef(
        name="move_to_trash",
        fn=move_to_trash_tool,
        label="Trashing {name}",
        category=ToolCategory.FILESYSTEM,
        operation="trash",
        destructive=True,
        confirm=True,
    ),
    "use_skill": ToolDef(
        name="use_skill",
        fn=use_skill_tool,
        label="Loading skill {name}",
        category=ToolCategory.SKILL,
        operation="read",
        path_param="name",
    ),
}
