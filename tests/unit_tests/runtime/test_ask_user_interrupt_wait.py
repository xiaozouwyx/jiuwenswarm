# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.

"""Ask-user interrupts park the stream as an idle user wait."""

from __future__ import annotations

import pytest

from jiuwenswarm.runtime.events import RuntimeEvent
from jiuwenswarm.runtime.interaction import interaction_ids
from jiuwenswarm.runtime.session import (
    RuntimeSessionCoordinator,
    SessionPersistencePolicy,
    SessionWorkKind,
)
from jiuwenswarm.runtime.session.model import (
    ExecutionWaitKind,
    SessionExecutionState,
)

pytestmark = pytest.mark.unit


def _question_event(payload: dict) -> RuntimeEvent:
    return RuntimeEvent(
        request_id="original",
        channel_id="web",
        session_id="session-a",
        payload={"event_type": "chat.ask_user_question", "request_id": "question-1", **payload},
    )


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"plan_approval_kind": "plan_approval", "source": "confirm_interrupt"}, True),
        ({"source": "ask_user_interrupt", "interrupt_id": "intr-1", "kind": "ask_user"}, True),
        ({"source": "ask_user_interrupt", "interrupt_id": " "}, False),
        ({"source": "ask_user_interrupt"}, False),
        ({"source": "permission_interrupt", "interrupt_id": "intr-1"}, False),
        ({"source": "confirm_interrupt", "interrupt_id": "intr-1"},
         False),
        ({"source": "confirm_interrupt", "plan_approval_kind": "other"}, False),
    ],
)
def test_waits_for_user_input_matches_plan_and_ask_user(payload: dict, expected: bool) -> None:
    assert _question_event(payload).waits_for_user_input is expected


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "expected_wait"),
    [
        (
            {"source": "ask_user_interrupt", "interrupt_id": "intr-1", "kind": "ask_user"},
            ExecutionWaitKind.USER_INPUT,
        ),
        (
            {"source": "permission_interrupt", "interrupt_id": "intr-1"},
            None,
        ),
    ],
)
async def test_question_wait_kind_on_parked_chat_stream(
    payload: dict, expected_wait: ExecutionWaitKind | None,
) -> None:
    coordinator = RuntimeSessionCoordinator()
    await coordinator.register_session(
        "session-a", "process", SessionPersistencePolicy.PERSISTENT
    )
    event = _question_event(payload)

    async def original():
        yield event

    stream = coordinator.run_stream(
        "session-a",
        "original",
        SessionWorkKind.CHAT_STREAM,
        original,
        interaction_ids=interaction_ids,
    )
    assert [item async for item in stream] == [event]

    snapshot = coordinator.snapshot_session("session-a")
    assert snapshot is not None
    parent = snapshot.executions[0]
    assert parent.state is SessionExecutionState.WAITING_FOR_CONTROL
    assert parent.wait_kind is expected_wait
    await coordinator.close()
