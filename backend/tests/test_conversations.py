"""Conversation CRUD, ownership isolation and message persistence."""

from __future__ import annotations

from tests.helpers import auth_header, register_and_login


def _create(client, auth, **overrides):
    payload = {"title": None, **overrides}
    response = client.post(
        "/api/v1/conversations", json=payload, headers=auth_header(auth["access"])
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_and_fetch_conversation(client, auth):
    created = _create(client, auth)
    assert created["title"] == "New chat"
    assert created["model"]

    fetched = client.get(
        f"/api/v1/conversations/{created['id']}", headers=auth_header(auth["access"])
    )
    assert fetched.status_code == 200
    assert fetched.json()["messages"] == []


def test_conversations_require_auth(client):
    assert client.get("/api/v1/conversations").status_code == 401


def test_list_conversations_is_scoped_to_the_user(client, auth):
    _create(client, auth)
    other = register_and_login(client)

    mine = client.get("/api/v1/conversations", headers=auth_header(auth["access"]))
    theirs = client.get("/api/v1/conversations", headers=auth_header(other["access"]))

    assert len(mine.json()) == 1
    assert theirs.json() == []


def test_other_users_conversation_is_not_found(client, auth):
    created = _create(client, auth)
    other = register_and_login(client)

    response = client.get(
        f"/api/v1/conversations/{created['id']}", headers=auth_header(other["access"])
    )
    # 404 rather than 403: the API must not confirm the ID exists.
    assert response.status_code == 404


def test_send_message_persists_both_turns_and_titles_the_chat(client, auth, fake_provider):
    conversation = _create(client, auth)
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "How do I reverse a list in Python?"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["user_message"]["role"] == "user"
    assert body["assistant_message"]["role"] == "assistant"
    assert body["assistant_message"]["content"] == fake_provider.reply
    assert body["usage"]["total_tokens"] == 30

    detail = client.get(
        f"/api/v1/conversations/{conversation['id']}", headers=auth_header(auth["access"])
    ).json()
    assert len(detail["messages"]) == 2
    assert detail["title"].startswith("How do I reverse")


def test_history_is_sent_to_the_provider_on_later_turns(client, auth, fake_provider):
    conversation = _create(client, auth)
    headers = auth_header(auth["access"])

    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "first question"},
        headers=headers,
    )
    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "second question"},
        headers=headers,
    )

    second_call = fake_provider.calls[-1]
    contents = [message.content for message in second_call]
    assert "first question" in contents
    assert fake_provider.reply in contents
    assert contents[-1] == "second question"


def test_regenerate_replaces_the_last_reply(client, auth, fake_provider):
    conversation = _create(client, auth)
    headers = auth_header(auth["access"])

    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "hello"},
        headers=headers,
    )
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "hello", "regenerate": True},
        headers=headers,
    )
    assert response.status_code == 200

    detail = client.get(
        f"/api/v1/conversations/{conversation['id']}", headers=headers
    ).json()
    assistant_messages = [m for m in detail["messages"] if m["role"] == "assistant"]
    assert len(assistant_messages) == 1


def test_rename_and_archive(client, auth):
    conversation = _create(client, auth)
    headers = auth_header(auth["access"])

    renamed = client.patch(
        f"/api/v1/conversations/{conversation['id']}",
        json={"title": "Refactor plan"},
        headers=headers,
    )
    assert renamed.json()["title"] == "Refactor plan"

    client.patch(
        f"/api/v1/conversations/{conversation['id']}", json={"archived": True}, headers=headers
    )
    listed = client.get("/api/v1/conversations", headers=headers).json()
    assert listed == []
    with_archived = client.get(
        "/api/v1/conversations?include_archived=true", headers=headers
    ).json()
    assert len(with_archived) == 1


def test_delete_conversation_removes_messages(client, auth, fake_provider):
    conversation = _create(client, auth)
    headers = auth_header(auth["access"])
    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "hi"},
        headers=headers,
    )

    assert (
        client.delete(
            f"/api/v1/conversations/{conversation['id']}", headers=headers
        ).status_code
        == 204
    )
    assert (
        client.get(f"/api/v1/conversations/{conversation['id']}", headers=headers).status_code
        == 404
    )


def test_search_matches_message_content(client, auth, fake_provider):
    conversation = _create(client, auth)
    headers = auth_header(auth["access"])
    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "explain quicksort partitioning"},
        headers=headers,
    )

    found = client.get("/api/v1/conversations?search=quicksort", headers=headers).json()
    assert len(found) == 1


def test_task_mode_reaches_the_system_prompt(client, auth, fake_provider):
    conversation = _create(client, auth)
    client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "review this", "task": "review"},
        headers=auth_header(auth["access"]),
    )
    system_prompt = fake_provider.calls[-1][0].content
    assert "review the provided code" in system_prompt.lower()


def test_blank_message_rejected(client, auth):
    conversation = _create(client, auth)
    response = client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "   "},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 422
