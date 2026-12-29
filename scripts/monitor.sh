#!/bin/zsh
# Print serial logs while the board is awake (it vanishes from USB during deep sleep).
until PORTS=(/dev/cu.usbmodem*(N) /dev/ttyACM*(N)) && (( $#PORTS )); do sleep 0.2; done
PORT=$PORTS[1]
exec arduino-cli monitor -p "$PORT" -c baudrate=115200
