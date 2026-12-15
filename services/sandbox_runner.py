"""Run untrusted Python in a throwaway, locked-down container. Callers choose only the code."""
import asyncio
import os
import time

import docker
import requests
from fastapi import Header, HTTPException
from prometheus_client import Counter
from pydantic import BaseModel, Field

from common import api, require

IMAGE = os.environ.get("SANDBOX_IMAGE", "python:3.11-slim")
TIMEOUT = 10
STDOUT_LIMIT, STDERR_LIMIT = 4000, 2000
CLIENT = None
runs = Counter("day28_sandbox_runs", "Sandbox runs", ("outcome",))
slots = asyncio.Semaphore(2)


def container_options(code: str, runtime: str) -> dict:
    return dict(image=IMAGE, command=["python", "-I", "-c", code], network_mode="none",
                read_only=True, cap_drop=["ALL"], security_opt=["no-new-privileges"],
                user="65534:65534", pids_limit=64, mem_limit="256m", memswap_limit="256m",
                nano_cpus=500_000_000, tmpfs={"/tmp": "rw,noexec,nosuid,size=16m"},
                runtime=runtime)


def pick_runtime(client) -> str:
    return "runsc" if "runsc" in client.info().get("Runtimes", {}) else "runc"


def execute(client, code: str, timeout: float = TIMEOUT) -> dict:
    runtime = pick_runtime(client)
    started = time.monotonic()
    box = client.containers.create(**container_options(code, runtime))
    try:
        box.start()
        timed_out = False
        try:
            exit_code = box.wait(timeout=timeout)["StatusCode"]
        except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectionError):
            timed_out, exit_code = True, 137
            try:
                box.kill()
            except docker.errors.APIError:
                pass  # already exited
        box.reload()
        return dict(exit_code=exit_code, timed_out=timed_out,
                    stdout=box.logs(stdout=True, stderr=False).decode(errors="replace")[:STDOUT_LIMIT],
                    stderr=box.logs(stdout=False, stderr=True).decode(errors="replace")[:STDERR_LIMIT],
                    oom_killed=bool(box.attrs["State"].get("OOMKilled")),
                    runtime=box.attrs["HostConfig"].get("Runtime") or runtime,
                    seconds=round(time.monotonic() - started, 3))
    finally:
        box.remove(force=True)


def probe(client) -> dict:
    result = execute(client, "import platform; print(platform.release())")
    return {"kernel": result["stdout"].strip(), "runtime": result["runtime"]}


def client():
    global CLIENT
    if CLIENT is None:
        CLIENT = docker.from_env()
    return CLIENT


class RunBody(BaseModel):
    code: str = Field(min_length=1, max_length=8000)


app = api()


async def guarded(fn, *args):
    async with slots:
        try:
            return await asyncio.to_thread(fn, client(), *args)
        except docker.errors.DockerException:
            runs.labels("error").inc()
            raise HTTPException(503, "Sandbox unavailable") from None


@app.post("/run")
async def run(body: RunBody, authorization: str = Header(None)):
    require(authorization, "SANDBOX_TOKEN")
    result = await guarded(execute, body.code)
    runs.labels("timeout" if result["timed_out"] else "ok" if result["exit_code"] == 0 else "error").inc()
    return result


@app.get("/probe")
async def probe_endpoint(authorization: str = Header(None)):
    require(authorization, "SANDBOX_TOKEN")
    return await guarded(probe)
