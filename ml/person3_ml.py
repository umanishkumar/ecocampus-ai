"""
person3_ml.py - Person 3 (ML & Advice), Team D-Block, PS09 Smart Campus
Trained on the IIIT-Delhi Academic building (I-BLEND). Hourly data, IST, timezone-naive.
All energy values are kWh per hour.
"""
import json, os
import numpy as np
import pandas as pd
import xgboost as xgb
import joblib

FORECAST_FEATURES = ["hour", "day_of_week", "month", "is_weekend", "day_type",
                     "lag_1", "lag_2", "lag_24", "lag_168",
                     "rolling_mean_24", "rolling_mean_168", "rolling_std_24", "occupancy_lag_1"]
NORMAL_FEATURES = ["hour", "day_of_week", "month", "is_weekend", "day_type", "occupancy_clean",
                   "lag_168", "same_hour_med_7d", "mean_7d_lag24"]
IF_FEATURES = ["hour", "day_type", "kwh_ratio", "occupancy_clean"]
DAY_TYPE_NAMES = {0: "non-working day", 1: "vacation working day", 2: "semester working day"}
LOW_OCCUPANCY = 20
SEV_WEIGHT = {"High": 3, "Medium": 2, "Low": 1}


# ---------------- loading ----------------
def load_artifacts(folder):
    cfg = json.load(open(os.path.join(folder, "config.json")))
    def _xgb(name):
        m = xgb.XGBRegressor()
        m.load_model(os.path.join(folder, name))
        return m
    typ = pd.read_csv(os.path.join(folder, "typical_occupancy.csv")).set_index(["day_type", "hour"])["occ"]
    return {"config": cfg,
            "forecast": _xgb("forecast_model.json"),
            "normal_ratio": _xgb("normal_ratio_model.json"),
            "normal_abs": _xgb("normal_abs_model.json"),
            "iforest": joblib.load(os.path.join(folder, "isolation_forest.joblib")),
            "if_threshold": cfg["if_threshold"],
            "thresholds": pd.DataFrame.from_dict(cfg["thresholds"], orient="index")[["P05", "P95", "P99"]],
            "typical_occ": typ}


# ---------------- helpers ----------------
def _hourly(s):
    s = s.copy()
    s.index = pd.to_datetime(s.index)
    s = s[~s.index.duplicated()].sort_index()
    return s.asfreq("h")

def _cal(calendar):
    c = calendar.copy()
    c["Date"] = pd.to_datetime(c["Date"])
    return c.drop_duplicates("Date").set_index("Date")

def day_type_series(index, calendar):
    """0 = non-working day, 1 = vacation working day (L), 2 = semester working day (H)."""
    c = _cal(calendar)
    dt = pd.Series(np.select([c["working_day"] == 0, c["activity"] == "L", c["activity"] == "H"],
                             [0, 1, 2], np.nan), index=c.index)
    return pd.Series(np.asarray(index.normalize().map(dt), dtype=float), index=index)

def working_day_series(index, calendar):
    wd = _cal(calendar)["working_day"]
    return pd.Series(np.asarray(index.normalize().map(wd), dtype=float), index=index)


# ---------------- forecasting (Stage 4) ----------------
def forecast_features(kwh, occupancy, day_type):
    kwh = _hourly(kwh)
    idx = kwh.index
    F = pd.DataFrame(index=idx)
    F["hour"], F["day_of_week"], F["month"] = idx.hour, idx.dayofweek, idx.month
    F["is_weekend"] = (F["day_of_week"] >= 5).astype(int)
    F["day_type"] = day_type.reindex(idx)
    F["lag_1"], F["lag_2"] = kwh.shift(1), kwh.shift(2)
    F["lag_24"], F["lag_168"] = kwh.shift(24), kwh.shift(168)
    past = kwh.shift(1)
    F["rolling_mean_24"] = past.rolling(24, min_periods=18).mean()
    F["rolling_mean_168"] = past.rolling(168, min_periods=120).mean()
    F["rolling_std_24"] = past.rolling(24, min_periods=18).std()
    F["occupancy_lag_1"] = occupancy.reindex(idx).shift(1) if occupancy is not None else np.nan
    return F[FORECAST_FEATURES]

def forecast_next_hour(art, kwh_history, occupancy_history, calendar):
    """Forecast kWh for the hour after the last timestamp. Needs >= 8 days of hourly history."""
    kwh = _hourly(kwh_history)
    t = kwh.index[-1] + pd.Timedelta(hours=1)
    ext = pd.concat([kwh, pd.Series([np.nan], index=[t])])
    F = forecast_features(ext, occupancy_history, day_type_series(ext.index, calendar))
    return t, float(art["forecast"].predict(F.iloc[[-1]])[0])


