"""Sensor platform for the sonnenBatterie v2 integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import SonnenConfigEntry
from .const import CONF_EXPOSE_POWERMETER_SENSORS, OPERATING_MODES
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,  # noqa: F401
)

from .entity import SonnenEntity


@dataclass(frozen=True, kw_only=True)
class SonnenSensorEntityDescription(SensorEntityDescription):
    """Sensor description with a value extractor against the coordinator data."""

    value_fn: Callable[[dict[str, Any]], StateType]
    # Per-instance placeholders for the localized name (dynamic power-meter sensors).
    translation_placeholders: dict[str, str] | None = None


# --- small helpers ----------------------------------------------------------
def _round(value: Any, ndigits: int = 2) -> StateType:
    """Round a numeric value if possible."""
    return round(value, ndigits) if isinstance(value, (int, float)) else None


def _pos(value: Any) -> StateType:
    """Positive part (>=0), or None if not numeric."""
    if not isinstance(value, (int, float)):
        return None
    return value if value > 0 else 0


def _neg_abs(value: Any) -> StateType:
    """Absolute value of the negative part, or None if not numeric."""
    if not isinstance(value, (int, float)):
        return None
    return abs(value) if value < 0 else 0


def _safe_int(value: Any) -> int | None:
    """Safely convert a value to integer, return None on failure."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _invert(value: Any) -> int | float | None:
    """Invert an integer or floating-point value."""
    return -value if isinstance(value, (int, float)) else None


def _remaining_wh(d: dict[str, Any]) -> StateType:
    s = d["status"]
    value = s.get("RemainingCapacity_W")
    return value if value is not None else s.get("RemainingCapacity_Wh")


# Names are provided via translations (entity.sensor.<key>.name); see translations/*.json
STATUS_SENSORS: tuple[SonnenSensorEntityDescription, ...] = (
    # --- status -------------------------------------------------------------
    SonnenSensorEntityDescription(
        key="battery_state",
        translation_key="battery_state",
        icon="mdi:home-battery",
        device_class=SensorDeviceClass.ENUM,
        options=["standby", "charging", "discharging"],
        value_fn=lambda d: d["derived"].get("battery_state"),
    ),
    SonnenSensorEntityDescription(
        key="consumption",
        translation_key="consumption",
        icon="mdi:home-lightning-bolt",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=lambda d: d["status"].get("Consumption_W"),
    ),
    SonnenSensorEntityDescription(
        key="consumption_avg",
        translation_key="consumption_avg",
        icon="mdi:home-lightning-bolt",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["status"].get("Consumption_Avg"),
    ),
    SonnenSensorEntityDescription(
        key="production",
        translation_key="production",
        icon="mdi:solar-power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        # _pos clamps small negative PV values at night to 0
        value_fn=lambda d: _pos(d["status"].get("Production_W")),
    ),
    SonnenSensorEntityDescription(
        key="grid_power",
        translation_key="grid_power",
        icon="mdi:transmission-tower",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=lambda d: _invert(d["status"].get("GridFeedIn_W")),
    ),
    SonnenSensorEntityDescription(
        key="grid_export",
        translation_key="grid_export",
        icon="mdi:transmission-tower-export",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _pos(d["status"].get("GridFeedIn_W")),
    ),
    SonnenSensorEntityDescription(
        key="grid_import",
        translation_key="grid_import",
        icon="mdi:transmission-tower-import",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _neg_abs(d["status"].get("GridFeedIn_W")),
    ),
    SonnenSensorEntityDescription(
        key="battery_power",
        translation_key="battery_power",
        icon="mdi:battery-charging",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=lambda d: d["status"].get("Pac_total_W"),
    ),
    SonnenSensorEntityDescription(
        key="battery_charge",
        translation_key="battery_charge",
        icon="mdi:battery-charging",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _neg_abs(d["status"].get("Pac_total_W")),
    ),
    SonnenSensorEntityDescription(
        key="battery_discharge",
        translation_key="battery_discharge",
        icon="mdi:battery-charging",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _pos(d["status"].get("Pac_total_W")),
    ),
    SonnenSensorEntityDescription(
        key="soc_user",
        translation_key="soc_user",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: d["status"].get("USOC"),
    ),
    SonnenSensorEntityDescription(
        key="soc_relative",
        translation_key="soc_relative",
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["status"].get("RSOC"),
    ),
    SonnenSensorEntityDescription(
        key="remaining_capacity",
        translation_key="remaining_capacity",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        value_fn=_remaining_wh,
    ),
    SonnenSensorEntityDescription(
        key="operating_mode",
        translation_key="operating_mode",
        icon="mdi:state-machine",
        device_class=SensorDeviceClass.ENUM,
        options=list(OPERATING_MODES.values()),
        value_fn=lambda d: OPERATING_MODES.get(str(d["status"].get("OperatingMode"))),
    ),
    SonnenSensorEntityDescription(
        key="voltage_battery",
        translation_key="voltage_battery",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        value_fn=lambda d: _round(d["status"].get("Ubat"), 1),
    ),
    SonnenSensorEntityDescription(
        key="frequency_ac",
        translation_key="frequency_ac",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        suggested_display_precision=2,
        value_fn=lambda d: _round(d["status"].get("Fac"), 2),
    ),
    SonnenSensorEntityDescription(
        key="voltage_ac",
        translation_key="voltage_ac",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        value_fn=lambda d: _round(d["status"].get("Uac"), 1),
    ),
    SonnenSensorEntityDescription(
        key="backup_buffer",
        translation_key="backup_buffer",
        icon="mdi:battery-lock",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        value_fn=lambda d: _safe_int(d["status"].get("BackupBuffer")),
    ),
)

