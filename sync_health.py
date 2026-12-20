"""Allowlisted daily Garmin recovery summaries; no raw data or profiles are stored."""
import datetime as dt
import math
import re
from urllib.parse import quote

WINDOW = 90
INITIAL_DAYS = 7
REFRESH_DAYS = 3
GROUPS = ("hrv", "sleep", "resting_heart_rate", "recovery")

def obj(x):
    return x if isinstance(x, dict) else {}

def num(x):
    return x if type(x) in (int, float) and math.isfinite(x) and x >= 0 else None

def enum(x):
    return x if isinstance(x, str) and re.fullmatch(r"[A-Z0-9_-]{1,64}", x) else None

def timestamp(x):
    if not isinstance(x, str):
        return None
    try:
        dt.datetime.fromisoformat(x.replace("Z", "+00:00"))
        return x
    except ValueError:
        return None

def fields(data, mapping):
    return {k: num(data.get(v)) for k, v in mapping.items()}

def hrv(payload):
    data = obj(obj(payload).get("hrvSummary"))
    baseline = obj(data.get("baseline"))
    return {**fields(data, {"overnight_avg_ms": "lastNightAvg", "weekly_avg_ms": "weeklyAvg",
                           "overnight_5min_high_ms": "lastNight5MinHigh"}),
            "status": enum(data.get("status")),
            **fields(baseline, {"baseline_low_ms": "balancedLow", "baseline_high_ms": "balancedUpper"})}

def sleep(payload):
    data = obj(obj(payload).get("dailySleepDTO"))
    overall = obj(obj(data.get("sleepScores")).get("overall"))
    return {**fields(data, {"total_seconds": "sleepTimeSeconds", "deep_seconds": "deepSleepSeconds",
                          "light_seconds": "lightSleepSeconds", "rem_seconds": "remSleepSeconds",
                          "awake_seconds": "awakeSleepSeconds", "start_epoch_ms": "sleepStartTimestampGMT",
                          "end_epoch_ms": "sleepEndTimestampGMT"}),
            "score": num(overall.get("value"))}

def resting_heart_rate(payload):
    return {"bpm": num(obj(payload).get("restingHeartRate")),
            "weekly_avg_bpm": num(obj(payload).get("lastSevenDaysAvgRestingHeartRate")),
            "source": "daily_heart_rate"}

def recovery(payload, date):
    rows = payload if isinstance(payload, list) else [payload]
    rows = [r for r in rows if isinstance(r, dict) and r.get("calendarDate", date) == date]
    if not rows:
        return {}
    # Never infer chronology between multiple records lacking timestamps.
    timed = [(timestamp(r.get("timestamp")), r) for r in rows]
    timed = [(t, r) for t, r in timed if t]
    if timed:
        def order(item):
            value = dt.datetime.fromisoformat(item[0].replace("Z", "+00:00"))
            if value.tzinfo is None:
                value = value.replace(tzinfo=dt.timezone.utc)
            return value
        _, data = max(timed, key=order)
    elif len(rows) == 1:
        data = rows[0]
    else:
        return {}
    raw = num(data.get("recoveryTime"))
    phrase = enum(data.get("recoveryTimeChangePhrase"))
    return {"reported_minutes": raw, "recovery_minutes": 0 if phrase == "REACHED_ZERO" else raw,
            "change_phrase": phrase, "readiness_score": num(data.get("score")),
            "observed_at": timestamp(data.get("timestamp")),
            "input_context": enum(data.get("inputContext"))}

def has_values(group, value):
    required = {"hrv": ("overnight_avg_ms", "weekly_avg_ms"),
                "sleep": ("total_seconds", "score"),
                "resting_heart_rate": ("bpm",),
                "recovery": ("recovery_minutes", "readiness_score")}
    return any(value.get(k) is not None for k in required[group])

def error_status(error):
    # Never serialize an exception, response, URL, or account identifier.
    if type(error).__name__ == "GarminConnectTooManyRequestsError":
        return "http_429"
    if type(error).__name__ == "GarminConnectAuthenticationError":
        return "http_401"
    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None)
    if status is None:
        for cause in (getattr(error, "__cause__", None), getattr(error, "error", None)):
            status = getattr(getattr(cause, "response", None), "status_code", None)
            if status is not None:
                break
    return f"http_{status}" if type(status) is int and 400 <= status <= 599 else "request_error"

def collect_health(fetch, username, today, previous=None):
    cutoff = today - dt.timedelta(days=WINDOW - 1)
    existing = {}
    for row in obj(previous).get("days", []):
        if not isinstance(row, dict):
            continue
        date = dt.date.fromisoformat(row["date"])
        if cutoff <= date <= today:
            existing[row["date"]] = row
    days = INITIAL_DAYS if not existing or obj(previous).get("schema_version") != 2 else REFRESH_DAYS
    # Keep prior days; refresh recent dates to allow late watch uploads.
    end = today.isoformat()
    floor = today - dt.timedelta(days=days - 1)
    dates = [floor + dt.timedelta(days=i) for i in range(days)]
    ident = quote(username, safe="") if isinstance(username, str) and username else None
    blocked = False
    for date in dates:
        key = date.isoformat()
        row = existing.get(key, {"date": key})
        status = dict(obj(row.get("status")))
        sleep_rhr = None
        specs = {
            "hrv": (f"/hrv-service/hrv/{key}", {}, hrv),
            "sleep": (f"/wellness-service/wellness/dailySleepData/{ident}" if ident else None,
                      {"date": key, "nonSleepBufferMinutes": 60}, sleep),
            "resting_heart_rate": (f"/wellness-service/wellness/dailyHeartRate/{ident}" if ident else None,
                                   {"date": key}, resting_heart_rate),
            "recovery": (f"/metrics-service/metrics/trainingreadiness/{key}", {},
                         lambda v: recovery(v, key)),
        }
        for group, (path, params, parser) in specs.items():
            row.setdefault(group, None)
            if blocked or path is None:
                status[group] = "rate_limited" if blocked else "profile_unavailable"
                continue
            try:
                payload = fetch(path, params)
                if group == "sleep":
                    sleep_rhr = num(obj(payload).get("restingHeartRate"))
                value = parser(payload)
                if has_values(group, value):
                    row[group] = value
                    status[group] = "ok"
                else:
                    status[group] = "no_data"
            except Exception as error:
                status[group] = error_status(error)
                blocked = status[group] == "http_429"
            if group == "resting_heart_rate" and status[group] != "ok" and sleep_rhr is not None:
                row[group] = {"bpm": sleep_rhr, "weekly_avg_bpm": None, "source": "daily_sleep"}
                status[group] = "ok"
            # Retain an earlier successful snapshot on incomplete requests.
        row["status"] = status
        existing[key] = row
    return {"schema_version": 2, "date": end, "window_days": WINDOW,
            "daily_suggested_workout": {"status": "manual_only", "source": "device"},
            "days": [existing[k] for k in sorted(existing)]}

