# Hardware facts

Read from Seeed's files, which are linked here rather than copied:
[schematic](https://files.seeedstudio.com/wiki/Epaper/EE02/202000224_XIAO_ePaper_Display_Board_EE02_V1.pdf),
[KiCad source](https://files.seeedstudio.com/wiki/Epaper/EE02/XIAO_ePaper_Display_Board_EE02_V1.0_final_SCH_and_PCB_251202.zip),
[panel datasheet](https://files.seeedstudio.com/wiki/Epaper/EE02/13_3_E6_eInk_Display_module_Datasheet.pdf),
[wiki](https://wiki.seeedstudio.com/getting_started_with_ee02/), and the Seeed_GFX source.

## Parts

| Part | Detail |
|---|---|
| Panel | Seeed 13.3" Spectra 6 (E6), 1200x1600 native (portrait), 208.8x284.7 mm, 0.85 mm glass, 60-pin 0.5 mm FPC. SKU 100088646 |
| Driver board | XIAO ePaper Display Board EE02 (XIAO ESP32-S3 Plus, 16 MB flash, 8 MB OPI PSRAM), 80x43x7 mm. SKU 100067144 |
| Battery | 3.7 V LiPo with a JST PH 2.0 plug. The case fits an EEMB LP103395 (3700 mAh) |
| Antenna | XIAO FPC antenna (U.FL) |

## EE02 pin map (from the KiCad PCB netlist, XIAO pads)

| Function | GPIO | XIAO pin | Notes |
|---|---|---|---|
| BAT_ADC | 1 | D0/A0 | Battery voltage through a divider (firmware assumes 1:2, calibrate against a multimeter) |
| Button 1 "refresh" | 2 | D1 | Active low, 10K pull-up to 3V3, RTC-capable (deep-sleep wake) |
| Button 2 "previous" | 3 | D2 | Active low |
| Button 3 "next" | 5 | D4 | Active low |
| EPD BUSY | 4 | D3 | |
| ADC_EN | 6 | D5 | Drive HIGH to enable the battery divider |
| PWR_EN (panel power) | 43 | D6/TX | `TFT_ENABLE` in Seeed_GFX |
| EPD SPI CLK / MOSI | 7 / 9 | D8 / D10 | |
| EPD CS master / slave | 44 / 41 | | The 13.3" panel has two controllers; each takes half of every row |
| EPD DC | 10 | | |
| EPD RST | 38 | | |

Battery switch `SW1` sits on the board edge next to the buttons and drives P-MOSFET Q3. With USB-C plugged in, Q4 forces Q3 on, so the battery charges regardless of SW1. The battery input is NOT reverse-polarity protected (Q3's body diode faces the battery). Charging is a BQ24070 at about 300 mA. Full power architecture and operating steps: [ee02-board-architecture.md](ee02-board-architecture.md).

## Panel buffer format (Seeed_GFX `T133A01` driver, setup 510)

- 4 bits per pixel, 2 pixels per byte (left pixel in the high nibble), row-major, 1200 px per row: 600 bytes per row, 960000 bytes in total.
- Color codes: white `0x0`, black `0xF`, yellow `0xB`, red `0x6`, blue `0xD`, green `0x2`.
- `driver.h` must contain `BOARD_SCREEN_COMBO 510` and `USE_XIAO_EPAPER_DISPLAY_BOARD_EE02`.
- Arduino FQBN: `esp32:esp32:XIAO_ESP32S3_Plus:PSRAM=opi` (PSRAM is required for the 960 KB buffer).

## USB behavior

- Shows up as `/dev/cu.usbmodem*` (Espressif USB JTAG/serial, VID 0x303a, PID 0x1001).
- The port disappears whenever the ESP32 deep-sleeps; the factory firmware and ours both do this.
- Bootloader mode for flashing: hold BOOT, tap RESET, release BOOT. The port then stays up.

## Frame build

Two ways: [a store-bought frame with a mat](frame-build-12x16.md), or [a 3D-printed insert](frame-build-printed.md).
