"""Isolated code execution.

The runner is deliberately narrow: it can start one short-lived container from
a fixed, allowlisted image with no network, no capabilities and no host mounts,
and it returns captured output. Nothing about the request can influence those
constraints.
"""

from app.services.sandbox.docker_runner import DockerSandboxRunner, SandboxRunner
from app.services.sandbox.types import SandboxRequest, SandboxResult, validate_files

__all__ = [
    "DockerSandboxRunner",
    "SandboxRequest",
    "SandboxResult",
    "SandboxRunner",
    "validate_files",
]
