from decimal import Decimal

import argparse

import pytest

from trmnl_nws_weather.__main__ import _build_parser, _coordinate

_lat = _coordinate(Decimal(-90), Decimal(90), "latitude")
_lon = _coordinate(Decimal(-180), Decimal(180), "longitude")


def test_truncates_to_four_digits():
    assert _lat("39.739212") == 39.7392
    assert _lon("-104.990299") == -104.9902  # truncated toward zero
    assert _lat("40.04049999") == 40.0404  # no binary-float rounding drift


def test_inclusive_bounds():
    assert _lat("90") == 90.0
    assert _lat("-90") == -90.0
    assert _lon("180") == 180.0
    assert _lon("-180") == -180.0


@pytest.mark.parametrize("value", ["95", "-90.1", "90.0001"])
def test_latitude_out_of_range_rejected(value):
    with pytest.raises(argparse.ArgumentTypeError):
        _lat(value)


@pytest.mark.parametrize("value", ["200", "-180.1", "180.5"])
def test_longitude_out_of_range_rejected(value):
    with pytest.raises(argparse.ArgumentTypeError):
        _lon(value)


def test_non_decimal_rejected():
    with pytest.raises(argparse.ArgumentTypeError):
        _lat("abc")
    with pytest.raises(argparse.ArgumentTypeError):
        _lon("N40")


def test_parser_accepts_lat_lon():
    args = _build_parser().parse_args(["--lat", "12.3456789", "--lon", "-65.4321"])
    assert args.lat == 12.3456
    assert args.lon == -65.4321


def test_host_defaults_to_none():
    args = _build_parser().parse_args([])
    assert args.host is None


def test_parser_accepts_host():
    args = _build_parser().parse_args(["--webserver", "--host", "127.0.0.1"])
    assert args.host == "127.0.0.1"


def test_host_overrides_bind_address(monkeypatch):
    # --host should reach run_webserver via Settings.bind_address.
    from trmnl_nws_weather import __main__ as cli

    captured = {}

    def fake_run_webserver(settings, port):
        captured["bind_address"] = settings.bind_address
        captured["port"] = port

    monkeypatch.setattr(cli, "run_webserver", fake_run_webserver)
    rc = cli.main(["--webserver", "--host", "127.0.0.1", "--port", "9999"])
    assert rc == 0
    assert captured == {"bind_address": "127.0.0.1", "port": 9999}


def test_data_field_defaults_to_none():
    args = _build_parser().parse_args([])
    assert args.data_field is None


def test_parser_accepts_data_field():
    args = _build_parser().parse_args(["--data-field", "UV"])  # case-insensitive
    assert args.data_field == "uv"


def test_data_field_rejects_unknown():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["--data-field", "pollen"])


def test_data_field_overrides_settings(monkeypatch):
    # --data-field should reach render_once via Settings.data_field.
    from trmnl_nws_weather import __main__ as cli
    from trmnl_nws_weather.config import DataField

    captured = {}

    def fake_render_once(settings, **kwargs):
        captured["data_field"] = settings.data_field
        return {"filename": "x.png", "cached": False, "description": "x"}

    monkeypatch.setattr(cli, "render_once", fake_render_once)
    rc = cli.main(["--once", "--data-field", "uv"])
    assert rc == 0
    assert captured["data_field"] is DataField.UV


def test_provider_defaults_to_none():
    args = _build_parser().parse_args([])
    assert args.provider is None


def test_parser_accepts_provider():
    args = _build_parser().parse_args(["--provider", "Open-Meteo"])  # case-insensitive
    assert args.provider == "open-meteo"


def test_provider_rejects_unknown():
    with pytest.raises(SystemExit):
        _build_parser().parse_args(["--provider", "accuweather"])


def test_provider_overrides_settings(monkeypatch):
    # --provider should reach render_once via Settings.provider.
    from trmnl_nws_weather import __main__ as cli
    from trmnl_nws_weather.config import Provider

    captured = {}

    def fake_render_once(settings, **kwargs):
        captured["provider"] = settings.provider
        return {"filename": "x.png", "cached": False, "description": "x"}

    monkeypatch.setattr(cli, "render_once", fake_render_once)
    rc = cli.main(["--once", "--provider", "open-meteo"])
    assert rc == 0
    assert captured["provider"] is Provider.OPEN_METEO


def _capture_units(monkeypatch, argv):
    from trmnl_nws_weather import __main__ as cli

    captured = {}

    def fake_render_once(settings, **kwargs):
        captured["units"] = settings.units
        captured["provider"] = settings.provider
        return {"filename": "x.png", "cached": False, "description": "x"}

    monkeypatch.setattr(cli, "render_once", fake_render_once)
    assert cli.main(argv) == 0
    return captured


