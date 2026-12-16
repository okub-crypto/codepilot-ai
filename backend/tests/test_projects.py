"""Project and task CRUD with ownership isolation."""

from __future__ import annotations

from tests.helpers import auth_header, register_and_login


def _create(client, auth, name="CodePilot", **extra):
    response = client.post(
        "/api/v1/projects",
        json={"name": name, **extra},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_and_list_projects(client, auth):
    _create(client, auth, "Alpha")
    _create(client, auth, "Beta")

    listed = client.get("/api/v1/projects", headers=auth_header(auth["access"]))
    assert listed.status_code == 200
    names = {project["name"] for project in listed.json()}
    assert names == {"Alpha", "Beta"}


def test_project_defaults(client, auth):
    project = _create(client, auth)
    assert project["status"] == "planning"
    assert project["file_count"] == 0
    assert project["task_count"] == 0


def test_projects_require_auth(client):
    assert client.get("/api/v1/projects").status_code == 401


def test_projects_are_scoped_to_the_owner(client, auth):
    _create(client, auth)
    other = register_and_login(client)
    assert client.get("/api/v1/projects", headers=auth_header(other["access"])).json() == []


def test_other_users_project_is_not_found(client, auth):
    project = _create(client, auth)
    other = register_and_login(client)

    assert (
        client.get(
            f"/api/v1/projects/{project['id']}", headers=auth_header(other["access"])
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/projects/{project['id']}", headers=auth_header(other["access"])
        ).status_code
        == 404
    )


def test_update_project(client, auth):
    project = _create(client, auth)
    response = client.patch(
        f"/api/v1/projects/{project['id']}",
        json={"name": "Renamed", "status": "active", "language": "typescript"},
        headers=auth_header(auth["access"]),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Renamed"
    assert body["status"] == "active"
    assert body["language"] == "typescript"


def test_delete_project(client, auth):
    project = _create(client, auth)
    assert (
        client.delete(
            f"/api/v1/projects/{project['id']}", headers=auth_header(auth["access"])
        ).status_code
        == 204
    )
    assert (
        client.get(
            f"/api/v1/projects/{project['id']}", headers=auth_header(auth["access"])
        ).status_code
        == 404
    )


def test_search_projects(client, auth):
    _create(client, auth, "Payment service")
    _create(client, auth, "Design system")
    found = client.get(
        "/api/v1/projects?search=payment", headers=auth_header(auth["access"])
    ).json()
    assert len(found) == 1
    assert found[0]["name"] == "Payment service"


def test_blank_project_name_rejected(client, auth):
    response = client.post(
        "/api/v1/projects", json={"name": ""}, headers=auth_header(auth["access"])
    )
    assert response.status_code == 422


# --- tasks ----------------------------------------------------------------
def test_task_crud(client, auth):
    project = _create(client, auth)
    headers = auth_header(auth["access"])

    created = client.post(
        f"/api/v1/projects/{project['id']}/tasks",
        json={"title": "Write the parser", "priority": "high"},
        headers=headers,
    )
    assert created.status_code == 201
    task = created.json()
    assert task["status"] == "todo"
    assert task["priority"] == "high"
    assert task["position"] == 0

    updated = client.patch(
        f"/api/v1/projects/{project['id']}/tasks/{task['id']}",
        json={"status": "done"},
        headers=headers,
    )
    assert updated.json()["status"] == "done"

    listed = client.get(f"/api/v1/projects/{project['id']}/tasks", headers=headers).json()
    assert len(listed) == 1

    assert (
        client.delete(
            f"/api/v1/projects/{project['id']}/tasks/{task['id']}", headers=headers
        ).status_code
        == 204
    )
    assert client.get(f"/api/v1/projects/{project['id']}/tasks", headers=headers).json() == []


def test_task_count_is_reported(client, auth):
    project = _create(client, auth)
    headers = auth_header(auth["access"])
    for index in range(3):
        client.post(
            f"/api/v1/projects/{project['id']}/tasks",
            json={"title": f"Task {index}"},
            headers=headers,
        )
    fetched = client.get(f"/api/v1/projects/{project['id']}", headers=headers).json()
    assert fetched["task_count"] == 3


def test_tasks_are_scoped_to_the_project_owner(client, auth):
    project = _create(client, auth)
    other = register_and_login(client)

    response = client.post(
        f"/api/v1/projects/{project['id']}/tasks",
        json={"title": "Sneaky"},
        headers=auth_header(other["access"]),
    )
    assert response.status_code == 404


def test_task_position_increments(client, auth):
    project = _create(client, auth)
    headers = auth_header(auth["access"])
    positions = []
    for index in range(3):
        response = client.post(
            f"/api/v1/projects/{project['id']}/tasks",
            json={"title": f"T{index}"},
            headers=headers,
        )
        positions.append(response.json()["position"])
    assert positions == [0, 1, 2]
