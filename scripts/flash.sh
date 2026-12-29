#!/bin/zsh
# Build and flash the photo frame firmware.
# Usually no buttons: press RESET (or any frame button) to wake the board and the upload resets it into the
# bootloader by itself. Only if that fails: hold BOOT while plugging in USB-C, then release.
set -euo pipefail
cd "${0:A:h}/.."

FQBN="esp32:esp32:XIAO_ESP32S3_Plus:PSRAM=opi"
SKETCH=firmware/photo_frame
BACKUP=backups/ee02_factory_sensecraft_16MB.bin

[[ -f $SKETCH/config.h ]] || { echo "Create $SKETCH/config.h from config.h.example first"; exit 1; }

arduino-cli compile -b "$FQBN" --library vendor/Seeed_GFX --output-dir "$SKETCH/build" "$SKETCH"

echo "Waiting for the board: press RESET to wake it (fallback: hold BOOT while plugging in USB)..."
until PORTS=(/dev/cu.usbmodem*(N) /dev/ttyACM*(N)) && (( $#PORTS )); do sleep 0.5; done
PORT=$PORTS[1]
echo "Board on $PORT"

if [[ ! -f $BACKUP ]]; then
  mkdir -p backups
  echo "Backing up factory firmware to $BACKUP (one time, ~3 min)..."
  .venv/bin/python -m esptool --port "$PORT" --before default-reset --after no-reset read-flash 0 0x1000000 "$BACKUP.partial"
  mv "$BACKUP.partial" "$BACKUP"
fi

arduino-cli upload -b "$FQBN" -p "$PORT" --input-dir "$SKETCH/build" "$SKETCH"
echo "Flashed. Press RESET on the XIAO to start."
