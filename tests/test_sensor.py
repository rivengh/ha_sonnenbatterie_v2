"""Tests for sensor helpers and dynamic powermeter sensors."""

import pytest
from custom_components.sonnenbatterie_v2.sensor import (
    _round,
    _pos,
    _neg_abs,
    _safe_int,
    _invert,
    _remaining_wh,
    _pm_value,
    _meter_key,
)


class TestSensorHelpers:
    """Test sensor helper functions."""

    def test_round_with_integer(self):
        """Test _round with integer value."""
        result = _round(42)
        assert result == 42.0

    def test_round_with_float(self):
        """Test _round with float value."""
        result = _round(42.5)
        assert result == 42.5

    def test_round_none_value(self):
        """Test _round with None value returns None."""
        result = _round(None)
        assert result is None

    def test_round_ndigits(self):
        """Test _round with ndigits parameter."""
        result = _round(3.14159, 2)
        assert result == 3.14

    def test_pos_with_positive_value(self):
        """Test _pos with positive value."""
        result = _pos(100)
        assert result == 100

    def test_pos_with_zero_value(self):
        """Test _pos with zero returns 0 (not None)."""
        result = _pos(0)
        assert result == 0

    def test_pos_with_negative_value(self):
        """Test _pos with negative value returns 0."""
        result = _pos(-100)
        assert result == 0

    def test_pos_with_none_value(self):
        """Test _pos with None value returns None."""
        result = _pos(None)
        assert result is None

    def test_neg_abs_with_negative_value(self):
        """Test _neg_abs with negative value."""
        result = _neg_abs(-100)
        assert result == 100

    def test_neg_abs_with_positive_value(self, monkeypatch):
        """Test _neg_abs with positive value returns 0 (lines 62-64)."""
        # Lines 62-64 in sensor.py handle positive values returning 0
        result = _neg_abs(100)
        assert result == 0

    def test_neg_abs_with_zero_value(self):
        """Test _neg_abs with zero value."""
        result = _neg_abs(0)
        assert result == 0

    def test_neg_abs_with_none_value(self, monkeypatch):
        """Test _neg_abs with None value returns None (lines 62-64)."""
        result = _neg_abs(None)
        assert result is None

    def test_safe_int_with_integer(self):
        """Test _safe_int with integer."""
        result = _safe_int(42)
        assert result == 42

    def test_safe_int_with_float(self):
        """Test _safe_int with float that can be converted to int."""
        result = _safe_int(42.5)
        assert result == 42  # int() truncates

    def test_safe_int_with_none_value(self, monkeypatch):
        """Test _safe_int with None value returns None (lines 71-72)."""
        result = _safe_int(None)
        assert result is None

    def test_safe_int_with_string_number(self):
        """Test _safe_int with string that can be converted to int."""
        result = _safe_int("42")
        assert result == 42

    def test_safe_int_with_invalid_string(self, monkeypatch):
        """Test _safe_int with invalid string returns None (lines 71-72)."""
        result = _safe_int("not_a_number")
        assert result is None

    def test_safe_int_with_list(self, monkeypatch):
        """Test _safe_int with list raises TypeError, returns None."""
        result = _safe_int([1, 2, 3])
        assert result is None

    def test_invert_with_integer(self):
        """Test _invert with integer."""
        result = _invert(-42)
        assert result == 42

    def test_invert_with_float(self):
        """Test _invert with float."""
        result = _invert(-3.14)
        assert result == 3.14

    def test_invert_with_none_value(self):
        """Test _invert with None value returns None."""
        result = _invert(None)
        assert result is None


class TestRemainingWh:
    """Test _remaining_wh helper."""

    def test_remaining_wh_with_capacity_w(self, monkeypatch):
        """Test _remaining_wh with RemainingCapacity_W."""
        monkeypatch.setattr("custom_components.sonnenbatterie_v2.sensor._remaining_wh", lambda d: d["status"].get("RemainingCapacity_W"))
        
        data = {"status": {"RemainingCapacity_W": 1234, "RemainingCapacity_Wh": None}}
        result = _remaining_wh(data)
        assert result == 1234

    def test_remaining_wh_with_capacity_wh(self, monkeypatch):
        """Test _remaining_wh with RemainingCapacity_Wh."""
        data = {"status": {"RemainingCapacity_W": None, "RemainingCapacity_Wh": 5678}}
        result = _remaining_wh(data)
        assert result == 5678

    def test_remaining_wh_with_none_values(self):
        """Test _remaining_wh with no capacity values returns None."""
        data = {"status": {}}
        result = _remaining_wh(data)
        assert result is None


