# Copyright 2026 Sofcase, LLC. All Rights Reserved.
# Licensed under the terms of the LICENSE file in the project root.

import uuid
import pytest
from aia.config.defaults import ProviderCredentials
from aia.context.schema import AgentConfig
from aia.core.engine import TurnRequest
from aia.core.engine.langgraph import LangGraphEngine
from aia.core.events import EventBus
from tests.mocks.mock_llm import MockModelRouter


@pytest.fixture
def mock_router():
    return MockModelRouter()


@pytest.fixture
def agent_config():
    return AgentConfig(
        context_text="",
    )


@pytest.fixture
def engine(mock_router, agent_config):
    return LangGraphEngine(
        router=mock_router,
        config=agent_config,
        yolo=False,
        creds=ProviderCredentials(),
        depth=1,
        bus=EventBus(),
    )


def test_run_returns_final_output(engine):
    """Single-shot run returns a non-empty final_output."""
    result = engine.run(TurnRequest(task="Hello"), thread_id=str(uuid.uuid4()))
    assert result.state.get("final_output")
    assert isinstance(result.state["final_output"], str)


def test_stable_thread_id_accumulates_messages(engine):
    """Turns sharing a thread_id accumulate messages in MemorySaver."""
    tid = str(uuid.uuid4())

    engine.run(TurnRequest(task="Hello"), thread_id=tid)
    result2 = engine.run(TurnRequest(task="Explain Python"), thread_id=tid)

    # After two turns the messages list must contain at least 4 entries
    # (user + assistant for each turn, accumulated via add_messages).
    messages = result2.state.get("messages", [])
    assert len(messages) >= 4
    types = [m.type for m in messages]
    assert types.count("human") >= 2
    assert types.count("ai") >= 2


def test_no_thread_id_produces_independent_results(engine):
    """Calls with distinct thread_ids are isolated — each starts fresh."""
    tid1, tid2 = str(uuid.uuid4()), str(uuid.uuid4())
    result1 = engine.run(TurnRequest(task="Hello"), thread_id=tid1)
    result2 = engine.run(TurnRequest(task="Hello"), thread_id=tid2)

    assert result1.state.get("final_output")
    assert result2.state.get("final_output")
    # Each independent thread seeded exactly one user message
    assert len(result1.state.get("messages", [])) == 2  # user + assistant
    assert len(result2.state.get("messages", [])) == 2


def test_new_thread_id_resets_history(engine):
    """Replacing the thread_id (simulating /clear) starts a fresh conversation."""
    tid1 = str(uuid.uuid4())
    engine.run(TurnRequest(task="Hello"), thread_id=tid1)
    engine.run(TurnRequest(task="How are you?"), thread_id=tid1)

    # Simulate /clear by switching to a new thread_id
    tid2 = str(uuid.uuid4())
    result = engine.run(TurnRequest(task="Hello again"), thread_id=tid2)

    # New thread has only the single seeded turn
    messages = result.state.get("messages", [])
    assert len(messages) == 2  # one user + one assistant
