#!/usr/bin/env bash
# Linux/macOS counterpart to build.ps1. Same output shape: one zip at the repo
# root holding exactly Mimic and README.txt.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$root"

python packaging/make_icon.py packaging/mimic.ico

python -m pip install --upgrade pip
python -m pip install -e ".[dev]" pyinstaller
python -m PyInstaller --noconfirm --clean packaging/mimic.spec

stage="$root/packaging/release"
rm -rf "$stage"
mkdir -p "$stage"
cp dist/Mimic "$stage/"
cp packaging/README.txt "$stage/"

version="$(python -c 'import mimic_gui; print(mimic_gui.__version__)')"
zip="Mimic-v${version}-linux-x64.zip"
rm -f "$zip"
(cd "$stage" && zip -9 -X "$root/$zip" Mimic README.txt)

echo "Built $zip"