# ---------------- normal behaviour (Stage 5) ----------------
def clean_occupancy(occupancy, working_day):
    """Working days whose daytime occupancy falls below 25% of the prior 4 weeks are treated as sensor failure."""
    occ = _hourly(occupancy)
    wd = working_day.reindex(occ.index)
    mask = (wd == 1) & occ.index.hour.isin(range(10, 17))
    day_mean = occ[mask].resample("D").mean()
    ref = day_mean.shift(1).rolling(28, min_periods=10).median()
    bad = day_mean[day_mean < 0.25 * ref].index
    occ[occ.index.normalize().isin(bad)] = np.nan
    return occ

def normal_features(kwh, occupancy_clean, day_type):
    kwh = _hourly(kwh)
    idx = kwh.index
    F = pd.DataFrame(index=idx)
    F["hour"], F["day_of_week"], F["month"] = idx.hour, idx.dayofweek, idx.month
    F["is_weekend"] = (F["day_of_week"] >= 5).astype(int)
    F["day_type"] = day_type.reindex(idx)
    F["occupancy_clean"] = occupancy_clean.reindex(idx)
    F["lag_168"] = kwh.shift(168)
    F["same_hour_med_7d"] = pd.concat([kwh.shift(24 * k) for k in range(1, 8)], axis=1).median(axis=1)
    F["mean_7d_lag24"] = kwh.shift(24).rolling(168, min_periods=120).mean()
    F["ctx"] = np.select([F["day_type"] == 0, (F["hour"] < 7) | (F["hour"] >= 20)],
                         ["nonworking", "night"], "workday_daytime")
    return F

def expected_normal(art, F):
    """Expected kWh under normal operation: ratio model x recent level, absolute model as fallback."""
    sc = art["config"]["scale_feature"]
    ratio = art["normal_ratio"].predict(F[NORMAL_FEATURES]) * F[sc].values
    fallback = art["normal_abs"].predict(F[NORMAL_FEATURES])
    ok = np.isfinite(ratio) & (F[sc].values > 0)
    return pd.Series(np.where(ok, ratio, fallback), index=F.index)


# ---------------- wastage detection (Stage 5) ----------------
def detect_wastage(art, F, kwh):
    d = F.copy()
    d["actual_kwh"] = _hourly(kwh).reindex(d.index)
    d = d[d["actual_kwh"].notna()].copy()
    d["expected"] = expected_normal(art, d).values
    d["excess_kwh"] = d["actual_kwh"] - d["expected"]
    d["kwh_ratio"] = d["actual_kwh"] / d["mean_7d_lag24"]

    ok = d[IF_FEATURES].notna().all(axis=1)
    flag = pd.Series(False, index=d.index)
    if ok.any():
        flag[ok] = art["iforest"].score_samples(d.loc[ok, IF_FEATURES]) < art["if_threshold"]
    d["if_flag"] = flag.astype(bool)

    t = art["thresholds"].reindex(d["ctx"]).set_axis(d.index)
    low_occ = d["occupancy_clean"] < LOW_OCCUPANCY
    after = d["ctx"] != "workday_daytime"
    dev = d["excess_kwh"] > t["P95"]
    strong = d["excess_kwh"] > t["P99"]
    if_high = d["if_flag"] & (d["excess_kwh"] > 0)
    pts = (dev.astype(int) + strong.astype(int) + if_high.astype(int)
           + ((after | low_occ) & dev).astype(int))
    sev = pd.Series(np.select([pts >= 3, pts == 2, pts == 1], ["High", "Medium", "Low"], "None"),
                    index=d.index)
    a = sev != "None"
    run_len = a.groupby((a != a.shift()).cumsum()).transform("sum")
    sev[(sev == "Low") & (run_len == 1)] = "None"          # drop isolated single-hour Low alerts

    d["severity"] = sev
    d["context"] = np.select([low_occ, after], ["low_occupancy", "after_hours"], "daytime_excess")
    d["supply_event"] = d["if_flag"] & (d["excess_kwh"] < t["P05"])   # unusually LOW: power cut / DG / meter
    occupied_day = (d["ctx"] == "workday_daytime") & ~low_occ
    d["category"] = np.where(d["severity"] == "None", "none",
                     np.where(occupied_day, "efficiency_review", "wastage"))
    d.loc[d["category"] == "efficiency_review", "severity"] = "Low"
    d.index.name = "timestamp"
    return d

