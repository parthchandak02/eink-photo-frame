# 13.3" Spectra 6 photo frame -- physical build

## Design target
Wall-mounted, gallery look, flush to the wall, electronics + battery hidden inside. (Desk/kickstand was rejected in favor of wall mount.)

## Print files (all free)
- Primary: Printables model 1588184 "E-Ink Painting Frame for Seeed 13.3 Spectra" -- 4 dovetail insert plates, parametric Fusion 360 file, passe-partout window 27x20.2cm. Built for this exact panel + EE02 + LiPo inside an IKEA LOMVIKEN 30x40.
- Wall mount: Printables 189905 French cleat (alternative 52617).
- Alternative shell: Cults3D "IKEA RODALM Hack 13.3 Spectra e-ink frame mounts XIAO EE02" (free, needs a Cults3D login) + MakerWorld 782650 command-strip hanger.

## Print settings
PLA, 0.1mm layers, +/-0.1mm XY compensation (for the dovetails), ~6-7h total on a Bambu A1 Mini.

## Hardware
- Frame: IKEA LOMVIKEN 30x40cm (gallery shell).
- M2x8 screws + M3 nuts (M2 into the frame, M3 for the cleat).
- Right-angle USB-C adapter so you can charge without pulling the frame off the wall.
- French cleat: print two rails, screw one to the wall and one to the frame back -- flush, level, removable.
- Mat board is optional: the printed insert is what carries the panel. Keep the mat only if its aperture is ~27x20.2cm.

## Assembly order
1. Bench-test the display first (see [ee02-board-architecture.md](ee02-board-architecture.md)).
2. Panel into the printed insert.
3. EE02 + battery behind the panel.
4. Backplate on.
5. French cleat to the wall.

## Gotchas
- Snip the LOMVIKEN clip tips.
- Cut a slot in the backplate for the FPC.
- Spacers carry the load -- never let the panel front take pressure.
- Verify battery polarity before the first plug.

## Build guides
- myembeddedstuff.com/diy-13-3-spectra-e-ink-photo-frame (full RODALM-hack walkthrough)
- reddit r/eink thread 1rcm3a0 (no-print mat-board build)
- CNX Software EE02 review (unboxing + SenseCraft HMI + Arduino walkthrough)
