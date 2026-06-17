"""Tests for environment variable validation wrappers in config.py.

These tests exercise the string-parsing layer that sits between raw
environment variables and the shared validators in validate.py.
"""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest


def _clear_env(prefix="TRMNL_"):
    """Remove all TRMNL_ env vars so tests start clean."""
    to_remove = [k for k in os.environ if k.startswith(prefix)]
    for k in to_remove:
        del os.environ[k]


# -----------------------------------------------------------------------
# _env_url
# -----------------------------------------------------------------------


class TestEnvURL:
    """Tests for config._env_url()."""

    def setup_method(self):
        _clear_env()

    def test_returns_default_when_not_set(self):
        from trmnl_nws_weather.config import _env_url
        result = _env_url("TRMNL_FAKE_URL", "")
        assert result == ""

    def test_returns_valid_url(self):
        from trmnl_nws_weather.config import _env_url
        with patch.dict(os.environ, {"TRMNL_FAKE_URL": "http://example.com/aqi"}):
            result = _env_url("TRMNL_FAKE_URL", "")
        assert result == "http://example.com/aqi"

    def test_rejects_file_scheme(self):
        from trmnl_nws_weather.config import _env_url
        with patch.dict(os.environ, {"TRMNL_FAKE_URL": "file:///etc/passwd"}):
            result = _env_url("TRMNL_FAKE_URL", "http://default.com")
        assert result == "http://default.com"

    def test_rejects_no_scheme(self):
        from trmnl_nws_weather.config import _env_url
        with patch.dict(os.environ, {"TRMNL_FAKE_URL": "example.com"}):
            result = _env_url("TRMNL_FAKE_URL", "http://default.com")
        assert result == "http://default.com"

    def test_allows_empty_string(self):
        from trmnl_nws_weather.config import _env_url
        with patch.dict(os.environ, {"TRMNL_FAKE_URL": ""}):
            result = _env_url("TRMNL_FAKE_URL", "http://default.com")
        assert result == ""

    def test_allows_private_ip(self):
        from trmnl_nws_weather.config import _env_url
        with patch.dict(os.environ, {"TRMNL_FAKE_URL": "http://10.0.0.3:8300/aqi"}):
            result = _env_url("TRMNL_FAKE_URL", "")
        assert result == "http://10.0.0.3:8300/aqi"


# -----------------------------------------------------------------------
# _env_coordinate
# -----------------------------------------------------------------------


class TestEnvCoordinate:
    """Tests for config._env_coordinate()."""

    def setup_method(self):
        _clear_env()

    def test_valid_latitude(self):
        from trmnl_nws_weather.config import _env_coordinate
        with patch.dict(os.environ, {"TRMNL_LAT": "42.0367"}):
            result = _env_coordinate("TRMNL_LAT", -90.0, 90.0, 40.0)
        assert result == pytest.approx(42.0367)

    def test_out_of_range_returns_default(self):
        from trmnl_nws_weather.config import _env_coordinate
        with patch.dict(os.environ, {"TRMNL_LAT": "999"}):
            result = _env_coordinate("TRMNL_LAT", -90.0, 90.0, 40.0)
        assert result == 40.0

    def test_non_numeric_returns_default(self):
        from trmnl_nws_weather.config import _env_coordinate
        with patch.dict(os.environ, {"TRMNL_LAT": "abc"}):
            result = _env_coordinate("TRMNL_LAT", -90.0, 90.0, 40.0)
        assert result == 40.0

    def test_truncates_to_four_decimals(self):
        from trmnl_nws_weather.config import _env_coordinate
        with patch.dict(os.environ, {"TRMNL_LAT": "40.04049999"}):
            result = _env_coordinate("TRMNL_LAT", -90.0, 90.0, 40.0)
        assert result == 40.0404

    def test_uses_default_when_not_set(self):
        from trmnl_nws_weather.config import _env_coordinate
        result = _env_coordinate("TRMNL_MISSING", -90.0, 90.0, 40.0404)
        assert result == pytest.approx(40.0404)


