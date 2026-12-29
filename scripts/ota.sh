#!/bin/zsh
# Build the firmware and publish it for over-the-air update. The frame installs it at its next
# check-in (within poll_minutes) once the battery is above ota_min_mv; no USB needed.
# The board must already run OTA-capable firmware (0.3.0+, flashed once with scripts/flash.sh).
set -euo pipefail
cd "${0:A:h}/.."

FQBN="esp32:esp32:XIAO_ESP32S3_Plus:PSRAM=opi"
SKETCH=firmware/photo_frame
OUT=cache/firmware

VERSION=$(sed -n 's/^#define FW_VERSION "\(.*\)"/\1/p' $SKETCH/photo_frame.ino)
[[ -n $VERSION ]] || { echo "FW_VERSION not found in $SKETCH/photo_frame.ino"; exit 1; }

arduino-cli compile -b "$FQBN" --library vendor/Seeed_GFX --output-dir "$SKETCH/build" "$SKETCH"

mkdir -p $OUT
FILE="photo_frame-$VERSION.bin"
cp "$SKETCH/build/photo_frame.ino.bin" "$OUT/$FILE"
MD5=$(md5 -q "$OUT/$FILE" 2>/dev/null || md5sum "$OUT/$FILE" | cut -d" " -f1)
printf '{"version": "%s", "file": "%s", "md5": "%s", "published": "%s"}\n' \
  "$VERSION" "$FILE" "$MD5" "$(date +%Y-%m-%dT%H:%M:%S)" > "$OUT/manifest.json.tmp"
mv "$OUT/manifest.json.tmp" "$OUT/manifest.json"
echo "Published $VERSION ($MD5). The frame picks it up at its next check-in."
