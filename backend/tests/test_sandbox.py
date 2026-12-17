"""Sandbox API, validation and persistence, using a fake runner.

The real container isolation is exercised in test_sandbox_docker.py; these
tests cover everything around it that must not depend on Docker.
"""

from __future__ import annotations

import uuid

import pytest

from app.services.sandbox import service as sandbox_service
from app.services.sandbox.types import SandboxRequest, SandboxResult, validate_files
from tests.helpers import auth_header, register_and_login


class FakeRunner:
    def __init__(self, result: SandboxResult | None = None) -> None:
        self.requests: list[SandboxRequest] = []
        self.result = result or SandboxResult(
            status="passed", exit_code=0, stdout="ok\n", stderr="", duration_ms=12
        )

    async def run(self, request: SandboxRequest) -> SandboxResult:
        self.requests.append(request)
        return self.result


@pytest.fixture
def enabled(monkeypatch, settings):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    return settings


@pytest.fixture
def runner():
    fake = FakeRunner()
    sandbox_service.set_runner(fake)
    yield fake
    sandbox_service.set_runner(None)


def _run(client, token, **overrides):
    body = {"language": "python", "files": {"main.py": "print(1)"}, **overrides}
    return client.post("/api/v1/sandbox/run", json=body, headers=auth_header(token))


def test_disabled_by_default(client, settings):
    auth = register_and_login(client)
    assert settings.SANDBOX_ENABLED is False
    response = _run(client, auth["access"])
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "sandbox_unavailable"


def test_run_persists_output(client, enabled, runner):
    auth = register_and_login(client)
    response = _run(client, auth["access"])
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "passed"
    assert body["exit_code"] == 0
    assert body["stdout"] == "ok\n"
    assert runner.requests[0].files == {"main.py": "print(1)"}


def test_run_requires_authentication(client, enabled):
    assert _run(client, "not-a-token").status_code == 401


def test_run_requires_verified_email(client, enabled, runner, settings, monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_EMAIL_VERIFICATION", True)
    auth = register_and_login(client)
    response = _run(client, auth["access"])
    assert response.status_code == 403


def test_unsupported_language(client, enabled, runner):
    auth = register_and_login(client)
    response = _run(client, auth["access"], language="cobol")
    assert response.status_code == 503


def test_empty_files_rejected(client, enabled, runner):
    auth = register_and_login(client)
    response = _run(client, auth["access"], files={})
    assert response.status_code == 400


@pytest.mark.parametrize(
    "path",
    ["../escape.py", "/etc/passwd", "a/../../b.py", "dir//x.py", "..\\win.py", "a/./b.py"],
)
def test_path_traversal_rejected(client, enabled, runner, path):
    auth = register_and_login(client)
    response = _run(client, auth["access"], files={path: "print(1)"})
    assert response.status_code == 400, f"{path} should be rejected"
    assert runner.requests == []


def test_oversized_file_rejected(client, enabled, runner, settings):
    auth = register_and_login(client)
    big = "x" * (settings.SANDBOX_MAX_FILE_BYTES + 1)
    response = _run(client, auth["access"], files={"main.py": big})
    assert response.status_code == 413
    assert runner.requests == []


def test_too_many_files_rejected(client, enabled, runner, settings):
    auth = register_and_login(client)
    files = {f"f{i}.py": "x" for i in range(settings.SANDBOX_MAX_FILES + 1)}
    response = _run(client, auth["access"], files=files)
    assert response.status_code == 400


def test_runner_failure_is_recorded_as_error(client, enabled, monkeypatch):
    from app.core.errors import SandboxError

    class BoomRunner:
        async def run(self, request):
            raise SandboxError("daemon down")

    sandbox_service.set_runner(BoomRunner())
    try:
        auth = register_and_login(client)
        response = _run(client, auth["access"])
        assert response.status_code == 503
        runs = client.get("/api/v1/sandbox/runs", headers=auth_header(auth["access"])).json()
        assert runs[0]["status"] == "error"
    finally:
        sandbox_service.set_runner(None)


def test_timeout_result_maps_to_timeout_status(client, enabled):
    sandbox_service.set_runner(
        FakeRunner(
            SandboxResult(status="timeout", exit_code=None, timed_out=True, duration_ms=10_000)
        )
    )
    try:
        auth = register_and_login(client)
        body = _run(client, auth["access"]).json()
        assert body["status"] == "timeout"
        assert body["exit_code"] is None
    finally:
        sandbox_service.set_runner(None)


def test_runs_are_scoped_to_the_owner(client, enabled, runner):
    owner = register_and_login(client)
    other = register_and_login(client)
    run_id = _run(client, owner["access"]).json()["id"]

    assert (
        client.get(
            f"/api/v1/sandbox/runs/{run_id}", headers=auth_header(owner["access"])
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/api/v1/sandbox/runs/{run_id}", headers=auth_header(other["access"])
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/sandbox/runs/{run_id}", headers=auth_header(other["access"])
        ).status_code
        == 404
    )
    assert client.get("/api/v1/sandbox/runs", headers=auth_header(other["access"])).json() == []


def test_unknown_run_is_404(client, enabled, runner):
    auth = register_and_login(client)
    response = client.get(
        f"/api/v1/sandbox/runs/{uuid.uuid4()}", headers=auth_header(auth["access"])
    )
    assert response.status_code == 404


def test_stdin_is_passed_as_a_file(client, enabled, runner):
    auth = register_and_login(client)
    _run(client, auth["access"], stdin="hello")
    assert runner.requests[0].files[".stdin"] == "hello"


def test_execution_is_metered(client, enabled, runner):
    auth = register_and_login(client)
    _run(client, auth["access"])
    usage = client.get("/api/v1/usage", headers=auth_header(auth["access"])).json()
    assert usage["requests"] >= 1


def test_validate_files_accepts_nested_relative_paths():
    files = {"src/pkg/module.py": "x", "tests/test_a.py": "y"}
    assert validate_files(files, max_files=4, max_file_bytes=100, max_payload_bytes=1000) == files
