#!/usr/bin/env bash
# Installs the desktop app by handing off to the project's main install_desktop.sh.
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$DIR/../.."

if [ ! -f "$ROOT/install_desktop.sh" ] || [ ! -f "$ROOT/pyproject.toml" ]; then
    echo "[ERROR] This script needs the full project, two folders above it." >&2
    echo "        To install without it, use the installer inside the standalone app:" >&2
    echo "          tar -xzf LidarContourStudio-Linux-x86_64.tar.gz" >&2
    echo "          ./LidarContourStudio/install_desktop.sh" >&2
    exit 1
fi

exec bash "$ROOT/install_desktop.sh" "$@"
