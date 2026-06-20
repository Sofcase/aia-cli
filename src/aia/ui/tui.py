# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""New Textual TUI — Phase 3 full implementation.

Architecture: UI layer only. Never imports from aia.core.
All backend communication flows through SessionController via Textual Messages.
"""

from __future__ import annotations

import os
import random
from typing import TYPE_CHECKING

import asyncio

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.events import Key
from textual.message import Message
from textual.reactive import var
from textual.widgets import Label, TextArea

from aia.ui.colors import THEME
from aia.ui.messages import (
    DirectoryDenied,
    PermissionRequired,
    SessionFailed,
    SessionReady,
    SubSessionComplete,
    SubSessionFailed,
    SubSessionStarted,
    ThinkingReceived,
    TokenReceived,
    ToolFinished,
    ToolStarted,
    TurnComplete,
    TurnFailed,
    TurnStarted,
    UsageUpdated,
)

from aia.ui.widgets import (
    AgentResponse,
    AgentsModal,
    ConfirmWidget,
    DirectoryAccessWidget,
    HelpModal,
    ModelsModal,
    SessionsModal,
    SkillsModal,
    SplashWidget,
    StatusBar,
    SystemNote,
    ThinkingBlock,
    ToolStep,
    UserMessage,
)
from aia.log import get_logger

_log = get_logger("ui.tui")

if TYPE_CHECKING:
    from aia.ui.session_ctrl import SessionController


# ---------------------------------------------------------------------------
# ChatTextArea
# ---------------------------------------------------------------------------


class ChatTextArea(TextArea):
    """Single/multi-line chat input.

    Enter submits. Shift+Enter inserts a newline.
    Up/Down recall history when cursor is on the first/last line.
    """

    _HISTORY_LIMIT = 10

    class Submitted(Message):
        """Posted when the user presses Enter to submit their prompt."""

        def __init__(self, text_area: "ChatTextArea", value: str) -> None:
            super().__init__()
            self.text_area = text_area
            self.value = value

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._history: list[str] = []
        self._history_index: int = -1
        self._draft: str = ""

    def add_to_history(self, value: str) -> None:
        """Record a submitted prompt in the history ring."""
        if self._history and self._history[-1] == value:
            return
        self._history.append(value)
        if len(self._history) > self._HISTORY_LIMIT:
            self._history.pop(0)
        self._history_index = -1

    def _recall(self, delta: int) -> None:
        """Navigate history by *delta* (-1 = older, +1 = newer)."""
        if not self._history:
            return
        if self._history_index == -1:
            # Save the current draft before entering history navigation
            self._draft = self.text
        new_index = self._history_index + delta
        if new_index < -1:
            return
        if new_index >= len(self._history):
            return
        self._history_index = new_index
        if self._history_index == -1:
            self.load_text(self._draft)
        else:
            # History is stored oldest-first; newer items have higher indices
            entry = self._history[len(self._history) - 1 - self._history_index]
            self.load_text(entry)
        # Move cursor to end of text
        self.move_cursor(self.get_cursor_line_end_location())

    async def _on_key(self, event: Key) -> None:
        if event.key == "enter":
            event.stop()
            event.prevent_default()
            value = self.text.strip()
            if value:
                self.add_to_history(value)
                self._history_index = -1
                self._draft = ""
                self.post_message(self.Submitted(self, value))
            return
        if event.key == "shift+enter":
            event.stop()
            event.prevent_default()
            start, end = self.selection
            self._replace_via_keyboard("\n", start, end)
            return
        if event.key == "up":
            cursor_row = self.cursor_location[0]
            if cursor_row == 0:
                event.stop()
                event.prevent_default()
                self._recall(+1)
                return
        if event.key == "down":
            last_row = self.document.line_count - 1
            cursor_row = self.cursor_location[0]
            if cursor_row >= last_row:
                event.stop()
                event.prevent_default()
                self._recall(-1)
                return
        await super()._on_key(event)


# ---------------------------------------------------------------------------
# Conversation
# ---------------------------------------------------------------------------


class Conversation(Vertical):
    """Main conversation container.

    Owns the turn lifecycle and all message → widget routing.
    ``turn`` reactive drives CSS class ``-running`` via ``toggle_class``.
    """

    DEFAULT_CSS = ""  # Layout comes entirely from tui.tcss

    can_focus = True

    BINDINGS = [
        Binding("escape", "cancel_turn", "Cancel", show=False, priority=True),
    ]

    turn: var[str | None] = var("init", toggle_class="-running")

    def __init__(self, ctrl: "SessionController") -> None:
        super().__init__()
        self._ctrl = ctrl
        self._current_response: AgentResponse | None = None
        self._current_thinking: ThinkingBlock | None = None
        self._current_tool: ToolStep | None = None
        self._outcome: str = "success"
        # Per-session widget cache: session_name → list of widgets currently in #contents.
        # Widgets are hidden (display=False) rather than removed so they can be restored.
        self._session_widgets: dict[str, list] = {}
        self._active_session_name: str = ""

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="window"):
            yield Vertical(id="contents")
        yield StatusBar(id="status-bar")
        with Horizontal(id="input-row"):
            yield Label("❯", id="prompt-glyph")
            yield ChatTextArea(
                id="chat-input",
                soft_wrap=True,
                show_line_numbers=False,
                theme="css",
                highlight_cursor_line=False,
            )
        yield Label("/help for commands  •  /exit to quit", id="footer-hint", markup=True)

    # ------------------------------------------------------------------
    # User input
    # ------------------------------------------------------------------

    @on(ChatTextArea.Submitted)
    async def on_chat_submitted(self, event: ChatTextArea.Submitted) -> None:
        if not event.value or self.turn == "agent":
            return
        cmd = event.value.strip().lower()
        if cmd == "/exit":
            event.text_area.clear()
            self.app.exit(self._outcome)
            return
        if cmd == "/models":
            event.text_area.clear()
            await self._handle_models_command()
            return
        if cmd in ("/agents", "/agent"):
            event.text_area.clear()
            await self._handle_agents_command()
            return
        if cmd == "/help":
            event.text_area.clear()
            await self.app.push_screen(HelpModal())
            return
        if cmd == "/skills":
            event.text_area.clear()
            await self._handle_skills_command()
            return
        if cmd == "/sessions":
            event.text_area.clear()
            await self._handle_sessions_command()
            return
        if cmd == "/compact":
            event.text_area.clear()
            await self._handle_compact_command()
            return
        if cmd == "/clear":
            event.text_area.clear()
            await self._handle_clear_command()
            return
        raw = event.value.strip()
        if raw.lower().startswith("/session ") or raw.lower() == "/session":
            event.text_area.clear()
            await self._handle_session_subcommand(raw)
            return
        if raw.startswith("@"):
            event.text_area.clear()
            await self._handle_background_agent(raw)
            return
        if raw.startswith("#"):
            event.text_area.clear()
            await self._handle_skill_shortcut(raw)
            return
        self.turn = "agent"
        event.text_area.clear()
        self._ctrl.send(event.value, cwd=os.getcwd() + "/")

    async def _handle_models_command(self) -> None:
        models = self._ctrl.list_models()
        model_names = {m["id"]: m["name"] for m in models}

        async def on_model_selected(model_id: str | None) -> None:
            if model_id is None:
                return
            switched = self._ctrl.switch_model(model_id)
            if switched:
                status = self.query_one("#status-bar", StatusBar)
                status.update_session(None, model_id)
                name = model_names.get(model_id, model_id)
                self._mount_in_contents(SystemNote(f"Model switched to {name}", severity="success"))

        await self.app.push_screen(ModelsModal(models), on_model_selected)

    async def _handle_agents_command(self) -> None:
        agents = self._ctrl.list_agents()
        active_name = self._ctrl.agent_name or "prime"

        async def on_agent_selected(slug: str | None) -> None:
            if slug is None:
                return
            agent_arg = None if slug == "prime" else slug
            switched = self._ctrl.switch_agent(agent_arg)
            if switched:
                status = self.query_one("#status-bar", StatusBar)
                status.update_session(slug, None)
                agent = next((a for a in agents if a["slug"] == slug), None)
                name = agent["name"] if agent else slug
                self._mount_in_contents(
                    SystemNote(f"Switched to agent: {name}", severity="success")
                )
            else:
                self._mount_in_contents(
                    SystemNote(f"Failed to switch to agent: {slug}", severity="error")
                )

        await self.app.push_screen(AgentsModal(agents, active_name), on_agent_selected)

    async def _handle_skills_command(self) -> None:
        session = self._ctrl._session if self._ctrl else None
        skills = session.resolved_skills if session else []
        await self.app.push_screen(SkillsModal(skills))

    def _save_current_view(self) -> None:
        """Hide the active session's widgets and stash them in the cache."""
        if not self._active_session_name:
            return
        contents = self.query_one("#contents")
        visible = [w for w in contents.children if w.display]
        for w in visible:
            w.display = False
        self._session_widgets[self._active_session_name] = list(
            self._session_widgets.get(self._active_session_name, [])
        )
        # Replace cache with the complete list of widgets owned by this session
        # (hidden ones already in cache + the newly hidden ones)
        owned = self._session_widgets[self._active_session_name]
        new_ids = {id(w) for w in visible}
        # Keep previously stashed widgets that are still in the DOM
        kept = [w for w in owned if id(w) not in new_ids and w.is_mounted]
        self._session_widgets[self._active_session_name] = kept + visible

    def _restore_session_view(self, name: str) -> None:
        """Show cached widgets for *name*, or leave the screen blank for a new session."""
        for widget in self._session_widgets.get(name, []):
            if widget.is_mounted:
                widget.display = True
        try:
            self.query_one("#window", VerticalScroll).scroll_end(animate=False)
        except Exception:
            pass

    async def _handle_clear_command(self) -> None:
        contents = self.query_one("#contents")
        # Only remove widgets that belong to the active session.
        owned = self._session_widgets.pop(self._active_session_name, [])
        visible_in_contents = {id(w) for w in contents.children}
        to_remove = [w for w in owned if id(w) in visible_in_contents]
        # Also remove any widgets currently displayed that weren't yet tracked.
        untracked = [w for w in contents.children if w.display]
        all_to_remove = list({id(w): w for w in (to_remove + untracked)}.values())
        for w in all_to_remove:
            await w.remove()

    async def _handle_compact_command(self) -> None:
        if self._ctrl._session is None:
            self._mount_in_contents(SystemNote("No active session.", severity="error"))
            return

        self._mount_in_contents(SystemNote("Summarizing conversation…", severity="info"))
        self.run_worker(
            self._run_compact(),
            name="compact",
            group="compact",
            exclusive=True,
        )

    async def _run_compact(self) -> None:
        import asyncio as _asyncio

        loop = _asyncio.get_event_loop()
        try:
            result = await loop.run_in_executor(None, self._ctrl.compact)
        except RuntimeError as exc:
            self._mount_in_contents(SystemNote(str(exc), severity="info"))
            return
        except Exception as exc:
            self._mount_in_contents(SystemNote(f"Compact failed: {exc}", severity="error"))
            return
        n = result["message_count"]
        label = f"{n} message{'s' if n != 1 else ''}"
        self._mount_in_contents(
            SystemNote(f"Context compacted: {label} → 1 summary", severity="success")
        )
        self.query_one("#status-bar", StatusBar).clear_usage()

    async def _handle_sessions_command(self) -> None:
        sessions = self._ctrl.list_sessions()
        foreground = self._ctrl.foreground_session_name()

        async def on_session_selected(name: str | None) -> None:
            if name is None or name == foreground:
                return
            self._save_current_view()
            await self._ctrl.switch_session(name)
            self._active_session_name = name
            self._restore_session_view(name)
            status = self.query_one("#status-bar", StatusBar)
            entry = next((s for s in sessions if s["name"] == name), None)
            if entry:
                status.update_session(None, entry["model"])
            status.update_session_name(name)

        await self.app.push_screen(SessionsModal(sessions, foreground), on_session_selected)

    async def _handle_session_subcommand(self, raw: str) -> None:
        parts = raw.split(None, 2)
        # parts[0] == "/session"
        if len(parts) < 2:
            self._mount_in_contents(
                SystemNote(
                    "Usage: /session new [@agent]  •  /session rename <name>  •  /session close <name>",
                    severity="info",
                )
            )
            return

        sub = parts[1].lower()

        if sub == "new":
            agent_slug = parts[2].lstrip("@") if len(parts) >= 3 else None
            await self._handle_session_new(agent_slug)

        elif sub == "rename":
            if len(parts) < 3:
                self._mount_in_contents(
                    SystemNote("Usage: /session rename <new-name>", severity="info")
                )
                return
            self._handle_session_rename(parts[2])

        elif sub == "close":
            if len(parts) < 3:
                self._mount_in_contents(SystemNote("Usage: /session close <name>", severity="info"))
                return
            self._handle_session_close(parts[2])

        else:
            self._mount_in_contents(
                SystemNote(
                    "Usage: /session new [@agent]  •  /session rename <name>  •  /session close <name>",
                    severity="info",
                )
            )

    async def _handle_background_agent(self, raw: str) -> None:
        """Handle '@agent-name task text' — launch agent in a background session."""
        import re
        from aia.context.loader import list_available_agents

        # Split "@agent-name rest of task"
        match = re.match(r"^@([a-zA-Z0-9][a-zA-Z0-9-]*)\s*(.*)", raw, re.DOTALL)
        if not match:
            self._mount_in_contents(
                SystemNote(
                    "Usage: @agent-name <task>",
                    severity="info",
                )
            )
            return

        agent_slug = match.group(1)
        task = match.group(2).strip()

        if not task:
            self._mount_in_contents(
                SystemNote(
                    f"Usage: @{agent_slug} <task>",
                    severity="info",
                )
            )
            return

        available = [slug for slug, _ in list_available_agents()]
        if agent_slug not in available:
            hint = f"Available: {', '.join(available)}" if available else "No agents found."
            self._mount_in_contents(
                SystemNote(f"Unknown agent: @{agent_slug}. {hint}", severity="error")
            )
            return

        self._ctrl.launch_sub_agent(agent_slug, task, os.getcwd() + "/")

    async def _handle_skill_shortcut(self, raw: str) -> None:
        """Handle '#<skill-name> [message]' — load skill guidance and send as enriched prompt."""
        import re
        from pathlib import Path
        from aia.context.loader import load_named_skill, list_available_skills

        match = re.match(r"^#([a-zA-Z0-9][a-zA-Z0-9_-]*)\s*(.*)", raw, re.DOTALL)
        if not match:
            self._mount_in_contents(SystemNote("Usage: #skill-name [message]", severity="info"))
            return

        skill_slug = match.group(1).lower()
        user_message = match.group(2).strip()

        try:
            skill = load_named_skill(skill_slug)
        except ValueError:
            available = [s.slug for s in list_available_skills() if s.slug]
            hint = f"Available: {', '.join(available)}" if available else "No skills found."
            self._mount_in_contents(
                SystemNote(f"Unknown skill: #{skill_slug}. {hint}", severity="error")
            )
            return

        # Read the skill content (strip frontmatter, same as use_skill tool)
        skill_content = ""
        if skill.source_file:
            try:
                raw_content = Path(skill.source_file).read_text()
                if raw_content.startswith("---"):
                    parts = raw_content.split("---", 2)
                    skill_content = parts[2].strip() if len(parts) >= 3 else raw_content
                else:
                    skill_content = raw_content
            except Exception as exc:
                self._mount_in_contents(
                    SystemNote(f"Error loading skill '{skill_slug}': {exc}", severity="error")
                )
                return

        if not skill_content:
            self._mount_in_contents(
                SystemNote(f"Skill '{skill_slug}' has no content.", severity="error")
            )
            return

        skill_label = skill.name or skill_slug
        prompt = f"[Skill: {skill_label}]\n{skill_content}"
        if user_message:
            prompt = f"{prompt}\n\n{user_message}"

        self.turn = "agent"
        self._ctrl.send(prompt, cwd=os.getcwd() + "/")

    async def _handle_session_new(self, agent_slug: str | None) -> None:
        import re
        from aia.context.loader import list_available_agents

        if agent_slug is not None:
            if not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9-]*$", agent_slug):
                self._mount_in_contents(
                    SystemNote(
                        f"Invalid agent name: {agent_slug!r}. Must start with a letter or digit.",
                        severity="error",
                    )
                )
                return
            available = [slug for slug, _ in list_available_agents()]
            if agent_slug not in available:
                hint = f"Available: {', '.join(available)}" if available else "No agents found."
                self._mount_in_contents(
                    SystemNote(f"Unknown agent: {agent_slug!r}. {hint}", severity="error")
                )
                return

        try:
            name = await self._ctrl.new_session(agent_name=agent_slug)
        except Exception as exc:
            self._mount_in_contents(
                SystemNote(f"Failed to create session: {exc}", severity="error")
            )
            return

        self._save_current_view()
        self._active_session_name = name

        label = f" with @{agent_slug}" if agent_slug else ""
        self._mount_in_contents(
            SystemNote(f"New session started{label}: {name}", severity="success")
        )
        status = self.query_one("#status-bar", StatusBar)
        status.update_session(agent_slug or "prime", self._ctrl.model_id)
        status.update_session_name(name)

    def _handle_session_rename(self, new_name: str) -> None:
        ok, err = self._ctrl.rename_session(new_name)
        if ok:
            self._mount_in_contents(
                SystemNote(f"Session renamed to {new_name}", severity="success")
            )
            status = self.query_one("#status-bar", StatusBar)
            status.update_session_name(new_name)
        else:
            self._mount_in_contents(SystemNote(f"Rename failed: {err}", severity="error"))

    def _handle_session_close(self, name: str) -> None:
        ok, err = self._ctrl.close_session(name)
        if ok:
            self._mount_in_contents(SystemNote(f"Session {name} closed.", severity="success"))
        elif err == "active":
            self._mount_in_contents(
                SystemNote(
                    "Cannot close the active session. Switch first with /sessions.",
                    severity="error",
                )
            )
        else:
            self._mount_in_contents(SystemNote(f"No session named {name!r}.", severity="error"))

    async def _show_system_markdown(self, content: str) -> None:
        """Mount an AgentResponse pre-loaded with *content* (no streaming)."""
        response = AgentResponse()
        contents = self.query_one("#contents")
        await contents.mount(response)
        response.init_stream()
        await response.stream_token(content)
        await response.finish_stream()

    def on_mount(self) -> None:
        self.query_one("#chat-input", ChatTextArea).focus()

    _PHASES = ["Working", "Analyzing", "Thinking", "Processing", "Reasoning"]
    _FOOTER_DEFAULT = "/help for commands  •  /exit to quit"

    def watch_turn(self, turn: str | None) -> None:
        """Disable/enable the chat input in sync with the turn state."""
        try:
            footer = self.query_one("#footer-hint", Label)
            if turn == "agent":
                phase = random.choice(self._PHASES)
                footer.update(
                    f"[green]●[/green] [blink]{phase}...[/blink]  [#666666]•  esc to stop[/#666666]"
                )
                footer.add_class("-thinking")
            else:
                footer.remove_class("-thinking")
                footer.update(self._FOOTER_DEFAULT)
        except Exception:
            pass
        try:
            chat = self.query_one("#chat-input", ChatTextArea)
            chat.disabled = turn in ("agent", "init")
            if turn == "agent":
                # Only grab focus if no ConfirmWidget is waiting for input.
                if not self.query(ConfirmWidget):
                    self.focus()  # hold focus on Conversation so ESC binding stays active
            elif turn is None:
                chat.focus()
        except Exception:
            pass  # Widget may not be mounted yet during startup.

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "cancel_turn":
            return self.turn == "agent"
        return True

    def action_cancel_turn(self) -> None:
        if self._ctrl:
            self._ctrl.cancel_turn()

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------

    @on(SessionReady)
    def on_session_ready(self, event: SessionReady) -> None:
        status = self.query_one("#status-bar", StatusBar)
        status.update_session(event.agent_name or "prime", event.model_id)
        name = self._ctrl.foreground_session_name()
        status.update_session_name(name)
        status.update_yolo(self._ctrl._yolo)
        if not self._active_session_name:
            self._active_session_name = name
        self.turn = None

    @on(SessionFailed)
    def on_session_failed(self, event: SessionFailed) -> None:
        self._outcome = "init_failed"
        self._mount_in_contents(SystemNote(f"Session failed: {event.reason}", severity="error"))

    # ------------------------------------------------------------------
    # Turn lifecycle
    # ------------------------------------------------------------------

    @on(TurnStarted)
    async def on_turn_started(self, event: TurnStarted) -> None:
        if self._current_response is not None:
            await self._current_response.finish_stream()
            self._current_response = None
        self._current_thinking = None
        self._current_tool = None
        contents = self.query_one("#contents")
        await contents.mount(UserMessage(event.prompt))
        self._track_widget(contents.children[-1])
        response = AgentResponse()
        await contents.mount(response)
        self._track_widget(response)
        response.init_stream()
        self._current_response = response

    @on(TurnComplete)
    async def on_turn_complete(self, event: TurnComplete) -> None:
        if self._current_response is not None:
            await self._current_response.finish_stream()
            self._current_response = None
        self._current_thinking = None
        self._current_tool = None
        self.turn = None

    @on(TurnFailed)
    async def on_turn_failed(self, event: TurnFailed) -> None:
        if self._current_response is not None:
            await self._current_response.finish_stream()
            self._current_response = None
        self._current_thinking = None
        self._current_tool = None
        self.turn = None
        if event.error == "Cancelled.":
            self._mount_in_contents(SystemNote("Turn cancelled.", severity="info"))
        else:
            self._mount_in_contents(SystemNote(f"Error: {event.error}", severity="error"))

    # ------------------------------------------------------------------
    # Streaming content
    # ------------------------------------------------------------------

    @on(TokenReceived)
    async def on_token_received(self, event: TokenReceived) -> None:
        if self._current_response is not None:
            await self._current_response.stream_token(event.content)

    @on(ThinkingReceived)
    async def on_thinking_received(self, event: ThinkingReceived) -> None:
        if self._current_thinking is None:
            block = ThinkingBlock()
            await self.query_one("#contents").mount(block)
            self._track_widget(block)
            self._current_thinking = block
        self._current_thinking.append_thinking(event.content)

    # ------------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------------

    @on(ToolStarted)
    async def on_tool_started(self, event: ToolStarted) -> None:
        step = ToolStep(event.tool_name, event.label)
        await self.query_one("#contents").mount(step)
        self._track_widget(step)
        self._current_tool = step

    @on(ToolFinished)
    async def on_tool_finished(self, event: ToolFinished) -> None:
        if self._current_tool is not None:
            if event.success:
                self._current_tool.remove()
            else:
                self._current_tool.finish(success=False)
            self._current_tool = None
        path_suffix = f" — {event.path}" if event.path else ""
        if event.success:
            note = SystemNote(f"{event.label} completed{path_suffix}", severity="success")
        else:
            note = SystemNote(f"{event.label} failed{path_suffix}", severity="error")
        contents = self.query_one("#contents")
        await contents.mount(note)
        self._track_widget(note)
        self.query_one("#window", VerticalScroll).scroll_end(animate=False)

    # ------------------------------------------------------------------
    # Permissions
    # ------------------------------------------------------------------

    @on(PermissionRequired)
    async def on_permission_required(self, event: PermissionRequired) -> None:
        try:
            if self._current_tool is not None:
                self._current_tool.remove()
                self._current_tool = None
            widget = ConfirmWidget(
                future=event.future,
                tool_name=event.tool_name,
                path=event.path,
                args=event.args,
                ctrl=self._ctrl,
            )
            await self.query_one("#contents").mount(widget)
            self._track_widget(widget)
            self.query_one("#window", VerticalScroll).scroll_end(animate=False)
            widget.focus()
            _log.debug("ConfirmWidget mounted and focused for tool=%s", event.tool_name)
        except Exception:
            _log.exception("on_permission_required failed — denying tool call")
            if not event.future.done():
                event.future.get_loop().call_soon_threadsafe(event.future.set_result, False)

    # ------------------------------------------------------------------
    # Usage
    # ------------------------------------------------------------------

    @on(UsageUpdated)
    def on_usage_updated(self, event: UsageUpdated) -> None:
        self.query_one("#status-bar", StatusBar).update_usage(
            event.input_tokens, event.context_window
        )

    # ------------------------------------------------------------------
    # Directory
    # ------------------------------------------------------------------

    @on(DirectoryDenied)
    def on_directory_denied(self, event: DirectoryDenied) -> None:
        self._mount_in_contents(
            SystemNote(f"Directory access denied: {event.path}", severity="error")
        )

    # ------------------------------------------------------------------
    # Sub-sessions
    # ------------------------------------------------------------------

    @on(SubSessionStarted)
    def on_sub_session_started(self, event: SubSessionStarted) -> None:
        self._mount_in_contents(
            SystemNote(f"@{event.name} running in background…", severity="info")
        )

    @on(SubSessionComplete)
    async def on_sub_session_complete(self, event: SubSessionComplete) -> None:
        self._mount_in_contents(SystemNote(f"@{event.name} finished", severity="success"))
        if event.output:
            await self._show_system_markdown(event.output)

    @on(SubSessionFailed)
    def on_sub_session_failed(self, event: SubSessionFailed) -> None:
        self._mount_in_contents(
            SystemNote(f"@{event.name} failed: {event.error}", severity="error")
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _track_widget(self, widget: object) -> None:
        """Register *widget* as belonging to the active session."""
        if self._active_session_name:
            self._session_widgets.setdefault(self._active_session_name, []).append(widget)

    def _mount_in_contents(self, widget: object) -> None:
        """Schedule *widget* for mounting in ``#contents`` on the next tick, then scroll."""
        contents = self.query_one("#contents")
        session_name = self._active_session_name

        async def _mount_and_scroll() -> None:
            await contents.mount(widget)
            # Register with the active session's widget list.
            if session_name:
                bucket = self._session_widgets.setdefault(session_name, [])
                bucket.append(widget)
            try:
                self.query_one("#window", VerticalScroll).scroll_end(animate=False)
            except Exception:
                pass

        self.app.call_later(_mount_and_scroll)


# ---------------------------------------------------------------------------
# AiaApp
# ---------------------------------------------------------------------------


class AiaApp(App[str]):
    """Top-level Textual application."""

    CSS_PATH = "tui.tcss"
    THEME = "ansi-dark"

    BINDINGS: list[Binding] = []

    def __init__(self, ctrl: "SessionController") -> None:
        super().__init__(ansi_color=True)
        self._ctrl = ctrl

    def compose(self) -> ComposeResult:
        yield Conversation(self._ctrl)

    def on_mount(self) -> None:
        # Wire the message target to the Conversation widget so all
        # SessionController messages bubble up through it.
        conv = self.query_one(Conversation)
        self._ctrl._target = conv
        self._startup()

    @work
    async def _startup(self) -> None:
        conv = self.query_one(Conversation)
        contents = conv.query_one("#contents")
        await contents.mount(SplashWidget())
        cwd = os.getcwd() + "/"
        allowlist = self._ctrl._allowlist
        if allowlist is not None and not allowlist.is_allowed(cwd):
            loop = asyncio.get_running_loop()
            future: asyncio.Future[str] = loop.create_future()
            await contents.mount(DirectoryAccessWidget(cwd, future))
            result = await future
            if result == "yes":
                allowlist.allow(cwd, persist=False)
            elif result == "remember":
                allowlist.allow(cwd, persist=True)
            else:
                conv._outcome = "init_failed"
                self.exit("init_failed")
                return
        if allowlist is None or allowlist.is_allowed(cwd):
            contents.mount(SystemNote(f"Allowed directory: {cwd}", severity="success"))
        await self._ctrl.start()

    async def action_quit(self) -> None:
        outcome = getattr(self.query_one(Conversation), "_outcome", "success")
        self.exit(outcome)

    def get_theme_variable_defaults(self) -> dict[str, str]:
        return THEME
