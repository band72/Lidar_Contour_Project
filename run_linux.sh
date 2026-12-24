#!/usr/bin/env bash
set -e

echo "================================================================="
echo "       LiDAR Contour Studio Engine (Linux Local Worker)"
echo "================================================================="

if ! command -v python3 &> /dev/null; then
    echo "[ERROR] python3 could not be found. Please install Python 3.10+."
    exit 1
fi

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR"

# Keep packages in ~/.local out of the venv (e.g. a NumPy that conflicts with system GDAL).
export PYTHONNOUSERSITE=1

# A venv is usable only if it can be activated, has pip, and can see system GDAL.
venv_ok() {
    [ -f venv/bin/activate ] &&
        venv/bin/python -m pip --version > /dev/null 2>&1 &&
        grep -qi '^include-system-site-packages *= *true' venv/pyvenv.cfg
}

if ! venv_ok; then
    if [ -d "venv" ]; then
        echo "[!] Existing venv is incomplete or cannot see system GDAL. Rebuilding it..."
    else
        echo "[*] Creating virtual environment..."
    fi
    if ! python3 -m venv --clear --system-site-packages venv; then
        echo "[ERROR] Could not create the virtual environment." >&2
        echo "        On Debian/Ubuntu: sudo apt install python3-venv" >&2
        exit 1
    fi
fi

source venv/bin/activate

# GDAL comes from the system because its Python bindings must match the system library.
if ! python -c "from osgeo import gdal, ogr, osr" || ! command -v gdal_contour > /dev/null; then
    echo "[ERROR] GDAL is missing or not working." >&2
    echo "        On Debian/Ubuntu: sudo apt install python3-gdal gdal-bin" >&2
    exit 1
fi

echo "[*] Ensuring dependencies..."
if ! python -m pip install --quiet --disable-pip-version-check -e .; then
    echo "[ERROR] Dependency installation failed. See the pip output above." >&2
    exit 1
fi

echo "[*] Starting Local LiDAR Processing Engine on http://127.0.0.1:8000"
exec python run_server.py
