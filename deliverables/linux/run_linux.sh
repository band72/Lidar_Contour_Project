#!/usr/bin/env bash
# Runs LiDAR Contour Studio from source by handing off to the project's main run_linux.sh.
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$DIR/../.."

if [ ! -f "$ROOT/run_linux.sh" ] || [ ! -f "$ROOT/run_server.py" ] || [ ! -f "$ROOT/pyproject.toml" ]; then
    echo "[ERROR] This script needs the full project source, two folders above it." >&2
    echo "        To run without the source, use the standalone app instead:" >&2
    echo "          tar -xzf LidarContourStudio-Linux-x86_64.tar.gz" >&2
    echo "          ./LidarContourStudio/LidarContourStudio" >&2
    exit 1
fi

exec bash "$ROOT/run_linux.sh" "$@"
