# ml/ (Person 3)

Create `ml/api.py` with `forecast`, `detect_wastage`, `recommend`: exact shapes in `../docs/CONTRACT.md`.
Until then the server uses fake versions (see `/integrations`).
Also hand Person 2 the replay CSV: `backend/data/replay_sample.csv` (timestamp, actual_kwh, forecast_kwh, baseline_kwh).
Keep `ml/api.py` fast to import (train offline, load a saved model), because the server imports it at start.
