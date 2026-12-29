#!/bin/zsh
# Restore the factory SenseCraft firmware from the backup taken by flash.sh.
set -euo pipefail
cd "${0:A:h}/.."
BACKUP=backups/ee02_factory_sensecraft_16MB.bin
[[ -f $BACKUP ]] || { echo "No backup at $BACKUP"; exit 1; }
echo "Hold BOOT, tap RESET, release BOOT..."
until PORTS=(/dev/cu.usbmodem*(N) /dev/ttyACM*(N)) && (( $#PORTS )); do sleep 0.5; done
PORT=$PORTS[1]
.venv/bin/python -m esptool --port "$PORT" --before default-reset write-flash 0 "$BACKUP"
