# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""ModelsModal — /models command overlay for the TUI."""

from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Label, OptionList
from textual.widgets.option_list import Option

from aia.ui.colors import PRIMARY
from aia.ui.widgets.configure_services import ConfigureServicesWidget


def _service_label(service: str) -> str:
    """Human-readable service group label."""
    _MAP = {
        "google": "Google Gemini",
        "ollama": "Ollama (Local)",
        "openai": "OpenAI",
        "anthropic": "Anthropic Claude",
        "openrouter": "Openrouter",
    }
    return _MAP.get(service.lower(), service.title())


def _build_option_prompt(model: dict, active_id: str) -> Text:
    """Build a Rich Text prompt for one model option row."""
    is_active = model["id"] == active_id
    is_available = model["available"]

    t = Text()
    if is_active:
        t.append("✓ ", style=f"bold {PRIMARY}")
    else:
        t.append("  ")

    name_style = "bold" if is_active else ("dim" if not is_available else "")
    t.append(f"{model['name']:<26}", style=name_style)

    if model.get("description"):
        desc_style = "dim"
        t.append(f"  {model['description']}", style=desc_style)

    if not is_available:
        t.append("  [no key]", style="dim red")

    return t


class ModelsModal(Screen[str | None]):
    """Full-screen model picker overlay.

    Dismisses with the selected model ID (str) or None if cancelled.
    Unavailable models (no API key/URL) are shown but disabled.
    If no models are configured at all, the configure-services panel is shown.
    """

    BINDINGS = [
        Binding("escape", "dismiss_none", "Close", show=False),
    ]

    DEFAULT_CSS = """
    ModelsModal {
        background: transparent;
    }
    ModelsModal > Vertical {
        width: 1fr;
        height: 1fr;
        background: transparent;
    }
    ModelsModal #models-section-label {
        padding: 1 2 1 2;
        color: $aia-primary;
    }
    ModelsModal #models-body {
        height: 1fr;
        padding: 0 2;
    }
    ModelsModal #models-configure {
        height: 1fr;
        padding: 1 2;
        scrollbar-size: 0 0;
    }
    ModelsModal OptionList {
        background: transparent;
        border: none;
        height: 1fr;
        scrollbar-size: 0 0;
        outline: none;
    }
    ModelsModal OptionList:focus {
        background: transparent;
        background-tint: transparent;
        border: none;
        outline: none;
    }
    ModelsModal OptionList > .option-list--option {
        padding: 0 1;
    }
    ModelsModal OptionList > .option-list--option-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    ModelsModal OptionList:focus > .option-list--option-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    ModelsModal OptionList > .option-list--option-hover {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    ModelsModal OptionList > .option-list--option-hover-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    ModelsModal OptionList:focus > .option-list--option-hover-highlighted {
        background: $aia-modal-boost;
        color: $text;
        text-style: none;
    }
    ModelsModal #models-footer {
        padding: 0 2 1 2;
        color: $text-muted;
    }
    """

    def __init__(self, models: list[dict]) -> None:
        super().__init__()
        # Only keep models from providers that have at least one available model
        configured_services = {m["service"] for m in models if m["available"]}
        self._models = [m for m in models if m["service"] in configured_services]
        self._has_models = bool(self._models)
        # index into _selectable_ids for quick lookup
        self._selectable_ids: list[str] = []

    def compose(self) -> ComposeResult:
        with Vertical():
            if not self._has_models:
                # No models configured — show setup guidance
                yield Label("MODELS", id="models-section-label")
                with VerticalScroll(id="models-configure"):
                    yield ConfigureServicesWidget(show_intro=True, id="models-configure-content")
            else:
                yield Label("MODELS", id="models-section-label")
                with VerticalScroll(id="models-body"):
                    yield self._build_option_list()

            if self._has_models:
                yield Label(
                    "↑↓ scroll  •  enter  select  •  esc  close",
                    id="models-footer",
                )
            else:
                yield Label("↑↓ scroll  •  esc  close", id="models-footer")

    def _build_option_list(self) -> OptionList:
        """Build the OptionList with service-grouped model entries."""
        active_id = next((m["id"] for m in self._models if m["active"]), "")
        options: list = []
        self._selectable_ids = []

        # Group by service preserving order
        seen_services: list[str] = []
        groups: dict[str, list[dict]] = {}
        for m in self._models:
            svc = m["service"]
            if svc not in seen_services:
                seen_services.append(svc)
                groups[svc] = []
            groups[svc].append(m)

        first_group = True
        for svc in seen_services:
            if not first_group:
                # Visual spacer between service groups (disabled, non-selectable)
                options.append(Option(Text(""), id=f"__sep__{svc}", disabled=True))
            first_group = False

            svc_text = Text(_service_label(svc), style="bold white")
            options.append(Option(svc_text, id=f"__svc__{svc}", disabled=True))

            for model in groups[svc]:
                prompt = _build_option_prompt(model, active_id)
                options.append(
                    Option(
                        prompt,
                        id=model["id"],
                        disabled=not model["available"],
                    )
                )
                if model["available"]:
                    self._selectable_ids.append(model["id"])

        return OptionList(*options, id="models-list")

    def on_mount(self) -> None:
        if self._has_models:
            try:
                option_list = self.query_one("#models-list", OptionList)
                # Highlight the currently active model
                active_id = next((m["id"] for m in self._models if m["active"]), None)
                if active_id:
                    for i, opt in enumerate(option_list._options):
                        if getattr(opt, "id", None) == active_id:
                            option_list.highlighted = i
                            break
                option_list.focus()
            except Exception:
                pass

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        """Dismiss with the selected model ID."""
        option_id = event.option_id
        # Ignore service-header and separator pseudo-options
        if (
            option_id
            and not option_id.startswith("__svc__")
            and not option_id.startswith("__sep__")
        ):
            self.dismiss(option_id)

    def action_dismiss_none(self) -> None:
        self.dismiss(None)
