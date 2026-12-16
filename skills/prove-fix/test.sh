#!/usr/bin/env bash
set -euo pipefail
main() {
    cd "$(dirname "$0")"
    python3 -B -m unittest test_replay
}
if [ "${BASH_SOURCE[0]}" = "$0" ]; then main "$@"; fi
