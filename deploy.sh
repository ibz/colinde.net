#!/usr/bin/env bash
#
# deploy.sh — build the Zola site and sync it to the production server.
#
# Usage: ./deploy.sh [--dry-run]
#   --dry-run   show what rsync would transfer, without changing the server.

set -euo pipefail

# Run from the project root (the directory this script lives in).
cd "$(dirname "$0")"

# Host and port come from .env (not committed; see .env.example).
if [[ ! -f .env ]]; then
    echo "Error: .env not found — copy .env.example to .env and fill it in." >&2
    exit 1
fi
set -a; source .env; set +a
: "${DEPLOY_HOST:?DEPLOY_HOST is not set in .env}"
: "${DEPLOY_PORT:?DEPLOY_PORT is not set in .env}"

DEST="ibz@$DEPLOY_HOST:/var/www/colinde.net/"
SSH="ssh -p $DEPLOY_PORT"

# Zola rewrites every file on each build, so mtimes are useless as a change
# signal. Compare by content (--checksum) and don't copy local mtimes
# (--no-times): unchanged files are left alone, so the server's Last-Modified
# header only moves for pages that actually changed.
# Audio is served from R2 via the /media/* Worker, never from the origin, so
# the local static/audio/ copy (built into public/audio/) is left out.
RSYNC_FLAGS=(-avz --checksum --no-times --delete --exclude '/audio/' -e "$SSH")
if [[ "${1:-}" == "--dry-run" ]]; then
    RSYNC_FLAGS+=(--dry-run)
    echo "== DRY RUN (no changes will be made on the server) =="
fi

echo "== Building site with Zola =="
zola build

echo "== Syncing public/ -> $DEST =="
rsync "${RSYNC_FLAGS[@]}" public/ "$DEST"

echo "== Done =="
