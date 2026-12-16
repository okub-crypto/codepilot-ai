"""Docker-backed execution with a hardened, fixed container configuration.

Every constraint that makes the sandbox safe is set here and is *not* derived
from the request: no network, no capabilities, no host mounts, non-root user,
read-only root filesystem, sized tmpfs for the working directory, PID cap,
memory cap, CPU cap and a wall-clock timeout.

The API talks to the Docker daemon over its Unix socket. The sandboxed
container never receives that socket, and nothing from the request is ever
interpolated into a shell string.
"""

from __future__ import annotations

import base64
import io
import logging
import tarfile
import time
import uuid
from typing import Protocol

import httpx

from app.core.errors import SandboxError
from app.services.sandbox.types import LANGUAGE_COMMANDS, SandboxRequest, SandboxResult

logger = logging.getLogger(__name__)

# Fixed bootstrap. Reads the payload from the environment (never interpolated),
# unpacks it into the writable tmpfs, then execs the requested command.
_BOOTSTRAP = (
    "set -eu; "
    "mkdir -p /work; "
    'printf %s "$CP_SANDBOX_PAYLOAD" | base64 -d | tar -xzf - -C /work; '
    "unset CP_SANDBOX_PAYLOAD; "
    'if [ -f /work/.stdin ]; then exec "$@" < /work/.stdin; else exec "$@"; fi'
)

_RUN_USER = "65534:65534"  # nobody:nogroup


class SandboxRunner(Protocol):
    async def run(self, request: SandboxRequest) -> SandboxResult: ...


def _demux(raw: bytes) -> tuple[str, str]:
    """Split Docker's multiplexed log stream into stdout and stderr."""
    out: list[bytes] = []
    err: list[bytes] = []
    index = 0
    length = len(raw)
    while index + 8 <= length:
        stream = raw[index]
        size = int.from_bytes(raw[index + 4 : index + 8], "big")
        payload = raw[index + 8 : index + 8 + size]
        if len(payload) < size:  # truncated frame; keep what arrived
            payload = raw[index + 8 :]
        (out if stream == 1 else err).append(payload)
        index += 8 + size
    return (
        b"".join(out).decode("utf-8", "replace"),
        b"".join(err).decode("utf-8", "replace"),
    )


def _build_payload(files: dict[str, str]) -> str:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path, content in files.items():
            data = content.encode("utf-8")
            info = tarfile.TarInfo(name=path)
            info.size = len(data)
            info.mode = 0o644
            info.mtime = 0
            archive.addfile(info, io.BytesIO(data))
    return base64.b64encode(buffer.getvalue()).decode("ascii")


