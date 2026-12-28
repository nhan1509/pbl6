#!/usr/bin/env bash
set -euo pipefail
echo 'Legacy entry point: starting the Pi web mission controller.' >&2
exec "$(dirname "$0")/run_vehicle_web_pi.sh" "$@"
