# Person 3 – ML & Advice module (Team D-Block, PS09 Smart Campus)

## What this does
1. **Forecasts** next-hour electricity use (XGBoost).
2. **Estimates normal use** for any hour (normal-behaviour model) – the reference for wastage and savings.
3. **Detects wastage** (normal-behaviour excess + Isolation Forest), with severity and category.
4. **Recommends actions** (rules R1–R6) with kWh, ₹ and CO₂.
5. **Measures savings** after an intervention.

## Data and units
- Trained on the IIIT-Delhi Academic building (I-BLEND open dataset), 2013–2017.
- Hourly data, Indian Standard Time, timezone-naive timestamps. Energy = **kWh per hour**.
- Calendar: `calendar.csv` with `Date`, `working_day` (1/0), `activity` (H = semester day, L = low-activity day).

## Results (test year 2017, never seen in training)
- Forecast: MAE 1.70 kWh, WAPE 5.44%, R² 0.966; 41.5% lower error than the best simple baseline.
- Same method on a second building (BDG2, Ottawa): WAPE 1.68%, 31% better than the best baseline.
- Normal-behaviour model passes ASHRAE Guideline 14 (hourly NMBE 1.96%, CV(RMSE) 16.7%).
- Wastage alerts: 3.5% of hours. Injected test waste of 10–15 kWh at night: 100% of days alerted.

## Cost and CO₂ factors (in config.json)
- Tariff ₹7.00/kWh: BESCOM HT-2(c)(ii) private educational institutions, KERC Tariff Order 2025, FY2026-27 energy charge.
  Energy charge only (no demand charges, taxes, or time-of-day adjustments). Confirm the category on the campus bill.
- Emission factor 0.675 kg CO₂/kWh: CEA CO₂ Baseline Database v22.0, weighted average.
- Both can be overridden in `recommend(...)` and `measured_savings(...)`.

## Quick start
```python
import pandas as pd, person3_ml as p3
art = p3.load_artifacts("person3_package")
cal = pd.read_csv("person3_package/calendar.csv")

# kwh, occ: pandas Series indexed by hourly timestamps (at least 8 days of history)
t, kwh_next = p3.forecast_next_hour(art, kwh, occ, cal)

day_type = p3.day_type_series(kwh.index, cal)
occ_clean = p3.clean_occupancy(occ, p3.working_day_series(kwh.index, cal))
F = p3.normal_features(kwh, occ_clean, day_type)
alerts = p3.detect_wastage(art, F, kwh)          # hourly: expected, excess_kwh, severity, category
events = p3.make_events(alerts)
recs = p3.recommend(art, events)                 # reasons, actions, kWh, ₹, CO₂, priority
```

## Limitations
- Models and thresholds are specific to the training building. For another building, retrain with its data (same notebook).
- Detection needs about 8 days of history; occupancy cleaning works best with 4+ weeks.
- Savings below about 2–3% cannot be told apart from baseline error.
- Low-side anomalies (`supply_event`) usually mean power cuts, DG backup or meter issues, not savings.
- Data correction: timestamps in the source data were shifted from 8 Jul 2017 (+270 min) and 28 Oct 2017 (+60 min more); corrected and verified against occupancy.



## FastAPI integration — Stage 8B

### Input contract

`analyze_building(payload, artifacts)` accepts:

- `building_id`: string
- `source_mode`: `historical_replay` or `live_simulation`
- `kwh_history`: timestamp and kWh records
- `occupancy_history`: timestamp and people-count records
- `calendar`: Date, working_day and activity records

All timestamps represent IST. Energy is kWh per hour.

The model requires at least 169 consecutive hourly energy readings.
Occupancy should be supplied whenever available.

### Example FastAPI integration

```python
from fastapi import FastAPI, HTTPException
import person3_ml as p3

app = FastAPI()

ARTIFACTS = p3.load_artifacts("person3_package")

@app.post("/api/ml/analyze")
def analyze(payload: dict):
    try:
        return p3.analyze_building(payload, ARTIFACTS)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
```

Person 2 must validate authentication and administrator permissions
separately. ML recommendations do not execute device commands.

### Data ownership

- Person 1: Packet Tracer sensor readings.
- Person 4: device-level energy and building-level hourly kWh.
- Person 3: historical forecasting, wastage detection and advice.
- Person 2: API orchestration, dashboard and approval workflow.

Building-level kWh must not be added again to device-level kWh.
Estimated excess is not verified savings.

### Live simulation limitation

The supplied models were trained on I-BLEND. Live predictions
for another building are experimental until validated against
that building's actual energy readings.

### Installation

```bash
pip install -r requirements.txt
```

Use the package directory on Python's import path, or install
the package into the backend environment.