def make_events(d):
    cat = d["category"]
    eid = (cat != cat.shift()).cumsum()
    A = d[cat != "none"].copy()
    A["event_id"] = eid[cat != "none"]
    A = A.reset_index()
    return (A.groupby("event_id")
             .agg(category=("category", "first"),
                  start=("timestamp", "min"), end=("timestamp", "max"),
                  hours=("timestamp", "size"),
                  excess_kwh=("excess_kwh", lambda s: s.clip(lower=0).sum()),
                  severity=("severity", lambda s: max(s, key=SEV_WEIGHT.get)),
                  context=("context", lambda s: s.mode()[0]),
                  avg_occupancy=("occupancy_clean", "mean"),
                  day_type=("day_type", "first"))
             .round(2).sort_values("excess_kwh", ascending=False))


# ---------------- recommendations (Stage 6) ----------------
def _night_share(start, end):
    hrs = pd.date_range(start, end, freq="h").hour
    return float(np.mean([(h >= 20) or (h < 7) for h in hrs]))

def _typical(art, day_type, start, end):
    vals = [art["typical_occ"].get((day_type, h.hour), np.nan) for h in pd.date_range(start, end, freq="h")]
    return float(np.nanmean(vals)) if not all(pd.isna(vals)) else np.nan

def _rule(e):
    occ, typ = e["avg_occupancy"], e["typical_occ"]
    if pd.isna(occ):
        occ_txt = "occupancy unknown (no sensor data)"
    elif pd.notna(typ):
        occ_txt = f"{occ:.0f} people on average (usual for this time: {typ:.0f})"
    else:
        occ_txt = f"{occ:.0f} people on average"
    kwh = f"{e['excess_kwh']:.0f} kWh above expected"
    verify = "" if e["occ_known"] else "Occupancy data unavailable: first confirm whether the building was in use. "

    if e["category"] == "efficiency_review":
        return ("R6_efficiency_review",
                f"{kwh} over {e['hours']} h on a {DAY_TYPE_NAMES.get(e['day_type'], 'working day')} while occupied ({occ_txt}).",
                "Not necessarily waste. Check AC setpoints (BEE recommends a 24°C default), check AC/AHU "
                "performance, and look for equipment running at full load unnecessarily.")
    if e["day_type"] == 0 and e["night_share"] < 0.5:
        if e["extra_people"]:
            return ("R2_holiday_extra_people",
                    f"Building busier than usual on a non-working day ({occ_txt}); {kwh}.",
                    "Verify the activity was scheduled (exam, event, lab work). Run AC/lighting only in the "
                    "zones in use and bring people together into fewer rooms.")
        return ("R1_holiday_normal_occupancy",
                f"Near-working-day load on a non-working day, {occ_txt}; {kwh}.",
                verify + "Make AC/AHU and lighting timers follow the academic calendar's holidays; "
                         "switch off non-essential loads before holidays.")
    if e["night_share"] >= 0.5:
        if e["extra_people"]:
            return ("R4_night_extra_people",
                    f"Higher night-time load with more people than usual ({occ_txt}); {kwh}.",
                    "Provide zoned lighting/AC for the occupied area only and switch off unused floors.")
        return ("R3_night_normal_occupancy",
                f"Night-time load well above normal while occupancy was at its usual level ({occ_txt}); {kwh}. "
                "The extra load is not explained by people.",
                verify + "Something was likely left running: check that ACs, lights and lab equipment not needed "
                         "by night users are switched off at closing time; add auto-off timers.")
    return ("R5_few_people_working_hours",
            f"High load during working hours with very few people ({occ_txt}); {kwh}.",
            "Switch off lights/AC in empty rooms; consider occupancy sensors in classrooms and labs.")

