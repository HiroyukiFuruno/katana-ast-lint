#!/usr/bin/env bash
set -euo pipefail
: "${1:?version is required}"
version="$(awk -F '"' '/^version = / { print $2; exit }' Cargo.toml)"
exec python3 "$(dirname "$0")/package_crate.py" "${version:?missing Cargo.toml version}"
