#!/bin/sh
# Start the AquaWatch API on a host such as Railway (docs/DEPLOY.md).
# Research prototype on simulated data; read-only analytics, never connects to operational systems.
#
# - Listens on $PORT (set by the host), default 8000.
# - AQUAWATCH_SEED_DEMO=1: on first start (empty store), load the simulated data up to
#   AQUAWATCH_SEED_UNTIL and score it once, so the Live warnings tab has something to show.
#   The store lives on a volume, so later restarts keep crew changes.
set -e

if [ "${AQUAWATCH_SEED_DEMO:-0}" = "1" ] && aquawatch status | grep -q "is empty"; then
    echo "Empty store: loading simulated data and scoring it once (first start only)."
    aquawatch replay --dataset simulated --until "${AQUAWATCH_SEED_UNTIL:-2026-07-31 00:00}"
    aquawatch score
fi

if [ -z "${AQUAWATCH_API_KEY:-}" ]; then
    echo "Warning: AQUAWATCH_API_KEY is not set, so anyone who finds this address can change warnings." >&2
fi

exec aquawatch serve --host 0.0.0.0 --port "${PORT:-8000}"
