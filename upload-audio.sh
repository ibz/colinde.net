#!/usr/bin/env bash
#
# upload-audio.sh — push NEW episode MP3s from static/audio/ to the R2 bucket.
#
# Usage:
#   ./upload-audio.sh --check      count what is local vs. in the bucket
#   ./upload-audio.sh --dry-run    list what would be uploaded, change nothing
#   ./upload-audio.sh              upload
#   ./upload-audio.sh --prune --dry-run   list bucket MP3s with no local copy
#   ./upload-audio.sh --prune      delete those from the bucket (asks first)
#
# Only files missing from the bucket are uploaded (--ignore-existing): an MP3
# never changes once generate.sh has written it, so anything already there is
# left alone. MP3s go at the bucket ROOT, where media-proxy.js expects them
# (colinde.net/media/<name>.mp3 -> media.colinde.net/<name>.mp3).
#
# Uploading uses `rclone copy`, which never deletes at the destination.
# Deleting is only ever done by --prune, which removes MP3s at the bucket root
# that no longer exist in static/audio/ (nothing in subfolders, nothing that
# isn't an .mp3, nothing a content/*.md still uses). It lists them and asks for confirmation, and refuses to run
# when static/audio/ has no MP3s at all (wrong checkout, nothing generated),
# since that would delete everything.
#
# One-time setup:
#   1. sudo pacman -S rclone
#   2. Cloudflare dashboard -> R2 -> Manage API tokens -> Create API token:
#      permission "Object Read & Write", scoped to the colinde bucket.
#      Note the Access Key ID, Secret Access Key and the S3 endpoint
#      (https://<account-id>.r2.cloudflarestorage.com).
#   3. rclone config create r2 s3 \
#          provider=Cloudflare \
#          access_key_id=<Access Key ID> \
#          secret_access_key=<Secret Access Key> \
#          endpoint=https://<account-id>.r2.cloudflarestorage.com \
#          acl=private no_check_bucket=true

set -euo pipefail
cd "$(dirname "$0")"

BUCKET="${R2_BUCKET:-colinde}"
REMOTE="${R2_REMOTE:-r2}"
SRC="static/audio"
DEST="$REMOTE:$BUCKET"

command -v rclone >/dev/null 2>&1 || { echo "Error: rclone is not installed (see the setup notes at the top)." >&2; exit 1; }
rclone listremotes | grep -qx "$REMOTE:" || { echo "Error: no rclone remote '$REMOTE' (see the setup notes at the top)." >&2; exit 1; }
[[ -d "$SRC" ]] || { echo "Error: $SRC does not exist — run ./generate.sh first." >&2; exit 1; }

# Only finished episode files: *.mp3 at the top of static/audio/, skipping
# generate.sh's in-progress hidden ".<name>.part.mp3" files.
FILTER=(--filter '- /.*' --filter '+ /*.mp3' --filter '- **')

CHECK=0 DRY=0 PRUNE=0
for arg in "$@"; do
    case "$arg" in
        --check)   CHECK=1 ;;
        --dry-run) DRY=1 ;;
        --prune)   PRUNE=1 ;;
        *) echo "Error: unknown option '$arg' (see the usage at the top)." >&2; exit 1 ;;
    esac
done

local_list() { find "$SRC" -maxdepth 1 -type f -name '*.mp3' ! -name '.*' -printf '%f\n' | sort; }
remote_list() { rclone lsf "$DEST" "${FILTER[@]}" --max-depth 1 --files-only | sort; }

if (( CHECK )); then
    echo "local:  $(local_list | wc -l) MP3s in $SRC"
    remote_files="$(remote_list)" || { echo "Error: could not list $DEST (wrong bucket name, endpoint or key?)." >&2; exit 1; }
    echo "bucket: $(printf '%s' "$remote_files" | grep -c .) MP3s in $DEST"
    exit 0
fi

if (( PRUNE )); then
    local_files="$(local_list)"
    if [[ -z "$local_files" ]]; then
        echo "Error: no MP3s in $SRC — refusing to prune (it would empty the bucket)." >&2
        exit 1
    fi
    remote_files="$(remote_list)" || { echo "Error: could not list $DEST — refusing to prune." >&2; exit 1; }
    # In the bucket but not local.
    mapfile -t gone < <(comm -13 <(printf '%s\n' "$local_files") <(printf '%s\n' "$remote_files") | sed '/^$/d')
    # Never delete audio a page still uses, even if its local copy is missing.
    declare -A used=()
    while IFS= read -r f; do used[$f]=1; done < <(
        sed -n 's/^audio_file = "\(.*\)"$/\1/p' content/*.md 2>/dev/null)
    keep=() del=()
    for f in "${gone[@]}"; do
        if [[ -n "${used[$f]:-}" ]]; then keep+=("$f"); else del+=("$f"); fi
    done
    if [[ ${#keep[@]} -gt 0 ]]; then
        echo "== keeping ${#keep[@]} MP3(s) missing locally but still used by content/*.md =="
        printf '  %s\n' "${keep[@]}"
    fi
    gone=("${del[@]}")
    if [[ ${#gone[@]} -eq 0 ]]; then
        echo "Nothing to prune."
        exit 0
    fi
    echo "== ${#gone[@]} MP3(s) in $DEST with no copy in $SRC =="
    printf '  %s\n' "${gone[@]}"
    if (( DRY )); then
        echo "== DRY RUN — nothing deleted =="
        exit 0
    fi
    if [[ ! -t 0 ]]; then
        echo "Error: --prune asks for confirmation; run it from a terminal." >&2
        exit 1
    fi
    read -r -p "Delete these ${#gone[@]} file(s) from the bucket? Pages still linking to them will lose their audio. [y/N] " ans
    [[ "$ans" == [yY] || "$ans" == [yY][eE][sS] ]] || { echo "Aborted, nothing deleted."; exit 1; }
    list="$(mktemp)"
    trap 'rm -f "$list"' EXIT
    printf '%s\n' "${gone[@]}" > "$list"
    rclone delete "$DEST" --files-from-raw "$list" --max-depth 1 -v
    echo "== deleted ${#gone[@]} file(s) =="
    exit 0
fi

RCLONE_FLAGS=(
    "${FILTER[@]}"
    --ignore-existing
    --header-upload 'Content-Type: audio/mpeg'
    --header-upload 'Cache-Control: public, max-age=1209600, immutable'
    --transfers 8
)
if (( DRY )); then
    RCLONE_FLAGS+=(--dry-run -v)
    echo "== DRY RUN — nothing will be written =="
else
    RCLONE_FLAGS+=(--progress)
fi

echo "== $SRC -> $DEST (new files only) =="
rclone copy "$SRC" "$DEST" "${RCLONE_FLAGS[@]}"

(( DRY )) && exit 0
echo "== done. spot-check: =="
echo "   curl -sI https://colinde.net/media/<name>.mp3 | head -5"
