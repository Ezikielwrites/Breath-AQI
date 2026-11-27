# Breath AQI

Hyperlocal air-quality estimation and short-term forecasting for Delhi-NCR, with a weather-style app focused on SRM University, Rai (Sonipat).
Uses only free public data: CPCB station readings (data.gov.in or OpenAQ) and Open-Meteo wind. No new hardware, no paid APIs.

## What it does
- **Estimates PM2.5/PM10 at any point**, not just at monitoring stations, with Inverse Distance Weighting (IDW, weight ∝ 1/d²).
- **Wind-weighted IDW:** each station's weight is scaled by `max(ε, 1 + α·cos θ)`, where θ is the angle between the wind direction and the station→point vector, so points downwind of a station lean on it more. α is tuned on held-out data.
- **Validates itself:** leave-one-out (hide a station, estimate it from the others, compare). Reports RMSE/MAE for plain vs wind-weighted IDW.
- **Forecasts 3–6 hours ahead** per station (linear trend + time-of-day adjustment) and compares against a persistence baseline.
- **Weather-style app:** current AQI at campus, 6-hour forecast tiles, tap-anywhere map, PM2.5/PM10 switch, measured error shown in the footer.

## Project layout
| File | Purpose |
|---|---|
| `ingest_gov.py` | Pull live CPCB data from data.gov.in + wind from Open-Meteo into SQLite |
| `ingest.py` | Alternative source: OpenAQ v3 (has history) |
| `common.py`, `idw.py` | DB helpers, geometry, IDW and wind-weighted IDW (numpy only) |
| `validate.py` | Leave-one-out RMSE/MAE, scatter plot, per-station error |
| `forecast.py` | Forecast vs persistence baseline, rolling-origin evaluation |
| `build_map.py`, `app_template.html` | Precompute grids and build the app (`out/data/index.html`) |
| `synth.py` | FAKE data generator for offline testing only. Never quote its numbers. |

## Setup
```
python -m venv .venv
.venv\Scripts\activate          # Windows      (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env   -> then put your key in .env
```
Keys live only in `.env` (git-ignored). See SETUP_CHECKLIST.md for the full list of things to fill in.

## Run
```
python ingest_gov.py --loop 60                    # collect hourly history (leave running)
python validate.py pm25
python forecast.py pm25
python build_map.py pm25                          # or: python build_map.py pm25 pm10
```
Open `out/data/index.html` in a browser (needs internet for map tiles and fonts).
Offline smoke test with fake data: `BREATH_DB=synthetic.db python synth.py` (PowerShell: `$env:BREATH_DB="synthetic.db"`), then run the three scripts above.

## Results (fill in from your real run)
| Method | RMSE | MAE |
|---|---|---|
| Plain IDW | _ | _ |
| Wind-weighted IDW | _ | _ |

| Horizon | Persistence RMSE | Best model RMSE |
|---|---|---|
| 3 h | _ | _ |
| 6 h | _ | _ |

## Limitations (stated honestly)
- IDW cannot estimate above the highest or below the lowest station reading.
- One city-wide wind value per hour (Open-Meteo at central Delhi).
- The data.gov.in feed is a live snapshot; history only exists from when you start collecting. Forecast evaluation needs about 1–2 days of collected hours.
- Edge stations are extrapolation cases in leave-one-out, so their errors are larger (see `per_station_mae_*.csv`).
- Interpolation is done on PM concentration, then converted to AQI sub-index with CPCB breakpoints.

## Data sources
CPCB real-time station data via data.gov.in (Open Government Licence – India) or OpenAQ; wind from Open-Meteo; map tiles © OpenStreetMap contributors.
