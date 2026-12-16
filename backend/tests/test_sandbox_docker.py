"""Isolation tests against a real Docker daemon.

These are the tests that justify calling the sandbox "isolated". Each one
asserts a boundary the runner claims to enforce: no network, no capabilities,
non-root, read-only root, no host socket, capped memory/disk/PIDs/time, and no
state shared between runs.

Skipped when no Docker socket is reachable (for example in CI), so the rest of
the suite stays hermetic. Run them explicitly with:

    pytest tests/test_sandbox_docker.py -v
"""

from __future__ import annotations

import os
import socket
import uuid

import httpx
import pytest

from app.services.sandbox.docker_runner import DockerSandboxRunner
from app.services.sandbox.types import SandboxRequest

SOCKET = os.environ.get("SANDBOX_TEST_DOCKER_SOCKET", "/var/run/docker.sock")
IMAGE = os.environ.get("SANDBOX_TEST_IMAGE", "python:3.12-slim")

pytestmark = pytest.mark.sandbox


def _daemon_reachable() -> bool:
    if not os.path.exists(SOCKET):
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
            probe.settimeout(2)
            probe.connect(SOCKET)
        return True
    except OSError:
        return False


pytestmark = [
    pytest.mark.sandbox,
    pytest.mark.skipif(not _daemon_reachable(), reason="no Docker daemon socket available"),
]


def make_runner(**overrides) -> DockerSandboxRunner:
    params = {
        "socket_path": SOCKET,
        "image_python": IMAGE,
        "image_bash": os.environ.get("SANDBOX_TEST_BASH_IMAGE", "debian:12-slim"),
        "timeout_seconds": 10,
        "memory_mb": 64,
        "cpu_limit": 1.0,
        "disk_mb": 8,
        "pids_limit": 32,
        "max_output_bytes": 8_000,
    }
    params.update(overrides)
    return DockerSandboxRunner(**params)


def run_python(code: str, **overrides):
    import asyncio

    runner = make_runner(**overrides)
    return asyncio.run(runner.run(SandboxRequest(language="python", files={"main.py": code})))


@pytest.fixture(scope="module", autouse=True)
def _ensure_image():
    import asyncio

    async def pull() -> None:
        transport = httpx.AsyncHTTPTransport(uds=SOCKET)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://docker", timeout=600
        ) as c:
            try:
                await c.get(f"/images/{IMAGE}/json")
                return
            except httpx.HTTPError:
                pass
            await c.post("/images/create", params={"fromImage": IMAGE})

    asyncio.run(pull())


def test_prints_output_and_exits_zero():
    result = run_python("print('hello sandbox')")
    assert result.status == "passed"
    assert result.exit_code == 0
    assert "hello sandbox" in result.stdout


def test_non_zero_exit_is_reported():
    result = run_python("import sys; sys.exit(3)")
    assert result.status == "failed"
    assert result.exit_code == 3


def test_stderr_is_captured_separately():
    result = run_python("import sys; print('to-out'); print('to-err', file=sys.stderr)")
    assert "to-out" in result.stdout
    assert "to-err" not in result.stdout
    assert "to-err" in result.stderr


def test_timeout_kills_the_container():
    result = run_python("while True:\n    pass\n", timeout_seconds=2)
    assert result.status == "timeout"
    assert result.timed_out is True
    assert result.exit_code is None


def test_network_is_disabled():
    code = (
        "import socket\n"
        "try:\n"
        "    socket.create_connection(('1.1.1.1', 53), timeout=3)\n"
        "    print('NETWORK_REACHABLE')\n"
        "except OSError as exc:\n"
        "    print('NETWORK_BLOCKED', type(exc).__name__)\n"
    )
    result = run_python(code)
    assert "NETWORK_BLOCKED" in result.stdout
    assert "NETWORK_REACHABLE" not in result.stdout


def test_runs_as_non_root():
    result = run_python("import os; print('uid', os.getuid())")
    assert "uid 65534" in result.stdout


