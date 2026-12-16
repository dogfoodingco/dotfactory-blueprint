"""Summarize local proof attempts. Optionally check GitHub job metadata, read only."""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


def median(values):
    return statistics.median(values) if values else None


def proofs(items):
    completed = [p for p in items if len(p["after"]) == 2 and
                 all(a["outcome"] in ("passed", "reproduced") for a in p["after"])]
    inconsistent = sum(p["after"][0]["outcome"] != p["after"][1]["outcome"] for p in completed)
    incidents = {(p["case"], p["base"]) for p in items if p["before"]["outcome"] == "reproduced"}
    releases = {(p["case"], p["release"]) for p in items if p["release"] and p["before"]["outcome"] == "reproduced"}
    return {"attempts": len(items), "verified_attempts": sum(p["verified"] for p in items),
            "distinct_reproduced_bases_by_case": dict(Counter(case for case, _ in incidents)),
            "reported_regressions_by_release": dict(Counter(release for _, release in releases)),
            "median_reproduction_ms": median([p["before"]["duration_ms"] for p in items
                                              if p["before"]["outcome"] == "reproduced"]),
            "comparable_pairs": len(completed), "inconsistent_pairs": inconsistent,
            "inconsistent_fraction": inconsistent / len(completed) if completed else None,
            "mutations_detected": sum(p.get("mutation", {}).get("outcome") == "reproduced" for p in items),
            "mutations_attempted": sum("mutation" in p for p in items)}


def elapsed(start, end):
    return (datetime.fromisoformat(end.replace("Z", "+00:00")) -
            datetime.fromisoformat(start.replace("Z", "+00:00"))).total_seconds()


def timing(jobs, runners, now):
    queue, runtime, waiting = [], [], []
    for job in jobs:
        labels = {label.lower() for label in job["labels"]}
        if "self-hosted" not in labels:
            continue
        if not job.get("runner_id") and not job.get("runner_name"):
            if job["status"] != "queued":
                continue
            matches = [r for r in runners if labels <= {v["name"].lower() for v in r["labels"]}]
            online = [r for r in matches if r["status"] == "online"]
            reason = ("no matching labels" if not matches else "offline" if not online else
                      "busy" if all(r["busy"] for r in online) else "unassigned")
            waiting.append({"job": job["id"], "reason": reason, "labels": sorted(labels),
                            "age_seconds": int(elapsed(job["created_at"], now))})
        elif job.get("started_at") and job.get("completed_at") and job["status"] == "completed":
            queue.append(elapsed(job["created_at"], job["started_at"]))
            runtime.append(elapsed(job["started_at"], job["completed_at"]))
    return {"waiting": waiting, "completed": len(runtime), "median_created_to_start_s": median(queue),
            "median_start_to_finish_s": median(runtime)}


def ci(repo, sha):
    def get(path):
        return json.loads(subprocess.check_output(["gh", "api", f"repos/{repo}/actions/{path}"],
                                                  stderr=subprocess.DEVNULL, timeout=30))
    runners = get("runners?per_page=100")
    runs = get("runs?per_page=20&head_sha=" + sha)
    jobs = []
    partial = runs["total_count"] > len(runs["workflow_runs"])
    if runners["total_count"] > len(runners["runners"]):
        raise ValueError("runner inventory truncated")
    for run in runs["workflow_runs"]:
        page = get(f"runs/{int(run['id'])}/jobs?per_page=100")
        partial |= page["total_count"] > len(page["jobs"])
        jobs.extend(page["jobs"])
    return dict(timing(jobs, runners["runners"], datetime.now(timezone.utc).isoformat()),
                partial=partial, head=sha, runs=len(runs["workflow_runs"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ci", metavar="OWNER/REPO")
    parser.add_argument("--month", help="UTC month YYYY-MM")
    args = parser.parse_args()
    if args.month:
        datetime.strptime(args.month, "%Y-%m")
    folder = Path(subprocess.check_output(["git", "rev-parse", "--git-common-dir"], text=True).strip())
    items = [json.loads(file.read_text()) for file in (folder / "dotfactory-proofs").glob("*.json")]
    result = proofs([p for p in items if p["utc"].startswith(args.month or "")])
    if args.ci:
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.ci):
            parser.error("expected OWNER/REPO")
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        try:
            result["ci"] = ci(args.ci, sha)
        except (ValueError, KeyError, OSError, subprocess.SubprocessError):
            result["ci"] = {"unavailable": True}
    print(json.dumps(result, indent=2))
    return int(result.get("ci", {}).get("unavailable", False))


if __name__ == "__main__":
    raise SystemExit(main())
