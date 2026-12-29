<div align="center">

<h1>eink-display</h1>

<p><b>A colour e-paper photo frame that sleeps between pictures.</b></p>

<p><i>A digital photo frame is a backlit screen on the wall. This one is six inks of e-paper that keep the picture with the power off.</i></p>

<h6>

![Panel](https://img.shields.io/badge/panel-13.3%22%20Spectra%206-233F8E?style=flat-square)
![Board](https://img.shields.io/badge/XIAO%20EE02-ESP32--S3-111111?style=flat-square&logo=espressif&logoColor=white)
![Python](https://img.shields.io/badge/server-Python-111111?style=flat-square&logo=python&logoColor=white)
![Arduino](https://img.shields.io/badge/firmware-Arduino-233F8E?style=flat-square&logo=arduino&logoColor=white)
![Status](https://img.shields.io/badge/status-personal%20build-555555?style=flat-square)

</h6>

<a href="#how-it-works"><b>How it works</b></a> ·
<a href="#features"><b>Features</b></a> ·
<a href="#hardware"><b>Hardware</b></a> ·
<a href="#set-it-up"><b>Set it up</b></a>

<br><br>

<img src="docs/assets/readme/hero.jpg" width="100%" alt="A photo of two macaws, the same photo as the six-colour panel will show it, and a 4x close-up of the dithered pixels around one eye">

<sub>Left: source photo. Middle: <code>render.py</code> output shown in the panel's measured colours. Right: pixel detail at 4x. Sample image: Kodak test suite (kodim23).</sub>

</div>

<br>

## The problem

A 13.3" Spectra 6 panel can only show six colours (black, white, yellow, red, blue, green),
takes about 30 seconds to refresh, and needs a 960 KB buffer per picture. A small battery-powered
board should not be decoding JPEGs and dithering photos. So the work is split: a server (any
Linux or Mac computer, reached over HTTPS) does all the image processing, and the frame only wakes, downloads a ready-made
screen, refreshes if something changed, and goes back to deep sleep.

## How it works

<table>
<tr>
<td width="33%" valign="top">

**1 · Collect photos**

Anything under `photos/` is in the rotation: web uploads, a synced iCloud folder or album,
a chat inbox, or a Google Photos Picker import. Symlinked folders work.

</td>
<td width="33%" valign="top">

**2 · Render on the server**

`server/render.py` crops or fits the photo, sharpens it, then error-diffuses it in OKLab to
the panel's six measured inks and packs it into the panel's native 4-bit buffer.

</td>
<td width="33%" valign="top">

**3 · Wake, fetch, sleep**

The frame wakes on the clock (every 30 minutes by default), calls `GET /api/frame`, refreshes
only on a new picture, and sleeps for as long as the server's `X-Sleep-Seconds` header says.

</td>
</tr>
</table>

```
 photos/   uploads · synced folders · Google Photos Picker
    │
 server/frame_server.py  (127.0.0.1:8377, reached as https://frame.example.com)
    │  fit/crop → sharpen → Burkes dither in OKLab → 1200x1600, 4 bpp → 960,000 bytes
    │  web UI · framectl CLI · shuffled rotation · quiet hours · OTA firmware
    ▼
 XIAO EE02 + 13.3" Spectra 6
    wake (timer or button) → Wi-Fi → HTTPS GET /api/frame + X-Frame-Key → refresh if 200, skip if 204 → deep sleep
```

## The web UI

<div align="center">

<img src="docs/assets/readme/web-ui.jpg" width="720" alt="Frame web page: last check-in, battery 3.91 V, Wi-Fi strength, the photo currently on the panel with a battery badge, an upload form and a library of five thumbnails">

<sub>The server's page at <code>:8377</code>, running on sample Kodak images with a simulated check-in.</sub>

</div>

The page shows the last check-in, battery, Wi-Fi strength and exactly what the panel is
displaying, rendered in its real colours. Upload photos, pick the next one or delete one.
`server/framectl.py` exposes the same controls from the command line, so a script or an
assistant can run the frame too.

## Features

- **Six-colour rendering tuned to the real panel.** The dither palette is the measured Spectra 6 inks rescaled to the panel's own black and white, so dark blues and reds stay dark and light skies don't turn white.
- **Refreshes only when something changes.** A poll with nothing new returns `204` and the panel is never touched.
- **Photos change on the clock.** Shuffled rotation on a fixed interval, quiet hours overnight, pause and resume, and a pinned "show next" queue.
- **Three buttons.** Refresh, previous and next wake the board from deep sleep instantly.
- **Battery badge.** A small green, yellow or red battery icon in the corner, always or only when low.
- **Over-the-air updates with rollback.** `scripts/ota.sh` publishes a build; the frame installs it at its next check-in, only above a battery threshold, and the bootloader falls back if the new image never reaches the server.
- **Panel care built in.** At least 180 s between refreshes, a redraw at least once a day, no refresh below 5 °C, and `framectl.py clear` whitens the panel before storage.
- **Wakes on time.** The server learns the ESP32 RTC's drift from previous sleeps and corrects the next one; Wi-Fi reconnects by cached access point and channel to cut radio time.
- **Printable case.** `case/ee02_case.py` generates a clamp-in case for the EE02 board and a battery cradle as STL files.

## Hardware

| Part | Detail |
|---|---|
| Panel | Seeed 13.3" Spectra 6 (E6) colour e-paper, 1200 x 1600 native, two controllers |
| Driver board | Seeed XIAO ePaper Display Board EE02: XIAO ESP32-S3 Plus, 16 MB flash, 8 MB OPI PSRAM (needed for the frame buffer) |
| Battery | 3.7 V 3700 mAh LiPo, JST PH 2.0 (the board has no reverse-polarity protection) |
| Antenna | XIAO FPC antenna (U.FL) |
| Server | Any Linux or Mac computer that stays on, with an HTTPS address the frame can reach |
| Enclosure | 12 x 16 in picture frame with a mat; EE02 and battery on the back |

Pin map, buffer format and the board's power architecture are in [docs/hardware.md](docs/hardware.md)
and [docs/ee02-board-architecture.md](docs/ee02-board-architecture.md).

## Set it up

You need the parts above, a computer that stays on, [uv](https://docs.astral.sh/uv/), and a domain on
Cloudflare (or any other way to give the server an HTTPS address).

**1. Run the server**

```bash
git clone https://github.com/parthchandak02/eink-photo-frame eink-display && cd eink-display
uv venv .venv && uv pip install -p .venv -r requirements.txt   # exact Linux versions: requirements-lock.txt
cp config.example.json config.json
python3 -c "import secrets;print('FRAME_KEY='+secrets.token_urlsafe(36))" > .env && chmod 600 .env
.venv/bin/python server/frame_server.py
```

Open http://127.0.0.1:8377/ and upload a few photos. To keep it running, use
[deploy/eink-frame.service](deploy/eink-frame.service) on Linux or `scripts/install_service.sh` on a Mac.

**2. Give it an HTTPS address**

The firmware only speaks HTTPS and trusts the certificate authorities Cloudflare uses
(`firmware/photo_frame/certs.h`). With a [Cloudflare tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/):

```bash
cloudflared tunnel login
cloudflared tunnel create photo-frame
cloudflared tunnel route dns photo-frame frame.example.com      # your own domain
cloudflared tunnel run --url http://127.0.0.1:8377 photo-frame
```

Behind another HTTPS proxy, check that your certificate's root is in `certs.h`, and add it if not.

**3. Flash the frame**

Follow [firmware/photo_frame/FLASHING.md](firmware/photo_frame/FLASHING.md): put your Wi-Fi, address and
`FRAME_KEY` in `config.h`, then run `scripts/flash.sh` once over USB. After that, `scripts/ota.sh` updates it over Wi-Fi.

## Who can reach it

Only requests made directly on the server's own computer are let in without a key. Everything else, from your
network or through a proxy, needs `FRAME_KEY`: the frame sends it as `X-Frame-Key`, and a browser asks for a
password (any user name, the key as the password). Without a key set, those requests are refused.
Responses are marked `private, no-store` so a proxy never keeps a photo.

Built firmware contains your Wi-Fi password and the key, so don't share the files in `build/` or `cache/`.

To try the renderer on its own: `.venv/bin/python server/render.py photo.jpg preview.png`.

<details>
<summary><b>Settings (<code>config.json</code>)</b></summary>

```json
{
  "interval_minutes": 60,
  "quiet_start": "23:00",
  "quiet_end": "07:00",
  "render": {"orientation": "portrait", "fit": "cover"},
  "battery_badge": "always"
}
```

| Key | Default | |
|---|---|---|
| `title` | Photo frame | Name shown on the web page |
| `interval_minutes` | 180 | How often the photo changes |
| `poll_minutes` | 30 | How often the frame checks in |
| `quiet_start` / `quiet_end` | 23:00 / 07:00 | No check-ins or changes in between |
| `battery_badge` | `low` | `always`, or only below `low_battery_mv` (3550) |
| `ota_min_mv` | 3600 | No firmware update below this battery voltage |
| `render.orientation` | `landscape` | How the frame hangs; `landscape_rotation` 90 or 270 if upside down |
| `render.fit` | `smart` | `cover` crops; `smart` crops matching orientations and letterboxes the rest over a blurred fill |
| `render.saturation` | 1.4 | Also `exposure`, `shadows`, `highlights`, `sharpness`, `dither` |

</details>

<details>
<summary><b>framectl commands</b></summary>

| Command | |
|---|---|
| `status` | What's showing, battery, next change, settings |
| `list` | Photos in rotation, newest first |
| `show <photo\|latest\|random>` | Queue a photo for the next check-in |
| `next` | Queue a random photo |
| `delete <photo>` | Remove a photo from the library |
| `interval <minutes>` | How often the photo changes |
| `quiet <HH:MM> <HH:MM>` | Quiet hours |
| `pause` / `resume` | Stop or start rotation |
| `clear` | Whiten the panel and pause, before storing the frame |
| `preview <photo>` | Path to a PNG of how it will look on the panel |

`<photo>` can be any unique part of the file name.

</details>

<details>
<summary><b>Project layout</b></summary>

```
server/render.py           Photo to panel buffer: fit, enhance, dither, pack
server/frame_server.py     HTTP server, web UI, rotation, panel care, OTA
server/framectl.py         Command-line control
server/gphotos_import.py   Google Photos Picker import into photos/google/
firmware/photo_frame/      Arduino firmware for the EE02
case/                      Parametric case and battery cradle (STL + generator)
scripts/                   flash, OTA, restore, serial monitor, service install, iCloud album sync
deploy/                    systemd unit
docs/                      Hardware notes and two frame builds
```

</details>

## Licence

MIT, see [LICENSE](LICENSE). Not made by or connected to Seeed Studio.

<br>

<div align="center">
<sub>Built with Python, Pillow, epaper-dithering, Arduino ESP32 and Seeed_GFX.</sub>
</div>