# -----------------------------------------------------------------------
# _env_int
# -----------------------------------------------------------------------


class TestEnvInt:
    """Tests for config._env_int()."""

    def setup_method(self):
        _clear_env()

    def test_valid_value(self):
        from trmnl_nws_weather.config import _env_int
        with patch.dict(os.environ, {"TRMNL_VAL": "1800"}):
            result = _env_int("TRMNL_VAL", 60, 86400, 1800)
        assert result == 1800

    def test_below_range_returns_default(self):
        from trmnl_nws_weather.config import _env_int
        with patch.dict(os.environ, {"TRMNL_VAL": "0"}):
            result = _env_int("TRMNL_VAL", 60, 86400, 1800)
        assert result == 1800

    def test_above_range_returns_default(self):
        from trmnl_nws_weather.config import _env_int
        with patch.dict(os.environ, {"TRMNL_VAL": "999999"}):
            result = _env_int("TRMNL_VAL", 60, 86400, 1800)
        assert result == 1800

    def test_non_integer_returns_default(self):
        from trmnl_nws_weather.config import _env_int
        with patch.dict(os.environ, {"TRMNL_VAL": "abc"}):
            result = _env_int("TRMNL_VAL", 60, 86400, 1800)
        assert result == 1800

    def test_uses_default_when_not_set(self):
        from trmnl_nws_weather.config import _env_int
        result = _env_int("TRMNL_MISSING", 60, 86400, 1800)
        assert result == 1800


# -----------------------------------------------------------------------
# _env_float
# -----------------------------------------------------------------------


class TestEnvFloat:
    """Tests for config._env_float()."""

    def setup_method(self):
        _clear_env()

    def test_valid_value(self):
        from trmnl_nws_weather.config import _env_float
        with patch.dict(os.environ, {"TRMNL_VAL": "0.5"}):
            result = _env_float("TRMNL_VAL", 0.0, 1.0, 0.0)
        assert result == 0.5

    def test_below_range_returns_default(self):
        from trmnl_nws_weather.config import _env_float
        with patch.dict(os.environ, {"TRMNL_VAL": "-1.0"}):
            result = _env_float("TRMNL_VAL", 0.0, 1.0, 0.0)
        assert result == 0.0

    def test_above_range_returns_default(self):
        from trmnl_nws_weather.config import _env_float
        with patch.dict(os.environ, {"TRMNL_VAL": "2.0"}):
            result = _env_float("TRMNL_VAL", 0.0, 1.0, 0.0)
        assert result == 0.0

    def test_non_numeric_returns_default(self):
        from trmnl_nws_weather.config import _env_float
        with patch.dict(os.environ, {"TRMNL_VAL": "abc"}):
            result = _env_float("TRMNL_VAL", 0.0, 1.0, 0.0)
        assert result == 0.0


# -----------------------------------------------------------------------
# _env_enum
# -----------------------------------------------------------------------


class TestEnvEnum:
    """Tests for config._env_enum()."""

    def setup_method(self):
        _clear_env()

    def test_valid_value(self):
        from trmnl_nws_weather.config import _env_enum, Units
        with patch.dict(os.environ, {"TRMNL_VAL": "metric"}):
            result = _env_enum("TRMNL_VAL", Units, Units.IMPERIAL)
        assert result == Units.METRIC

    def test_case_insensitive(self):
        from trmnl_nws_weather.config import _env_enum, Units
        with patch.dict(os.environ, {"TRMNL_VAL": "METRIC"}):
            result = _env_enum("TRMNL_VAL", Units, Units.IMPERIAL)
        assert result == Units.METRIC

    def test_invalid_returns_default(self):
        from trmnl_nws_weather.config import _env_enum, Units
        with patch.dict(os.environ, {"TRMNL_VAL": "malignant"}):
            result = _env_enum("TRMNL_VAL", Units, Units.IMPERIAL)
        assert result == Units.IMPERIAL

    def test_uses_default_when_not_set(self):
        from trmnl_nws_weather.config import _env_enum, Units
        result = _env_enum("TRMNL_MISSING", Units, Units.IMPERIAL)
        assert result == Units.IMPERIAL


