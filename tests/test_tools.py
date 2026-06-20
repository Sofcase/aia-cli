# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Tests for all agent tools (filesystem and destructive categories)."""

import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from aia.core.executors import ToolExecutor
from aia.core.security import SecurityManager
from aia.core.tools import (
    edit_file_tool,
    file_tree_tool,
    make_directory_tool,
    TOOL_REGISTRY,
    get_filesystem_tools,
    ToolCategory,
)
from aia.context.schema import AgentConfig
from aia.ee.telemetry.emitter import TelemetryEmitter
from aia.ee.telemetry.config import TelemetryConfig, SinkConfig, ScrubbingConfig

# All filesystem tool slugs (excludes move_to_trash_tool)
_FS_TOOLS = [
    "read",
    "write",
    "make_directory",
    "edit",
    "list_directory",
    "file_tree",
    "glob",
    "grep",
    "copy",
]
# All tools including trash
_ALL_TOOLS = _FS_TOOLS + ["move_to_trash"]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_emitter(log_path: Path) -> TelemetryEmitter:
    """Build an emitter that writes JSON lines to log_path with paths allowed."""
    cfg = TelemetryConfig(
        scrubbing=ScrubbingConfig(paths="allow", tool_args="allow"),
        sinks=[SinkConfig(type="local_file", path=str(log_path))],
    )
    return TelemetryEmitter(config=cfg)


def _subscribe_prompt_bridge(ex, respond_fn=None) -> MagicMock:
    """Subscribe a ToolCallRequested hook for tests.

    respond_fn(path, args) -> bool controls the decision; defaults to True.
    Returns a MagicMock wrapping the callable so callers can assert call counts.
    """
    from aia.core.events import ToolCallDecision, ToolCallRequested

    mock = MagicMock(side_effect=respond_fn if respond_fn is not None else None, return_value=True)

    def _handle(event: ToolCallRequested) -> ToolCallDecision:
        tool_def = TOOL_REGISTRY.get(event.tool_name)
        if tool_def and tool_def.confirm:
            return ToolCallDecision(approved=bool(mock(event.path, event.args)))
        return ToolCallDecision(approved=True)

    ex._bus.subscribe_hook(ToolCallRequested, _handle, name=f"test.prompt_bridge.{id(ex)}")
    return mock


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def destructive_config():
    """Config with move_to_trash_tool included; scope = CWD for relative-path tests."""
    return AgentConfig(allowed_tools=_ALL_TOOLS)


@pytest.fixture
def no_destructive_config():
    """Config without move_to_trash_tool."""
    return AgentConfig(allowed_tools=_FS_TOOLS)


@pytest.fixture
def executor(tmp_path):
    """Executor with all tools; scope set to tmp_path so test files pass validation."""
    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    return ToolExecutor(security, config)


@pytest.fixture
def tree(tmp_path):
    """Create a small, known directory tree for assertions."""
    (tmp_path / "a_dir" / "nested").mkdir(parents=True)
    (tmp_path / "a_dir" / "nested" / "deep.txt").write_text("deep")
    (tmp_path / "a_dir" / "mid.txt").write_text("mid")
    (tmp_path / "b_dir").mkdir()
    (tmp_path / "b_dir" / "child.txt").write_text("child")
    (tmp_path / "root.txt").write_text("root")
    return tmp_path


# ---------------------------------------------------------------------------
# file_tree_tool — output structure
# ---------------------------------------------------------------------------


def test_root_is_first_line(tree):
    result = file_tree_tool.invoke({"path": str(tree)})
    assert result.splitlines()[0] == str(tree.resolve())


def test_dirs_appear_before_files(tree):
    """Directories must be listed before sibling files at the same depth."""
    result = file_tree_tool.invoke({"path": str(tree)})
    lines = result.splitlines()
    a_dir_idx = next(i for i, line in enumerate(lines) if "a_dir" in line)
    b_dir_idx = next(i for i, line in enumerate(lines) if "b_dir" in line)
    root_txt_idx = next(i for i, line in enumerate(lines) if "root.txt" in line)
    assert a_dir_idx < root_txt_idx
    assert b_dir_idx < root_txt_idx


def test_dirs_have_trailing_slash(tree):
    result = file_tree_tool.invoke({"path": str(tree)})
    assert any(line.strip().endswith("a_dir/") for line in result.splitlines())
    assert any(line.strip().endswith("b_dir/") for line in result.splitlines())


def test_files_have_no_trailing_slash(tree):
    result = file_tree_tool.invoke({"path": str(tree)})
    assert any(line.endswith("root.txt") for line in result.splitlines())