def recommend(art, events, tariff_rs_per_kwh=None, emission_kg_per_kwh=None):
    tariff = tariff_rs_per_kwh if tariff_rs_per_kwh is not None else art["config"].get("tariff_rs_per_kwh")
    ef = emission_kg_per_kwh if emission_kg_per_kwh is not None else art["config"].get("emission_kg_per_kwh")
    ev = events.copy().reset_index(drop=True)
    ev["start"], ev["end"] = pd.to_datetime(ev["start"]), pd.to_datetime(ev["end"])
    ev["night_share"] = [_night_share(s, e) for s, e in zip(ev["start"], ev["end"])]
    ev["typical_occ"] = pd.Series([_typical(art, dt, s, e) for dt, s, e
                                   in zip(ev["day_type"], ev["start"], ev["end"])]).round(1)
    ev["occ_known"] = ev["avg_occupancy"].notna()
    ev["extra_people"] = (ev["avg_occupancy"] >= LOW_OCCUPANCY) & (ev["avg_occupancy"] >= 1.5 * ev["typical_occ"])
    ev[["rule", "reason", "action"]] = pd.DataFrame([_rule(r) for _, r in ev.iterrows()], index=ev.index)
    ev["when"] = [f"{s:%a %d %b %Y, %H:%M} to {e:%a %d %b, %H:%M}" for s, e in zip(ev["start"], ev["end"])]
    ev = ev.sort_values("start").reset_index(drop=True)

    ev["similar_past_2wk"] = [int(((ev["rule"] == r) & (ev["start"] < s)
                                   & (ev["start"] >= s - pd.Timedelta(days=14))
                                   & ((ev["start"].dt.hour - s.hour).abs() <= 2)).sum())
                              for r, s in zip(ev["rule"], ev["start"])]
    ev["recurring"] = (ev["category"] == "wastage") & (ev["similar_past_2wk"] >= 2)
    ev.loc[ev["recurring"], "action"] += (" RECURRING (" + ev.loc[ev["recurring"], "similar_past_2wk"].astype(str)
                                          + " similar events in the past 2 weeks): schedule an inspection "
                                          "of building timers and equipment.")
    ev["excess_kwh"] = ev["excess_kwh"].round(1)
    ev["est_cost_rs"] = (ev["excess_kwh"] * tariff).round(0) if tariff else np.nan
    ev["est_co2_kg"] = (ev["excess_kwh"] * ef).round(1) if ef else np.nan
    ev["priority_score"] = (ev["excess_kwh"] * ev["severity"].map(SEV_WEIGHT)
                            * np.where(ev["category"] == "wastage", 1.0, 0.3)).round(1)
    ev["priority_rank"] = ev["priority_score"].rank(ascending=False, method="first").astype(int)
    cols = ["priority_rank", "category", "severity", "rule", "start", "end", "when", "hours",
            "avg_occupancy", "typical_occ", "excess_kwh", "est_cost_rs", "est_co2_kg",
            "recurring", "reason", "action"]
    return ev.sort_values("priority_rank")[cols].reset_index(drop=True)


# ---------------- savings (Stage 7) ----------------
def measured_savings(actual_kwh, expected_kwh, tariff_rs_per_kwh=None, emission_kg_per_kwh=None):
    """Verified savings after an intervention: expected (normal-behaviour model) minus actual.
    Results within about +/-2-3% are not distinguishable from baseline error."""
    both = pd.concat([actual_kwh, expected_kwh], axis=1, keys=["actual", "expected"]).dropna()
    saved = float((both["expected"] - both["actual"]).sum())
    return {"hours": len(both),
            "expected_kwh": round(float(both["expected"].sum()), 1),
            "actual_kwh": round(float(both["actual"].sum()), 1),
            "saved_kwh": round(saved, 1),
            "saved_%": round(saved / float(both["expected"].sum()) * 100, 2),
            "saved_rs": round(saved * tariff_rs_per_kwh) if tariff_rs_per_kwh else None,
            "saved_co2_kg": round(saved * emission_kg_per_kwh, 1) if emission_kg_per_kwh else None}




# ============================================================
# STAGE 8B STEP 5: UNIFIED INTEGRATION API
# ============================================================

def _person3_parse_records(records, value_column):
    """Convert timestamp/value JSON records into an hourly Series."""
    frame = pd.DataFrame(records)

    if not {"timestamp", value_column}.issubset(frame.columns):
        raise ValueError(
            f"Records require timestamp and {value_column} fields."
        )

    timestamps = pd.DatetimeIndex(
        pd.to_datetime(frame["timestamp"], errors="raise")
    )

    if timestamps.tz is not None:
        timestamps = timestamps.tz_convert(
            "Asia/Kolkata"
        ).tz_localize(None)

    values = pd.to_numeric(
        frame[value_column], errors="coerce"
    )

    result = pd.Series(
        values.to_numpy(dtype=float),
        index=timestamps,
        name=value_column
    )

    return _hourly(result)


def _person3_json_value(value):
    """Convert pandas/numpy values into strict JSON-compatible values."""
    if value is None or value is pd.NA:
        return None

    if isinstance(value, pd.Timestamp):
        return value.isoformat()

    if isinstance(value, np.generic):
        value = value.item()

    if isinstance(value, float) and not np.isfinite(value):
        return None

    if pd.isna(value):
        return None

    return value


