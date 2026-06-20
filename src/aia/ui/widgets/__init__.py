# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Phase 3 UI widgets.

All widgets live in this sub-package. They are pure Textual Widgets with no
imports from aia.core.  Communication with the backend flows exclusively
through Textual Messages defined in aia.ui.messages.
"""

from aia.ui.widgets.agent_response import AgentResponse
from aia.ui.widgets.agents_modal import AgentsModal
from aia.ui.widgets.configure_services import ConfigureServicesWidget
from aia.ui.widgets.confirm_widget import ConfirmWidget
from aia.ui.widgets.directory_access_widget import DirectoryAccessWidget
from aia.ui.widgets.help_modal import HelpModal
from aia.ui.widgets.models_modal import ModelsModal
from aia.ui.widgets.sessions_modal import SessionsModal
from aia.ui.widgets.skills_modal import SkillsModal
from aia.ui.widgets.splash import SplashWidget
from aia.ui.widgets.status_bar import StatusBar
from aia.ui.widgets.system_note import SystemNote
from aia.ui.widgets.thinking_block import ThinkingBlock
from aia.ui.widgets.tool_step import ToolStep
from aia.ui.widgets.user_message import UserMessage

__all__ = [
    "AgentResponse",
    "AgentsModal",
    "ConfigureServicesWidget",
    "ConfirmWidget",
    "DirectoryAccessWidget",
    "HelpModal",
    "ModelsModal",
    "SessionsModal",
    "SkillsModal",
    "SplashWidget",
    "StatusBar",
    "SystemNote",
    "ThinkingBlock",
    "ToolStep",
    "UserMessage",
]
