# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Core exceptions for aia CLI."""


class ToolUnsupportedError(Exception):
    """Raised when a model does not support tool use.

    aia CLI requires tool use to function. This exception is raised at graph
    construction time and during model switches so callers can surface a clear
    message and prevent the agent from running in a degraded state.
    """

    def __init__(self, model_id: str) -> None:
        self.model_id = model_id
        super().__init__(
            f"Model '{model_id}' does not support tool use. "
            "aia CLI requires tool use to function. "
            "Please select a model that supports tool calling."
        )