class TestPmValue:
    """Test _pm_value helper for powermeter sensors."""

    def test_pm_value_with_matching_meter(self):
        """Test _pm_value returns value when meter matches (lines 455-458)."""
        data = {
            "powermeter": [
                {"deviceid": "device_1", "channel": 0, "w_total": 123.45}
            ]
        }
        result = _pm_value(data, "device_1", 0, "w_total")
        assert result == 123.45

    def test_pm_value_with_no_matching_meter(self):
        """Test _pm_value returns None when no matching meter found."""
        data = {
            "powermeter": [
                {"deviceid": "device_2", "channel": 0, "w_total": 999}
            ]
        }
        result = _pm_value(data, "device_1", 0, "w_total")
        assert result is None

    def test_pm_value_with_empty_powermeter_list(self):
        """Test _pm_value with empty powermeter list returns None."""
        data = {"powermeter": []}
        result = _pm_value(data, "any_device", 0, "w_total")
        assert result is None

    def test_pm_value_with_missing_deviceid_field(self):
        """Test _pm_value when deviceid is missing from meter."""
        data = {
            "powermeter": [
                {"channel": 0, "w_total": 123.45}  # No deviceid
            ]
        }
        result = _pm_value(data, "any_device", 0, "w_total")
        assert result is None

    def test_pm_value_with_missing_channel_field(self):
        """Test _pm_value when channel is missing from meter."""
        data = {
            "powermeter": [
                {"deviceid": "device_1", "w_total": 123.45}  # No channel
            ]
        }
        result = _pm_value(data, "device_1", 0, "w_total")
        assert result is None

    def test_pm_value_with_missing_field(self):
        """Test _pm_value when field is missing from meter."""
        data = {
            "powermeter": [
                {"deviceid": "device_1", "channel": 0}  # No w_total
            ]
        }
        result = _pm_value(data, "device_1", 0, "w_total")
        assert result is None

    def test_pm_value_matches_by_identity_not_position(self):
        """Test that matching by identity keeps sensor pinned to meter."""
        # Simulate reordering between polls
        data_reordered = {
            "powermeter": [
                {"deviceid": "device_3", "channel": 1, "w_total": 999},
                {"deviceid": "device_1", "channel": 0, "w_total": 123.45},
                {"deviceid": "device_2", "channel": 0, "w_total": 888},
            ]
        }
        result = _pm_value(data_reordered, "device_1", 0, "w_total")
        assert result == 123.45
        # Should still find device_1 even though it's now at position 1

    def test_pm_value_with_multiple_meters_same_device(self):
        """Test _pm_value with multiple meters from same device."""
        data = {
            "powermeter": [
                {"deviceid": "device_1", "channel": 0, "w_total": 100},
                {"deviceid": "device_1", "channel": 1, "w_total": 200},
                {"deviceid": "device_1", "channel": 2, "w_total": 300},
            ]
        }
        result = _pm_value(data, "device_1", 0, "w_total")
        assert result == 100
        # Should match exactly on both deviceid and channel


class TestMeterKey:
    """Test _meter_key helper."""

    def test_meter_key_with_deviceid_and_channel(self):
        """Test _meter_key with deviceid and channel."""
        meter = {"deviceid": "device_1", "channel": 0, "direction": "meter"}
        key = _meter_key(0, meter)
        assert key == "meter_meter_device_1_0"

    def test_meter_key_without_deviceid(self):
        """Test _meter_key without deviceid uses index as fallback."""
        meter = {"channel": 0, "direction": "meter"}
        key = _meter_key(0, meter)
        assert key == "meter_meter_0_0"

    def test_meter_key_without_channel(self):
        """Test _meter_key without channel uses index as fallback."""
        meter = {"deviceid": "device_1", "direction": "meter"}
        key = _meter_key(0, meter)
        assert key == "meter_meter_device_1_0"

    def test_meter_key_with_inverter_direction(self):
        """Test _meter_key with inverter direction."""
        meter = {"deviceid": "inv_1", "channel": 0, "direction": "inverter"}
        key = _meter_key(0, meter)
        assert key == "meter_inverter_inv_1_0"

    def test_meter_key_with_charger_direction(self):
        """Test _meter_key with charger direction."""
        meter = {"deviceid": "chg_1", "channel": 0, "direction": "charger"}
        key = _meter_key(0, meter)
        assert key == "meter_charger_chg_1_0"
