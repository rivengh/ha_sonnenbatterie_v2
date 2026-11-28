# ☀️🔋 sonnenBatterie (v2 API) – Home Assistant Integration

Home Assistant custom integration for sonnenBatterie systems using the `/api/v2` interface.

> [!NOTE]
> Fork from [Leonhard-Schwarz/ha_sonnenbatterie_v2](https://github.com/Leonhard-Schwarz/ha_sonnenbatterie_v2). Adds configurable polling intervals and optional power meter sensors.

## ✅ Requirements

- Home Assistant **2026.2** or newer
- sonnenBatterie with local `/api/v2` read access enabled
- Auth-Token from Dashboard → *Software Integration* (write access for controls)

## 📦 Installation

Newer versions (2026.11+) have a built-in **Marketplace**; older ones use HACS.

### Marketplace (HA 2026.11+)

1. **Settings** > **Marketplace**
2. **Add from link**: `https://github.com/rivengh/ha_sonnenbatterie_v2`
3. Type: **Integration**, select and install

### HACS (older HA versions)

Add custom repository: `rivengh/ha_sonnenbatterie_v2` | Category: **Integration** → Download → restart HA.

### Manual

Copy `custom_components/sonnenbatterie_v2/` into `<config>/custom_components/`.

## ⚙️ Setup

After installing and restarting HA:

- **Host**: Battery IP or hostname
- **Token**: Auth-Token from Dashboard → Software Integration
- **Scan interval**: Status polling (default: `30s`)
- **Diagnostic scan interval**: Diagnostics polling (default: `300s`)
- **Configuration scan interval**: Config polling (default: `3600s`)
- **Expose power meter sensors**: Toggle power meter entities (default: `off`)

## 📊 Sensor Summary

| Category | Polling Interval | Key Sensors |
| ---------- | ------------------ | ------------- |
| Status | Configurable | Battery state, consumption/production/grid power, AC charge/discharge, SoC, voltage, frequency, operating mode, backup buffer |
| Diagnostics | Configurable | Inverter temp/PV data, battery cycles/capacity/SoH, cell temps/voltages/currents |
| Power meter* | Same as diagnostics | 3-phase power, energy import/export (disabled by default) |
| Configuration | Configurable | System software version, inverter max power, installed capacity |

*\*Power meter sensors require enabling during setup.*

## 🎛️ Control Entities

- Operating mode selector
- Battery reserve level slider
- Manual charge/discharge sliders (requires manual mode)
- Reset buttons for manual setpoints

## 🛠️ Development

**Prerequisites:**

- Python 3.13 virtual environment at `.venv`
- Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
```

**Development environment:**

```bash
pip install -r requirements_test.txt  # pytest, ruff
ruff check .                          # Lint
ruff format .                         # Format code
pytest tests/ -v                      # Run tests
```

See [AGENTS.md](./AGENTS.md) for detailed development instructions.

## ⚠️ Known Limitations

- v2 API only
- Time-of-Use schedules and standby controls not implemented
- Some features require firmware support

## 🖼️ Screenshots

![Sensors Dashboard](assets/sensors-dashboard.png#200x) ![Device Info](assets/device-info.png#150x)
![Diagnostic](assets/device-diagnostic.png#180x) ![Controls](assets/device-controls.png#180x)

## 🙏 Credits

- Forked from [Leonhard-Schwarz/ha_sonnenbatterie_v2](https://github.com/Leonhard-Schwarz/ha_sonnenbatterie_v2)
- Inspired by [weltmeyer/ha_sonnenbatterie](https://github.com/weltmeyer/ha_sonnenbatterie)
