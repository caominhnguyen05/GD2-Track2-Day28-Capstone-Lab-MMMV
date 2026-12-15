"""Run every unit test inside the services image, which has the service dependencies the host lacks.

The host only needs the Python standard library, so tests that import langchain, docker or mcp would be
skipped there. Here they all run; a skipped test fails the check so a missing dependency cannot hide.
"""
from pathlib import Path
import subprocess
from lab import check, verify

ROOT = Path(__file__).resolve().parents[1]


def validate(log):
    code = '''import sys,unittest
suite=unittest.TestSuite([unittest.TestLoader().discover('/workspace/tests'),
                         unittest.TestLoader().discover('/workspace/tests/data_handoff')])
result=unittest.TextTestRunner(stream=sys.stdout,verbosity=2).run(suite)
print(f"skipped={len(result.skipped)}")
sys.exit(not result.wasSuccessful() or bool(result.skipped))'''
    result = subprocess.run(["docker", "compose", "run", "--rm", "--no-deps", "--volume", f"{ROOT}:/workspace:ro",
                             "--workdir", "/workspace", "--env", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", "python",
                             "pipeline", "-c", code], text=True, encoding="utf-8", stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    log(result.stdout.strip())
    check(result.returncode == 0, f"Unit tests in the services image failed or were skipped (exit {result.returncode})")
    return True


if __name__ == '__main__':
    raise SystemExit(not verify('data-handoff-tests.txt', validate))
