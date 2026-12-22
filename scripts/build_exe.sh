#!/bin/bash
# Build the macOS app bundle and optionally package it as a DMG.

set -e

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( dirname "$SCRIPT_DIR" )"
python_command="${PYTHON:-python3}"

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "The macOS app must be built on macOS." >&2
    exit 1
fi

if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--dmg" ) ]]; then
    echo "Usage: $0 [--dmg]" >&2
    exit 2
fi

echo "==================================="
echo "FileSling PyInstaller Build"
echo "==================================="
echo ""

cd "$PROJECT_ROOT"

# Check if PyInstaller is installed
if ! "$python_command" -m pip show pyinstaller > /dev/null 2>&1; then
    echo "Installing PyInstaller..."
    "$python_command" -m pip install pyinstaller
fi

# Build executable
echo "Building standalone executable..."

"$python_command" -m PyInstaller \
    --name=FileSling \
    --windowed \
    --noconfirm \
    --icon=assets/icons/generated/FileSling.icns \
    --add-data="assets:assets" \
    --hidden-import=paramiko \
    --hidden-import=pydantic \
    --hidden-import=PySide6 \
    --hidden-import=pymobiledevice3 \
    main.py

echo ""
echo "Build complete!"
echo "Executable: $PROJECT_ROOT/dist/FileSling.app"

if [[ "${1:-}" == "--dmg" ]]; then
    dmg_work_dir="$(mktemp -d "$PROJECT_ROOT/dist/.dmg.XXXXXX")"
    trap 'rm -rf -- "$dmg_work_dir"' EXIT

    mkdir "$dmg_work_dir/contents"
    ditto dist/FileSling.app "$dmg_work_dir/contents/FileSling.app"
    ln -s /Applications "$dmg_work_dir/contents/Applications"

    hdiutil create -volname FileSling -srcfolder "$dmg_work_dir/contents" \
        -format UDZO "$dmg_work_dir/FileSling.dmg"
    hdiutil verify "$dmg_work_dir/FileSling.dmg"
    mv -f "$dmg_work_dir/FileSling.dmg" dist/FileSling.dmg
    echo "Disk image: $PROJECT_ROOT/dist/FileSling.dmg"
fi