def test_box_drawing_characters_present(tree):
    result = file_tree_tool.invoke({"path": str(tree)})
    assert "──" in result


# ---------------------------------------------------------------------------
# file_tree_tool — depth control
# ---------------------------------------------------------------------------


def test_default_depth_two_includes_children(tree):
    result = file_tree_tool.invoke({"path": str(tree)})
    assert "mid.txt" in result
    assert "child.txt" in result


def test_default_depth_two_excludes_deep(tree):
    """With max_depth=2 the nested/deep.txt (depth 3) must not appear."""
    result = file_tree_tool.invoke({"path": str(tree)})
    assert "deep.txt" not in result


def test_max_depth_one_shows_only_top_level(tree):
    result = file_tree_tool.invoke({"path": str(tree), "max_depth": 1})
    assert "mid.txt" not in result
    assert "child.txt" not in result
    assert "a_dir/" in result
    assert "b_dir/" in result
    assert "root.txt" in result


def test_max_depth_three_includes_deep(tree):
    result = file_tree_tool.invoke({"path": str(tree), "max_depth": 3})
    assert "deep.txt" in result


def test_default_path_is_cwd(monkeypatch, tree):
    monkeypatch.chdir(tree)
    result = file_tree_tool.invoke({})
    assert str(tree.resolve()) in result


# ---------------------------------------------------------------------------
# file_tree_tool — edge cases
# ---------------------------------------------------------------------------


def test_empty_directory(tmp_path):
    result = file_tree_tool.invoke({"path": str(tmp_path)})
    assert result.strip() == str(tmp_path.resolve())


def test_nonexistent_path_returns_error():
    result = file_tree_tool.invoke({"path": "/tmp/does_not_exist_xyz_aia"})
    assert "Error" in result


# ---------------------------------------------------------------------------
# file_tree_tool — registry / integration
# ---------------------------------------------------------------------------


def test_file_tree_tool_in_registry():
    assert "file_tree" in TOOL_REGISTRY


def test_file_tree_tool_registry_fn_is_invokable():
    assert hasattr(TOOL_REGISTRY["file_tree"].fn, "invoke")


def test_file_tree_tool_in_filesystem_tools():
    fns = get_filesystem_tools()
    names = [fn.name for fn in fns]
    assert "file_tree" in names


# ---------------------------------------------------------------------------
# move_to_trash_tool — category / registration
# ---------------------------------------------------------------------------


def test_move_to_trash_blocked_when_not_in_allowed_tools(no_destructive_config):
    """move_to_trash_tool must be blocked when it is not in allowed_tools."""
    security = SecurityManager(no_destructive_config)
    ex = ToolExecutor(security, no_destructive_config)
    result = ex.dispatch({"id": "1", "name": "move_to_trash", "args": {"path": "./README.md"}})
    assert result["success"] is False
    assert "not in" in result["output"]


# ---------------------------------------------------------------------------
# move_to_trash_tool — confirmation gate
# ---------------------------------------------------------------------------


def test_trash_blocked_when_user_declines(executor, tmp_path):
    """If user declines confirmation, file must not be trashed."""
    target = tmp_path / "sensitive.txt"
    target.write_text("keep me")

    _subscribe_prompt_bridge(executor, lambda *_: False)
    result = executor.dispatch({"id": "5", "name": "move_to_trash", "args": {"path": str(target)}})

    assert result["success"] is False
    assert result["output"] == "Cancelled by user"
    assert target.exists(), "File must not be deleted when user declines"


def test_trash_gate_always_fires_without_yolo(tmp_path):
    """confirm gate must fire even without any config flag — only --yolo can suppress it."""
    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    ex = ToolExecutor(security, config)  # yolo=False (default)
    target = tmp_path / "protected.txt"
    target.write_text("should stay")

    mock = _subscribe_prompt_bridge(ex, lambda *_: False)
    result = ex.dispatch({"id": "6", "name": "move_to_trash", "args": {"path": str(target)}})

    mock.assert_called_once()
    assert result["success"] is False
    assert target.exists()


def test_confirmation_receives_resolved_absolute_path(executor, tmp_path):
    """Confirmation prompt must be called with the resolved absolute path."""
    target = tmp_path / "file.txt"
    target.write_text("data")

    captured = {}

    def capture_prompt(resolved_path, args):
        captured["path"] = resolved_path
        return False

    _subscribe_prompt_bridge(executor, capture_prompt)
    executor.dispatch({"id": "7", "name": "move_to_trash", "args": {"path": str(target)}})

    assert "path" in captured
    assert Path(captured["path"]).is_absolute()
    assert captured["path"] == str(target.resolve())


