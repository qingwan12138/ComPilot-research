#!/usr/bin/env bash
# Run on a fresh Ubuntu 22.04 x86_64 CPU host; no experiment/model service starts.
set -euo pipefail
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$here/cpu_environment_bundle.py" restore "$@"
