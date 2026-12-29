# Flashing the frame

## Set up the tools once

Install [arduino-cli](https://arduino.github.io/arduino-cli/) and zsh, then from the repo's folder:

```bash
arduino-cli config init
arduino-cli config add board_manager.additional_urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core update-index && arduino-cli core install esp32:esp32@3.3.12
git clone https://github.com/Seeed-Studio/Seeed_GFX.git vendor/Seeed_GFX
git -C vendor/Seeed_GFX checkout 0dfdd7135425be82b5bb4b4b58d74dd51ab29a59
cp firmware/photo_frame/config.h.example firmware/photo_frame/config.h
```

Fill in `config.h`: `WIFI_SSID` and `WIFI_PASSWORD` (a 2.4 GHz network), `SERVER_URL` (your HTTPS address, no
trailing slash) and `FRAME_KEY` (the one in the server's `.env`). Git ignores this file.

## First flash, over USB

1. Check the battery's polarity with a multimeter before you plug it in. The board has no protection against a
   reversed battery.
2. Connect the XIAO's USB-C port with a data cable and run `scripts/flash.sh`. It builds the firmware, saves the
   factory firmware to `backups/` the first time, then uploads.
3. If the script keeps waiting for the board, press RESET. If that doesn't help, hold BOOT while you plug in USB-C.
4. Press RESET to start. `scripts/monitor.sh` shows the log while the board is awake. Expect
   `Wi-Fi up in ...`, then `Received 960000 bytes`.

On the server, `.venv/bin/python server/framectl.py status` should show a `last_check_in` of just now.

## Later updates, over Wi-Fi

Raise `FW_VERSION` in `photo_frame.ino` and run `scripts/ota.sh` on the server's computer. The frame installs it at
its next check-in if the battery is above `ota_min_mv`. If the new version can't reach the server, the board goes
back to the old one by itself.

If you change `FRAME_KEY`, publish firmware with the new key and wait for the frame to install it before you change
the server's `.env`. Otherwise you need the USB cable again.

## If it doesn't work

| Log line | What to check |
|---|---|
| Never `Wi-Fi up` | Name and password, and that the network is 2.4 GHz |
| `HTTP 401` | `FRAME_KEY` in `config.h` and `.env` differ. Restart the server after changing `.env` |
| `HTTP -1` | The address, or a certificate whose root isn't in `certs.h` |
| `No frame buffer` | Build with `PSRAM=opi`, as `flash.sh` does |

`scripts/restore_factory.sh` puts the factory firmware back.