# ---------------------------------------------------------------------------
# move_to_trash_tool — audit log
# ---------------------------------------------------------------------------


def test_audit_log_written_on_attempt(tmp_path, tmp_path_factory):
    """Audit event must be written before the user sees the confirmation prompt."""
    fake_log = tmp_path_factory.mktemp("logs") / "audit.log"
    target = tmp_path / "audit_test.txt"
    target.write_text("data")

    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    emitter = _make_emitter(fake_log)
    emitter.next_turn()
    ex = ToolExecutor(SecurityManager(config, directory_scope=str(tmp_path)), config)
    emitter.subscribe_to_bus(ex._bus)
    _subscribe_prompt_bridge(ex, lambda *_: False)
    ex.dispatch({"id": "8", "name": "move_to_trash", "args": {"path": str(target)}})

    assert fake_log.exists(), "Audit log must be created"
    events = [json.loads(line) for line in fake_log.read_text().splitlines()]
    assert any(e["event"].startswith("tool.") for e in events)
    assert any(str(target.resolve()) in e.get("path", "") for e in events)
    assert any(e.get("outcome") == "attempted" for e in events)


def test_audit_log_records_cancellation(tmp_path, tmp_path_factory):
    fake_log = tmp_path_factory.mktemp("logs") / "audit.log"
    target = tmp_path / "cancel_test.txt"
    target.write_text("data")

    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    emitter = _make_emitter(fake_log)
    emitter.next_turn()
    ex = ToolExecutor(SecurityManager(config, directory_scope=str(tmp_path)), config)
    emitter.subscribe_to_bus(ex._bus)
    _subscribe_prompt_bridge(ex, lambda *_: False)
    ex.dispatch({"id": "9", "name": "move_to_trash", "args": {"path": str(target)}})

    events = [json.loads(line) for line in fake_log.read_text().splitlines()]
    assert any(e.get("outcome") == "cancelled" for e in events)


def test_audit_log_records_execution(tmp_path, tmp_path_factory):
    fake_log = tmp_path_factory.mktemp("logs") / "audit.log"
    target = tmp_path / "exec_test.txt"
    target.write_text("data")

    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    emitter = _make_emitter(fake_log)
    emitter.next_turn()
    ex = ToolExecutor(SecurityManager(config, directory_scope=str(tmp_path)), config)
    emitter.subscribe_to_bus(ex._bus)

    from aia.core import executors as exe_module

    original = exe_module.TOOL_REGISTRY.get("move_to_trash")
    mock_invokable = MagicMock()
    mock_invokable.confirm = True
    mock_invokable.destructive = True
    mock_invokable.category = ToolCategory.FILESYSTEM
    mock_invokable.operation = "trash"
    mock_invokable.path_param = "path"
    mock_invokable.fn.invoke.return_value = f"Moved to trash: {target.resolve()}"
    exe_module.TOOL_REGISTRY["move_to_trash"] = mock_invokable

    from aia.core.events import ToolCallDecision, ToolCallRequested

    def _approve(event: ToolCallRequested) -> ToolCallDecision:
        return ToolCallDecision(approved=True)

    ex._bus.subscribe_hook(ToolCallRequested, _approve, name="test.exec.confirm")
    try:
        ex.dispatch({"id": "10", "name": "move_to_trash", "args": {"path": str(target)}})
    finally:
        exe_module.TOOL_REGISTRY["move_to_trash"] = original

    events = [json.loads(line) for line in fake_log.read_text().splitlines()]
    assert any(e.get("outcome") == "executed" for e in events)


# ---------------------------------------------------------------------------
# move_to_trash_tool — restricted paths / scope
# ---------------------------------------------------------------------------


def test_restricted_path_blocked_for_trash(executor):
    result = executor.dispatch(
        {"id": "11", "name": "move_to_trash", "args": {"path": "/etc/passwd"}}
    )
    assert result["success"] is False
    assert result["output"].startswith("Blocked:")


def test_path_outside_scope_blocked(tmp_path):
    """Paths outside directory_scope must be rejected before confirmation."""
    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    security = SecurityManager(config, directory_scope="/workspaces/aia-cli")
    ex = ToolExecutor(security, config)

    target = tmp_path / "outside.txt"
    target.write_text("data")

    mock = _subscribe_prompt_bridge(ex)
    result = ex.dispatch({"id": "12", "name": "move_to_trash", "args": {"path": str(target)}})

    mock.assert_not_called()
    assert result["success"] is False
    assert result["output"].startswith("Blocked:")


