# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

"""Mock LLM for testing without external dependencies."""

from typing import Any, List, Optional
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, AIMessage
from langchain_core.outputs import ChatResult, ChatGeneration
from langchain_core.callbacks import CallbackManagerForLLMRun


class MockChatModel(BaseChatModel):
    """
    Mock LLM that returns predefined responses for testing.

    Usage:
        mock_llm = MockChatModel()
        response = mock_llm.invoke([HumanMessage(content="Hello")])
        # Returns: "Hello! I'm a test assistant."
    """

    responses: dict = {
        "hello": "Hello! I'm a test assistant ready to help.",
        "python": "Python is a high-level programming language known for its simplicity.",
        "explain": "Let me explain: This is a detailed test explanation.",
        "list": "Here are the items:\n1. Item one\n2. Item two\n3. Item three",
        "error": "I encountered a test error.",
        "default": "I'm a mock AI assistant. This is a simulated response for testing.",
    }

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Generate a mock response based on input."""
        # Extract last message content
        last_msg = messages[-1].content.lower() if messages else ""

        # Choose response based on keywords
        response_text = self.responses["default"]
        for key, response in self.responses.items():
            if key in last_msg:
                response_text = response
                break

        # Create AI message
        message = AIMessage(content=response_text)
        generation = ChatGeneration(message=message)

        return ChatResult(generations=[generation])

    def bind_tools(self, tools, **kwargs):
        """Return self — mock ignores tool binding."""
        return self

    @property
    def _llm_type(self) -> str:
        """Return identifier for this LLM type."""
        return "mock"


class MockModelRouter:
    """Mock model router for testing."""

    def __init__(self, *args, **kwargs):
        self.current_model_id = "mock-model"

    def get_current_model(self, inference_config=None) -> BaseChatModel:
        return MockChatModel()

    def get_model(self, model_type: str = "default") -> BaseChatModel:
        return MockChatModel()

    def get_model_by_id(self, model_id: str, inference_config=None) -> BaseChatModel:
        return MockChatModel()

    def set_current_model(self, model_id: str) -> bool:
        self.current_model_id = model_id
        return True

    def list_available_models(self) -> list[str]:
        return ["mock-model (test)"]
