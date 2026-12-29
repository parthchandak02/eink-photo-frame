# EE02 board: power architecture and how to operate it

Sources: [EE02 V1.0 KiCad files](https://files.seeedstudio.com/wiki/Epaper/EE02/XIAO_ePaper_Display_Board_EE02_V1.0_final_SCH_and_PCB_251202.zip), [Seeed wiki](https://wiki.seeedstudio.com/getting_started_with_ee02/), [CNX Software review](https://www.cnx-software.com/2026/02/05/review-of-xiao-epaper-diy-kit-ee02-13-3-inch-color-e-ink-display-with-sensecraft-hmi-and-arduino/).

## Block diagram

```
USB-C 5V ─ F1 2A fuse ─ TVS ─ VBUS ─┬─ BQ24070 charger (U1) ── VSYS ─┬─ TPS62065 buck (U8) ─ 3V3 ─ XIAO + flash
                                    │      │  charge 297 mA          ├─ ME2805 LDO (U4)
                                    │      │  NTC R20 (10K, onboard) │
                                    │      VBAT                      └─ panel power switch U16 (PWR_EN, GPIO43)
                                    │       │                              └─ 13.3" panel HV generators
                                    │       ├─ Q10 (off when USB present) ─ XIAO BAT pad
                                    │       ├─ U17 switch (ADC_EN, GPIO6) ─ 10K/10K divider ─ BAT_ADC (GPIO1)
                                    │       │
                                    │      Q3 P-MOSFET (battery switch)
                                    │       │
                                    │      J3 JST PH 2.0 "BAT 3.7V": pin 1 = +, pin 2 = GND
                                    │
                                    └─ Q4: USB present -> forces Q3 ON (so the battery charges even with SW1 OFF)
SW1 slide switch (silkscreen ON/OFF): ON grounds Q3's gate -> battery connected. OFF -> R34 pulls the gate up -> battery disconnected.
```

## Facts that matter

- **SW1 only matters on battery.** With USB-C plugged in, Q4 turns Q3 on, so the battery is connected and charging whatever SW1 says. With USB unplugged, SW1 OFF fully isolates the battery (no drain while stored).
- **Not reverse-polarity protected.** Q3's body diode points from the board into the battery connector, so a reversed battery is not blocked. Always check polarity with a meter before plugging in.
- **Charge current is about 300 mA.** A flat 3700 mAh cell takes about 12 to 14 hours. The charger has a safety timer; if the CHG LED stops early on a flat cell, unplug and replug USB to restart it.
- **Battery temperature sensing** uses an NTC on the board (R20), not a third wire on the battery. A 2-wire cell is correct.
- **Battery reading:** GPIO1 through a 1:2 divider (10K/10K), enabled by GPIO6 (`ADC_EN`) so the divider does not drain the battery during sleep.
- **LEDs:** CHG solid green = charging. Blinking = no battery seen (normal when the battery is unplugged or SW1 is OFF without USB). Off with USB in and battery connected = charge done.
- **Buttons:** RESET, KEY1 refresh (GPIO2, wakes from sleep), KEY2 previous (GPIO3), KEY3 next (GPIO5). BOOT is the small button on the XIAO module itself.

## How to operate

### Plug in the battery (first time or after rewiring)
1. Unplug USB-C. Slide SW1 to **OFF**.
2. Multimeter on DC volts: red probe in the battery plug's hole that lands on the board's `+`, black in the `-` hole. Expect +3.6 to +4.2 V. If you see a minus sign, stop: it is still reversed.
3. Push the plug straight into J3 (`BAT 3.7V`). Pull on the plug body, never the wires, to remove it.
4. Slide SW1 to **ON**. The board boots from the battery.
5. Plug USB-C in to charge. CHG goes solid green.

### Daily use
- Charging: plug USB-C in. SW1 position does not matter.
- Running on battery: unplug USB-C, SW1 **ON**.
- Storage or shipping: SW1 **OFF** and USB unplugged. Or unplug the battery.
- Before touching the FPC or panel: USB unplugged and SW1 **OFF**.

### Flashing
1. USB-C in (SW1 either way).
2. Hold BOOT on the XIAO, tap RESET, release BOOT.
3. Run `scripts/flash.sh`. Press RESET afterwards to start the new firmware.

### Things not to do
- Do not plug or unplug the panel FPC with any power on.
- Do not run the bare LiPo without checking polarity after any rewiring.
- Do not charge a swollen, hot or punctured cell.
