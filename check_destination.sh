#!/usr/bin/env bash
# Fail closed unless GitHub hides this repository from an anonymous request.
set -euo pipefail
if [[ ! "${DEST_REPO:-}" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  echo "Missing or invalid destination repository." >&2
  exit 1
fi
if [[ "${DEST_REPO,,}" == "${GITHUB_REPOSITORY,,}" ]]; then
  echo "Destination must differ from source." >&2
  exit 1
fi
status=$(curl --silent --show-error --location --max-time 15 --output /dev/null --write-out '%{http_code}' "https://api.github.com/repos/$DEST_REPO")
if [[ "$status" != 404 ]]; then
  echo "Destination may be public or visibility could not be checked. Refusing sync." >&2
  exit 1
fi
# An authenticated private checkout must still succeed separately.
