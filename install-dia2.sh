#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
DIA2_REVISION=6fd53097ceff90aafe007469c85f6bb7b63b9362
DIA2_SOURCE="$ROOT/.cache/dia2-swift"
if [[ "$(uname -s)" != Darwin || "$(uname -m)" != arm64 ]]; then
  echo "Dia2 requires Apple Silicon macOS 26+ and Swift 6.2+."
  exit 1
fi
if ! xcrun metal --version >/dev/null 2>&1; then
  echo "Install Apple's Metal compiler first: xcodebuild -downloadComponent MetalToolchain"
  exit 1
fi
if [[ ! -d "$DIA2_SOURCE/.git" ]]; then
  git clone https://github.com/xocialize/mlx-dia2-tts-swift.git "$DIA2_SOURCE"
fi
git -C "$DIA2_SOURCE" fetch origin "$DIA2_REVISION"
git -C "$DIA2_SOURCE" checkout --detach "$DIA2_REVISION"
GIT_CONFIG_COUNT=3 GIT_CONFIG_KEY_0=http.version GIT_CONFIG_VALUE_0=HTTP/1.1 \
GIT_CONFIG_KEY_1=http.lowSpeedLimit GIT_CONFIG_VALUE_1=1024 \
GIT_CONFIG_KEY_2=http.lowSpeedTime GIT_CONFIG_VALUE_2=60 \
  swift build --package-path "$ROOT/native/dia2" -c release --product studio-dia2 --force-resolved-versions -j 4
echo "Dia2 runtime ready. Restart the studio to use it."