DIAGNOSTIC_SENSORS: tuple[SonnenSensorEntityDescription, ...] = (
    # --- inverter -----------------------------------------------------------
    SonnenSensorEntityDescription(
        key="inverter_temperature",
        translation_key="inverter_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: _round(d["inverter"].get("tmax"), 1),
    ),
    SonnenSensorEntityDescription(
        key="inverter_pv_power",
        translation_key="inverter_pv_power",
        icon="mdi:solar-power-variant",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_registry_enabled_default=False,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: _round(d["inverter"].get("ppv"), 1),
    ),
    SonnenSensorEntityDescription(
        key="inverter_pv_voltage",
        translation_key="inverter_pv_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["inverter"].get("upv"), 1),
    ),
    SonnenSensorEntityDescription(
        key="inverter_pv_current",
        translation_key="inverter_pv_current",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["inverter"].get("ipv"), 2),
    ),
    # --- battery ------------------------------------------------------------
    SonnenSensorEntityDescription(
        key="battery_cycles",
        translation_key="battery_cycles",
        icon="mdi:battery-sync",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["battery"].get("cyclecount"),
    ),
    SonnenSensorEntityDescription(
        key="battery_full_charge_capacity",
        translation_key="battery_full_charge_capacity",
        icon="mdi:battery-heart",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["battery"].get("fullchargecapacitywh"), 0),
    ),
    SonnenSensorEntityDescription(
        key="battery_system_dc_voltage",
        translation_key="battery_system_dc_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["battery"].get("systemdcvoltage"), 2),
    ),
    SonnenSensorEntityDescription(
        key="battery_system_dc_current",
        translation_key="battery_system_dc_current",
        icon="mdi:current-dc",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["battery"].get("systemcurrent"), 2),
    ),
    SonnenSensorEntityDescription(
        key="battery_cell_temperature_max",
        translation_key="battery_cell_temperature_max",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["battery"].get("maximumcelltemperature"), 1),
    ),
    SonnenSensorEntityDescription(
        key="battery_cell_temperature_min",
        translation_key="battery_cell_temperature_min",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["battery"].get("minimumcelltemperature"), 1),
    ),
    SonnenSensorEntityDescription(
        key="battery_cell_voltage_max",
        translation_key="battery_cell_voltage_max",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["battery"].get("maximumcellvoltage"), 2),
    ),
    SonnenSensorEntityDescription(
        key="battery_cell_voltage_min",
        translation_key="battery_cell_voltage_min",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=2,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _round(d["battery"].get("minimumcellvoltage"), 2),
    ),
    SonnenSensorEntityDescription(
        key="battery_state_of_health",
        translation_key="battery_state_of_health",
        icon="mdi:battery-heart-variant",
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["derived"].get("state_of_health_pct"),
    ),
)

CONFIGURATION_SENSORS: tuple[SonnenSensorEntityDescription, ...] = (
    # --- configurations -----------------------------------------------------
    SonnenSensorEntityDescription(
        key="system_module_count",
        translation_key="system_module_count",
        icon="mdi:battery",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: _safe_int(d["configurations"].get("IC_BatteryModules")),
    ),
    SonnenSensorEntityDescription(
        key="system_inverter_max_power",
        translation_key="system_inverter_max_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: _safe_int(d["configurations"].get("IC_InverterMaxPower_w")),
    ),
    SonnenSensorEntityDescription(
        key="system_software_version",
        translation_key="system_software_version",
        icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d["configurations"].get("DE_Software"),
    ),
    SonnenSensorEntityDescription(
        key="system_installed_capacity",
        translation_key="system_installed_capacity",
        icon="mdi:battery-high",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda d: d["derived"].get("installed_capacity_wh"),
    ),
)


