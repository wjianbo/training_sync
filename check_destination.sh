#!/usr/bin/env bash
# Check that the source token can see unrelated public repos but not the destination.
# The dedicated deploy-key checkout must also succeed before data is written.
set -euo pipefail
if [[ ! "${DEST_REPO:-}" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  echo "Missing or invalid destination repository." >&2
  exit 1
fi
if [[ "${DEST_REPO,,}" == "${GITHUB_REPOSITORY,,}" ]]; then
  echo "Destination must differ from source." >&2
  exit 1
fi
if [[ -z "${VISIBILITY_TOKEN:-}" ]]; then
  echo "Missing GitHub visibility check token." >&2
  exit 1
fi
http_status() {
  curl --disable --silent --show-error --connect-timeout 5 --max-time 15 \
    --retry 2 --retry-delay 2 --retry-max-time 20 \
    --header "Authorization: Bearer $VISIBILITY_TOKEN" \
    --header 'Accept: application/vnd.github+json' \
    --header 'Cache-Control: no-cache' \
    --output /dev/null --write-out '%{http_code}' \
    "https://api.github.com/repos/$1"
}
# A cross-owner public control is essential: a token that cannot see other
# public repositories is not suitable for the negative visibility check.
if ! control=$(http_status actions/checkout); then
  echo "Public visibility control request failed. Refusing sync." >&2
  exit 1
fi
if [[ "$control" != 200 ]]; then
  echo "Public visibility control HTTP $control. Refusing sync." >&2
  exit 1
fi
if ! status=$(http_status "$DEST_REPO"); then
  echo "Destination visibility request failed. Refusing sync." >&2
  exit 1
fi
if [[ "$status" != 404 ]]; then
  echo "Destination visibility HTTP $status (expected 404). Refusing sync." >&2
  exit 1
fi
echo "Destination inaccessible to source token; dedicated SSH checkout required."
