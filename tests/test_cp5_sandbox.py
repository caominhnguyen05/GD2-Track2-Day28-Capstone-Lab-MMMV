import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services"))
try:
    import docker  # noqa: F401
    import requests
    from fastapi.testclient import TestClient
except ImportError as missing:  # host without the services image dependencies
    raise unittest.SkipTest(f"service dependencies not installed: {missing}")
import sandbox_runner


class FakeContainer:
    def __init__(self, status=0, stdout=b"", stderr=b"", hang=False):
        self.status, self.out, self.err, self.hang = status, stdout, stderr, hang
        self.attrs = {"State": {"OOMKilled": False}, "HostConfig": {"Runtime": "runc"}}
        self.killed = self.removed = self.started = False

    def start(self):
        self.started = True

    def wait(self, timeout=None):
        if self.hang:
            raise requests.exceptions.ReadTimeout("timed out")
        return {"StatusCode": self.status}

    def kill(self):
        self.killed = True

    def reload(self):
        pass

    def logs(self, stdout=True, stderr=True):
        return self.out if stdout else self.err

    def remove(self, force=False):
        self.removed = force


class FakeClient:
    def __init__(self, container=None, runtimes=("runc",)):
        self.container = container or FakeContainer()
        self.runtimes = runtimes
        self.created = None
        outer = self

        class Containers:
            def create(self, **kwargs):
                outer.created = kwargs
                return outer.container

        self.containers = Containers()

    def info(self):
        return {"Runtimes": {name: {} for name in self.runtimes}}


class Options(unittest.TestCase):
    def test_options_are_hardened(self):
        opts = sandbox_runner.container_options("print(1)", "runc")
        self.assertEqual(opts["image"], "python:3.11-slim")
        self.assertEqual(opts["command"], ["python", "-I", "-c", "print(1)"])
        self.assertEqual(opts["network_mode"], "none")
        self.assertIs(opts["read_only"], True)
        self.assertEqual(opts["cap_drop"], ["ALL"])
        self.assertEqual(opts["security_opt"], ["no-new-privileges"])
        self.assertEqual(opts["user"], "65534:65534")
        self.assertEqual(opts["pids_limit"], 64)
        self.assertEqual(opts["mem_limit"], "256m")
        self.assertEqual(opts["memswap_limit"], "256m")
        self.assertEqual(opts["nano_cpus"], 500_000_000)
        self.assertEqual(opts["tmpfs"], {"/tmp": "rw,noexec,nosuid,size=16m"})
        self.assertEqual(opts["runtime"], "runc")

    def test_runtime_prefers_runsc(self):
        self.assertEqual(sandbox_runner.pick_runtime(FakeClient(runtimes=("runc", "runsc"))), "runsc")
        self.assertEqual(sandbox_runner.pick_runtime(FakeClient(runtimes=("runc",))), "runc")


class Execute(unittest.TestCase):
    def test_execute_ok(self):
        client = FakeClient(FakeContainer(stdout=b"5050\n"))
        result = sandbox_runner.execute(client, "print(sum(range(101)))")
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["stdout"], "5050\n")
        self.assertIs(result["timed_out"], False)
        self.assertEqual(result["runtime"], "runc")
        self.assertTrue(client.container.removed)

    def test_timeout_kills_and_removes(self):
        client = FakeClient(FakeContainer(hang=True))
        result = sandbox_runner.execute(client, "while True: pass", timeout=0.1)
        self.assertEqual(result["exit_code"], 137)
        self.assertIs(result["timed_out"], True)
        self.assertTrue(client.container.killed)
        self.assertTrue(client.container.removed)

    def test_output_truncated(self):
        client = FakeClient(FakeContainer(stdout=b"x" * 10_000, stderr=b"e" * 5_000, status=1))
        result = sandbox_runner.execute(client, "print('x'*10000)")
        self.assertEqual(len(result["stdout"]), 4000)
        self.assertEqual(len(result["stderr"]), 2000)


class Api(unittest.TestCase):
    def setUp(self):
        os.environ["SANDBOX_TOKEN"] = "t" * 24
        sandbox_runner.CLIENT = FakeClient(FakeContainer(stdout=b"ok\n"))
        self.client = TestClient(sandbox_runner.app)
        self.auth = {"Authorization": "Bearer " + "t" * 24}

    def test_run_rejects_bad_token_and_size(self):
        self.assertEqual(self.client.post("/run", json={"code": "print(1)"}).status_code, 401)
        self.assertEqual(self.client.post("/run", json={"code": ""}, headers=self.auth).status_code, 422)
        self.assertEqual(self.client.post("/run", json={"code": "x" * 8001}, headers=self.auth).status_code, 422)

    def test_run_returns_result(self):
        res = self.client.post("/run", json={"code": "print('ok')"}, headers=self.auth)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["stdout"], "ok\n")


if __name__ == "__main__":
    unittest.main()
