#!/bin/bash
# Build the self-contained arm64 DMG from tracked source and locked wheels.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
test "$(uname -m)" = arm64
git diff --quiet HEAD -- app src-tauri pyproject.toml uv.lock scripts || {
  echo "Commit the application changes before packaging." >&2
  exit 1
}
stage=$(mktemp -d /private/tmp/mlx-studio.XXXXXXXX)
echo "Staging in $stage"
kit="$stage/build"
image="$stage/image"
mkdir -p "$kit" "$image" "$root/dist"
git archive HEAD | tar -xf - -C "$kit"
cd "$kit"
uv sync --managed-python --python 3.11 --locked --no-dev
version=$(.venv/bin/python -c 'import json;print(json.load(open("src-tauri/tauri.conf.json"))["version"])')
name="MLX-Studio-$version-macos-arm64"
export CARGO_TARGET_DIR="$root/src-tauri/target"
bash scripts/build-macos.sh
bundle="$image/MLX Studio.app"
mv "dist/MLX Studio.app" "$bundle"
payload="$bundle/Contents/Resources/Studio"
mkdir -p "$payload/runtime/bin" "$payload/runtime/lib"
cp -R app LICENSE "$payload/"
base=$(.venv/bin/python -c 'import sys;print(sys.base_prefix)')
cp "$base/bin/python3.11" "$payload/runtime/bin/"
rsync -a --exclude=__pycache__ --exclude='*.pyc' --exclude=site-packages   "$base/lib/" "$payload/runtime/lib/"
rsync -a --exclude=__pycache__ --exclude='*.pyc'   .venv/lib/python3.11/site-packages "$payload/runtime/lib/python3.11/"
test -f "$payload/runtime/lib/python3.11/LICENSE.txt"
"$payload/runtime/bin/python3.11" -E -s -B -c 'import sys, mlx.core, mlx_audio, fastapi, numpy, torch, en_core_web_sm; assert sys.prefix == sys.base_prefix; print(sys.prefix)'
if grep -aFq "$HOME/" "$bundle/Contents/MacOS/mlx-tts-studio"; then
  echo "Build contains a home directory" >&2
  exit 1
fi
codesign --force --sign - "$bundle"
codesign --verify --strict "$bundle"
ln -s /Applications "$image/Applications"
hdiutil create -quiet -volname "MLX Studio" -srcfolder "$image" -fs HFS+ -format UDZO "$stage/$name.dmg"
hdiutil verify -quiet "$stage/$name.dmg"
mv "$stage/$name.dmg" "$root/dist/"
cd "$root/dist"
shasum -a 256 "$name.dmg"
