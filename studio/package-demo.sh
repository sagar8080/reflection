#!/bin/bash
# Build from the repository root using the active Python interpreter.
set -euo pipefail
cd "$(dirname "$0")/.."
export CARGO_TARGET_DIR="$PWD/studio/target"
export PYINSTALLER_CONFIG_DIR="$PWD/.local/pyinstaller-cache"
export PYTHONPATH="$PWD/.local/studio-build:$PWD/.local/python"
mkdir -p .local runs
python3 -m studio.prepare_demo "$@"
(
  cd kernel
  mkdir -p build
  blood build --release kernel.motion.main -o build/motion
)
python3 -m PyInstaller --noconfirm --onedir --name reflection-worker \
  --distpath .local/distribution --specpath .local --workpath .local/pyinstaller \
  --collect-submodules av --exclude-module pandas --exclude-module scipy \
  --exclude-module matplotlib --exclude-module pyarrow --exclude-module PIL \
  --exclude-module torch --exclude-module IPython --exclude-module sklearn studio/observe.py
(cd studio && cargo tauri build --bundles app --ci -- --locked)
bundle="$CARGO_TARGET_DIR/release/bundle/macos/Reflection Studio.app"
resources="$bundle/Contents/Resources"
ditto .local/distribution/reflection-worker "$resources/reflection-worker"
mkdir -p "$resources/robot"
cp local-data/studio/"Robot arm.mp4" local-data/studio/robot.json "$resources/robot/"
cp kernel/build/motion "$resources/"
cp LICENSE "$resources/LICENSE"
codesign --force --deep --sign - "$bundle"
codesign --verify --deep --strict "$bundle"
# Keep a working demo when Cargo cleans or rebuilds its target directory.
dest=$(mktemp -d "$PWD/runs/studio-XXXXXXXX")
ditto "$bundle" "$dest/Reflection Studio.app"
codesign --verify --deep --strict "$dest/Reflection Studio.app"
printf 'Demo ready in %s\n' "$dest"
