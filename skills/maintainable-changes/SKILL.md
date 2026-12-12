---
name: maintainable-changes
description: Inventory Python noqa suppressions in a Git commit and flag growth against a comparison commit.
---

Run `python3 skills/maintainable-changes/python_noqa.py` from the repository root.
Investigate recurring suppressions in Git history. Fix the shared cause before
adding checks. Replay a known failure and a valid change before opting into
[CI enforcement](INTEGRATION.md).
