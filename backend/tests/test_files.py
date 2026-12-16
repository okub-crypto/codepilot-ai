"""Project file upload, context retrieval and diff application."""

from __future__ import annotations

from tests.helpers import auth_header, register_and_login


def _project(client, auth, name: str = "Demo") -> str:
    response = client.post(
        "/api/v1/projects",
        json={"name": name, "language": "python"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _upload(client, auth, project_id, name: str, content: bytes, mime="text/x-python"):
    return client.post(
        f"/api/v1/projects/{project_id}/files",
        files={"file": (name, content, mime)},
        headers=auth_header(auth["access"]),
    )


def test_upload_text_file_and_read_it_back(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)

    response = _upload(client, auth, project_id, "app.py", b"def main():\n    return 1\n")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["filename"] == "app.py"
    assert body["size_bytes"] > 0
    assert len(body["sha256"]) == 64

    detail = client.get(
        f"/api/v1/projects/{project_id}/files/{body['id']}",
        headers=auth_header(auth["access"]),
    )
    assert detail.status_code == 200
    assert "def main" in detail.json()["content"]


def test_upload_rejects_disallowed_extension(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)

    response = _upload(
        client, auth, project_id, "payload.exe", b"MZ\x90\x00", "application/octet-stream"
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"


def test_upload_rejects_binary_content(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)

    response = _upload(client, auth, project_id, "sneaky.py", b"abc\x00def")
    assert response.status_code == 415


def test_upload_rejects_oversized_file(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(settings, "MAX_UPLOAD_BYTES", 64)
    project_id = _project(client, auth)

    response = _upload(client, auth, project_id, "big.py", b"x" * 200)
    assert response.status_code == 413


def test_upload_rejects_empty_file(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)

    response = _upload(client, auth, project_id, "empty.py", b"")
    assert response.status_code == 400


def test_upload_strips_directory_from_filename(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)

    response = _upload(client, auth, project_id, "../../etc/passwd.py", b"print(1)")
    assert response.status_code == 201
    assert response.json()["filename"] == "passwd.py"


def test_cannot_upload_to_another_users_project(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)
    other = register_and_login(client)

    response = _upload(client, other, project_id, "x.py", b"print(1)")
    assert response.status_code == 404


def test_context_preview_ranks_relevant_files(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)
    _upload(client, auth, project_id, "auth.py", b"def login(user, password):\n    return token\n")
    _upload(client, auth, project_id, "styles.css", b"body { color: red }\n")

    response = client.get(
        f"/api/v1/projects/{project_id}/context?q=how%20does%20login%20work",
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    files = response.json()["files"]
    assert files
    assert files[0]["path"] == "auth.py"


def test_apply_diff_updates_the_stored_file(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)
    original = "def add(a, b):\n    return a + b\n"
    file_id = _upload(client, auth, project_id, "maths.py", original.encode()).json()["id"]

    diff = (
        "--- a/maths.py\n"
        "+++ b/maths.py\n"
        "@@ -1,2 +1,5 @@\n"
        " def add(a, b):\n"
        "     return a + b\n"
        "+\n"
        "+\n"
        "+def subtract(a, b):\n"
        "+    return a - b\n"
    )
    response = client.post(
        f"/api/v1/projects/{project_id}/files/{file_id}/apply-diff",
        json={"diff": diff},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200, response.text
    assert response.json()["applied"] is True

    detail = client.get(
        f"/api/v1/projects/{project_id}/files/{file_id}", headers=auth_header(auth["access"])
    ).json()
    assert "def subtract" in detail["content"]


def test_apply_diff_rejects_a_mismatched_patch(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)
    file_id = _upload(
        client, auth, project_id, "maths.py", b"def add(a, b):\n    return a + b\n"
    ).json()["id"]

    stale_diff = (
        "--- a/maths.py\n"
        "+++ b/maths.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a - b\n"
        "+    return a * b\n"
    )
    response = client.post(
        f"/api/v1/projects/{project_id}/files/{file_id}/apply-diff",
        json={"diff": stale_diff},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 400


def test_apply_diff_dry_run_does_not_write(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)
    file_id = _upload(
        client, auth, project_id, "maths.py", b"def add(a, b):\n    return a + b\n"
    ).json()["id"]

    diff = (
        "--- a/maths.py\n"
        "+++ b/maths.py\n"
        "@@ -1,2 +1,2 @@\n"
        " def add(a, b):\n"
        "-    return a + b\n"
        "+    return a + b  # sum\n"
    )
    response = client.post(
        f"/api/v1/projects/{project_id}/files/{file_id}/apply-diff",
        json={"diff": diff, "dry_run": True},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    assert response.json()["applied"] is False

    detail = client.get(
        f"/api/v1/projects/{project_id}/files/{file_id}", headers=auth_header(auth["access"])
    ).json()
    assert detail["content"] == "def add(a, b):\n    return a + b\n"


def test_delete_file(client, auth, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", tmp_path)
    project_id = _project(client, auth)
    file_id = _upload(client, auth, project_id, "a.py", b"print(1)").json()["id"]

    response = client.delete(
        f"/api/v1/projects/{project_id}/files/{file_id}", headers=auth_header(auth["access"])
    )
    assert response.status_code == 204
    listed = client.get(
        f"/api/v1/projects/{project_id}/files", headers=auth_header(auth["access"])
    ).json()
    assert listed == []