def _person3_records(frame):
    """Convert a DataFrame into JSON-compatible records."""
    if frame is None or len(frame) == 0:
        return []

    data = frame.copy()

    if data.index.name == "timestamp":
        data = data.reset_index()

    records = data.to_dict(orient="records")

    return [
        {
            str(key): _person3_json_value(value)
            for key, value in record.items()
        }
        for record in records
    ]


def analyze_building(payload, artifacts):
    """
    Complete Person 3 inference pipeline.

    Required payload:
      building_id: str
      source_mode: historical_replay or live_simulation
      kwh_history: [{timestamp, kwh}, ...]
      occupancy_history: [{timestamp, occupancy}, ...]
      calendar: [{Date, working_day, activity}, ...]

    Timestamps: IST.
    Energy: kWh per hour.
    Occupancy: people, not raw motion sensor counts.

    Returns JSON-compatible forecast, alerts, events and recommendations.
    Does not execute device commands or calculate device-level energy.
    """

    source_mode = payload.get("source_mode")

    if source_mode not in ("historical_replay", "live_simulation"):
        raise ValueError(
            "source_mode must be historical_replay or live_simulation."
        )

    building_id = payload.get("building_id")

    if not building_id:
        raise ValueError("building_id is required.")

    kwh = _person3_parse_records(
        payload.get("kwh_history", []), "kwh"
    )

    occupancy = _person3_parse_records(
        payload.get("occupancy_history", []), "occupancy"
    )

    calendar = pd.DataFrame(payload.get("calendar", []))

    required_calendar = {"Date", "working_day", "activity"}

    if not required_calendar.issubset(calendar.columns):
        raise ValueError(
            "Calendar requires Date, working_day and activity."
        )

    calendar["Date"] = pd.to_datetime(
        calendar["Date"], errors="raise"
    )

    if len(kwh) < 169:
        raise ValueError(
            "At least 169 hourly energy readings are required."
        )

    if kwh.tail(169).isna().any():
        raise ValueError(
            "The latest 169 hourly energy readings must be complete."
        )

    if not kwh.index.is_unique or not kwh.index.is_monotonic_increasing:
        raise ValueError("Energy timestamps must be unique and ordered.")

    next_timestamp = kwh.index[-1] + pd.Timedelta(hours=1)

    next_day_type = day_type_series(
        pd.DatetimeIndex([next_timestamp]), calendar
    ).iloc[0]

    if pd.isna(next_day_type):
        raise ValueError(
            "Calendar does not contain the next forecast hour."
        )

    # 1. Forecasting
    forecast_time, forecast_kwh = forecast_next_hour(
        artifacts, kwh, occupancy, calendar
    )

    # 2. Normal behaviour and wastage detection
    day_type = day_type_series(kwh.index, calendar)

    working_days = working_day_series(
        kwh.index, calendar
    )

    occupancy_clean = clean_occupancy(
        occupancy, working_days
    )

    features = normal_features(
        kwh, occupancy_clean, day_type
    )

    alerts = detect_wastage(
        artifacts, features, kwh
    )

    # 3. Event grouping
    events = make_events(alerts)

    # 4. Recommendations
    if events.empty:
        recommendations = pd.DataFrame()
    else:
        recommendations = recommend(
            artifacts, events
        )

    # Positive excess is an estimated opportunity,
    # NOT verified energy savings.
    excess_opportunity = float(
        alerts["excess_kwh"].clip(lower=0).sum()
    )

    model_building = artifacts["config"].get(
        "building", "I-BLEND"
    )

    return {
        "building_id": str(building_id),
        "source_mode": source_mode,
        "timezone": "Asia/Kolkata",
        "energy_unit": "kWh/hour",
        "model_training_building": model_building,

        "model_scope_warning": (
            "Historical replay uses the historical dataset. "
            "Live simulation uses a model trained on I-BLEND; "
            "predictions for another building are experimental "
            "until locally validated and calibrated."
        ) if source_mode == "live_simulation" else None,

        "forecast": {
            "timestamp": forecast_time.isoformat(),
            "predicted_kwh": round(float(forecast_kwh), 3)
        },

        "estimated_excess_kwh_not_verified_savings": round(
            excess_opportunity, 3
        ),

        "hourly_alerts": _person3_records(alerts),
        "events": _person3_records(events),
        "recommendations": _person3_records(recommendations),

        "control_commands": [],
        "administrator_approval_required": True
    }