class DockerSandboxRunner:
    def __init__(
        self,
        *,
        socket_path: str,
        image_python: str,
        image_bash: str,
        timeout_seconds: int,
        memory_mb: int,
        cpu_limit: float,
        disk_mb: int,
        pids_limit: int,
        max_output_bytes: int,
    ) -> None:
        self._socket_path = socket_path
        self._images = {"python": image_python, "bash": image_bash}
        self._timeout = timeout_seconds
        self._memory = memory_mb
        self._cpu = cpu_limit
        self._disk = disk_mb
        self._pids = pids_limit
        self._max_output = max_output_bytes

    # -- public ---------------------------------------------------------

    async def run(self, request: SandboxRequest) -> SandboxResult:
        image = self._images.get(request.language)
        if image is None:
            raise SandboxError(f"Language {request.language!r} is not supported.")

        command = request.command or LANGUAGE_COMMANDS[request.language]
        env = {
            "CP_SANDBOX_PAYLOAD": _build_payload(request.files),
            "HOME": "/tmp",
            "TMPDIR": "/tmp",
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "LANG": "C.UTF-8",
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

        started = time.monotonic()
        async with self._client() as client:
            container_id = await self._create(client, image=image, command=command, env=env)
            timed_out = False
            try:
                await self._start(client, container_id)
                exit_code, timed_out = await self._wait(client, container_id)
                stdout, stderr = await self._logs(client, container_id)
            finally:
                await self._destroy(client, container_id)

        duration_ms = int((time.monotonic() - started) * 1000)
        stdout, truncated_out = self._truncate(stdout)
        stderr, truncated_err = self._truncate(stderr)

        if timed_out:
            status = "timeout"
        elif exit_code == 0:
            status = "passed"
        else:
            status = "failed"

        return SandboxResult(
            status=status,
            exit_code=exit_code,
            stdout=stdout,
            stderr=stderr,
            duration_ms=duration_ms,
            truncated=truncated_out or truncated_err,
            timed_out=timed_out,
        )

    # -- internals ------------------------------------------------------

    def _client(self) -> httpx.AsyncClient:
        transport = httpx.AsyncHTTPTransport(uds=self._socket_path)
        return httpx.AsyncClient(
            transport=transport, base_url="http://docker", timeout=httpx.Timeout(30.0)
        )

    def _host_config(self) -> dict[str, object]:
        memory = self._memory * 1024 * 1024
        return {
            "NetworkMode": "none",
            "Memory": memory,
            "MemorySwap": memory,  # no swap headroom
            "NanoCpus": int(self._cpu * 1_000_000_000),
            "PidsLimit": self._pids,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"],
            "ReadonlyRootfs": True,
            "IpcMode": "private",
            "Tmpfs": {
                "/tmp": "rw,noexec,nosuid,nodev,size=16m,mode=1777",
                "/work": f"rw,noexec,nosuid,nodev,size={self._disk}m,mode=1777",
            },
        }

    async def _create(
        self, client: httpx.AsyncClient, *, image: str, command: list[str], env: dict[str, str]
    ) -> str:
        name = f"codepilot-sbx-{uuid.uuid4().hex[:12]}"
        body = {
            "Image": image,
            "Cmd": ["/bin/sh", "-c", _BOOTSTRAP, "--", *command],
            "WorkingDir": "/work",
            "User": _RUN_USER,
            "Env": [f"{key}={value}" for key, value in env.items()],
            "AttachStdout": False,
            "AttachStderr": False,
            "Tty": False,
            "NetworkDisabled": True,
            "HostConfig": self._host_config(),
        }
        response = await self._request(
            client, "POST", "/containers/create", params={"name": name}, json=body
        )
        if response.status_code == 404:
            await self._pull(client, image)
            response = await self._request(
                client, "POST", "/containers/create", params={"name": name}, json=body
            )
        if response.status_code not in (201, 200):
            raise SandboxError(f"Could not create the sandbox container: {response.text[:200]}")
        return response.json()["Id"]

    async def _pull(self, client: httpx.AsyncClient, image: str) -> None:
        response = await self._request(
            client,
            "POST",
            "/images/create",
            params={"fromImage": image},
            request_timeout=httpx.Timeout(600.0),
        )
        if response.status_code != 200:
            raise SandboxError(f"Could not pull the sandbox image: {response.text[:200]}")

    async def _start(self, client: httpx.AsyncClient, container_id: str) -> None:
        response = await self._request(client, "POST", f"/containers/{container_id}/start")
        if response.status_code not in (204, 304):
            raise SandboxError(f"Could not start the sandbox: {response.text[:200]}")

    async def _wait(self, client: httpx.AsyncClient, container_id: str) -> tuple[int | None, bool]:
        """Return (exit_code, timed_out). Kills the container on timeout."""
        try:
            response = await self._request(
                client,
                "POST",
                f"/containers/{container_id}/wait",
                params={"condition": "not-running"},
                request_timeout=httpx.Timeout(self._timeout + 5.0),
            )
        except (httpx.TimeoutException, TimeoutError):
            await self._kill(client, container_id)
            return None, True

        if response.status_code != 200:
            return None, False
        payload = response.json()
        status_code = payload.get("StatusCode")
        return (status_code if isinstance(status_code, int) else None), False

    async def _kill(self, client: httpx.AsyncClient, container_id: str) -> None:
        try:
            await self._request(client, "POST", f"/containers/{container_id}/kill")
        except Exception:  # already exited
            return

    async def _logs(self, client: httpx.AsyncClient, container_id: str) -> tuple[str, str]:
        try:
            response = await self._request(
                client,
                "GET",
                f"/containers/{container_id}/logs",
                params={"stdout": "true", "stderr": "true"},
            )
        except Exception:
            return "", ""
        if response.status_code != 200:
            return "", ""
        return _demux(response.content)

    async def _destroy(self, client: httpx.AsyncClient, container_id: str) -> None:
        try:
            await self._request(
                client, "DELETE", f"/containers/{container_id}", params={"force": "true"}
            )
        except Exception:
            logger.warning("sandbox_cleanup_failed container=%s", container_id, exc_info=True)

    async def _request(
        self,
        client: httpx.AsyncClient,
        method: str,
        path: str,
        *,
        request_timeout: httpx.Timeout | None = None,
        **kwargs,
    ) -> httpx.Response:
        try:
            return await client.request(method, path, timeout=request_timeout, **kwargs)
        except httpx.TimeoutException:
            # Callers distinguish "the run exceeded its budget" from "the daemon
            # is down", so timeouts must not be flattened into SandboxError.
            raise
        except (PermissionError, FileNotFoundError) as exc:
            raise SandboxError(
                "The Docker socket is not usable by the API process. "
                "Check that the socket is mounted and that the container user "
                "is in its group."
            ) from exc
        except httpx.HTTPError as exc:
            raise SandboxError("The execution sandbox is unreachable.") from exc

    def _truncate(self, text: str) -> tuple[str, bool]:
        encoded = text.encode("utf-8")
        if len(encoded) <= self._max_output:
            return text, False
        clipped = encoded[: self._max_output].decode("utf-8", "ignore")
        return clipped + "\n… output truncated", True