# --- dynamic powermeter sensors ---------------------------------------------
_PM_FIELDS: dict[str, tuple[SensorDeviceClass, str]] = {
    "w_total": (SensorDeviceClass.POWER, UnitOfPower.WATT),
    "w_l1": (SensorDeviceClass.POWER, UnitOfPower.WATT),
    "w_l2": (SensorDeviceClass.POWER, UnitOfPower.WATT),
    "w_l3": (SensorDeviceClass.POWER, UnitOfPower.WATT),
    "a_l1": (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE),
    "a_l2": (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE),
    "a_l3": (SensorDeviceClass.CURRENT, UnitOfElectricCurrent.AMPERE),
    "v_l1_n": (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
    "v_l2_n": (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
    "v_l3_n": (SensorDeviceClass.VOLTAGE, UnitOfElectricPotential.VOLT),
}


def _pm_value(d: dict[str, Any], deviceid: Any, channel: Any, field: str) -> Any:
    """Look up a meter value by its (deviceid, channel) identity.

    Matching by identity instead of list position keeps each sensor pinned to
    its meter even if the /powermeter array is reordered between polls.
    """
    for meter in d.get("powermeter", []):
        if meter.get("deviceid") == deviceid and meter.get("channel") == channel:
            return meter.get(field)
    return None


def _meter_key(index: int, meter: dict[str, Any]) -> str:
    """Stable entity-key prefix of a meter (part of its entities' unique ids).

    Uses (deviceid, channel); falls back to the list position only if the meter
    exposes no ids at all.
    """
    deviceid = meter.get("deviceid")
    channel = meter.get("channel")
    direction = str(meter.get("direction", "meter"))
    key_device = deviceid if deviceid is not None else index
    key_channel = channel if channel is not None else index
    return f"meter_{direction}_{key_device}_{key_channel}".lower()


def _meter_descriptions(
    coordinator: DataUpdateCoordinator[dict],
) -> list[SonnenSensorEntityDescription]:
    """Build per-meter sensor descriptions.

    Names are localized via a shared per-field translation_key ("pm_<field>")
    plus a {meter} placeholder; see translations/*.json.
    """
    descriptions: list[SonnenSensorEntityDescription] = []
    meters = coordinator.data.get("powermeter", []) if coordinator.data else []
    for index, meter in enumerate(meters):
        prefix = _meter_key(index, meter)
        deviceid = meter.get("deviceid")
        channel = meter.get("channel")
        direction = str(meter.get("direction", "meter"))
        placeholders = {
            "meter": f"{direction.capitalize()} {channel if channel is not None else index}"
        }

        for field, (device_class, unit) in _PM_FIELDS.items():
            descriptions.append(
                SonnenSensorEntityDescription(
                    key=f"{prefix}_{field}",
                    translation_key=f"pm_{field}",
                    translation_placeholders=placeholders,
                    device_class=device_class,
                    state_class=SensorStateClass.MEASUREMENT,
                    native_unit_of_measurement=unit,
                    suggested_display_precision=2,
                    entity_category=EntityCategory.DIAGNOSTIC,
                    entity_registry_enabled_default=False,
                    value_fn=lambda d,
                    deviceid=deviceid,
                    channel=channel,
                    field=field: (
                        _round(_pm_value(d, deviceid, channel, field), ndigits=2)
                    ),
                )
            )
        for field in ("kwh_imported", "kwh_exported"):
            descriptions.append(
                SonnenSensorEntityDescription(
                    key=f"{prefix}_{field}",
                    translation_key=f"pm_{field}",
                    translation_placeholders=placeholders,
                    device_class=SensorDeviceClass.ENERGY,
                    state_class=SensorStateClass.TOTAL_INCREASING,
                    native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
                    suggested_display_precision=3,
                    entity_category=EntityCategory.DIAGNOSTIC,
                    entity_registry_enabled_default=False,
                    value_fn=lambda d,
                    deviceid=deviceid,
                    channel=channel,
                    field=field: (_pm_value(d, deviceid, channel, field)),
                )
            )
    return descriptions


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SonnenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sonnenBatterie sensors."""
    runtime = entry.runtime_data

    entities: list[SonnenSensor] = [
        SonnenSensor(runtime.coordinator, description) for description in STATUS_SENSORS
    ]

    entities.extend(
        SonnenSensor(runtime.diagnostic_coordinator, description)
        for description in DIAGNOSTIC_SENSORS
    )

    entities.extend(
        SonnenSensor(runtime.configuration_coordinator, description)
        for description in CONFIGURATION_SENSORS
    )

    if entry.data.get(CONF_EXPOSE_POWERMETER_SENSORS, True):
        entities.extend(
            SonnenSensor(runtime.diagnostic_coordinator, description)
            for description in _meter_descriptions(runtime.diagnostic_coordinator)
        )

    async_add_entities(entities)


class SonnenSensor(SonnenEntity, SensorEntity):  # type: ignore[misc]
    """A sonnenBatterie sensor."""

    entity_description: SonnenSensorEntityDescription  # type: ignore[assignment]

    @property
    def native_value(self) -> StateType:  # type: ignore[override]
        return self.entity_description.value_fn(self.coordinator.data)
