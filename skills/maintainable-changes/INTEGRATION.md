# Check Python suppressions

Use Git and Python 3.9+ from a trusted checkout. No packages or network required.
Set `repo` to the repository root and `head` and `base` to locally available commits.
Inventory first. The second command can run in existing CI.

```bash
python3 skills/maintainable-changes/python_noqa.py --root "$repo" --revision "$head"
python3 skills/maintainable-changes/python_noqa.py --root "$repo" --revision "$head" --base "$base"
/bin/bash skills/maintainable-changes/test.sh
```

Exit 1 means growth, 2 means unavailable input. Counts follow path, directive
scope (line or Ruff/Flake8 file) and code or blanket. New paths start at zero.
Same-count moves within a file can pass. Only Python comment tokens in committed
UTF-8 .py/.pyi candidates count. The script does not run a linter or assess
whether an exception is justified.
