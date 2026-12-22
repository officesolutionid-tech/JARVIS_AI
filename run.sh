#!/usr/bin/env bash
# JARVIS AI — peluncur Linux / macOS / Termux
# Pemakaian: ./run.sh [port] [opsi server.py lain...]
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-}"
if [[ -z ${PY} ]]; then
	if command -v python3 >/dev/null 2>&1; then PY="python3"; else PY="python"; fi
fi

PORT="${JARVIS_PORT:-8787}"
if [[ $# -gt 0 && "$1" =~ ^[0-9]+$ ]]; then
	PORT="$1"
	shift
fi

exec "${PY}" server.py --host "${JARVIS_HOST:-127.0.0.1}" --port "${PORT}" --open "$@"