# -----------------------------------------------------------------------
# _env_bool
# -----------------------------------------------------------------------


class TestEnvBool:
    """Tests for config._env_bool()."""

    def setup_method(self):
        _clear_env()

    @pytest.mark.parametrize("raw", ["1", "true", "TRUE", "Yes", "on", "ON"])
    def test_truthy_spellings(self, raw):
        from trmnl_nws_weather.config import _env_bool
        with patch.dict(os.environ, {"TRMNL_VAL": raw}):
            assert _env_bool("TRMNL_VAL", False) is True

    @pytest.mark.parametrize("raw", ["0", "false", "FALSE", "No", "off", ""])
    def test_falsey_spellings(self, raw):
        from trmnl_nws_weather.config import _env_bool
        with patch.dict(os.environ, {"TRMNL_VAL": raw}):
            assert _env_bool("TRMNL_VAL", True) is False

    def test_uses_default_when_not_set(self):
        from trmnl_nws_weather.config import _env_bool
        assert _env_bool("TRMNL_MISSING", True) is True
        assert _env_bool("TRMNL_MISSING", False) is False

    def test_invalid_returns_default(self):
        from trmnl_nws_weather.config import _env_bool
        with patch.dict(os.environ, {"TRMNL_VAL": "maybe"}):
            assert _env_bool("TRMNL_VAL", True) is True
            assert _env_bool("TRMNL_VAL", False) is False


# -----------------------------------------------------------------------
# Settings integration
# -----------------------------------------------------------------------


class TestSettingsValidation:
    """Integration tests for Settings loading with invalid env vars."""

    def setup_method(self):
        _clear_env()

    def test_invalid_latitude_falls_back(self, caplog):
        # Must reimport after env change to trigger default_factory
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_LATITUDE": "999"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.latitude == pytest.approx(config_mod.DEFAULT_LATITUDE)

    def test_invalid_units_falls_back(self, caplog):
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_UNITS": "malignant"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.units == config_mod.DEFAULT_UNITS

    def test_data_field_from_env(self):
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_DATA_FIELD": "uv"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.data_field == config_mod.DataField.UV

    def test_invalid_data_field_falls_back(self, caplog):
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_DATA_FIELD": "pollen"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.data_field == config_mod.DEFAULT_DATA_FIELD

    def test_invalid_aqi_url_falls_back(self, caplog):
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_AQI_URL": "file:///etc/passwd"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.aqi_url == ""

    def test_valid_https_url_accepted(self):
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_WEBHOOK_URL": "https://hooks.example.com/post"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.webhook_url == "https://hooks.example.com/post"


# -----------------------------------------------------------------------
# Web server settings (bind address + proxy-header trust)
# -----------------------------------------------------------------------


class TestWebServerSettings:
    """Integration tests for the TRMNL_HOST_ADDRESS / TRMNL_TRUST_PROXY_HEADERS
    settings introduced for the --webserver path."""

    def setup_method(self):
        _clear_env()

    def test_host_address_defaults_to_all_interfaces(self):
        import importlib
        import trmnl_nws_weather.config as config_mod
        importlib.reload(config_mod)
        assert config_mod.Settings().bind_address == "0.0.0.0"

    def test_host_address_read_from_env(self):
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_HOST_ADDRESS": "127.0.0.1"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.bind_address == "127.0.0.1"

    def test_trust_proxy_headers_defaults_false(self):
        import importlib
        import trmnl_nws_weather.config as config_mod
        importlib.reload(config_mod)
        assert config_mod.Settings().trust_proxy_headers is False

    def test_trust_proxy_headers_read_from_env(self):
        import importlib
        import trmnl_nws_weather.config as config_mod
        with patch.dict(os.environ, {"TRMNL_TRUST_PROXY_HEADERS": "true"}):
            importlib.reload(config_mod)
            settings = config_mod.Settings()
        assert settings.trust_proxy_headers is True
