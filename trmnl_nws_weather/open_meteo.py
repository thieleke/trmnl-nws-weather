"""Fetch and parse the Open-Meteo forecast as an alternative to NWS.

Open-Meteo (https://open-meteo.com) is a free, no-API-key weather API with
*global* coverage, so it works for points outside the US where the National
Weather Service (the default provider) has none.  Select it with
``--provider open-meteo`` or ``TRMNL_PROVIDER=open-meteo``.

A single request to the `Forecast API
<https://open-meteo.com/en/docs>`_ returns both the hourly forecast and the
``current`` conditions, so this module produces the same
:class:`~trmnl_nws_weather.models.Forecast` and
:class:`~trmnl_nws_weather.models.CurrentObservation` the NWS path does and the
renderer is none the wiser.

Values are requested in the feed-native units the models expect (Fahrenheit,
mph, inches) regardless of the display ``units`` setting; conversion to metric
still happens at render time.  Day/night for icon selection is computed locally
(see :mod:`trmnl_nws_weather.sun`), so the ``is_day`` flag is not requested.
"""

from __future__ import annotations

import json
import logging
import math
from datetime import datetime, timedelta, timezone

from . import nws
from .config import Settings, _format_coordinate
from .models import CurrentObservation, Forecast, HourPoint, Sky

log = logging.getLogger("trmnl_nws_weather")

# Hourly fields requested from the Forecast API, aligned positionally with the
# ``hourly.time`` array.  Units are pinned to the feed-native set the models use.
_HOURLY_FIELDS = (
    "temperature_2m",
    "dew_point_2m",
    "apparent_temperature",
    "precipitation_probability",
    "wind_speed_10m",
    "wind_gusts_10m",
    "wind_direction_10m",
    "cloud_cover",
    "relative_humidity_2m",
    "precipitation",
    "weather_code",
)

# Current-conditions fields requested in the same call.
_CURRENT_FIELDS = (
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "wind_speed_10m",
    "wind_gusts_10m",
    "wind_direction_10m",
    "weather_code",
)

_BASE_URL = "https://api.open-meteo.com/v1/forecast"


# WMO weather code -> (Sky, weather_types, human label).  ``weather_types`` feed
# :meth:`HourPoint.precip_type`, so they carry the keywords that method matches
# ("rain", "snow", "thunderstorm", "freezing", ...).  Clear/cloudy codes have no
# precipitation type.  See https://open-meteo.com/en/docs (WMO Weather codes).
_WMO: dict[int, tuple[Sky, list[str], str]] = {
    0: (Sky.SUNNY, [], "Clear"),
    1: (Sky.SUNNY, [], "Mostly Clear"),
    2: (Sky.PARTLY_CLOUDY, [], "Partly Cloudy"),
    3: (Sky.CLOUDY, [], "Cloudy"),
    45: (Sky.FOG, ["fog"], "Fog"),
    48: (Sky.FOG, ["fog"], "Freezing Fog"),
    51: (Sky.RAIN, ["drizzle"], "Light Drizzle"),
    53: (Sky.RAIN, ["drizzle"], "Drizzle"),
    55: (Sky.RAIN, ["drizzle"], "Heavy Drizzle"),
    56: (Sky.ICE, ["freezing drizzle"], "Freezing Drizzle"),
    57: (Sky.ICE, ["freezing drizzle"], "Freezing Drizzle"),
    61: (Sky.RAIN, ["rain"], "Light Rain"),
    63: (Sky.RAIN, ["rain"], "Rain"),
    65: (Sky.RAIN, ["rain"], "Heavy Rain"),
    66: (Sky.ICE, ["freezing rain"], "Freezing Rain"),
    67: (Sky.ICE, ["freezing rain"], "Freezing Rain"),
    71: (Sky.SNOW, ["snow"], "Light Snow"),
    73: (Sky.SNOW, ["snow"], "Snow"),
    75: (Sky.SNOW, ["snow"], "Heavy Snow"),
    77: (Sky.SNOW, ["snow"], "Snow Grains"),
    80: (Sky.RAIN, ["showers"], "Light Showers"),
    81: (Sky.RAIN, ["showers"], "Showers"),
    82: (Sky.RAIN, ["showers"], "Heavy Showers"),
    85: (Sky.SNOW, ["snow"], "Snow Showers"),
    86: (Sky.SNOW, ["snow"], "Snow Showers"),
    95: (Sky.THUNDERSTORM, ["thunderstorm"], "Thunderstorm"),
    96: (Sky.THUNDERSTORM, ["thunderstorm"], "Thunderstorm"),
    99: (Sky.THUNDERSTORM, ["thunderstorm"], "Thunderstorm"),
}

# Below this sustained wind (mph), with no precipitation, a clear/cloudy hour is
# left as-is; at or above it the hour reads as "windy".  Matches nws._classify.
_WINDY_MPH = 20.0

# A clear/cloudy sky may be re-classified WINDY when it is breezy enough.
_CALM_SKIES = (Sky.SUNNY, Sky.PARTLY_CLOUDY, Sky.CLOUDY)


def _decode(code: float | None) -> tuple[Sky, list[str], str]:
    """Map a WMO weather code to ``(Sky, weather_types, label)``.

    Unknown/missing codes fall back to a plain cloudy sky with no precip type.
    """
    if code is None:
        return Sky.CLOUDY, [], ""
    return _WMO.get(int(code), (Sky.CLOUDY, [], "Cloudy"))


def _classify(code: float | None, wind_mph: float | None) -> tuple[Sky, list[str]]:
    """Return ``(sky, weather_types)`` for an hour, applying the windy override."""
    sky, types, _ = _decode(code)
    if sky in _CALM_SKIES and wind_mph is not None and wind_mph >= _WINDY_MPH:
        sky = Sky.WINDY
    return sky, types


