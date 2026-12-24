#!/usr/bin/env bash
# Build standalone Linux binary
set -e

echo "======================================================="
echo "Building LiDAR Contour Studio Standalone Linux Binary"
echo "======================================================="

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
pip install pyinstaller pywebview -e .

pyinstaller --clean --noconfirm LidarContourStudio.spec

echo ""
echo "Build finished! Binary located in dist/LidarContourStudio/LidarContourStudio"
