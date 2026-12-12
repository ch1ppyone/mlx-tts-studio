#!/bin/bash
# Build the release kit from a clean Git tree. No local cache or credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
version=$(.venv/bin/python -c 'import json;print(json.load(open("src-tauri/tauri.conf.json"))["version"])')
name="MLX-Studio-$version-macos-arm64"
stage=$(mktemp -d /private/tmp/mlx-studio.XXXXXXXX)
kit="$stage/$name"
mkdir -p "$kit" "$root/dist"
git archive HEAD | tar -xf - -C "$kit"
(
  cd "$kit"
  export CARGO_TARGET_DIR="$root/src-tauri/target"
  export STUDIO_BUILD_PYTHON="$root/.venv/bin/python"
  bash scripts/build-macos.sh
  if grep -aFq "$HOME/" 'dist/MLX Studio.app/Contents/MacOS/mlx-tts-studio'; then
    echo "Build contains a home directory. Check compiler path remapping." >&2
    exit 1
  fi
)
(
  cd "$stage"
  /usr/bin/ditto -c -k --norsrc --keepParent "$name" "$root/dist/$name.zip"
)
cd "$root/dist"
shasum -a 256 "$name.zip" > "$name.zip.sha256"
echo "Prepared dist/$name.zip and checksum. Staging directory: $stage"