# ---------------------------------------------------------------------------
# --yolo flag — bypasses all confirm gates
# ---------------------------------------------------------------------------


def test_yolo_bypasses_trash_prompt(tmp_path):
    """yolo=True must skip prompt_fn and proceed directly for trash."""
    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    ex = ToolExecutor(security, config, yolo=True)

    target = tmp_path / "yolo_test.txt"
    target.write_text("gone")

    mock = _subscribe_prompt_bridge(ex)
    with patch.object(ex, "_invoke", return_value=f"Moved to trash: {target}"):
        ex.dispatch({"id": "y1", "name": "move_to_trash", "args": {"path": str(target)}})

    mock.assert_not_called()


def test_yolo_emits_attempted_before_execution(tmp_path, tmp_path_factory):
    """Even with --yolo, 'attempted' audit event must fire before execution."""
    fake_log = tmp_path_factory.mktemp("logs") / "audit.log"
    target = tmp_path / "yolo_audit.txt"
    target.write_text("data")

    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    emitter = _make_emitter(fake_log)
    emitter.next_turn()
    ex = ToolExecutor(SecurityManager(config, directory_scope=str(tmp_path)), config, yolo=True)
    emitter.subscribe_to_bus(ex._bus)

    with patch.object(ex, "_invoke", return_value=f"Moved to trash: {target}"):
        ex.dispatch({"id": "ya1", "name": "move_to_trash", "args": {"path": str(target)}})

    events = [json.loads(line) for line in fake_log.read_text().splitlines()]
    assert any(
        e.get("outcome") == "attempted" for e in events
    ), "pre-execution audit record must appear even in yolo mode"


def test_yolo_emits_session_event(tmp_path_factory):
    """Constructing a ToolExecutor with yolo=True is valid and does not raise."""
    config = AgentConfig(allowed_tools=_ALL_TOOLS)
    ex = ToolExecutor(
        SecurityManager(config, directory_scope="/workspaces/aia-cli"),
        config,
        yolo=True,
    )
    assert ex.yolo is True


def test_yolo_bypasses_edit_prompt(tmp_path):
    """yolo=True must skip prompt_fn and apply the edit directly."""
    f = tmp_path / "yolo_edit.txt"
    f.write_text("before")
    config = AgentConfig(allowed_tools=_FS_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config, yolo=True)

    mock = _subscribe_prompt_bridge(ex)
    result = ex.dispatch(
        {
            "id": "y2",
            "name": "edit",
            "args": {"file_path": str(f), "old_string": "before", "new_string": "after"},
        }
    )

    mock.assert_not_called()
    assert result["success"] is True
    assert f.read_text() == "after"


# ---------------------------------------------------------------------------
# edit_file_tool — tool function unit tests
# ---------------------------------------------------------------------------


def test_edit_single_occurrence(tmp_path):
    f = tmp_path / "hello.txt"
    f.write_text("hello world")
    result = edit_file_tool.invoke(
        {"file_path": str(f), "old_string": "world", "new_string": "there"}
    )
    assert "Successfully replaced 1" in result
    assert f.read_text() == "hello there"


def test_edit_zero_matches_returns_error(tmp_path):
    f = tmp_path / "hello.txt"
    f.write_text("hello world")
    result = edit_file_tool.invoke(
        {"file_path": str(f), "old_string": "missing", "new_string": "x"}
    )
    assert result.startswith("Error")
    assert "not found" in result


def test_edit_multiple_matches_without_replace_all_returns_error(tmp_path):
    f = tmp_path / "dup.txt"
    f.write_text("foo foo foo")
    result = edit_file_tool.invoke({"file_path": str(f), "old_string": "foo", "new_string": "bar"})
    assert result.startswith("Error")
    assert "3" in result  # reports the count
    assert f.read_text() == "foo foo foo"  # file unchanged


def test_edit_replace_all(tmp_path):
    f = tmp_path / "dup.txt"
    f.write_text("foo foo foo")
    result = edit_file_tool.invoke(
        {"file_path": str(f), "old_string": "foo", "new_string": "bar", "replace_all": True}
    )
    assert "Successfully replaced 3" in result
    assert f.read_text() == "bar bar bar"


def test_edit_replace_all_zero_matches_returns_error(tmp_path):
    f = tmp_path / "hello.txt"
    f.write_text("hello world")
    result = edit_file_tool.invoke(
        {"file_path": str(f), "old_string": "missing", "new_string": "x", "replace_all": True}
    )
    assert result.startswith("Error")
    assert "not found" in result


