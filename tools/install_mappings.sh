#!/bin/sh
# Copies the FLX-Pad mappings into Mixxx's user folder. Run it yourself; restart Mixxx afterwards.
# --chains also copies the effect chain presets that Extended's Beat FX needs.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd)
mixxx="$HOME/Library/Containers/org.mixxx.mixxx/Data/Library/Application Support/Mixxx"
[ -d "$mixxx" ] || { echo "Mixxx settings folder not found: $mixxx" >&2; exit 1; }
mkdir -p "$mixxx/controllers"
cp "$here"/mappings/dist/* "$mixxx/controllers/"
echo "Mappings copied to $mixxx/controllers"
if [ "${1:-}" = "--chains" ]; then
    mkdir -p "$mixxx/effects/chains"
    cp -n "$here"/mappings/elhanko/chains/*.xml "$mixxx/effects/chains/" || true
    echo "Effect chains copied (existing files were kept)"
fi