def test_open_meteo_defaults_to_metric(monkeypatch):
    from trmnl_nws_weather.config import Provider, Units

    monkeypatch.delenv("TRMNL_UNITS", raising=False)
    cap = _capture_units(monkeypatch, ["--once", "--provider", "open-meteo"])
    assert cap["provider"] is Provider.OPEN_METEO
    assert cap["units"] is Units.METRIC


def test_nws_defaults_to_imperial(monkeypatch):
    from trmnl_nws_weather.config import Units

    monkeypatch.delenv("TRMNL_UNITS", raising=False)
    cap = _capture_units(monkeypatch, ["--once"])  # provider defaults to NWS
    assert cap["units"] is Units.IMPERIAL


def test_explicit_units_flag_overrides_provider_default(monkeypatch):
    from trmnl_nws_weather.config import Units

    monkeypatch.delenv("TRMNL_UNITS", raising=False)
    # --units wins even though Open-Meteo would otherwise default to metric.
    cap = _capture_units(
        monkeypatch, ["--once", "--provider", "open-meteo", "--units", "imperial"])
    assert cap["units"] is Units.IMPERIAL


def test_env_units_overrides_provider_default(monkeypatch):
    from trmnl_nws_weather.config import Units

    # An explicit TRMNL_UNITS is respected even with Open-Meteo selected.
    monkeypatch.setenv("TRMNL_UNITS", "imperial")
    cap = _capture_units(monkeypatch, ["--once", "--provider", "open-meteo"])
    assert cap["units"] is Units.IMPERIAL


def test_is_us_coverage_spot_checks():
    from trmnl_nws_weather.config import is_us_coverage

    assert is_us_coverage(40.0404, -76.3042)   # Intercourse, PA (CONUS)
    assert is_us_coverage(21.3, -157.8)        # Honolulu, HI
    assert is_us_coverage(61.2, -149.9)        # Anchorage, AK
    assert is_us_coverage(18.4, -66.1)         # San Juan, PR
    assert not is_us_coverage(52.52, 13.41)    # Berlin, DE
    assert not is_us_coverage(-33.86, 151.20)  # Sydney, AU
    assert not is_us_coverage(51.5, -0.12)     # London, UK


def test_auto_switches_to_open_meteo_outside_us(monkeypatch):
    from trmnl_nws_weather.config import Provider, Units

    monkeypatch.delenv("TRMNL_UNITS", raising=False)
    monkeypatch.delenv("TRMNL_PROVIDER", raising=False)
    # A non-US point with no --provider auto-selects Open-Meteo (and metric).
    cap = _capture_units(monkeypatch, ["--once", "--lat", "52.52", "--lon", "13.41"])
    assert cap["provider"] is Provider.OPEN_METEO
    assert cap["units"] is Units.METRIC


def test_no_auto_switch_for_us_point(monkeypatch):
    from trmnl_nws_weather.config import Provider

    monkeypatch.delenv("TRMNL_PROVIDER", raising=False)
    cap = _capture_units(monkeypatch, ["--once", "--lat", "40.0404", "--lon", "-76.3042"])
    assert cap["provider"] is Provider.NWS


def test_explicit_nws_flag_disables_auto_switch(monkeypatch):
    from trmnl_nws_weather.config import Provider

    monkeypatch.delenv("TRMNL_PROVIDER", raising=False)
    # Explicit --provider nws is honoured even for an out-of-coverage point.
    cap = _capture_units(
        monkeypatch, ["--once", "--provider", "nws", "--lat", "52.52", "--lon", "13.41"])
    assert cap["provider"] is Provider.NWS


def test_explicit_env_provider_disables_auto_switch(monkeypatch):
    from trmnl_nws_weather.config import Provider

    monkeypatch.setenv("TRMNL_PROVIDER", "nws")
    cap = _capture_units(
        monkeypatch, ["--once", "--lat", "52.52", "--lon", "13.41"])
    assert cap["provider"] is Provider.NWS


def test_url_coordinates_padded_to_four_places():
    from dataclasses import replace
    from trmnl_nws_weather.config import Settings, _format_coordinate

    # Trailing zeros must be preserved for the NWS API (40.3 -> 40.3000).
    assert _format_coordinate(40.3) == "40.3000"
    assert _format_coordinate(42.0) == "42.0000"
    assert _format_coordinate(-76.3042) == "-76.3042"

    s = replace(Settings(), latitude=40.3, longitude=71.51)
    assert "lat=40.3000&lon=71.5100" in s.forecast_url
    assert "lat=40.3000&lon=71.5100" in s.observation_url
