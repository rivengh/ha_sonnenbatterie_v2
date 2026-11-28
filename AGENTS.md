# sonnenBatterie v2 API Integration – Agent Instructions

## Development Workflow

**Virtual environment:** Python 3.13 at `.venv`

```bash
source .venv/bin/activate
pip install -r requirements_test.txt  # pytest-homeassistant-custom-component, ruff
```

**Full test workflow order:**

```bash
pytest tests/ -v          # Run tests first
ruff check .              # Lint
ruff format .             # Auto-format
```

## Critical Architecture: Coordinator Initialization Order

The integration uses three coordinators with different polling intervals. **Initialize in this exact order** or you'll break derived value dependencies:

1. `SonnenConfigurationCoordinator` — reads `/api/v2/configurations`, computes installed capacity (modules × per-module capacity)
2. Call `await configuration_coordinator.async_config_entry_first_refresh()`
3. Create and refresh `SonnenCoordinator` (status, depends on config coordinator for derived values)
4. Create and refresh `SonnenDiagnosticCoordinator` (diagnostics, also depends on config coordinator for SoH calculation)

See `custom_components/sonnenbatterie_v2/__init__.py::async_setup_entry` for the canonical implementation.

**Why this order matters:** The status and diagnostic coordinators need `configuration_coordinator.installed_capacity_wh` to derive:
- Battery state of health (SoH = full_charge_capacity / installed_capacity × 100)
- Battery state from API flags (`BatteryCharging`, `BatteryDischarging`)

## Testing Patterns

**Fixtures in `tests/conftest.py`:**

- `battery` — mock responses for all read endpoints
- `config_entry` — test config entry with host/token data
- `auto_enable_custom_integrations` — automatic integration loading during tests

When testing coordinator behavior directly, follow the initialization order above. Do not initialize status/diagnostic coordinators before refreshing the configuration coordinator first.

## API & Error Handling

**API client (`custom_components/sonnenbatterie_v2/api.py`):**

- Timeout: 15s per request
- Retries: 3 attempts with exponential backoff (`2**attempt` seconds)

**Write operations** (`set_configuration`, `set_setpoint`) catch errors and raise `HomeAssistantError`:

| Error Type | HTTP Code | Retryable? | HA Translation Key |
|------------|-----------|------------|-------------------|
| `SonnenAuthError` | 401 | No (after grace period) | `write_denied` |
| `SonnenForbiddenError` | 403 | No (policy decision) | — |
| `SonnenConnectionError` | network failure | Yes | — |

**Auth flow:**
- Initial connect: `get_status()` — no token needed
- Token validation: `get_configurations()` — requires valid Auth-Token

## Home Assistant Requirements

- Minimum version: **2026.2** (see `hacs.json`)
- Validation workflows: `tests.yaml`, `hacs.yaml` (nightly), `hassfest.yaml`

## Constants & Defaults

From `custom_components/sonnenbatterie_v2/const.py`:

```python
DEFAULT_SCAN_INTERVAL = 30              # status polling (seconds)
DEFAULT_DIAGNOSTIC_SCAN_INTERVAL = 300  # diagnostics polling (seconds)
DEFAULT_CONFIGURATION_SCAN_INTERVAL = 3600  # configuration polling (seconds)
MIN_SCAN_INTERVAL = 5                   # lower bound for any interval
```

## Operating Modes Mapping

API value → Home Assistant option name:

| API Value | HA Option | Selectable via HA |
|-----------|-----------|-------------------|
| `1` | `manual` | Yes |
| `2` | `self_consumption` | Yes |
| `4` | `testing` | No (installer mode) |
| `6` | `module_extension` | No (installer mode) |
| `10` | `time_of_use` | Yes |
| `11` | `automatic_optimization` | Yes |

Selectable from HA dashboard: `self_consumption`, `automatic_optimization`, `time_of_use`, `manual`.

## Repository Structure

```
custom_components/sonnenbatterie_v2/
├── __init__.py          # async_setup_entry with coordinator initialization order
├── api.py               # API client with timeout/retry logic
├── config_flow.py       # Configuration flow (scan intervals, power meter toggle)
├── const.py             # Defaults, mode mappings
├── coordinator.py       # Three coordinator classes with shared error helpers
└── *.py                 # Entity implementations (sensor, binary_sensor, select, etc.)

tests/
├── conftest.py          # Fixtures: battery, config_entry
├── test_*.py            # Test files organized by functionality

.github/workflows/       # CI: tests.yaml, hacs.yaml, hassfest.yaml
```
