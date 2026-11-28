# sonnenBatterie v2 API Integration – Agent Instructions

## Project Overview

- Home Assistant custom integration for sonnenBatterie systems using the `/api/v2` interface
- Fork from [Leonhard-Schwarz/ha_sonnenbatterie_v2](https://github.com/Leonhard-Schwarz/ha_sonnenbatterie_v2)
- Main fork purpose: configurable polling intervals for status/diagnostic/configuration data; optional power meter sensors

## Development Environment

### Virtual Environment

Python 3.13.5 virtual environment at `.venv` (see `.venv/pyvenv.cfg`). Use this for development commands:

```bash
source .venv/bin/activate
pip install -r requirements_test.txt  # Test dependencies
pytest tests/ -v                      # Run tests
```

## Development Commands

Full test workflow:

1. `pip install -r requirements_test.txt`
2. `pytest tests/ -v`          # Run pytest
3. `ruff check .`              # Lint
4. `ruff format .`             # Format code

Quick linting:

- `ruff check .`               # Run linter
- `ruff format --check .`      # Check formatting
- `ruff format .`              # Auto-fix formatting

## Architecture & Key Entry Points

### Three Coordinators with Different Polling Intervals

The integration uses separate coordinators, each with configurable scan intervals:

- **SonnenConfigurationCoordinator** (configuration): Polls slowly-changing config (~3600s default)
  - File: `custom_components/sonnenbatterie_v2/coordinator.py`::`SonnenConfigurationCoordinator`
  - Reads `/api/v2/configurations`, stores setpoint state in-memory
  - Computes derived values: installed capacity (modules × per-module capacity)

- **SonnenCoordinator** (status): Polls battery operational status (~30s default)
  - File: `custom_components/sonnenbatterie_v2/coordinator.py`::`SonnenCoordinator`
  - Manages entities exposed by `/api/v2/status`
  - Derives battery state (charging/discharging/standby) from API data

- **SonnenDiagnosticCoordinator** (diagnostics): Polls inverter, battery diagnostics, optional power meter (~300s default)
  - File: `custom_components/sonnenbatterie_v2/coordinator.py`::`SonnenDiagnosticCoordinator`
  - Reads `/api/v2/inverter`, `/api/v2/battery`, optionally `/api/v2/powermeter`
  - Calculates battery state of health from full-charge capacity and installed capacity

### Critical Setup Order

**Do not skip this order** when initializing coordinators:

1. Initialize `SonnenConfigurationCoordinator` first (reads configuration to compute derived values)
2. Call `await configuration_coordinator.async_config_entry_first_refresh()` before others
3. Then initialize and refresh `SonnenCoordinator` and `SonnenDiagnosticCoordinator`

See `custom_components/sonnenbatterie_v2/__init__.py`::`async_setup_entry` for the exact implementation.

### Coordinator Dependencies

- `SonnenCoordinator` and `SonnenDiagnosticCoordinator` depend on `SonnenConfigurationCoordinator`
- They receive `configuration_coordinator` as a parameter to access derived values (e.g., installed capacity for SoH calculation)
- This design prevents circular refresh dependencies

## Configuration Options (User-Facing)

Defined in `custom_components/sonnenbatterie_v2/config_flow.py`:

| Config Key | Default | Description |
| ------------ | --------- | ------------- |
| `CONF_SCAN_INTERVAL` | 30s | Polling interval for status sensors |
| `CONF_DIAGNOSTIC_SCAN_INTERVAL` | 300s (5m) | Polling interval for diagnostic sensors |
| `CONF_CONFIGURATION_SCAN_INTERVAL` | 3600s (1h) | Polling interval for configuration sensors |
| `CONF_EXPOSE_POWERMETER_SENSORS` | false | Enable/disable power meter entities |

Constants in `custom_components/sonnenbatterie_v2/const.py`:

- `DEFAULT_SCAN_INTERVAL`: 30
- `DEFAULT_DIAGNOSTIC_SCAN_INTERVAL`: 300
- `DEFAULT_CONFIGURATION_SCAN_INTERVAL`: 3600
- `MIN_SCAN_INTERVAL`: 5 (lower bound for any interval)
- `DEFAULT_CONFIGURATION_SCAN_INTERVAL`: 3600 (1h)

## API & Error Handling

### API Client (`custom_components/sonnenbatterie_v2/api.py`)

- Timeout: 15s per request (`_TIMEOUT = ClientTimeout(total=15)`)
- Retries: 3 attempts with exponential backoff (`2**attempt` seconds between retries)
- `get_status()`: reads without authentication (no token needed, tests reachability)
- Write endpoints (`set_configuration`, `set_setpoint`): require valid token

### Error Types and Handling

- `SonnenAuthError`: HTTP 401 (invalid/missing token)
  - Handled with `AUTH_ERROR_GRACE_PERIOD` (300s) to allow transient auth failures during reboots
  - After grace period expires, raises `ConfigEntryAuthFailed`

- `SonnenForbiddenError`: HTTP 403 (e.g., VPP active)
  - Not retryable; represents a policy decision by the battery

- `SonnenConnectionError`: Network failure, timeout
  - Retryable via the exponential backoff loop

- `SonnenApiError`: Other API errors
  - Raised for unexpected HTTP status codes

### Write Operation Error Handling

Write operations (`set_configuration`, `set_setpoint`) catch API errors and convert them to `HomeAssistantError` with translation keys:

- `write_denied`: for auth failures
- `write_failed`: for other API errors (includes error message in placeholder)

## Home Assistant Version Requirements

- Minimum: **Home Assistant 2025.5.0** (see `hacs.json`)

## HACS & hassfest Validation

Three GitHub Actions workflows run automatically on push/PR:

- `tests.yaml`: Runs pytest, Ruff linting and formatting checks
- `hacs.yaml`: Validates with HACS (also runs nightly at 4am UTC)
- `hassfest.yaml`: Validates with Home Assistant's hassfest

## Notable Implementation Details

### Derived Value Calculation

- **Battery state** (charging/discharging/standby): derived in `SonnenCoordinator._derive()` from `/status` endpoints (`BatteryCharging`, `BatteryDischarging` flags)
- **State of health**: calculated in `SonnenDiagnosticCoordinator._derive()` using full charge capacity and installed capacity
  - Installed capacity = modules × per-module capacity (computed in `SonnenConfigurationCoordinator._derive()`)
  - SoH = (full_charge_capacity_wh / installed_capacity_wh) × 100

- **Installed capacity**: computed as modules × per-module capacity in `SonnenConfigurationCoordinator._derive()`

### Authentication Flow

- Initial connect: `get_status()` (no token needed, tests reachability)
- Token validation: `get_configurations()` (requires valid Auth-Token)

## Repository Structure

```txt
custom_components/sonnenbatterie_v2/
├── __init__.py          # Setup entry, creates coordinators (follows setup order)
├── coordinator.py       # Three independent coordinator classes with shared error handling helpers
├── api.py               # API client wrapper with timeout/retry logic
├── config_flow.py       # Configuration flow with scan interval options
├── const.py             # Constants, default intervals, mode mappings
├── entity.py            # Base entity class
├── sensor.py            # Status sensors
├── binary_sensor.py     # Battery state
├── select.py            # Operating mode selector
├── number.py            # Reserve level slider
├── button.py            # Reset setpoint buttons
└── diagnostics.py       # Debug info exposure

tests/
├── conftest.py          # Shared fixtures (battery mock, config_entry)
├── __init__.py          # Test data (ENTRY_DATA, HOST, mock_battery)
├── test_init.py         # Setup/unload tests
├── test_coordinator.py  # Coordinator behavior
├── test_config_flow.py  # Config flow validation
└── test_control.py      # Write operations

.github/workflows/       # GitHub Actions workflows (tests, HACS, hassfest)
AGENTS.md                # Agent instructions and development guide
hacs.json                # HACS manifest
pytest.ini               # Pytest configuration
pyproject.toml           # Ruff configuration (linting/formatting)
requirements_test.txt    # Test dependencies (pytest-homeassistant-custom-component, ruff)
```

## AGENTS.md Maintenance

- Update the **Repository Structure** section when major refactoring occurs
- Fix incorrect notes or constants references found in code review
- Add new features or configuration options to relevant sections

## Key Constants & Defaults

From `custom_components/sonnenbatterie_v2/const.py`:

- `DEFAULT_SCAN_INTERVAL`: 30s
- `DEFAULT_DIAGNOSTIC_SCAN_INTERVAL`: 300s (5m)
- `DEFAULT_CONFIGURATION_SCAN_INTERVAL`: 3600s (1h)
- `CONF_EXPOSE_POWERMETER_SENSORS`: Enable/disable power meter sensors

From `custom_components/sonnenbatterie_v2/manifest.json`:

- Current version: **0.5.2**
- Owner: `@rivengh`
- Dependencies: none (pure HA integration)

## Operating Modes Mapping

From `custom_components/sonnenbatterie_v2/const.py`:

API value → HA option name:

- `1` → `manual`
- `2` → `self_consumption`
- `4` → `testing` (installer mode, selectable only in dashboard)
- `6` → `module_extension` (installer mode)
- `10` → `time_of_use`
- `11` → `automatic_optimization`

Selectable modes from HA: `self_consumption`, `automatic_optimization`, `time_of_use`, `manual`
(`testing` and `module_extension` are shown but not selectable via HA)

## Testing Gotchas

### Test Fixtures

- Use `conftest.py` fixtures: `battery`, `config_entry`, `auto_enable_custom_integrations`
- The `battery` fixture sets up mock responses for all read endpoints
- Integration loads automatically via `auto_enable_custom_integrations`

### Coordinator Initialization in Tests

When testing coordinator behavior directly, ensure proper initialization order:

```python
# Correct pattern
configuration_coordinator = SonnenConfigurationCoordinator(...)
await configuration_coordinator.async_config_entry_first_refresh()
coordinator = SonnenCoordinator(
    ..., configuration_coordinator=configuration_coordinator
)
await coordinator.async_config_entry_first_refresh()
```

## Versioning

Uses semantic versioning (SemVer): MAJOR.MINOR.PATCH for releases. Breaking changes documented in release notes.