def test_docker_socket_is_not_mounted():
    result = run_python("import os; print('socket', os.path.exists('/var/run/docker.sock'))")
    assert "socket False" in result.stdout


def test_root_filesystem_is_read_only():
    code = (
        "try:\n"
        "    open('/etc/evil', 'w').write('x')\n"
        "    print('WRITE_ALLOWED')\n"
        "except OSError:\n"
        "    print('WRITE_BLOCKED')\n"
    )
    result = run_python(code)
    assert "WRITE_BLOCKED" in result.stdout


def test_memory_limit_is_enforced():
    # Allocating far past the 64 MB cap must not succeed.
    code = "data = bytearray(400 * 1024 * 1024)\nprint('ALLOCATED', len(data))\n"
    result = run_python(code)
    assert "ALLOCATED" not in result.stdout
    assert result.exit_code != 0 or result.status in ("failed", "timeout")


def test_disk_is_capped_by_the_tmpfs():
    # /work is an 8 MB tmpfs; writing 64 MB must fail.
    code = (
        "try:\n"
        "    with open('/work/big.bin', 'wb') as f:\n"
        "        for _ in range(64):\n"
        "            f.write(b'x' * 1024 * 1024)\n"
        "    print('DISK_WRITE_ALLOWED')\n"
        "except OSError:\n"
        "    print('DISK_WRITE_BLOCKED')\n"
    )
    result = run_python(code)
    assert "DISK_WRITE_ALLOWED" not in result.stdout
    assert "DISK_WRITE_BLOCKED" in result.stdout


def test_process_count_is_capped():
    code = (
        "import threading, time\n"
        "started = 0\n"
        "try:\n"
        "    for _ in range(200):\n"
        "        t = threading.Thread(target=time.sleep, args=(5,))\n"
        "        t.start()\n"
        "        started += 1\n"
        "except RuntimeError:\n"
        "    pass\n"
        "print('STARTED', started)\n"
    )
    result = run_python(code)
    assert "STARTED" in result.stdout
    started = int(result.stdout.split("STARTED")[1].split()[0])
    assert started < 200, "PID limit did not restrict thread creation"


def test_no_application_secrets_are_exposed():
    code = "import os\n" "keys = sorted(os.environ)\n" "print('ENVKEYS', ','.join(keys))\n"
    result = run_python(code)
    exposed = result.stdout.upper()
    for forbidden in ("GROQ_API_KEY", "SECRET_KEY", "DATABASE_URL", "SMTP_PASSWORD"):
        assert forbidden not in exposed, f"{forbidden} leaked into the sandbox"


def test_state_does_not_leak_between_runs():
    write = run_python("open('/work/marker.txt', 'w').write('secret')")
    assert write.status == "passed"
    check = run_python("import os; print('EXISTS', os.path.exists('/work/marker.txt'))")
    assert "EXISTS False" in check.stdout


def test_output_is_truncated():
    result = run_python("print('x' * 20000)", max_output_bytes=1_000)
    assert result.truncated is True
    assert len(result.stdout) < 2_000


def test_containers_are_removed_after_a_run():
    marker = f"codepilot-sbx-{uuid.uuid4().hex[:12]}"
    run_python(f"print('{marker}')")

    async def list_leftovers() -> list[str]:
        transport = httpx.AsyncHTTPTransport(uds=SOCKET)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://docker", timeout=30
        ) as c:
            response = await c.get(
                "/containers/json", params={"all": "true", "filters": '{"name":["codepilot-sbx-"]}'}
            )
            return [item["Id"] for item in response.json()]

    import asyncio

    assert asyncio.run(list_leftovers()) == [], "sandbox containers were left behind"


def test_multiple_files_are_available():
    import asyncio

    runner = make_runner()
    request = SandboxRequest(
        language="python",
        files={
            "main.py": "from helper import double\nprint(double(21))",
            "helper.py": "def double(n):\n    return n * 2\n",
        },
    )
    result = asyncio.run(runner.run(request))
    assert result.status == "passed"
    assert "42" in result.stdout
