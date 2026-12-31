#!/bin/sh
# Copies the FLX-Pad mappings into Mixxx's user folder. Quit Mixxx first; open it afterwards.
#
#   sh tools/install_mappings.sh [--chains]
#
# --chains also copies the effect chain presets that Extended's Beat FX needs.
# Works from a clone of the repository and from the unpacked FLXPad-mappings.zip of a release.
# Finds Mixxx's folder on macOS (App Store-style sandbox or not) and on Linux; MIXXX_SETTINGS
# names another one. On Windows, copy the files of mappings/dist by hand into
# %LOCALAPPDATA%\Mixxx\controllers.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
mixxx=${MIXXX_SETTINGS:-}
if [ -z "$mixxx" ]; then
    for folder in \
        "$HOME/Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx" \
        "$HOME/Library/Application Support/Mixxx" \
        "$HOME/.mixxx"; do
        if [ -d "$folder" ]; then mixxx=$folder; break; fi
    done
fi
if [ -z "$mixxx" ] || [ ! -d "$mixxx" ]; then
    echo "Mixxx's settings folder was not found. Open Mixxx once, quit it, and run this again." >&2
    exit 1
fi
if pgrep -xq Mixxx 2>/dev/null || pgrep -xq mixxx 2>/dev/null; then
    echo "Mixxx is open: quit it first, or it may overwrite the copied files when it closes." >&2
    exit 1
fi
mkdir -p "$mixxx/controllers"
cp "$here"/mappings/dist/* "$mixxx/controllers/"
echo "Mappings copied to $mixxx/controllers"
if [ "${1:-}" = "--chains" ]; then
    mkdir -p "$mixxx/effects/chains"
    cp -n "$here"/mappings/elhanko/chains/*.xml "$mixxx/effects/chains/" || true
    echo "Effect chains copied (existing files were kept)"
fi
