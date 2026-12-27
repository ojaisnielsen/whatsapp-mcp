#!/bin/bash
# Runs the WhatsApp bridge (loopback only) and the MCP HTTP server side by side.
# If either one stops, the container exits and Docker's restart policy restarts both.
set -euo pipefail
umask 077

data=$HOME # /data in the image

if ! mkdir -p "$data/store" "$data/outbox/.tmp"; then
  echo "Cannot write to $data: check that data/ belongs to PUID:PGID (and the DSM ACL)" >&2
  exit 1
fi
cd "$data" # the bridge keeps its databases in ./store

args=()
[[ "${WHATSAPP_FULL_HISTORY:-false}" == true ]] && args+=(--full-history-pair)

# The bridge prints the text of every message, and its API token on first start.
# Keep those out of the container log unless explicitly asked for.
if [[ "${WHATSAPP_BRIDGE_VERBOSE:-false}" == true ]]; then
  whatsapp-bridge "${args[@]}" &
else
  whatsapp-bridge "${args[@]}" > >(grep --line-buffered -aE '\[(Client|Database)[^]]* (WARN|ERROR)\]|Successfully connected to WhatsApp|^Starting REST API|^REST API server error') &
fi

# Converted voice messages are temp files, which the bridge only accepts from the outbox.
TMPDIR="$data/outbox/.tmp" python "${APP_DIR:-/app}/serve_http.py" &

trap 'kill $(jobs -p) 2>/dev/null || true' TERM INT
code=0
wait -n || code=$?
kill $(jobs -p) 2>/dev/null || true
wait || true
exit "$code"