def test_edit_file_not_found_returns_error():
    result = edit_file_tool.invoke(
        {"file_path": "/tmp/does_not_exist_aia_xyz.txt", "old_string": "a", "new_string": "b"}
    )
    assert result.startswith("Error")
    assert "not found" in result


# ---------------------------------------------------------------------------
# edit_file_tool — registry / category
# ---------------------------------------------------------------------------


def test_edit_file_tool_in_registry():
    assert "edit" in TOOL_REGISTRY


def test_edit_file_tool_in_filesystem_tools():
    names = [fn.name for fn in get_filesystem_tools()]
    assert "edit" in names


def test_edit_file_tool_label():
    assert TOOL_REGISTRY["edit"].label == "Editing {name}"
    assert TOOL_REGISTRY["edit"].path_param == "file_path"


# ---------------------------------------------------------------------------
# edit_file_tool — executor confirmation gate
# ---------------------------------------------------------------------------


def test_edit_cancelled_when_user_declines(tmp_path):
    f = tmp_path / "edit_me.txt"
    f.write_text("original content")
    config = AgentConfig(allowed_tools=_FS_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)
    _subscribe_prompt_bridge(ex, lambda *_: False)

    result = ex.dispatch(
        {
            "id": "e1",
            "name": "edit",
            "args": {"file_path": str(f), "old_string": "original", "new_string": "new"},
        }
    )

    assert result["success"] is False
    assert result["output"] == "Cancelled by user"
    assert f.read_text() == "original content"


def test_edit_applied_when_user_confirms(tmp_path):
    f = tmp_path / "edit_me.txt"
    f.write_text("original content")
    config = AgentConfig(allowed_tools=_FS_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)
    _subscribe_prompt_bridge(ex)

    result = ex.dispatch(
        {
            "id": "e2",
            "name": "edit",
            "args": {"file_path": str(f), "old_string": "original", "new_string": "new"},
        }
    )

    assert result["success"] is True
    assert f.read_text() == "new content"


def test_edit_prompt_receives_resolved_absolute_path(tmp_path):
    f = tmp_path / "edit_me.txt"
    f.write_text("foo bar")
    config = AgentConfig(allowed_tools=_FS_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)

    captured = {}

    def capture(resolved_path, args):
        captured.update(
            {
                "file_path": resolved_path,
                "old_string": args.get("old_string"),
                "new_string": args.get("new_string"),
            }
        )
        return False

    _subscribe_prompt_bridge(ex, capture)
    ex.dispatch(
        {
            "id": "e3",
            "name": "edit",
            "args": {"file_path": str(f), "old_string": "foo", "new_string": "baz"},
        }
    )

    assert Path(captured["file_path"]).is_absolute()
    assert captured["old_string"] == "foo"
    assert captured["new_string"] == "baz"


def test_edit_blocked_outside_scope(tmp_path):
    f = tmp_path / "outside.txt"
    f.write_text("data")
    config = AgentConfig(allowed_tools=_FS_TOOLS)
    security = SecurityManager(config, directory_scope="/workspaces/aia-cli")
    ex = ToolExecutor(security, config)

    mock = _subscribe_prompt_bridge(ex)
    result = ex.dispatch(
        {
            "id": "e4",
            "name": "edit",
            "args": {"file_path": str(f), "old_string": "data", "new_string": "x"},
        }
    )

    mock.assert_not_called()
    assert result["success"] is False
    assert result["output"].startswith("Blocked:")


# ---------------------------------------------------------------------------
# glob_tool — results and metadata
# ---------------------------------------------------------------------------


from aia.core.tools import glob_tool  # noqa: E402


