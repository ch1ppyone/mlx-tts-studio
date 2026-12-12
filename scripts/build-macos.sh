#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
python=${STUDIO_BUILD_PYTHON:-.venv/bin/python}
test -x "$python" || { echo "Run bash install.sh first"; exit 1; }
export RUSTFLAGS="${RUSTFLAGS:-} --remap-path-prefix=$HOME=/build"
cargo build --manifest-path src-tauri/Cargo.toml --release --locked
bundle="dist/MLX Studio.app"
mkdir -p "$bundle/Contents/"{MacOS,Resources}
cp "${CARGO_TARGET_DIR:-src-tauri/target}/release/mlx-tts-studio" "$bundle/Contents/MacOS/"
cp src-tauri/icons/icon.icns "$bundle/Contents/Resources/"
"$python" - "$bundle" <<'PY'
import json, plistlib, sys
from pathlib import Path
config = json.loads(Path("src-tauri/tauri.conf.json").read_text())
(Path(sys.argv[1]) / "Contents/Info.plist").write_bytes(plistlib.dumps(dict(
    CFBundleExecutable="mlx-tts-studio", CFBundleName=config["productName"],
    CFBundleShortVersionString=config["version"], CFBundleVersion=config["version"],
    CFBundleIdentifier=config["identifier"], CFBundlePackageType="APPL",
    CFBundleIconFile="icon.icns", NSHighResolutionCapable=True,
    NSMicrophoneUsageDescription="Запись образца голоса для локального синтеза.",
)))
PY
codesign --force --sign - "$bundle"
codesign --verify --strict "$bundle"
