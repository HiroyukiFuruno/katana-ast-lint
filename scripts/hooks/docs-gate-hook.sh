#!/usr/bin/env bash
set -euo pipefail
case "$1" in
  staged)
    scope="$(python3 scripts/hooks/docs-gate.py staged)"
    if [[ "$scope" == docs ]]; then exit 0; fi
    # Preserve the existing source-formatting contract for staged Rust files.
    if ! git diff --cached --quiet -- '*.rs'; then
      just fmt
    fi
    ;;
  pushed)
    scope="$(python3 scripts/hooks/docs-gate.py pushed)"
    if [[ "$scope" == docs ]]; then exit 0; fi
    just JOBS=2 check
    ;;
  *) exit 2 ;;
esac
