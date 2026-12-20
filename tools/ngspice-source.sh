#!/usr/bin/env bash
# Fetch only the official release. Never overwrite an existing archive.
set -euo pipefail
cd "$(dirname "$0")/.."
archive=archives/ngspice-47.tar.gz
sha=894e649651f1838a14095e5a5439e7d3aa63e87ede14d283173fda4fcdef675f
verify() { printf '%s  %s\n' "$sha" "$1" | sha256sum --check -; }
if [[ -e "$archive" ]]; then
    verify "$archive"
    exit
fi
mkdir -p archives
temp=$(mktemp archives/ngspice.XXXXXXXX)
trap 'rm -f -- "$temp"' EXIT
for url in \
    "https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/47/ngspice-47.tar.gz" \
    "https://sourceforge.net/projects/ngspice/files/ng-spice-rework/47/ngspice-47.tar.gz/download"
do
    if curl --fail --silent --show-error --location --proto '=https' --max-time 120 \
        --retry 2 --output "$temp" "$url" && verify "$temp"; then
        ln "$temp" "$archive"
        exit 0
    fi
done
echo "Could not obtain verified NGSPICE 47. See docs/TESTING.md for offline installation." >&2
exit 1
