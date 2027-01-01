#!/bin/sh
# Rebuilds the home scene. Needs Node with Playwright, and Python with numpy, scipy and Pillow.
# Usage: ./build.sh [scale] [out-dir]
set -e
cd "$(dirname "$0")"
scale=${1:-1}; out=${2:-../src/assets}; tmp=$(mktemp -d); mkdir -p "$out"
for shape in wide tall; do
  node layers.cjs "$tmp/$shape" $shape "$scale"
  for mood in dawn night; do python3 compose.py "$tmp/$shape" $mood "$out/$shape-$mood.webp"; done
done
rm -r "$tmp"
