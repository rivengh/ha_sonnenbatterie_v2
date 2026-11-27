"""Data update coordinators for the sonnenBatterie v2 integration."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, NoReturn

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    HomeAssistantError,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SonnenApiError, SonnenAuthError, SonnenV2Api
from .const import (
    CONF_EXPOSE_POWERMETER_SENSORS,
    DEFAULT_NAME,
    DOMAIN,
    LOGGER,
    MAX_API_RETRIES,
    AUTH_ERROR_GRACE_PERIOD,
)


async def _raise_api_error(
    err: Exception,
    auth_error_since: float | None = None,
) -> NoReturn:
    """Convert API exceptions into Home Assistant coordinator errors.

    Args:
        err: The caught exception
        auth_error_since: Timestamp of last auth error (from instance attribute)

    Raises:
        UpdateFailed or ConfigEntryAuthFailed depending on error type
    """
    if isinstance(err, SonnenAuthError):
        now = time.monotonic()
        if auth_error_since is None:
            auth_error_since = now
        if now - auth_error_since < AUTH_ERROR_GRACE_PERIOD:
            raise UpdateFailed("Temporary authentication failure") from err
        raise ConfigEntryAuthFailed(str(err)) from err
    if isinstance(err, SonnenApiError):
        raise UpdateFailed(str(err)) from err
    raise err


async def _async_call_with_retry(
    api_call: Callable[[], Awaitable[Any]],
) -> Any:
    """Retry an API call up to MAX_API_RETRIES times with exponential backoff."""
    for attempt in range(MAX_API_RETRIES + 1):
        try:
            return await api_call()
        except Exception:
            if attempt == MAX_API_RETRIES:
                raise
            await asyncio.sleep(2**attempt)

    raise RuntimeError("API retry loop exited unexpectedly")


async def _write(call: Awaitable[Any]) -> None:
    """Await a write call and turn API errors into user-facing HA errors."""
    try:
        await call
    except SonnenAuthError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="write_denied"
        ) from err
    except SonnenApiError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="write_failed",
            translation_placeholders={"error": str(err)},
        ) from err


@dataclass
class SonnenRuntimeData:
    """Runtime coordinators for the integration."""

    coordinator: SonnenCoordinator
    diagnostic_coordinator: SonnenDiagnosticCoordinator
    configuration_coordinator: SonnenConfigurationCoordinator


type SonnenConfigEntry = ConfigEntry[SonnenRuntimeData]


class SonnenCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll frequently changing battery status data."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[dict],
        api: SonnenV2Api,
        scan_interval: int,
        configuration_coordinator: SonnenConfigurationCoordinator | None = None,
    ) -> None:
        """Initialize the status coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        # DataUpdateCoordinator stores config_entry internally; type annotation helps Pylance
        self.config_entry: ConfigEntry[dict] = entry  # type: ignore[assignment]
        self.api = api
        self._auth_error_since: float | None = (
            time.monotonic()
        )  # Initialize on error detection
        self._configuration_coordinator = configuration_coordinator

    @property
    def device_info(self) -> DeviceInfo:
        """Return device metadata shared by all integration entities."""
        cfg = (
            self._configuration_coordinator.data.get("configurations", {})
            if isinstance(self._configuration_coordinator, DataUpdateCoordinator)
            else {}
        )

        return DeviceInfo(
            identifiers={(DOMAIN, self.config_entry.entry_id)},
            manufacturer="Sonnen",
            model="sonnenBatterie",
            name=DEFAULT_NAME,
            sw_version=cfg.get("DE_Software"),
            configuration_url=f"http://{self.api.host}",
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch operational status and calculate derived values."""
        try:
            status = await _async_call_with_retry(self.api.get_status)
        except Exception as err:
            # For network errors (ConnectionError etc.), reset auth tracking
            # For auth/api errors, let _raise_api_error() handle with original timestamp
            if isinstance(err, ConnectionError):
                self._auth_error_since = time.monotonic()
            await _raise_api_error(err, self._auth_error_since)

        data: dict[str, Any] = {"status": status}
        data["derived"] = self._derive(data)
        self._auth_error_since = None
        return data

    async def async_set_configuration(self, key: str, value: int | str) -> None:
        """Write one configuration value, then refresh."""
        await _write(self.api.set_configuration(key, value))
        await self.async_request_refresh()

    @staticmethod
    def _derive(data: dict[str, Any]) -> dict[str, Any]:
        """Determine the current battery operating state."""
        status = data["status"]

        if status.get("BatteryCharging"):
            state = "charging"
        elif status.get("BatteryDischarging"):
            state = "discharging"
        else:
            state = "standby"

        return {"battery_state": state}


class SonnenDiagnosticCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll inverter, powermeter, and battery diagnostic data."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[dict],
        api: SonnenV2Api,
        scan_interval: int,
        configuration_coordinator: SonnenConfigurationCoordinator | None = None,
        expose_powermeter_sensors: bool | None = None,
    ) -> None:
        """Initialize the diagnostic coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.api = api
        # DataUpdateCoordinator stores config_entry internally; type annotation helps Pylance
        self.config_entry: ConfigEntry[dict] = entry  # type: ignore[assignment]
        self.api = api
        self._auth_error_since: float | None = (
            time.monotonic()
        )  # Initialize on error detection
        self._configuration_coordinator = configuration_coordinator
        # Default to True if not specified and config entry doesn't have it set
        self._expose_powermeter_sensors = (
            expose_powermeter_sensors
            if expose_powermeter_sensors is not None
            else entry.data.get(CONF_EXPOSE_POWERMETER_SENSORS, True)
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return device metadata shared by all integration entities."""
        cfg = (
            self._configuration_coordinator.data.get("configurations", {})
            if isinstance(self._configuration_coordinator, DataUpdateCoordinator)
            else {}
        )

        return DeviceInfo(
            identifiers={(DOMAIN, self.config_entry.entry_id)},
            manufacturer="Sonnen",
            model="sonnenBatterie",
            name=DEFAULT_NAME,
            sw_version=cfg.get("DE_Software"),
            configuration_url=f"http://{self.api.host}",
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch diagnostic endpoints concurrently."""
        try:
            if self._expose_powermeter_sensors:
                inverter, battery, powermeter = await asyncio.gather(
                    _async_call_with_retry(self.api.get_inverter),
                    _async_call_with_retry(self.api.get_battery),
                    _async_call_with_retry(self.api.get_powermeter),
                )
            else:
                inverter, battery = await asyncio.gather(
                    _async_call_with_retry(self.api.get_inverter),
                    _async_call_with_retry(self.api.get_battery),
                )
                powermeter = []
        except Exception as err:
            # For network errors (ConnectionError etc.), reset auth tracking
            if isinstance(err, ConnectionError):
                self._auth_error_since = time.monotonic()
            await _raise_api_error(err, self._auth_error_since)

        data = {
            "inverter": inverter or {},
            "powermeter": powermeter or [],
            "battery": battery or {},
        }
        data["derived"] = self._derive(data)
        self._auth_error_since = None
        return data

    def _derive(self, data: dict[str, Any]) -> dict[str, Any]:
        """Calculate battery state of health."""
        configuration_data = (
            self._configuration_coordinator.data
            if isinstance(self._configuration_coordinator, DataUpdateCoordinator)
            else {}
        )
        cfg_derived = (
            configuration_data.get("derived", {})
            if isinstance(configuration_data, dict)
            else {}
        )

        fcc = data["battery"].get("fullchargecapacitywh")
        installed = cfg_derived.get("installed_capacity_wh")

        if (
            isinstance(fcc, (int, float))
            and isinstance(installed, (int, float))
            and installed > 0
        ):
            state_of_health_pct = round(fcc / installed * 100, 1)
        else:
            state_of_health_pct = None

        return {"state_of_health_pct": state_of_health_pct}


class SonnenConfigurationCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Poll slowly changing battery configuration data."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[dict],
        api: SonnenV2Api,
        scan_interval: int,
    ) -> None:
        """Initialize the configuration coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        # DataUpdateCoordinator stores config_entry internally; type annotation helps Pylance
        self.config_entry: ConfigEntry[dict] = entry  # type: ignore[assignment]
        self.api = api
        # The API can't read forced setpoints back, so retain the last values.
        self.setpoints: dict[str, int] = {"charge": 0, "discharge": 0}
        self._auth_error_since: float | None = (
            time.monotonic()
        )  # Initialize on error detection

    @property
    def device_info(self) -> DeviceInfo:
        """Return device metadata shared by all integration entities."""
        cfg = self.data.get("configurations", {}) or {}

        return DeviceInfo(
            identifiers={(DOMAIN, self.config_entry.entry_id)},
            manufacturer="Sonnen",
            model="sonnenBatterie",
            name=DEFAULT_NAME,
            sw_version=cfg.get("DE_Software"),
            configuration_url=f"http://{self.api.host}",
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch configuration data and calculate derived capacity."""
        try:
            configurations = await _async_call_with_retry(self.api.get_configurations)
        except Exception as err:
            # For network errors (ConnectionError etc.), reset auth tracking
            if isinstance(err, ConnectionError):
                self._auth_error_since = time.monotonic()
            await _raise_api_error(err, self._auth_error_since)

        data: dict[str, Any] = {"configurations": configurations or {}}
        data["derived"] = self._derive(data)
        self._auth_error_since = None
        return data

    async def async_set_setpoint(self, direction: str, watts: int) -> None:
        """Set forced charging or discharging; zero ends the setpoint."""
        await _write(self.api.set_setpoint(direction, watts))
        if watts:
            self.setpoints = dict.fromkeys(self.setpoints, 0)
        self.setpoints[direction] = watts
        self.async_update_listeners()
        await self.async_request_refresh()

    @staticmethod
    def _derive(data: dict[str, Any]) -> dict[str, Any]:
        """Calculate total installed battery capacity in watt-hours."""
        cfg = data["configurations"]

        try:
            modules = int(cfg["IC_BatteryModules"])
            per_module = int(cfg["CM_MarketingModuleCapacity"])
            installed_capacity_wh = modules * per_module
        except (KeyError, TypeError, ValueError):
            installed_capacity_wh = None

        return {"installed_capacity_wh": installed_capacity_wh}
