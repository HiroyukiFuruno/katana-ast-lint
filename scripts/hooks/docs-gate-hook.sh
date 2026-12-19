#!/usr/bin/env bash
set -euo pipefail
case "$1" in
  staged)
    python3 scripts/hooks/file_length.py --staged
    scope="$(python3 scripts/hooks/docs-gate.py staged)"
    scope="${scope%$'\r'}"
    if [[ "$scope" == docs ]]; then exit 0; fi
    # Preserve the existing source-formatting contract for staged Rust files.
    if ! git diff --cached --quiet -- '*.rs'; then
      just fmt
    fi
    ;;
  pushed)
    scope="$(python3 scripts/hooks/docs-gate.py pushed)"
    scope="${scope%$'\r'}"
    if [[ "$scope" == docs || "$scope" == noop ]]; then exit 0; fi
    # Git exports repository-local variables to hooks; full quality tests may
    # create their own fixture repositories. Never let those subprocesses
    # accidentally inherit this worktree's Git directory/index/config.
    local_git_env="$(git rev-parse --local-env-vars)"
    while IFS= read -r name; do
      name="${name%$'\r'}"
      [[ -z "$name" ]] || unset "$name"
    done <<< "$local_git_env"
    just JOBS=2 check
    ;;
  *) exit 2 ;;
esac