def forecast_days(settings: Settings) -> int:
    """Number of forecast days to request to cover the configured windows.

    Sized from the wider of the temperature-graph window and the forecast strip
    (plus a day of slack), clamped to Open-Meteo's free 1..16 day range.
    """
    hours = max(settings.graph_window_hours, settings.forecast_hours * 6) + 24
    return max(2, min(16, math.ceil(hours / 24) + 1))


def forecast_url(settings: Settings) -> str:
    """Build the Forecast API URL for the configured point."""
    return (
        f"{_BASE_URL}"
        f"?latitude={_format_coordinate(settings.latitude)}"
        f"&longitude={_format_coordinate(settings.longitude)}"
        f"&hourly={','.join(_HOURLY_FIELDS)}"
        f"&current={','.join(_CURRENT_FIELDS)}"
        f"&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch"
        f"&timezone=auto&forecast_days={forecast_days(settings)}"
    )


def _tzinfo(payload: dict) -> timezone:
    """The forecast's fixed UTC offset, so parsed local times are tz-aware."""
    return timezone(timedelta(seconds=int(payload.get("utc_offset_seconds", 0))))


def _at(seq: list, i: int):
    return seq[i] if seq is not None and i < len(seq) else None


def _parse_time(text: str | None, tz: timezone) -> datetime | None:
    """Parse an Open-Meteo ``YYYY-MM-DDTHH:MM`` local time, attaching ``tz``."""
    if not text:
        return None
    return datetime.fromisoformat(text).replace(tzinfo=tz)


def parse(raw: bytes, settings: Settings) -> tuple[Forecast, CurrentObservation | None]:
    """Parse a Forecast API response into ``(Forecast, observation)``.

    The observation is best-effort: a malformed/absent ``current`` block yields
    ``None`` (the renderer then falls back to the current forecast hour) but
    still returns the forecast.
    """
    payload = json.loads(raw) or {}
    tz = _tzinfo(payload)

    latitude = float(payload.get("latitude", settings.latitude))
    longitude = float(payload.get("longitude", settings.longitude))

    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    dewpoints = hourly.get("dew_point_2m") or []
    apparent = hourly.get("apparent_temperature") or []
    pop = hourly.get("precipitation_probability") or []
    wind = hourly.get("wind_speed_10m") or []
    gust = hourly.get("wind_gusts_10m") or []
    direction = hourly.get("wind_direction_10m") or []
    cloud = hourly.get("cloud_cover") or []
    humidity = hourly.get("relative_humidity_2m") or []
    qpf = hourly.get("precipitation") or []
    codes = hourly.get("weather_code") or []

    hours: list[HourPoint] = []
    for i, raw_time in enumerate(times):
        when = _parse_time(raw_time, tz)
        if when is None:
            continue
        wind_mph = _at(wind, i)
        sky, wtypes = _classify(_at(codes, i), wind_mph)
        hours.append(
            HourPoint(
                time=when,
                temperature_f=_at(temps, i),
                dew_point_f=_at(dewpoints, i),
                heat_index_f=_at(apparent, i),
                pop_percent=_at(pop, i),
                wind_mph=wind_mph,
                gust_mph=_at(gust, i),
                wind_dir_deg=_at(direction, i),
                cloud_percent=_at(cloud, i),
                humidity_percent=_at(humidity, i),
                qpf_inches=_at(qpf, i),
                weather_types=wtypes,
                weather_coverage=None,
                sky=sky,
            )
        )

    forecast = Forecast(
        location_name=_location_name(latitude, longitude),
        latitude=latitude,
        longitude=longitude,
        generated_at=datetime.now(tz),
        hours=hours,
    )
    return forecast, _parse_observation(payload, tz)


def _location_name(latitude: float, longitude: float) -> str:
    """A coordinate label for the forecast (Open-Meteo returns no place name)."""
    return f"{_format_coordinate(latitude)}, {_format_coordinate(longitude)}"


def _parse_observation(payload: dict, tz: timezone) -> CurrentObservation | None:
    """Build a :class:`CurrentObservation` from the ``current`` block, or None."""
    current = payload.get("current") or {}
    if not current:
        return None
    code = current.get("weather_code")
    sky, _, label = _decode(code)
    wind_mph = _to_float(current.get("wind_speed_10m"))
    if sky in _CALM_SKIES and wind_mph is not None and wind_mph >= _WINDY_MPH:
        sky = Sky.WINDY
        label = label or "Windy"
    when = _parse_time(current.get("time"), tz)
    return CurrentObservation(
        station_name="Open-Meteo",
        observed_text=when.strftime("%d %b %I:%M %p") if when else "",
        temperature_f=_to_float(current.get("temperature_2m")),
        dew_point_f=_to_float(current.get("dew_point_2m")),
        humidity_percent=_to_float(current.get("relative_humidity_2m")),
        wind_mph=wind_mph,
        gust_mph=_to_float(current.get("wind_gusts_10m")),
        wind_dir_deg=_to_float(current.get("wind_direction_10m")),
        weather_text=label,
        sky=sky,
    )


def _to_float(value: object) -> float | None:
    """Coerce a JSON number to float, treating None/non-numeric as missing."""
    if value is None:
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def load(settings: Settings) -> tuple[Forecast, CurrentObservation | None]:
    """Fetch and parse the forecast and current conditions in one request."""
    url = forecast_url(settings)
    log.info("Fetching Open-Meteo forecast: %s", url)
    return parse(nws.fetch(url), settings)
