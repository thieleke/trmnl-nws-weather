"""Runtime configuration for the weather display service.

Settings are read from environment variables (prefixed ``TRMNL_``) with sane
defaults, so the service runs out of the box for hard-coded Intercourse, PA
location.

All environment variable values are validated before use.  Invalid values fall
back to their built-in defaults after a warning is logged, so malicious or
misconfigured input cannot crash the service or cause unexpected behaviour.

Validation logic is centralised in :mod:`trmnl_nws_weather.validate`; this
module provides thin wrappers that handle string parsing (since environment
variables are always strings) and delegate to the shared validators.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, Decimal
from enum import Enum
from pathlib import Path
from typing import TypeVar

from dotenv import load_dotenv

from . import validate
from .utils import TimeFormat  # noqa: PLC0414

load_dotenv()  # Reads variables from the .env file into the environment, so they can be picked up by Settings

log = logging.getLogger("trmnl_nws_weather")

_EnumT = TypeVar("_EnumT", bound=Enum)


def _format_coordinate(value: float) -> str:
    """Format a coordinate as a zero-padded, 4-decimal-place string.

    The NWS MapClick API expects the lat/lon to carry their fractional digits;
    a trailing-zero-trimmed value like ``40.3`` can be rejected, so we always
    emit four places (``40.3000``).  The value is truncated toward zero (not
    rounded) to keep it consistent with the CLI's coordinate handling.
    """
    quantized = Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
    return f"{quantized:f}"


class Units(str, Enum):
    """Measurement system for displayed values."""

    IMPERIAL = "imperial"  # degrees F, wind in mph
    METRIC = "metric"  # degrees C, wind in km/h


class Theme(str, Enum):
    """Light mode/Dark mode for the rendered image."""

    LIGHT = "light"  # black text on a white background
    DARK = "dark"  # white text on a black background


class Device(str, Enum):
    """A TRMNL hardware preset selecting panel size and bit depth at once."""

    OG = "og"  # original 7.5" panel: 800x480, 2-bit (4 grey levels)
    X = "x"  # 1872x1404, 4-bit (16 grey levels)


class Provider(str, Enum):
    """Which upstream weather service supplies the forecast and observation.

    ``nws`` (the default) uses the National Weather Service, which only covers
    the US and its territories.  ``open-meteo`` uses the free, key-less,
    globally-available Open-Meteo Forecast API (see :mod:`open_meteo`).
    """

    NWS = "nws"  # National Weather Service (US only)
    OPEN_METEO = "open-meteo"  # Open-Meteo (global)

    @property
    def cache_code(self) -> str:
        """Short stable code embedded in the cache tag / image filenames."""
        return "om" if self.value == Provider.OPEN_METEO.value else "nws"


class DataField(str, Enum):
    """Which environmental reading fills the top-left metric box.

    The 2x2 metric grid has room for one air/sun reading; this toggles between
    the air-quality index and the UV index (both sourced from Open-Meteo).
    """

    AQI = "aqi"  # US EPA Air Quality Index
    UV = "uv"  # UV index (0-11+)


# Each device preset expands to (width, height, bit_depth).  When a device is
# configured it overrides any individually-set width/height/bit_depth.
DEVICE_SPECS: dict[Device, tuple[int, int, int]] = {
    Device.OG: (800, 480, 2),
    Device.X: (1872, 1404, 4),
}


# -----------------------------------------------------------------------
# Environment variable helpers
# -----------------------------------------------------------------------


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off", ""})


def _env_bool(key: str, default: bool) -> bool:
    """Read a boolean environment variable.

    Accepts the usual truthy/falsey spellings (case-insensitive).  Returns
    *default* when the variable is unset or unrecognised (after a warning).
    """
    raw = os.environ.get(key)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    log.warning("%s value %r is not a valid boolean; falling back to default (%s)",
                key, raw, default)
    return default


def _env_url(key: str, default: str) -> str:
    """Read and validate a URL environment variable.

    Parses the raw string from the environment and delegates to
    :func:`validate.validate_url`.  Returns *default* on invalid input.
    """
    return validate.validate_url(_env(key, default), key, default=default)


def _env_coordinate(key: str, low: float, high: float, default: float) -> float:
    """Read and validate a coordinate environment variable.

    Parses the raw string to float and delegates to
    :func:`validate.validate_coordinate`.  Returns *default* on invalid input.
    """
    raw = _env(key, str(default))
    try:
        value = float(raw)
    except (ValueError, TypeError):
        log.warning("%s is not a valid number %r; falling back to default (%s)",
                    key, raw, default)
        return default
    return validate.validate_coordinate(value, key, low, high, default)


def _env_int(key: str, low: int, high: int, default: int) -> int:
    """Read and validate an integer environment variable.

    Parses the raw string to int and delegates to
    :func:`validate.validate_int`.  Returns *default* on invalid input.
    """
    raw = _env(key, str(default))
    try:
        value = int(raw)
    except (ValueError, TypeError):
        log.warning("%s is not a valid integer %r; falling back to default (%s)",
                    key, raw, default)
        return default
    return validate.validate_int(value, key, low, high, default)


def _env_float(key: str, low: float, high: float, default: float) -> float:
    """Read and validate a float environment variable.

    Parses the raw string to float and delegates to
    :func:`validate.validate_float`.  Returns *default* on invalid input.
    """
    raw = _env(key, str(default))
    try:
        value = float(raw)
    except (ValueError, TypeError):
        log.warning("%s is not a valid number %r; falling back to default (%s)",
                    key, raw, default)
        return default
    return validate.validate_float(value, key, low, high, default)


def _env_choice_int(key: str, choices: tuple[int, ...], default: int) -> int:
    """Read and validate an integer environment variable against a fixed set.

    Parses the raw string to int and delegates to
    :func:`validate.validate_choice`.  Returns *default* on invalid input.
    """
    raw = _env(key, str(default))
    try:
        value = int(raw)
    except (ValueError, TypeError):
        log.warning("%s is not a valid integer %r; falling back to default (%s)",
                    key, raw, default)
        return default
    return validate.validate_choice(value, key, choices, default)


def _env_device(key: str) -> Device | None:
    """Read an optional device preset from the environment.

    Returns ``None`` when unset/empty (so individual width/height/bit-depth
    apply) and on invalid input (after logging a warning).
    """
    raw = os.environ.get(key)
    if not raw:
        return None
    try:
        return Device(raw.lower())
    except ValueError:
        valid = ", ".join(member.value for member in Device)
        log.warning("%s value %r is not valid (allowed: %s); ignoring",
                    key, raw, valid)
        return None


def _env_enum(key: str, enum_class: type[_EnumT], default: _EnumT) -> _EnumT:
    """Read and validate an enum environment variable.

    Comparison is case-insensitive.  Returns *default* on invalid input.
    """
    raw = _env(key, default.value)
    try:
        return enum_class(raw.lower())
    except ValueError:
        valid = ", ".join(member.value for member in enum_class)
        log.warning("%s value %r is not valid (allowed: %s); "
                    "falling back to default (%s)",
                    key, raw, valid, default.value)
        return default


# Approximate bounding boxes ``(lat_min, lat_max, lon_min, lon_max)`` covering
# the National Weather Service forecast area: the contiguous US, Alaska (incl.
# the Aleutians, which cross the antimeridian), Hawaii, Puerto Rico / US Virgin
# Islands, Guam / the Northern Marianas, and American Samoa.  Used only to
# auto-select the global Open-Meteo provider for points the NWS does not serve;
# deliberately generous at the edges.
_US_COVERAGE_BOXES: tuple[tuple[float, float, float, float], ...] = (
    (24.5, 49.5, -125.0, -66.5),    # Contiguous US
    (51.0, 72.0, -170.0, -129.0),   # Alaska (mainland + eastern Aleutians)
    (51.0, 54.0, 172.0, 180.0),     # Western Aleutians (east of the antimeridian)
    (18.0, 23.0, -161.0, -154.0),   # Hawaii
    (17.5, 18.6, -68.0, -64.5),     # Puerto Rico & US Virgin Islands
    (13.0, 21.0, 144.0, 146.5),     # Guam & Northern Mariana Islands
    (-15.0, -13.5, -171.5, -168.0), # American Samoa
)


def is_us_coverage(latitude: float, longitude: float) -> bool:
    """Return True when the point lies within the NWS forecast area.

    A coarse bounding-box test over the CONUS, Alaska, Hawaii, and the US
    territories.  It is intentionally approximate: it only gates the automatic
    switch to the global Open-Meteo provider for clearly out-of-coverage points
    (see :mod:`__main__`).  An explicit provider choice always wins over it.
    """
    return any(
        lat_min <= latitude <= lat_max and lon_min <= longitude <= lon_max
        for lat_min, lat_max, lon_min, lon_max in _US_COVERAGE_BOXES
    )


# -----------------------------------------------------------------------
# Defaults
# -----------------------------------------------------------------------

DEFAULT_LATITUDE = 40.0404
DEFAULT_LONGITUDE = -76.3042
# Upstream weather provider.  NWS (US-only) is the default; Open-Meteo provides
# global coverage (see Provider and the open_meteo module).
DEFAULT_PROVIDER = Provider.NWS
DEFAULT_UNITS = Units.IMPERIAL
DEFAULT_THEME = Theme.LIGHT
# Output panel geometry and grey-ramp bit depth.  The default matches the OG
# 7.5" TRMNL panel (800x480, 2-bit / 4 grey levels).  The layout is authored at
# 800x480 and scaled to fit other sizes; non-5:3 panels are letterboxed with a
# framed border (see render._finalize).
DEFAULT_WIDTH = 800
DEFAULT_HEIGHT = 480
DEFAULT_BIT_DEPTH = 2
# Allowed panel pixel range and monochrome bit depths.
MIN_DIMENSION = 200
MAX_DIMENSION = 4000
ALLOWED_BIT_DEPTHS = (1, 2, 4, 8)
DEFAULT_TIME_FORMAT = TimeFormat.TWELVE_HOUR
DEFAULT_REFRESH_SECONDS = 30 * 60
DEFAULT_GRAPH_WINDOW_HOURS = 18
DEFAULT_GRAPH_NOW_POSITION = 0.0
DEFAULT_FORECAST_HOURS = 6
DEFAULT_CACHE_SECONDS = 15 * 60
DEFAULT_CLEANUP_AGE_SECONDS = 6 * 60 * 60
DEFAULT_OUTPUT_DIR = Path("images")
# AQI is sourced separately from the NWS feed.  By default we use the free,
# key-less Open-Meteo Air Quality API (see aqi.py); a custom URL overrides it.
DEFAULT_AQI_PROVIDER = "open-meteo"
DEFAULT_AQI_URL = ""
# Which reading occupies the top-left metric box (see DataField).  Defaults to
# AQI; set to ``uv`` to show the UV index (also from Open-Meteo) instead.
DEFAULT_DATA_FIELD = DataField.AQI
# Default webhook URL for --webhook; empty means one must be given on the CLI.
DEFAULT_WEBHOOK_URL = ""
# Web server bind address.  Defaults to all interfaces (LAN appliance); set to
# 127.0.0.1 to restrict to localhost (e.g. when fronted by a reverse proxy).
DEFAULT_BIND_ADDRESS = "0.0.0.0"
# Whether to trust X-Real-IP / X-Forwarded-For for client-IP logging.  These
# headers are client-controlled unless set by a trusted reverse proxy, so they
# are ignored by default and the direct peer address is logged instead.
DEFAULT_TRUST_PROXY_HEADERS = False

# User-Agent strings for outgoing HTTP requests.
NWS_USER_AGENT = "trmnl-nws-weather/0.1"
WEBHOOK_USER_AGENT = "curl/8.x"


@dataclass(frozen=True, slots=True)
class Settings:
    """Immutable service configuration."""

    latitude: float = field(
        default_factory=lambda: _env_coordinate(
            "TRMNL_LATITUDE", -90.0, 90.0, DEFAULT_LATITUDE)
    )
    longitude: float = field(
        default_factory=lambda: _env_coordinate(
            "TRMNL_LONGITUDE", -180.0, 180.0, DEFAULT_LONGITUDE)
    )
    # Upstream forecast provider: ``nws`` (US-only, default) or ``open-meteo``
    # (global).  Part of cache_tag so the two providers' renders never collide.
    provider: Provider = field(
        default_factory=lambda: _env_enum("TRMNL_PROVIDER", Provider, DEFAULT_PROVIDER)
    )
    units: Units = field(
        default_factory=lambda: _env_enum("TRMNL_UNITS", Units, DEFAULT_UNITS)
    )
    theme: Theme = field(
        default_factory=lambda: _env_enum("TRMNL_THEME", Theme, DEFAULT_THEME)
    )
    time_format: TimeFormat = field(
        default_factory=lambda: _env_enum("TRMNL_TIME_FORMAT", TimeFormat, DEFAULT_TIME_FORMAT)
    )
    # Output panel pixel dimensions.  The 800x480 layout is scaled to fit; a
    # panel that is not 5:3 (e.g. the 4:3 1872x1404) is centred and framed with a
    # double-line border rather than distorted.
    width: int = field(
        default_factory=lambda: _env_int(
            "TRMNL_WIDTH", MIN_DIMENSION, MAX_DIMENSION, DEFAULT_WIDTH)
    )
    height: int = field(
        default_factory=lambda: _env_int(
            "TRMNL_HEIGHT", MIN_DIMENSION, MAX_DIMENSION, DEFAULT_HEIGHT)
    )
    # Monochrome grey-ramp depth: 2-bit (4 levels) matches the OG panel; 4-bit
    # (16 levels) renders smoother gradients on panels that support it.
    bit_depth: int = field(
        default_factory=lambda: _env_choice_int(
            "TRMNL_BIT_DEPTH", ALLOWED_BIT_DEPTHS, DEFAULT_BIT_DEPTH)
    )
    # Optional hardware preset.  When set (CLI ``--device`` or ``TRMNL_DEVICE``),
    # it expands to a fixed width/height/bit_depth and overrides any individually
    # configured values (see :meth:`__post_init__`).
    device: Device | None = field(
        default_factory=lambda: _env_device("TRMNL_DEVICE")
    )
    # How often the service re-fetches the forecast and re-renders, in seconds.
    refresh_seconds: int = field(
        default_factory=lambda: _env_int(
            "TRMNL_REFRESH_SECONDS", 60, 86400, DEFAULT_REFRESH_SECONDS)
    )
    # Width of the temperature graph time window and where "now" sits in it,
    # as a fraction from the left edge.  The layout spec calls for "now" centred,
    # but the NWS digital DWML feed only provides *forward* hourly data (it
    # begins at the upcoming hour), so a centred marker would leave the left
    # half of the graph permanently empty.  We therefore anchor "now" near the
    # left and fill the window with the 18-hour forecast.  Override to 0.5 if a
    # data source with historical hours is ever wired in.
    graph_window_hours: int = field(
        default_factory=lambda: _env_int(
            "TRMNL_GRAPH_WINDOW_HOURS", 1, 720, DEFAULT_GRAPH_WINDOW_HOURS)
    )
    graph_now_position: float = field(
        default_factory=lambda: _env_float(
            "TRMNL_GRAPH_NOW_POSITION", 0.0, 1.0, DEFAULT_GRAPH_NOW_POSITION)
    )
    # Number of forecast columns shown along the bottom.
    # Window is centred on the current hour so the layout stays stable
    # (does not scroll left→right as time advances).
    forecast_hours: int = field(
        default_factory=lambda: _env_int(
            "TRMNL_FORECAST_HOURS", 1, 240, DEFAULT_FORECAST_HOURS)
    )
    # A freshly-requested image is served from cache if one exists for the same
    # coordinates and panel geometry (see Settings.cache_tag), generated within
    # this many seconds (unless --no-cache).
    cache_seconds: int = field(
        default_factory=lambda: _env_int(
            "TRMNL_CACHE_SECONDS", 0, 86400, DEFAULT_CACHE_SECONDS)
    )
    # Generated PNGs older than this are deleted after each fresh render, so the
    cleanup_age_seconds: int = field(
        default_factory=lambda: _env_int(
            "TRMNL_CLEANUP_AGE_SECONDS", 0, 604800, DEFAULT_CLEANUP_AGE_SECONDS)
    )
    # Directory generated PNGs are written to.
    output_dir: Path = field(
        default_factory=lambda: Path(_env("TRMNL_OUTPUT_DIR", str(DEFAULT_OUTPUT_DIR)))
    )
    # AQI (Air Quality Index) source.  ``aqi_provider`` selects the built-in
    # provider (``open-meteo`` or ``none``); ``aqi_url`` points at a custom
    # ``{"aqi": N}`` endpoint (e.g. a local sensor) and, when set, overrides the
    # provider.  See aqi.py.
    aqi_provider: str = field(
        default_factory=lambda: _env("TRMNL_AQI_PROVIDER", DEFAULT_AQI_PROVIDER)
    )
    aqi_url: str = field(
        default_factory=lambda: _env_url("TRMNL_AQI_URL", DEFAULT_AQI_URL)
    )
    # Which environmental reading the top-left metric box shows: ``aqi`` (default)
    # or ``uv``.  See DataField and aqi.py; the choice also affects which value
    # is fetched (so it is part of cache_tag).
    data_field: DataField = field(
        default_factory=lambda: _env_enum("TRMNL_DATA_FIELD", DataField, DEFAULT_DATA_FIELD)
    )
    # Default destination for ``--webhook`` when no URL is given on the CLI.
    webhook_url: str = field(
        default_factory=lambda: _env_url("TRMNL_WEBHOOK_URL", DEFAULT_WEBHOOK_URL)
    )
    # Web server bind address and whether to trust proxy-supplied client-IP
    # headers (see the DEFAULT_* notes above).
    bind_address: str = field(
        default_factory=lambda: _env("TRMNL_HOST_ADDRESS", DEFAULT_BIND_ADDRESS)
    )
    trust_proxy_headers: bool = field(
        default_factory=lambda: _env_bool("TRMNL_TRUST_PROXY_HEADERS",
                                          DEFAULT_TRUST_PROXY_HEADERS)
    )

    def __post_init__(self) -> None:
        # A device preset is a shortcut for a specific panel; applying it here
        # means it wins over width/height/bit_depth regardless of where those
        # came from (env or CLI).  ``frozen`` requires object.__setattr__.
        if self.device is not None:
            width, height, bit_depth = DEVICE_SPECS[self.device]
            object.__setattr__(self, "width", width)
            object.__setattr__(self, "height", height)
            object.__setattr__(self, "bit_depth", bit_depth)

    @property
    def coord_tag(self) -> str:
        """The ``<lat>_<lon>`` fragment of generated image filenames."""
        return (f"{_format_coordinate(self.latitude)}"
                f"_{_format_coordinate(self.longitude)}")

    @property
    def cache_tag(self) -> str:
        """The cache key embedded in generated image filenames.

        Combines the coordinates and the upstream provider with the panel
        geometry and the display options that change the rendered pixels:
        ``<lat>_<lon>_<nws|om>_<width>_<height>_<bit_depth>_<l|d>_<i|m>_<12|24>_<aqi|uv>``
        (provider, theme, units, time format, data field).  Including every
        option that affects the output means renders made close together in time
        for different devices/settings/providers do not collide or serve each
        other from the cache.
        """
        # Compare by ``.value`` (not enum identity) so the codes are stable even
        # if the enum classes are re-imported/reloaded.
        theme = "d" if self.theme.value == Theme.DARK.value else "l"
        units = "m" if self.units.value == Units.METRIC.value else "i"
        return (f"{self.coord_tag}_{self.provider.cache_code}"
                f"_{self.width}_{self.height}_{self.bit_depth}"
                f"_{theme}_{units}_{self.time_format.value}_{self.data_field.value}")

    @property
    def _coords(self) -> str:
        """The ``lat=&lon=`` query fragment, formatted to 4 decimal places."""
        return (f"lat={_format_coordinate(self.latitude)}"
                f"&lon={_format_coordinate(self.longitude)}")

    @property
    def forecast_url(self) -> str:
        """NWS digital DWML endpoint for the configured point."""
        return (f"https://forecast.weather.gov/MapClick.php"
                f"?{self._coords}&FcstType=digitalDWML")

    @property
    def observation_url(self) -> str:
        """MapClick JSON endpoint; its ``currentobservation`` block holds the
        latest measured conditions from the nearest station."""
        return (f"https://forecast.weather.gov/MapClick.php"
                f"?{self._coords}&FcstType=json")
