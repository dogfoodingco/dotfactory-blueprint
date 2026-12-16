# Install prove-fix

Copy or link this folder into your agent’s skills directory. Run
`/bin/bash skills/prove-fix/test.sh` from the repository root to verify it.
Requires Python 3.9+, Git and a trusted POSIX checkout. Only `report.py --ci`
needs gh. The offline tests use disposable local repositories.

Receipts under the common Git directory's `dotfactory-proofs/` contain case and
release slugs, revisions, hashes, durations and outcomes. Use synthetic slugs.
No raw output, command text or fixture archives are collected. Exit 0 means
the expected sequence matched, 1 means it did not, and 2 means replay was
unavailable. Reported times cover test execution. CI durations use job
timestamps, so runner startup and any internal capacity wait may be included.
