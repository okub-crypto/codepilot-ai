"""Server-Sent Events streaming, cancellation and partial persistence."""

from __future__ import annotations

import json
import uuid

import pytest

from app.db.session import get_session_factory
from app.models.conversation import Conversation
from app.models.enums import MessageRole
from app.models.user import User
from app.services.chat import prepare_turn, stream_turn
from app.services.conversations import ConversationService
from app.services.llm.base import estimate_tokens
from app.services.llm.prompts import AssistTask
from tests.helpers import auth_header


def parse_sse(text: str) -> list[tuple[str, dict]]:
    """Parse an SSE body into (event, data) pairs."""
    events: list[tuple[str, dict]] = []
    for block in text.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.split("\n"):
            if line.startswith("event: "):
                event_name = line[len("event: ") :]
            elif line.startswith("data: "):
                data_lines.append(line[len("data: ") :])
        if data_lines:
            events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def _conversation(client, auth) -> str:
    response = client.post("/api/v1/conversations", json={}, headers=auth_header(auth["access"]))
    assert response.status_code == 201
    return response.json()["id"]


def test_stream_emits_meta_deltas_usage_and_done(client, auth, fake_provider):
    fake_provider.chunks = ["Hello", " ", "world"]
    conversation_id = _conversation(client, auth)

    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={"content": "say hi"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert "delta" in names
    assert names[-2] == "usage"
    assert names[-1] == "done"

    text = "".join(data["text"] for name, data in events if name == "delta")
    assert text == "Hello world"


def test_streamed_reply_is_persisted(client, auth, fake_provider):
    fake_provider.chunks = ["Persisted", " reply"]
    conversation_id = _conversation(client, auth)

    client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={"content": "hello"},
        headers=auth_header(auth["access"]),
    )

    detail = client.get(
        f"/api/v1/conversations/{conversation_id}", headers=auth_header(auth["access"])
    ).json()
    roles = [m["role"] for m in detail["messages"]]
    assert roles == ["user", "assistant"]
    assert detail["messages"][1]["content"] == "Persisted reply"


def test_stream_records_usage(client, auth, fake_provider):
    conversation_id = _conversation(client, auth)
    client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={"content": "hello"},
        headers=auth_header(auth["access"]),
    )
    usage = client.get("/api/v1/usage", headers=auth_header(auth["access"])).json()
    assert usage["requests"] >= 1
    assert usage["total_tokens"] > 0


def test_stream_error_frame_when_provider_fails(client, auth, fake_provider):
    fake_provider.fail_with = "boom"
    conversation_id = _conversation(client, auth)

    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={"content": "hello"},
        headers=auth_header(auth["access"]),
    )
    events = parse_sse(response.text)
    error_events = [data for name, data in events if name == "error"]
    assert error_events
    assert error_events[0]["code"] == "provider_error"


def test_stream_requires_auth(client, auth):
    conversation_id = _conversation(client, auth)
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={"content": "hello"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_client_disconnect_persists_partial_reply(client, auth, fake_provider):
    """A cancelled stream must still save what the user already paid for."""
    fake_provider.chunks = ["part one ", "part two ", "part three"]
    conversation_id = uuid.UUID(_conversation(client, auth))

    factory = get_session_factory()
    async with factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        user = await session.get(User, uuid.UUID(auth["user"]["id"]))
        await ConversationService(session).append_message(
            conversation, role=MessageRole.USER, content="long answer please"
        )
        prepared = await prepare_turn(
            session,
            conversation=conversation,
            user=user,
            content="long answer please",
            task=AssistTask.CHAT,
            model="fake-model",
            use_project_context=False,
        )

    calls = {"count": 0}

    async def is_disconnected() -> bool:
        # Disconnect after the first delta has been consumed.
        calls["count"] += 1
        return calls["count"] > 1

    frames = []
    async for frame in stream_turn(
        session_factory=factory,
        provider=fake_provider,
        prepared=prepared,
        user_id=uuid.UUID(auth["user"]["id"]),
        conversation_id=conversation_id,
        is_disconnected=is_disconnected,
    ):
        frames.append(frame)

    done = [json.loads(f.split("data: ", 1)[1]) for f in frames if f.startswith("event: done")]
    assert done and done[0]["cancelled"] is True

    async with factory() as session:
        conversation = await session.get(Conversation, conversation_id)
        messages = await ConversationService(session).messages(conversation)
    assistant = [m for m in messages if m.role == MessageRole.ASSISTANT]
    assert len(assistant) == 1
    assert assistant[0].content == "part one "
    assert assistant[0].finish_reason == "cancelled"


def test_regenerate_does_not_duplicate_the_prompt(client, auth, fake_provider):
    """Regression: regenerating appended the prompt a second time, so the chat
    showed the question twice and burned budget on a duplicate turn."""
    conversation_id = _conversation(client, auth)
    payload = {"content": "say hi", "task": "chat"}
    headers = auth_header(auth["access"])

    client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream", json=payload, headers=headers
    )
    client.post(
        f"/api/v1/conversations/{conversation_id}/messages/stream",
        json={**payload, "regenerate": True},
        headers=headers,
    )

    detail = client.get(f"/api/v1/conversations/{conversation_id}", headers=headers).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]


def test_history_is_trimmed_to_the_configured_budget(client, auth, fake_provider, settings):
    """Regression: history was only trimmed to the context window, so long
    conversations exceeded a provider's per-request token cap and every later
    turn failed with 413."""
    settings.LLM_HISTORY_TOKEN_BUDGET = 400
    conversation_id = _conversation(client, auth)
    headers = auth_header(auth["access"])

    for _ in range(6):
        client.post(
            f"/api/v1/conversations/{conversation_id}/messages/stream",
            json={"content": "z" * 400, "task": "chat"},
            headers=headers,
        )

    sent = fake_provider.stream_calls[-1]
    history = sent[1:]  # sent[0] is the system prompt
    assert len(history) < 12
    assert any("omitted" in message.content for message in history)
    assert sum(estimate_tokens(message.content) for message in history) <= 400
