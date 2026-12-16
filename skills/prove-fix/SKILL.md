---
name: prove-fix
description: Reproduce a bug before repair, freeze a regression test, prove it on both commits and catch flaky or ineffective tests. Use for bug fixes, incident replays and regression audits.
---

# Prove a fix

1. Find the closest existing test, failed check or rejected fix. Record the
   broken revision and the observable failure. Keep private logs local.
2. Minimize the event sequence into synthetic input. Preserve order, gaps,
   retries and restart boundaries. Replace content and identifiers. Add a
   named test to the normal suite and run it before changing production.
   A setup error, timeout, build failure or skip leaves reproduction open.
3. Make the repair. Run the unchanged test twice and run neighboring cases.
   If the mechanism is subtle, revert just the affected behavior in a
   disposable copy. The same test should catch it.
4. Report case, revisions, observed failure, passing check and remaining
   limits in the PR. If native dependencies, hardware or timing prevent a
   replay, keep the smallest deterministic check and give the exact missing
   observation and procedure. Keep that claim open.

## Replay committed changes

In a trusted Git checkout set `skill` to this skill's directory. Inspect both
revisions and the runner first. Run a single test with distinct exact lines for
the broken assertion and completed case. Use a stable test name on success.
Use an absolute tool path for an existing virtual environment. Example for a
test that raises `AssertionError("retry lost")` and prints its own success line.

```bash
python3 "$skill/replay.py" --base "$broken" --case retry-after-restart \
  --test tests/test_retry.py --mutate src/storage.py \
  --red 'AssertionError: retry lost' --green 'retry persisted' \
  -- python3 tests/test_retry.py
```

Repeat `--test` for needed fixtures. Overlay only test files. The same argv
runs against the base with the HEAD tests, HEAD twice, and optionally HEAD
with one implementation file restored from base. Use `--head` for a different
fixed revision, `--red-exit` for a known assertion exit code and `--release`
only for an observed production incident. Check the actual assertion before
selecting lines. Generic runner summaries and echoed commands can mislead.

The runner is local and trusts the code. Use offline test commands. It gives
each run a clean temporary home, a minimal environment and regular Git blobs.
It cannot supply ignored dependencies, symlinks, submodules or a device.
Use the project's own harness when needed. Treat exact output matches as
advisory. Review the assertion and follow the project’s verification rules.

## Read the evidence

Run `python3 "$skill/report.py"` in the repo. Optional `--month YYYY-MM`
filters local attempts. Optional `--ci OWNER/REPO` reads GitHub Actions metadata
for HEAD through gh. Check label mismatches before retrying. Never change
runner settings to make this report green. Counts cover recorded attempts.
A repeated base or differing pair is a lead to investigate.
