#!/usr/bin/env python3
"""Local, trusted repositories only. Never load command lines from issue text or a checkout."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path


def git(*args):
    return subprocess.run(["git", "--no-replace-objects", *args], check=True,
                          stdout=subprocess.PIPE, timeout=60).stdout


def tree(sha):
    files = {}
    for record in git("ls-tree", "-rz", "--full-tree", sha).split(b"\0"):
        if not record:
            continue
        meta, name = record.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        path = os.fsdecode(name)
        if (mode not in ("100644", "100755") or kind != "blob" or
                any(p.lower() in ("", ".", "..", ".git") for p in path.split("/"))):
            raise ValueError("replay needs a regular-file Git tree")
        files[path] = (mode, oid)
    return files


def export(files, root):
    # Read raw blobs. No checkout hooks, export attributes or local edits.
    with tempfile.TemporaryFile() as batch:
        for _, oid in files.values():
            batch.write((oid + "\n").encode())
        batch.seek(0)
        with subprocess.Popen(["git", "--no-replace-objects", "cat-file", "--batch"],
                              stdin=batch, stdout=subprocess.PIPE) as child:
            try:
                for path, (mode, oid) in files.items():
                    actual, kind, size = child.stdout.readline().split()
                    if actual.decode() != oid or kind != b"blob":
                        raise ValueError("missing blob")
                    dest = root / path
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as out:
                        remaining = int(size)
                        while remaining:
                            buf = child.stdout.read(min(remaining, 1048576))
                            if not buf:
                                raise ValueError("short blob")
                            out.write(buf)
                            remaining -= len(buf)
                    if child.stdout.read(1) != b"\n":
                        raise ValueError("invalid blob stream")
                    dest.chmod(0o700 if mode == "100755" else 0o600)
            finally:
                child.stdout.close()
            if child.wait():
                raise ValueError("export failed")


def classify(code, output, args):
    lines = output.splitlines()
    if args.red in lines and args.green not in lines and code == args.red_exit:
        return "reproduced"
    if args.green in lines and args.red not in lines and code == 0:
        return "passed"
    return "inconclusive"


def run(files, args):
    with tempfile.TemporaryDirectory(prefix="prove-fix-") as directory:
        temp = Path(directory)
        root = temp / "src"
        export(files, root)
        env = {"PATH": os.environ["PATH"], "HOME": directory, "TMPDIR": directory,
               "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C"}
        start = time.monotonic()
        with tempfile.TemporaryFile() as log:
            child = subprocess.Popen(args.command, cwd=root, env=env, start_new_session=True,
                                     stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
            outcome = None
            try:
                while child.poll() is None:
                    if time.monotonic() - start > args.timeout:
                        outcome = "timeout"
                        break
                    if log.tell() > 4194304:
                        outcome = "output-limit"
                        break
                    time.sleep(.03)
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
            if log.tell() > 4194304:
                outcome = "output-limit"
            log.seek(0)
            if not outcome:
                outcome = classify(child.returncode, log.read().decode(errors="replace"), args)
        for name in args.test:
            path = root / name
            if (path.is_symlink() or not path.is_file() or
                    git("hash-object", "--no-filters", str(path)).decode().strip() != files[name][1]):
                outcome = "test-changed"
        return {"outcome": outcome, "duration_ms": round(1000 * (time.monotonic() - start))}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def prove(args):
    base, head = [git("rev-parse", "--verify", "--end-of-options", rev + "^{commit}").decode().strip()
                  for rev in (args.base, args.head)]
    if base == head:
        raise ValueError("choose different commits")
    old, new = tree(base), tree(head)
    tests = {}
    for path in args.test:
        if path not in new or not re.search(r"(?i)(^|/)(tests?|__tests__|fixtures?)/|(?:^|/)test[_.]|(?:[._]test|Tests)\.", path):
            raise ValueError("overlay requires committed test or fixture paths")
        tests[path] = new[path]
    if args.mutate and (args.mutate in tests or args.mutate not in old or args.mutate not in new
                        or old[args.mutate] == new[args.mutate]):
        raise ValueError("mutation must restore one changed non-overlay file")
    report = {"version": 1, "utc": datetime.now(timezone.utc).isoformat(), "case": args.case,
              "base": base, "head": head, "tests": fingerprint(tests),
              "recipe": fingerprint([args.command, args.red, args.green, args.red_exit, args.mutate]),
              "release": args.release, "verified": False, "after": []}
    report["before"] = run({**old, **tests}, args)
    if report["before"]["outcome"] == "reproduced":
        report["after"] = [run(new, args) for _ in range(2)]
        if all(check["outcome"] == "passed" for check in report["after"]):
            if args.mutate:
                report["mutation"] = run({**new, args.mutate: old[args.mutate]}, args)
                report["verified"] = report["mutation"]["outcome"] == "reproduced"
            else:
                report["verified"] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("case", "base", "red", "green"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--release")
    parser.add_argument("--test", action="append", required=True)
    parser.add_argument("--mutate")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--red-exit", type=int, choices=range(1, 126), default=1, metavar="CODE")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command[:1] == ["--"]:
        args.command = args.command[1:]
    if (not args.command or not shutil.which(args.command[0]) or not 1 <= args.timeout <= 1800
            or args.red == args.green or not all(s.strip() and s.isprintable() for s in (args.red, args.green))
            or not all(re.fullmatch(r"[A-Za-z0-9._-]{1,96}", s) for s in (args.case, args.release or "local"))):
        parser.error("use a command, distinct exact lines, a short case slug and a bounded timeout")
    try:
        result = prove(args)
        folder = Path(git("rev-parse", "--git-common-dir").decode().strip()) / "dotfactory-proofs"
        folder.mkdir(mode=0o700, exist_ok=True)
        data = json.dumps(result, sort_keys=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=folder, suffix=".json", delete=False) as receipt:
            receipt.write(data + "\n")
        print(data)
        return 0 if result["verified"] else 1
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("Replay unavailable", type(error).__name__, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