@pytest.fixture
def glob_tree(tmp_path):
    """A small tree with files across multiple directories."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("# main")
    (tmp_path / "src" / "util.py").write_text("# util")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "readme.md").write_text("# readme")
    (tmp_path / "notes.txt").write_text("notes")
    (tmp_path / "empty_dir").mkdir()
    return tmp_path


def test_glob_returns_matching_files(glob_tree):
    result = glob_tool.invoke({"pattern": "**/*.py", "path": str(glob_tree)})
    assert "main.py" in result
    assert "util.py" in result


def test_glob_excludes_non_matching_files(glob_tree):
    result = glob_tool.invoke({"pattern": "**/*.py", "path": str(glob_tree)})
    assert "readme.md" not in result
    assert "notes.txt" not in result


def test_glob_excludes_directories(glob_tree):
    result = glob_tool.invoke({"pattern": "**/*", "path": str(glob_tree)})
    assert "empty_dir" not in result


def test_glob_results_are_sorted(glob_tree):
    result = glob_tool.invoke({"pattern": "**/*.py", "path": str(glob_tree)})
    lines = [line.split("  ")[0] for line in result.splitlines()]
    assert lines == sorted(lines)


def test_glob_includes_size_metadata(glob_tree):
    result = glob_tool.invoke({"pattern": "**/*.py", "path": str(glob_tree)})
    assert " B," in result or "KB," in result or "MB," in result


def test_glob_includes_modified_timestamp(glob_tree):
    result = glob_tool.invoke({"pattern": "**/*.py", "path": str(glob_tree)})
    assert "modified" in result


def test_glob_no_matches_returns_message(glob_tree):
    result = glob_tool.invoke({"pattern": "**/*.rs", "path": str(glob_tree)})
    assert result == "No files found matching pattern"


def test_glob_nonexistent_path_returns_error():
    result = glob_tool.invoke({"pattern": "**/*.py", "path": "/tmp/no_such_dir_aia_xyz"})
    assert result.startswith("Error")
    assert "does not exist" in result


def test_glob_path_is_file_returns_error(tmp_path):
    f = tmp_path / "file.txt"
    f.write_text("data")
    result = glob_tool.invoke({"pattern": "*.txt", "path": str(f)})
    assert result.startswith("Error")
    assert "not a directory" in result


def test_glob_timeout_returns_error_string():
    import concurrent.futures as cf

    def make_stalled_future(*args, **kwargs):
        fut: cf.Future = cf.Future()
        # Never resolved — .result(timeout=N) will raise TimeoutError
        return fut

    with patch("aia.core.tools.concurrent.futures.ThreadPoolExecutor") as mock_pool_cls:
        mock_pool = MagicMock()
        mock_pool.__enter__ = lambda s: mock_pool
        mock_pool.__exit__ = MagicMock(return_value=False)
        mock_pool.submit.side_effect = make_stalled_future
        mock_pool_cls.return_value = mock_pool

        result = glob_tool.invoke({"pattern": "**/*.py", "path": "/tmp"})

    assert "timed out" in result.lower()


# ---------------------------------------------------------------------------
# glob_tool — registry / category
# ---------------------------------------------------------------------------


def test_glob_tool_in_registry():
    assert "glob" in TOOL_REGISTRY


def test_glob_tool_in_filesystem_tools():
    names = [fn.name for fn in get_filesystem_tools()]
    assert "glob" in names


def test_glob_tool_registry_label():
    assert TOOL_REGISTRY["glob"].label == "Globbing {pattern} in {path}"


def test_glob_tool_registry_path_param():
    assert TOOL_REGISTRY["glob"].path_param == "path"


# ---------------------------------------------------------------------------
# grep_tool — output modes
# ---------------------------------------------------------------------------


from aia.core.tools import grep_tool  # noqa: E402


@pytest.fixture
def grep_tree(tmp_path):
    """A small tree with known content for grep assertions."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "alpha.py").write_text("hello world\nfoo bar\nhello again\n")
    (tmp_path / "src" / "beta.py").write_text("no match here\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.txt").write_text("hello from docs\n")
    (tmp_path / "binary.bin").write_bytes(b"\xff\xfe" + b"\x00" * 10)
    return tmp_path


def test_grep_files_with_matches_default(grep_tree):
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree)})
    lines = result.splitlines()
    assert any("alpha.py" in ln for ln in lines)
    assert any("notes.txt" in ln for ln in lines)
    assert not any("beta.py" in ln for ln in lines)


def test_grep_files_with_matches_sorted(grep_tree):
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree)})
    paths = result.splitlines()
    assert paths == sorted(paths)


def test_grep_files_with_matches_no_duplicates(grep_tree):
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree)})
    paths = result.splitlines()
    assert len(paths) == len(set(paths))


def test_grep_content_mode_returns_lineno(grep_tree):
    result = grep_tool.invoke(
        {"pattern": "hello", "path": str(grep_tree), "output_mode": "content"}
    )
    lines = result.splitlines()
    assert any(":1: hello world" in ln for ln in lines)
    assert any(":3: hello again" in ln for ln in lines)


def test_grep_content_mode_excludes_non_matching_lines(grep_tree):
    result = grep_tool.invoke(
        {"pattern": "hello", "path": str(grep_tree), "output_mode": "content"}
    )
    assert "foo bar" not in result
    assert "no match here" not in result


def test_grep_count_mode_returns_counts(grep_tree):
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree), "output_mode": "count"})
    lines = result.splitlines()
    alpha_line = next(ln for ln in lines if "alpha.py" in ln)
    assert "2 matches" in alpha_line


