import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

from replay import classify
from report import proofs, timing

SCRIPT = Path(__file__).with_name("replay.py").resolve()


class ProofTests(unittest.TestCase):
    def test_overlay_mutation_and_privacy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Fixture", "-c", "user.email=f@example.invalid",
                                                "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                                                *args], cwd=root)

            git("init", "-q")
            (root / "state").write_text("lost")
            (root / "binary").write_bytes(bytes(range(256)))
            git("add", ".")
            git("commit", "-qm", "old")
            (root / "state").write_text("saved")
            (root / "tests").mkdir()
            (root / "tests/check.py").write_text("""import os, pathlib, sys
assert 'DO_NOT_COPY' not in os.environ
assert pathlib.Path('binary').read_bytes() == bytes(range(256))
print('private-output')
state = pathlib.Path('state').read_text()
print('retry', state)
sys.exit(int(state != 'saved'))
""")
            git("add", ".")
            git("commit", "-qm", "repair")
            (root / "state").write_text("local")
            args = [sys.executable, str(SCRIPT), "--case", "retry", "--base", "HEAD^", "--test", "tests/check.py",
                    "--red", "retry lost", "--green", "retry saved", "--mutate", "state",
                    "--", sys.executable, "tests/check.py"]
            for _ in range(2):
                out = subprocess.check_output(args, cwd=root, env=dict(os.environ, DO_NOT_COPY="private"))
                self.assertNotIn(b"private-output", out)
                self.assertTrue(json.loads(out)["verified"])
            self.assertEqual("local", (root / "state").read_text())
            receipts = [json.loads(f.read_text()) for f in (root / ".git/dotfactory-proofs").glob("*.json")]
            counts = proofs(receipts)
            self.assertEqual(2, counts["mutations_detected"])
            self.assertEqual({"retry": 1}, counts["distinct_reproduced_bases_by_case"])
            receipts[0]["after"][0]["outcome"] = "reproduced"
            self.assertEqual(.5, proofs(receipts)["inconsistent_fraction"])
            args[args.index("retry lost")] = "other failure"
            result = subprocess.run(args, cwd=root, capture_output=True)
            self.assertEqual(1, result.returncode)
            self.assertEqual([], json.loads(result.stdout)["after"])

    def test_no_implicit_success(self):
        spec = SimpleNamespace(red="bad", green="good", red_exit=1)
        for code, output in [(1, "setup bad"), (0, ""), (0, "skipped"), (1, "bad\ngood"), (-9, "bad")]:
            self.assertEqual("inconclusive", classify(code, output, spec))
        self.assertIsNone(proofs([])["inconsistent_fraction"])

    def test_unassigned_started_timestamp_is_not_execution(self):
        job = dict(id=1, labels=["self-hosted", "app"], status="queued",
                   created_at="2026-01-01T00:00:00Z", started_at="2026-01-01T00:00:10Z")
        done = dict(job, runner_id=2, status="completed", completed_at="2026-01-01T00:00:30Z")
        runner = dict(status="online", busy=False, labels=[{"name": "self-hosted"}])
        sample = timing([job, done], [runner], done["completed_at"])
        self.assertEqual("no matching labels", sample["waiting"][0]["reason"])
        self.assertEqual(30, sample["waiting"][0]["age_seconds"])
        self.assertEqual(10, sample["median_created_to_start_s"])
        self.assertEqual(20, sample["median_start_to_finish_s"])
