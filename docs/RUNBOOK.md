# Runbook — Generating the Weather PNG

Operational guide for producing the weather PNG for a TRMNL e-ink display.
Defaults to the TRMNL OG (2-bit 800×480) and also targets the TRMNL X (4-bit
1872×1404) or any custom panel — see [§5 Configuration](#5-configuration) and
the [panel geometry note](#panel-geometry-and-framing). For
design/layout details see [`../README.md`](../README.md).

---

## 1. What it does

On each run the service:

1. Checks the cache: if an image for the same coordinates, **provider, panel
   geometry and display options** was generated in the last 15 minutes, returns
   it (unless `--no-cache`) and stops here.
2. Fetches the hourly forecast and current conditions from the configured
   **provider** (`--provider` / `TRMNL_PROVIDER`):
   - **NWS** (default, US only): the **digital DWML** hourly forecast plus the
     MapClick **JSON** current observation + worded forecast (two requests).
   - **Open-Meteo** (global): the **Forecast API**, which returns the hourly
     forecast and the current conditions in a single request.

   With the default `nws` provider, a point **outside NWS coverage** (US and
   territories) automatically switches to Open-Meteo; an explicit `--provider` /
   `TRMNL_PROVIDER` disables that.
3. Renders a monochrome PNG at the configured panel size and bit depth
   (800×480, 2-bit / 4 grey levels by default; the TRMNL X is 1872×1404, 4-bit).
4. Writes it to
   `images/img_<lat>_<lon>_<nws|om>_<width>_<height>_<bit_depth>_<l|d>_<i|m>_<12|24>_<aqi|uv>_<unix-ts>.png`
   and prints a JSON result.

If the observation/current-conditions fetch fails, the render still succeeds
using the current forecast hour as a fallback.

---

## 2. Prerequisites

- **Python 3.10+**
- **[uv](https://docs.astral.sh/uv/)** *or* plain **`pip`** (both shown below)
- Outbound HTTPS to the forecast provider — `forecast.weather.gov` (NWS) or
  `api.open-meteo.com` (Open-Meteo) — and, for AQI/UV,
  `air-quality-api.open-meteo.com`

Fonts (Inter + DejaVu) are vendored in the package — no system fonts required.

---

## 3. One-time setup

From the project root, choose **one** of:

```bash
# uv — creates .venv/ and installs dependencies:
uv sync

# pip / plain Python:
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt   # or: pip install .  (also installs the CLI)
```

Verify the install:

```bash
uv run trmnl-nws-weather --help     # uv
python -m trmnl_nws_weather --help  # pip / plain Python
```

> **Every command below uses `uv run trmnl-nws-weather …`.** If you installed
> with pip, substitute `python -m trmnl_nws_weather …` (identical arguments).

### Set your location

Defaults render for Intercourse, PA. Point it at your location either with
`--lat`/`--lon` flags, or persistently via a `.env` file: copy the documented
[`.env.example`](../.env.example) to `.env` in the project root and edit the
coordinates (and anything else you want to change).

---

## 4. Generate a PNG

### 4a. Send to TRMNL (webhook image) — most common

This is how most people use the tool: render the current weather and POST it
straight to a TRMNL panel via the
**[Webhook Image](https://help.trmnl.com/en/articles/13213669-webhook-image)**
plugin.

1. In TRMNL: **Plugins → Webhook Image → Add to my plugins**, name the instance,
   and copy the private **webhook URL** (treat it like a password).
2. Render and upload in one step:

```bash
uv run trmnl-nws-weather --once \
  --webhook "https://usetrmnl.com/api/plugin_settings/<your-uuid>/image"
```

To avoid repeating the URL, store it in `.env` as `TRMNL_WEBHOOK_URL` and call
`--webhook` with no argument (a URL on the command line still overrides it):

```bash
uv run trmnl-nws-weather --once --webhook
```

The tool renders the PNG, then POSTs it as `Content-Type: image/png`.
On success you'll see the upload logged and the usual JSON on stdout:

```text
INFO Wrote img_40.0404_-76.3042_800_480_2_l_i_12_1780590454.png (Intercourse PA)
INFO Uploading img_40.0404_-76.3042_800_480_2_l_i_12_1780590454.png (... bytes) to https://usetrmnl.com/...
INFO Webhook response: 200 OK
```

TRMNL limits webhook images to **5 MB** and **12 uploads/hour** — the output is
~tens of KB, and refreshing every 30 minutes (2/hour) stays well inside both.

**Keep it current with a scheduler.** Run the command on a timer:

```bash
# Linux/macOS — crontab -e, every 30 minutes:
*/30 * * * * cd /path/to/trmnl-nws-weather && uv run trmnl-nws-weather --once --webhook "https://usetrmnl.com/api/plugin_settings/<your-uuid>/image" >> /tmp/trmnl.log 2>&1
```

```powershell
# Windows — Task Scheduler, repeat every 30 minutes:
schtasks /Create /SC MINUTE /MO 30 /TN trmnl-nws-weather /TR `
  "powershell -NoProfile -Command \"cd C:\path\to\trmnl-nws-weather; uv run trmnl-nws-weather --once --webhook 'https://usetrmnl.com/api/plugin_settings/<your-uuid>/image'\""
```

(Set your location once in `.env` so the scheduled command stays short, or add
`--lat`/`--lon` to the command.)

### 4b. One image to a file (no upload)

```bash
uv run trmnl-nws-weather --once
```

Progress logs go to **stderr**; the result is printed to **stdout** as JSON:

```text
INFO Fetching forecast: https://forecast.weather.gov/MapClick.php?...FcstType=digitalDWML
INFO Fetching observation: https://forecast.weather.gov/MapClick.php?...FcstType=json
INFO Observed: Fair, 67.0°F at Intercourse, Lancaster Airport
INFO Wrote img_40.0404_-76.3042_800_480_2_l_i_12_1780590454.png (Intercourse PA)
```

```json
{"filename": "img_40.0404_-76.3042_800_480_2_l_i_12_1780590454.png", "cached": false, "description": "Intercourse PA"}
```

The PNG is the file named by `"filename"` (under the output directory). On a
cache hit, `"cached"` is `true` and no fetch/render occurs. Capture just the
JSON with `2>/dev/null`.

### 4c. One image from committed sample data (offline / no network)

```bash
uv run trmnl-nws-weather --once --xml docs/MapClick.php.xml --obs docs/MapClick.json
```

Use this to test rendering changes deterministically. `--obs` is optional; omit
it to exercise the "no observation" fallback path.

### 4d. Continuous service or web server

```bash
# Re-render on an interval (TRMNL_REFRESH_SECONDS, default 1800 = 30 min):
uv run trmnl-nws-weather

# Or serve the latest image over HTTP at /weather (default port 8400):
uv run trmnl-nws-weather --webserver --port 8080

# Bind to localhost only (e.g. behind a reverse proxy):
uv run trmnl-nws-weather --webserver --host 127.0.0.1 --port 8080
```

The server is multi-threaded and, on a cache miss, renders a fresh image
(fetching from weather.gov) no more often than once per 60 seconds even if
`TRMNL_CACHE_SECONDS` is lower. Responses carry `Cache-Control`/`Last-Modified`
headers. It binds to all interfaces (`0.0.0.0`) by default; set `--host` /
`TRMNL_HOST_ADDRESS` to restrict it.

The service runs forever; stop with `Ctrl+C`. A transient fetch error is logged
and retried next interval — the loop does not exit. (The webhook method in 4a is
simpler for most users; use these when you want a long-running process or to
pull the image yourself.)

### 4e. Variations (units / theme / output location)

```bash
# Open-Meteo provider (global coverage; defaults to metric units):
uv run trmnl-nws-weather --once --provider open-meteo --lat 52.52 --lon 13.41

# Metric units (°C, km/h):
uv run trmnl-nws-weather --once --units metric

# Dark theme (white on black):
uv run trmnl-nws-weather --once --theme dark

# Target the TRMNL X panel (1872×1404, 4-bit) via the device preset:
uv run trmnl-nws-weather --once --device x

# Or a custom panel size / bit depth directly:
uv run trmnl-nws-weather --once --width 1024 --height 600 --bit-depth 4

# Write somewhere else:
uv run trmnl-nws-weather --once --output-dir /path/to/out
```

### 4f. All CLI options

| Flag | Description |
| --- | --- |
| `--once` | Render a single image and exit |
| `--xml PATH` | Load forecast XML from a file instead of the network |
| `--obs PATH` | Load observation JSON from a file (pairs with `--xml`) |
| `--lat DEG` | Override latitude, decimal -90..90 (requires `--lon`) |
| `--lon DEG` | Override longitude, decimal -180..180 (requires `--lat`) |
| `--provider {nws,open-meteo}` | Weather provider: NWS (US only, default) or Open-Meteo (global) |
| `--units {imperial,metric}` | Override unit system (default: imperial for NWS, metric for Open-Meteo) |
| `--theme {light,dark}` | Override theme |
| `--time-format {12,24}` | Override time format |
| `--data-field {aqi,uv}` | Top-left metric box: air quality index (default) or UV index |
| `--device {og,x}` | Panel preset (TRMNL OG or X); overrides `--width`/`--height`/`--bit-depth` |
| `--width INT` | Panel width in px, 200..4000 (default 800) |
| `--height INT` | Panel height in px, 200..4000 (default 480) |
| `--bit-depth {1,2,4,8}` | Monochrome grey-ramp depth (default 2 = 4 levels) |
| `--output-dir PATH` | Override the images output directory |
| `--no-cache` | Always render, ignoring any recent cached image |
| `--webhook [URL]` | POST the generated image to a webhook URL and exit; the URL may be omitted when `TRMNL_WEBHOOK_URL` is set |
| `--webserver` | Run a web server to serve the weather image |
| `--host ADDR` | Address the web server binds to, overriding `TRMNL_HOST_ADDRESS` (default `0.0.0.0` = all interfaces; `127.0.0.1` = localhost only) |
| `--port INT` | Port for the web server (default: 8400) |
| `-v`, `--verbose` | Enable debug logging |

---

## 5. Configuration

CLI flags override environment variables, which override defaults.

Values outside the listed range (or otherwise invalid) are rejected with a
warning and the default is used instead.

| Env var | Default | Range / allowed | Purpose |
| --- | --- | --- | --- |
| `TRMNL_PROVIDER` | `nws` | `nws` or `open-meteo` | Weather provider: NWS (US only) or Open-Meteo (global). Unset/`nws`, a point outside NWS coverage auto-switches to Open-Meteo |
| `TRMNL_LATITUDE` | `40.0404` | -90 to 90 | Forecast point latitude |
| `TRMNL_LONGITUDE` | `-76.3042` | -180 to 180 | Forecast point longitude |
| `TRMNL_UNITS` | provider default | `imperial` or `metric` | `imperial` (°F/mph) or `metric` (°C/km/h). Unset, it follows the provider: imperial for NWS, metric for Open-Meteo |
| `TRMNL_THEME` | `light` | `light` or `dark` | `light` (black on white) or `dark` |
| `TRMNL_DEVICE` | *(empty)* | `og` or `x` | Panel preset; overrides the three values below |
| `TRMNL_WIDTH` | `800` | 200 to 4000 | Panel width in px |
| `TRMNL_HEIGHT` | `480` | 200 to 4000 | Panel height in px |
| `TRMNL_BIT_DEPTH` | `2` | `1`, `2`, `4`, or `8` | Monochrome grey-ramp depth (2 = 4 levels, 4 = 16) |
| `TRMNL_REFRESH_SECONDS` | `1800` | 60 to 86400 | Service re-render interval |
| `TRMNL_GRAPH_WINDOW_HOURS` | `18` | 1 to 720 | Temperature graph time span |
| `TRMNL_GRAPH_NOW_POSITION` | `0.0` | 0.0 to 1.0 | "Now" position in graph (0 = left) |
| `TRMNL_FORECAST_HOURS` | `6` | 1 to 240 | Columns in the forecast strip |
| `TRMNL_CACHE_SECONDS` | `900` | 0 to 86400 | Cache window for same coordinates + geometry + display options |
| `TRMNL_TIME_FORMAT` | `12` | `12` or `24` | Time format, 12 or 24 hour |
| `TRMNL_CLEANUP_AGE_SECONDS` | `21600` | 0 to 604800 | Age of files to delete (seconds) |
| `TRMNL_OUTPUT_DIR` | `images` | any path | Output directory |
| `TRMNL_DATA_FIELD` | `aqi` | `aqi` or `uv` | Top-left metric box: air quality index or UV index |
| `TRMNL_AQI_PROVIDER` | `open-meteo` | `open-meteo` or `none` | AQI source: `open-meteo` (free, no key) or `none` |
| `TRMNL_AQI_URL` | *(empty)* | `http`/`https` URL | Custom `{"aqi": N}` endpoint; overrides the provider |
| `TRMNL_WEBHOOK_URL` | *(empty)* | `http`/`https` URL | Default URL for `--webhook` when none is given on the CLI |
| `TRMNL_HOST_ADDRESS` | `0.0.0.0` | any host/IP | Web server bind address (`--webserver`); `0.0.0.0` = all interfaces, `127.0.0.1` = localhost only |
| `TRMNL_TRUST_PROXY_HEADERS` | `false` | `true` or `false` | Trust `X-Real-IP`/`X-Forwarded-For` for client-IP logging; enable only behind a trusted reverse proxy |

| CLI flag | Purpose |
| --- | --- |
| `--once` | Render a single image and exit |
| `--xml PATH` | Load forecast XML from a file instead of the network |
| `--obs PATH` | Load observation JSON from a file (pairs with `--xml`) |
| `--lat DEG` | Override latitude, decimal -90..90 (requires `--lon`) |
| `--lon DEG` | Override longitude, decimal -180..180 (requires `--lat`) |
| `--provider {nws,open-meteo}` | Weather provider: NWS (US only, default) or Open-Meteo (global) |
| `--units {imperial,metric}` | Override unit system (default: imperial for NWS, metric for Open-Meteo) |
| `--theme {light,dark}` | Override theme |
| `--data-field {aqi,uv}` | Top-left metric box: air quality index (default) or UV index |
| `--device {og,x}` | Panel preset; overrides `--width`/`--height`/`--bit-depth` |
| `--width INT` | Panel width in px (200..4000) |
| `--height INT` | Panel height in px (200..4000) |
| `--bit-depth {1,2,4,8}` | Monochrome grey-ramp depth |
| `--output-dir PATH` | Override output directory |
| `--no-cache` | Always render, ignoring any recent cached image |
| `--webserver` | Run a web server serving the image at `/weather` |
| `--host ADDR` | Web server bind address; overrides `TRMNL_HOST_ADDRESS` |
| `--port INT` | Web server port (default 8400) |
| `-v`, `--verbose` | Debug logging |

**Change the location** (example — Denver, CO):

```bash
# Command-line flags (both required together; values truncated to 4 decimals):
uv run trmnl-nws-weather --once --lat 39.7392 --lon -104.9903
```

```powershell
# Or via environment variables (PowerShell):
$env:TRMNL_LATITUDE = "39.7392"; $env:TRMNL_LONGITUDE = "-104.9903"
uv run trmnl-nws-weather --once
```

`--lat` / `--lon` must be decimal degrees within range (-90..90 latitude,
-180..180 longitude); invalid or out-of-range values are rejected with an error.
With the default **NWS** provider the point must be within US coverage (United
States and territories); a point elsewhere automatically switches to the global
**Open-Meteo** provider (override or force with `--provider` /
`TRMNL_PROVIDER`).

**Persist settings with a `.env` file.** Copy [`.env.example`](../.env.example)
to `.env` in the project root; it is loaded automatically on every run. A
minimal example for a second city (Boring, Oregon):

```dotenv
# .env
TRMNL_LATITUDE=45.4318
TRMNL_LONGITUDE=-122.3756
TRMNL_UNITS=imperial
TRMNL_THEME=light
# Top-left metric box: aqi (default) or uv (UV index).
TRMNL_DATA_FIELD=aqi
# AQI: built-in free Open-Meteo by default; set a custom sensor URL if you have one.
TRMNL_AQI_PROVIDER=open-meteo
# TRMNL_AQI_URL=http://my-sensor.local/aqi
```

### Panel geometry and framing

Pick a panel the easy way with a **device preset** (`--device` / `TRMNL_DEVICE`),
which sets size and bit depth together and overrides the individual
`--width`/`--height`/`--bit-depth` flags (and their env vars):

| Preset | Model | Size | Bit depth |
| --- | --- | --- | --- |
| `og` | TRMNL OG Model | 800 × 480 | 2-bit (4 grey levels) |
| `x` | TRMNL X Model | 1872 × 1404 | 4-bit (16 grey levels) |

**Design decision — the layout is authored for 5:3 landscape only.** Everything
is drawn in a fixed 800 × 480 (5:3) coordinate space and scaled uniformly to the
target panel, so the design looks identical at any resolution and there is a
single layout to maintain. We deliberately do **not** re-flow the layout for
other aspect ratios.

The TRMNL X panel is **4:3 (1872 × 1404), not 5:3.** Rather than distort or
re-design the layout for it, the renderer keeps the content at its native 5:3
aspect, centres it, and fills the remaining area with **whitespace framed by a
double-line border**. The result fills the entire X display while the content
proportions are unchanged. Any non-5:3 panel (within a small tolerance) gets the
same framed treatment; a panel that *is* 5:3 (e.g. a 1600 × 960) fills edge to
edge with no border. In **dark** mode the border is omitted — a bright white
frame on the black letterbox is distracting, so the whitespace alone separates
the content from the panel edge. Implementation detail: see `render._finalize` /
`render._draw_border`.

> **Bit depth is a panel capability, not just a quality knob.** 4-bit only
> looks better on a panel that actually renders 16 grey levels (the X). On a
> 2-bit panel, leave it at the default — the `og` preset and the defaults
> already match that hardware.

### Top-left metric box: AQI or UV index

The top-left metric box shows one environmental reading, chosen with
`TRMNL_DATA_FIELD` (or `--data-field`):

- **`aqi`** (default) — the US EPA Air Quality Index (see below).
- **`uv`** — the current UV index (0–11+), fetched from the **no-API-key**
  [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api)
  (`uv_index`) for your `TRMNL_LATITUDE`/`TRMNL_LONGITUDE`.

Both are best-effort: a failure is logged, the box shows `--`, and the render
proceeds.

#### Air Quality Index (AQI)

When `TRMNL_DATA_FIELD=aqi`, the box is filled separately from the NWS feed:

- **`open-meteo`** (default) — the free, **no-API-key**
  [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api),
  which returns the US EPA AQI for your `TRMNL_LATITUDE`/`TRMNL_LONGITUDE`.
- **`none`** — disable the lookup; the box shows `--`.
- **Custom endpoint** — set `TRMNL_AQI_URL` to any URL returning JSON like
  `{"aqi": 42}` (e.g. a local sensor). When set it overrides
  `TRMNL_AQI_PROVIDER`.

---

## 6. Output format

- **Path:**
  `images/img_<lat>_<lon>_<nws|om>_<width>_<height>_<bit_depth>_<l|d>_<i|m>_<12|24>_<aqi|uv>_<unix-ts>.png` —
  coordinates to 4 decimals, then the provider (`nws`/`om`), the panel geometry,
  the display options (theme `l`/`d`, units `i`/`m`, time format `12`/`24`, data
  field `aqi`/`uv`), then `unix-ts` = generation time (seconds). E.g.
  `img_40.0404_-76.3042_nws_800_480_2_l_i_12_aqi_1780590454.png` (NWS, OG, light,
  imperial, 12-hour, AQI) or
  `img_52.5200_13.4100_om_1872_1404_4_d_m_24_uv_1780590454.png` (Open-Meteo, X,
  dark, metric, 24-hour, UV). Encoding every input that changes the pixels keeps
  renders for different providers, devices or settings from colliding or sharing
  a cache entry.
- **Format:** PNG, palette mode, at the configured panel size and bit depth
  (800×480, **2-bit** / 4 grey levels by default; `--device x` → 1872×1404,
  **4-bit** / 16 levels), suitable for direct display on the TRMNL panel. A
  non-5:3 panel is letterboxed with a framed border (see [§5](#panel-geometry-and-framing)).
  The location is stored in the PNG `Description` text chunk.
- **Result:** the one-shot command prints JSON to stdout —
  `{"filename": "...", "cached": true|false, "description": "..."}`.
- **Caching:** a request for the same coordinates, **provider, panel geometry
  and display options** within `TRMNL_CACHE_SECONDS` (default 900 s) returns the existing
  file with `"cached": true`. Every input that changes the output is in the
  cache key, so a render is never served for a request that would look different
  (an OG vs an X panel, light vs dark, etc.). Use `--no-cache` to force a fresh
  render. After each fresh render, files older than `TRMNL_CLEANUP_AGE_SECONDS`
  (default 6 h) are pruned automatically (per coordinates + geometry + options).
- **Hard cap:** before the age-based prune, the directory is trimmed to at most
  **50,000** images total (across all coordinates/devices/settings), deleting
  the oldest by timestamp regardless of age. This runs first so a directory that
  has somehow grown huge can never slow the per-render cache lookups.
- The `images/` directory is created automatically and is git-ignored.

Verify a generated file:

```bash
python -c "from PIL import Image; im=Image.open('images/<file>.png'); print(im.mode, im.size, im.info.get('Description'))"
# -> P (800, 480) Intercourse PA      # or P (1872, 1404) ... with --device x
```

---

## 7. Troubleshooting

| Symptom | Likely cause / fix |
| --- | --- |
| `HTTP Error 403` on fetch | weather.gov rejects default agents; the service already sends a descriptive `User-Agent`. Confirm outbound HTTPS is allowed. |
| `URLError` / timeout | Network/DNS issue. Retry; the service loop retries automatically each interval. |
| Current conditions look like the forecast, not observed | Observation fetch failed (logged as a warning). The render fell back to the current forecast hour; re-run when connectivity returns. |
| Graph is empty / flat | The forecast had fewer than two hourly points. Check the forecast URL returns `digitalDWML` data for the point. |
| Wrong location in output | `TRMNL_LATITUDE` / `TRMNL_LONGITUDE` not set as intended, or (with the NWS provider) the point is outside US coverage. |
| `HTTP 4xx` / no data for a non-US point | The NWS provider only covers the US and territories. A non-US point auto-switches to Open-Meteo unless you forced `--provider nws` / `TRMNL_PROVIDER=nws`; drop that to let it switch, or set `open-meteo` explicitly. |
| Text/icons look blocky | Expected on a 2-bit panel: the render supersamples then quantises to the panel's grey ramp. For a panel that supports more levels, use `--device x` or a higher `--bit-depth`. |
| Same image returned repeatedly (`"cached": true`) | A fresh image for those coordinates exists (within `TRMNL_CACHE_SECONDS`). Use `--no-cache` to force a render. |
| Webhook `HTTP 422` | Image too large, wrong format, or corrupt — should not happen with the built-in PNG (tens of KB at any preset); check the webhook URL is the **Webhook Image** plugin's. |
| Webhook `HTTP 429` | TRMNL rate limit (12 uploads/hour) exceeded. Increase your schedule interval. |
| Panel not updating after a `200` | Use **Force Refresh** in the TRMNL plugin settings; the device polls on its own cycle. |
| AQI box shows `--` | AQI disabled (`TRMNL_AQI_PROVIDER=none`), the source was unreachable (logged), or the observation fetch failed. |
| UV box shows `--` | `TRMNL_DATA_FIELD=uv` but Open-Meteo was unreachable (logged) or the observation fetch failed. Note a UV index of `0` at night is normal. |
| `command not found: uv` | Install uv (<https://docs.astral.sh/uv/getting-started/installation/>) or use the pip path with `python -m trmnl_nws_weather`. |

Run with `-v` for full debug logging (URLs, observed values, stack traces):

```bash
uv run trmnl-nws-weather --once -v
```

---

## 8. Validate after code changes

```bash
uv run python -m pytest            # unit tests (uv)
python -m pytest                   # unit tests (pip / activated venv)
uv run trmnl-nws-weather --once --xml docs/MapClick.php.xml --obs docs/MapClick.json
```

Open the written PNG and confirm the layout renders as expected before relying
on live output.
