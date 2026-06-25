import json
from dataclasses import replace
from datetime import timedelta, timezone

import pytest

from trmnl_nws_weather import open_meteo
from trmnl_nws_weather.config import Settings
from trmnl_nws_weather.models import Sky


def _settings(**kw):
    return replace(Settings(), latitude=52.52, longitude=13.41, **kw)


# A minimal but representative Open-Meteo Forecast API response (Berlin, +02:00).
SAMPLE = {
    "latitude": 52.52,
    "longitude": 13.41,
    "utc_offset_seconds": 7200,
    "timezone": "Europe/Berlin",
    "current": {
        "time": "2026-06-17T14:00",
        "temperature_2m": 71.4,
        "relative_humidity_2m": 55,
        "dew_point_2m": 54.0,
        "wind_speed_10m": 8.0,
        "wind_gusts_10m": 14.0,
        "wind_direction_10m": 230,
        "weather_code": 61,  # light rain
    },
    "hourly": {
        "time": ["2026-06-17T14:00", "2026-06-17T15:00", "2026-06-17T16:00"],
        "temperature_2m": [71.4, 72.0, 70.1],
        "dew_point_2m": [54.0, 54.2, 53.8],
        "apparent_temperature": [70.0, 71.0, 69.0],
        "precipitation_probability": [60, 40, 10],
        "wind_speed_10m": [8.0, 25.0, 9.0],
        "wind_gusts_10m": [14.0, 33.0, 15.0],
        "wind_direction_10m": [230, 240, 250],
        "cloud_cover": [90, 50, 5],
        "relative_humidity_2m": [55, 50, 45],
        "precipitation": [0.04, 0.0, 0.0],
        "weather_code": [61, 0, 95],  # rain, clear (but windy), thunderstorm
    },
}


def _raw(payload=SAMPLE):
    return json.dumps(payload).encode()


def test_parse_hours_and_units():
    forecast, _ = open_meteo.parse(_raw(), _settings())
    assert len(forecast.hours) == 3
    h0 = forecast.hours[0]
    assert h0.temperature_f == 71.4          # requested in Fahrenheit, stored as-is
    assert h0.wind_mph == 8.0
    assert h0.qpf_inches == 0.04
    assert h0.pop_percent == 60
    assert h0.sky is Sky.RAIN                 # WMO 61
    assert h0.weather_types == ["rain"]
    assert h0.precip_type == "Rain"


def test_times_are_timezone_aware_with_offset():
    forecast, _ = open_meteo.parse(_raw(), _settings())
    t0 = forecast.hours[0].time
    assert t0.tzinfo == timezone(timedelta(hours=2))
    assert t0.hour == 14


def test_windy_override_for_clear_but_breezy_hour():
    # Hour index 1 is WMO 0 (clear) but 25 mph wind -> reclassified WINDY.
    forecast, _ = open_meteo.parse(_raw(), _settings())
    assert forecast.hours[1].sky is Sky.WINDY


def test_thunderstorm_code_maps_to_storm():
    forecast, _ = open_meteo.parse(_raw(), _settings())
    assert forecast.hours[2].sky is Sky.THUNDERSTORM
    assert forecast.hours[2].precip_type == "T'Storm"


def test_observation_parsed_from_current_block():
    _, obs = open_meteo.parse(_raw(), _settings())
    assert obs is not None
    assert obs.temperature_f == 71.4
    assert obs.humidity_percent == 55
    assert obs.wind_mph == 8.0
    assert obs.sky is Sky.RAIN
    assert obs.weather_text == "Light Rain"
    assert obs.station_name == "Open-Meteo"


def test_observation_none_when_current_missing():
    payload = {k: v for k, v in SAMPLE.items() if k != "current"}
    _, obs = open_meteo.parse(_raw(payload), _settings())
    assert obs is None


def test_missing_hourly_values_become_none():
    payload = json.loads(json.dumps(SAMPLE))
    payload["hourly"]["temperature_2m"] = [71.4]  # shorter than time array
    forecast, _ = open_meteo.parse(_raw(payload), _settings())
    assert forecast.hours[0].temperature_f == 71.4
    assert forecast.hours[1].temperature_f is None  # padded with None, not an error


def test_unknown_weather_code_falls_back_to_cloudy():
    payload = json.loads(json.dumps(SAMPLE))
    payload["hourly"]["weather_code"] = [12345, 0, 0]
    forecast, _ = open_meteo.parse(_raw(payload), _settings())
    assert forecast.hours[0].sky is Sky.CLOUDY


@pytest.mark.parametrize("window,strip,expected_min", [
    (18, 6, 2),
    (240, 6, 12),
])
def test_forecast_days_scales_with_windows(window, strip, expected_min):
    s = _settings(graph_window_hours=window, forecast_hours=strip)
    days = open_meteo.forecast_days(s)
    assert expected_min <= days <= 16


def test_forecast_url_pins_native_units_and_point():
    url = open_meteo.forecast_url(_settings())
    assert "latitude=52.5200" in url
    assert "longitude=13.4100" in url
    assert "temperature_unit=fahrenheit" in url
    assert "wind_speed_unit=mph" in url
    assert "precipitation_unit=inch" in url
    assert "timezone=auto" in url


def test_load_uses_single_fetch(monkeypatch):
    calls = []

    def fake_fetch(url, **kw):
        calls.append(url)
        return _raw()

    monkeypatch.setattr(open_meteo.nws, "fetch", fake_fetch)
    forecast, obs = open_meteo.load(_settings())
    assert len(calls) == 1                    # one request yields both
    assert forecast.hours and obs is not None
