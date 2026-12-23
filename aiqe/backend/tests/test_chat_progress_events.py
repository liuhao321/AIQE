import pytest

from agentscope.event import (
    ModelCallEndEvent,
    ModelCallStartEvent,
    ToolCallStartEvent,
    ToolResultEndEvent,
)

from app.modules.chat.service import _progress_event


def test_model_events_map_to_phase() -> None:
    names: dict[str, str] = {}
    start = _progress_event(
        ModelCallStartEvent(reply_id="r", model_name="MiniMax"), names
    )
    assert start == {"type": "model", "phase": "start"}
    end = _progress_event(
        ModelCallEndEvent(reply_id="r", input_tokens=1, output_tokens=2), names
    )
    assert end == {"type": "model", "phase": "end"}


def test_tool_start_records_name() -> None:
    names: dict[str, str] = {}
    payload = _progress_event(
        ToolCallStartEvent(reply_id="r", tool_call_id="t1", tool_call_name="Bash"),
        names,
    )
    assert payload == {
        "type": "tool",
        "phase": "start",
        "id": "t1",
        "name": "Bash",
    }
    assert names["t1"] == "Bash"


def test_tool_end_carries_name_and_state() -> None:
    names: dict[str, str] = {"t1": "Bash"}
    payload = _progress_event(
        ToolResultEndEvent(reply_id="r", tool_call_id="t1", state="success"),
        names,
    )
    assert payload is not None
    assert payload["type"] == "tool"
    assert payload["phase"] == "end"
    assert payload["id"] == "t1"
    assert payload["name"] == "Bash"
    assert payload["state"] == "success"


def test_non_progress_event_returns_none() -> None:
    assert _progress_event(object(), {}) is None