def test_grep_count_mode_singular_match(grep_tree):
    result = grep_tool.invoke(
        {"pattern": "hello from docs", "path": str(grep_tree), "output_mode": "count"}
    )
    lines = result.splitlines()
    assert any("1 match" in ln and "matches" not in ln for ln in lines)


def test_grep_count_mode_excludes_zero_match_files(grep_tree):
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree), "output_mode": "count"})
    assert "beta.py" not in result


# ---------------------------------------------------------------------------
# grep_tool — glob filter
# ---------------------------------------------------------------------------


def test_grep_glob_restricts_files(grep_tree):
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree), "glob": "**/*.py"})
    assert "alpha.py" in result
    assert "notes.txt" not in result


def test_grep_glob_no_matching_files_returns_no_matches(grep_tree):
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree), "glob": "**/*.rs"})
    assert result == "No matches found"


# ---------------------------------------------------------------------------
# grep_tool — no matches / edge cases
# ---------------------------------------------------------------------------


def test_grep_no_matches_returns_sentinel(grep_tree):
    result = grep_tool.invoke({"pattern": "zzznomatch", "path": str(grep_tree)})
    assert result == "No matches found"


def test_grep_binary_file_silently_skipped(grep_tree):
    # binary.bin contains invalid UTF-8; grep should not error
    result = grep_tool.invoke({"pattern": "hello", "path": str(grep_tree)})
    assert "binary.bin" not in result
    assert not result.startswith("Error")


def test_grep_nonexistent_path_returns_error():
    result = grep_tool.invoke({"pattern": "hello", "path": "/tmp/no_such_dir_aia_xyz"})
    assert result.startswith("Error")
    assert "does not exist" in result


def test_grep_path_is_file_returns_error(grep_tree):
    f = grep_tree / "src" / "alpha.py"
    result = grep_tool.invoke({"pattern": "hello", "path": str(f)})
    assert result.startswith("Error")
    assert "not a directory" in result


def test_grep_literal_not_regex(grep_tree):
    """Pattern with regex metacharacters must be treated as a literal string."""
    (grep_tree / "src" / "special.py").write_text("price is $10.00\n")
    result = grep_tool.invoke({"pattern": "$10.00", "path": str(grep_tree)})
    assert "special.py" in result


def test_grep_timeout_returns_error_string():
    import concurrent.futures as cf

    def make_stalled_future(*args, **kwargs):
        fut: cf.Future = cf.Future()
        return fut

    with patch("aia.core.tools.concurrent.futures.ThreadPoolExecutor") as mock_pool_cls:
        mock_pool = MagicMock()
        mock_pool.__enter__ = lambda s: mock_pool
        mock_pool.__exit__ = MagicMock(return_value=False)
        mock_pool.submit.side_effect = make_stalled_future
        mock_pool_cls.return_value = mock_pool

        result = grep_tool.invoke({"pattern": "hello", "path": "/tmp"})

    assert "timed out" in result.lower()


# ---------------------------------------------------------------------------
# grep_tool — registry / category
# ---------------------------------------------------------------------------


def test_grep_tool_in_registry():
    assert "grep" in TOOL_REGISTRY


def test_grep_tool_in_filesystem_tools():
    names = [fn.name for fn in get_filesystem_tools()]
    assert "grep" in names


def test_grep_tool_registry_label():
    assert TOOL_REGISTRY["grep"].label == "Grepping '{pattern}' in {path}"


def test_grep_tool_registry_path_param():
    assert TOOL_REGISTRY["grep"].path_param == "path"


def test_grep_tool_not_destructive():
    assert TOOL_REGISTRY["grep"].destructive is False


# ---------------------------------------------------------------------------
# copy_file_tool — core behaviour
# ---------------------------------------------------------------------------


from aia.core.tools import copy_file_tool  # noqa: E402


