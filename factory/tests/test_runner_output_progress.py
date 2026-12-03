import json
import os
import time
import unittest
from dataclasses import replace

from dotfactory import LiveRunner
import test_live_runner as fixtures


class RunnerOutputProgressTests(unittest.TestCase):
    setUp = fixtures.LiveRunnerTests.setUp
    tearDown = fixtures.LiveRunnerTests.tearDown
    launch = fixtures.LiveRunnerTests.launch
    executable = fixtures.LiveRunnerTests.executable
    routes = fixtures.LiveRunnerTests.routes

    def test_buffered_output_is_read_after_the_silence_deadline(self):
        _, _, launch = self.launch()
        launch.request.config["timeout"] = "30m"
        lines = (fixtures.FIXTURES / "codex-0.147.0-success.jsonl").read_text().splitlines()
        frame = {
            "type": "item.completed",
            "item": {
                "id": "large", "type": "command_execution", "command": "fixture",
                "exit_code": 0, "aggregated_output": "x" * (256 * 1024),
            },
        }
        payload = self.root / "frames"
        payload.write_text("\n".join(lines[:2] + [json.dumps(frame)] + lines[2:]) + "\n")
        ready = self.root / "writing"
        executable = self.executable(f"""
            import pathlib, sys
            sys.stdin.read()
            frames = pathlib.Path({str(payload)!r}).read_bytes()
            sys.stdout.buffer.write(frames[:1024])
            sys.stdout.buffer.flush()
            pathlib.Path({str(ready)!r}).touch()
            sys.stdout.buffer.write(frames[1024:])
            sys.stdout.buffer.flush()
        """)
        route = replace(self.routes()["codex"], command=str(executable), silence_timeout_seconds=10)
        startup_ticks = iter((0, 0))

        def clock():
            tick = next(startup_ticks, None)
            if tick is not None:
                return tick
            # Simulate a supervisor returning to the pipe after the deadline.
            deadline = time.monotonic() + 3
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertTrue(ready.exists())
            return 12

        runner = LiveRunner(
            self.ledger, routes={"codex": route}, observed_versions={"codex": "0.147.0"},
            environment={"HOME": str(self.root), "PATH": os.environ["PATH"]},
            monotonic=clock,
        )
        self.assertEqual("succeeded", runner.run(launch).outcome)
