# Build without printing: Upsimples 12x16 black frame with mat (no-print)

For a 3D-printed insert in an IKEA frame instead, see [frame-build-printed.md](frame-build-printed.md).

## Key dimensions

| Item | Size |
|---|---|
| Frame interior (rabbet) | 16 x 12 in = 406 x 305 mm |
| Panel outline | 284.7 x 208.8 mm, 0.85 mm glass (fragile, no pressure on the front) |
| Panel active area (13.3", 4:3) | about 270 x 203 mm (10.65 x 7.98 in) |
| Ideal mat opening | about 266 x 199 mm (10.5 x 7.8 in): covers the panel's gray border, crops ~2 mm per side of image |
| EE02 board | 80 x 43 x 7 mm (taller at the XIAO, antenna and USB-C) |
| Battery EEMB LP103395 | 95 x 33 x 10 mm, 3.7 V, 3700 mAh, JST PH 2.0 |

### Mat check
- Opening about 8 x 10.5 in (mat for 8.5x11 prints): use it as is.
- Opening about 8.5 x 11.5 in (mat for 9x12): too big, you would see past the panel edge. Get a custom mat cut to 10.5 x 7.8 in opening, 16 x 12 in outside.
- Opening larger: same, custom mat.

## Stack (front to back)
1. Frame glass or acrylic (clean both sides first, dust shows on e-ink).
2. Mat.
3. Panel, face down, centered in the mat opening. Hold it with painter's or Kapton tape on the panel's outer border only.
4. Foam board or the frame's backboard with a slot cut where the FPC exits.
5. EE02 and battery on the back of the backboard, under a cover (foam board ring or a printed tray).

The frame's rabbet is shallow, so the electronics sit on the back. Plan for 12 to 15 mm of depth behind the backboard. Add equal-height bumpers on the bottom corners (or use a French cleat with the same offset) so the frame hangs flat.

## Steps
1. Bench-test first: panel + EE02 + battery loose on a table. Do not frame anything until the firmware is flashed and a refresh works on battery.
2. Measure: mat opening, rabbet depth, backboard thickness. Note which panel edge the FPC exits.
3. Lay the glass in the frame, then the mat, then the panel face down. Turn it over and check alignment through the glass. Adjust, then tape the panel's border to the mat back.
4. Mark the FPC exit on the backboard. Cut a slot about 5 mm wider than the FPC and 3 mm tall, right at the panel edge.
5. Guide the FPC through the slot in a gentle curve, never a crease. Seat it in the EE02 connector, close the latch.
6. Stick the EE02 to the backboard with double-sided foam tape so the buttons, battery switch and USB-C face the frame's outer edge.
7. Battery: check polarity with a multimeter (red on `+`). Stick it flat with foam tape, away from the hanger, nails and staples. Route the lead without strain.
8. Antenna: tape the FPC antenna flat on the back, away from the battery and any metal.
9. Close the frame tabs. Fit a cover over the electronics leaving USB-C and buttons reachable.
10. Hang it. Check orientation; if the image is upside down set `landscape_rotation` to 270 in `config.json`.

## Battery life (rough)
Measured on a 3700 mAh cell: about 8.5 days at 33 check-ins and 16 refreshes a day, which points to a high sleep current.
Firmware 0.4.0 and later hold the panel lines low in deep sleep, and one check-in a day (`interval_minutes` and `poll_minutes`
at 1440) cuts the rest. Watch the battery reading in the web UI over the first week.

## Safety
- Never press, bend or flex the panel. FPC damage is permanent.
- LiPo: no pressure, no punctures, no sharp edges against it. Do not charge it if it swells.