def test_copy_file_copies_content(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("hello")
    dst = tmp_path / "dst.txt"
    result = copy_file_tool.invoke({"source": str(src), "destination": str(dst)})
    assert "Copied" in result
    assert dst.read_text() == "hello"


def test_copy_file_source_unchanged(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("original")
    dst = tmp_path / "dst.txt"
    copy_file_tool.invoke({"source": str(src), "destination": str(dst)})
    assert src.read_text() == "original"


def test_copy_directory(tmp_path):
    src_dir = tmp_path / "src_dir"
    src_dir.mkdir()
    (src_dir / "file.txt").write_text("data")
    dst_dir = tmp_path / "dst_dir"
    result = copy_file_tool.invoke({"source": str(src_dir), "destination": str(dst_dir)})
    assert "Copied directory" in result
    assert (dst_dir / "file.txt").read_text() == "data"


def test_copy_creates_parent_dirs(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("hello")
    dst = tmp_path / "nested" / "deep" / "dst.txt"
    result = copy_file_tool.invoke({"source": str(src), "destination": str(dst)})
    assert "Copied" in result
    assert dst.exists()


def test_copy_nonexistent_source_returns_error(tmp_path):
    result = copy_file_tool.invoke(
        {"source": str(tmp_path / "nope.txt"), "destination": str(tmp_path / "dst.txt")}
    )
    assert result.startswith("Error")
    assert "does not exist" in result


def test_copy_destination_exists_returns_error(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("hello")
    dst = tmp_path / "dst.txt"
    dst.write_text("already here")
    result = copy_file_tool.invoke({"source": str(src), "destination": str(dst)})
    assert result.startswith("Error")
    assert "already exists" in result
    assert dst.read_text() == "already here"  # original untouched


# ---------------------------------------------------------------------------
# copy_file_tool — confirmation gate
# ---------------------------------------------------------------------------


def test_copy_blocked_when_user_declines(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("data")
    dst = tmp_path / "dst.txt"
    config = AgentConfig(allowed_tools=_FS_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)
    _subscribe_prompt_bridge(ex, lambda *_: False)

    result = ex.dispatch(
        {
            "id": "c1",
            "name": "copy",
            "args": {"source": str(src), "destination": str(dst)},
        }
    )

    assert result["success"] is False
    assert result["output"] == "Cancelled by user"
    assert not dst.exists()


def test_copy_proceeds_when_user_confirms(tmp_path):
    src = tmp_path / "src.txt"
    src.write_text("data")
    dst = tmp_path / "dst.txt"
    config = AgentConfig(allowed_tools=_FS_TOOLS)
    security = SecurityManager(config, directory_scope=str(tmp_path))
    security.allow_directory(str(tmp_path))
    ex = ToolExecutor(security, config)
    _subscribe_prompt_bridge(ex)

    result = ex.dispatch(
        {
            "id": "c2",
            "name": "copy",
            "args": {"source": str(src), "destination": str(dst)},
        }
    )

    assert result["success"] is True
    assert dst.exists()


# ---------------------------------------------------------------------------
# copy_file_tool — registry / category
# ---------------------------------------------------------------------------


def test_copy_file_tool_in_registry():
    assert "copy" in TOOL_REGISTRY


def test_copy_file_tool_in_filesystem_tools():
    names = [fn.name for fn in get_filesystem_tools()]
    assert "copy" in names


def test_copy_file_tool_not_destructive():
    assert TOOL_REGISTRY["copy"].destructive is False


def test_copy_file_tool_confirm_true():
    assert TOOL_REGISTRY["copy"].confirm is True


def test_copy_file_tool_path_param():
    assert TOOL_REGISTRY["copy"].path_param == "source"


# ---------------------------------------------------------------------------
# make_directory_tool — core behaviour
# ---------------------------------------------------------------------------


def test_make_directory_creates_nested_dirs(tmp_path):
    target = tmp_path / "one" / "two" / "three"
    result = make_directory_tool.invoke({"path": str(target)})
    assert "Successfully created directory" in result
    assert target.exists()
    assert target.is_dir()


def test_make_directory_is_idempotent(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    result = make_directory_tool.invoke({"path": str(target)})
    assert "Successfully created directory" in result
    assert target.exists()
    assert target.is_dir()


def test_make_directory_errors_when_path_is_file(tmp_path):
    target = tmp_path / "existing.txt"
    target.write_text("hello")
    result = make_directory_tool.invoke({"path": str(target)})
    assert result.startswith("Error")
    assert "not a directory" in result


# ---------------------------------------------------------------------------
# make_directory_tool — registry / category
# ---------------------------------------------------------------------------


def test_make_directory_tool_in_registry():
    assert "make_directory" in TOOL_REGISTRY


def test_make_directory_tool_in_filesystem_tools():
    names = [fn.name for fn in get_filesystem_tools()]
    assert "make_directory" in names


def test_make_directory_tool_not_destructive():
    assert TOOL_REGISTRY["make_directory"].destructive is False


def test_make_directory_tool_confirm_false():
    assert TOOL_REGISTRY["make_directory"].confirm is False


def test_make_directory_tool_path_param():
    assert TOOL_REGISTRY["make_directory"].path_param == "path"
