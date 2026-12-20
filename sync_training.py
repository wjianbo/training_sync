"""Read-only Garmin activity summaries for a private training repository."""
import argparse
import contextlib
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo
from sync_health import collect_health, error_status

FIELDS = ("activityId", "startTimeLocal", "distance", "duration", "movingDuration",
          "averageHR", "maxHR", "averageSpeed",
          "averageRunningCadenceInStepsPerMinute", "aerobicTrainingEffect",
          "anaerobicTrainingEffect", "activityTrainingLoad", "vO2MaxValue",
          "elevationGain")
ENDPOINT = "/activitylist-service/activities/search/activities"
DAYS = 90
SOURCE_ROOT = Path(__file__).resolve().parent

def output_path(value):
    path = Path(value).expanduser().resolve()
    if path == SOURCE_ROOT or SOURCE_ROOT in path.parents:
        raise ValueError("Output must be outside the public source checkout")
    return path

def normalize(activity):
    record = {}
    for key in FIELDS:
        value = activity.get(key)
        if key == "startTimeLocal":
            record[key] = value if isinstance(value, str) else None
        elif key == "activityId":
            if not isinstance(value, (int, str)) or isinstance(value, bool) or not str(value).isdigit():
                raise ValueError("Invalid activity ID")
            record[key] = str(value)
        else:
            record[key] = value if type(value) in (int, float) else None
    activity_type = (activity.get("activityType") or {}).get("typeKey")
    record["activity_type"] = activity_type if isinstance(activity_type, str) else None
    return record

def collect(fetch, today, days=DAYS):
    cutoff = today - dt.timedelta(days=days - 1)
    records = {}
    seen_pages = set()
    for start in range(0, 10000, 100):
        batch = fetch(start, 100)
        if not isinstance(batch, list) or len(batch) > 100:
            raise ValueError("Unexpected Garmin response")
        if not batch:
            break
        page = tuple(str(a.get("activityId")) for a in batch)
        if page in seen_pages:
            raise ValueError("Repeated activity page")
        seen_pages.add(page)
        oldest = today
        for activity in batch:
            record = normalize(activity)
            date = dt.date.fromisoformat(record["startTimeLocal"][:10])
            oldest = min(oldest, date)
            if cutoff <= date <= today:
                records[record["activityId"]] = record
        if oldest < cutoff or len(batch) < 100:
            break
    else:
        raise ValueError("Pagination limit reached")
    return sorted(records.values(), key=lambda a: (a["startTimeLocal"], a["activityId"]))

def write_snapshot(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".training-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="Path outside the public code checkout")
    parser.add_argument("--health-output", help="Optional daily recovery snapshot outside the source checkout")
    parser.add_argument("--session", required=True, help="Encrypted DI session outside source checkout")
    args = parser.parse_args()
    try:
        path = output_path(args.output)
        health_path = output_path(args.health_output) if args.health_output else None
        session_path = output_path(args.session)
        if len({p for p in (path, health_path, session_path) if p is not None}) != (3 if health_path else 2):
            raise ValueError("Output paths must differ")
    except ValueError:
        parser.error("Output must be outside the public code checkout")
    secret = os.environ.get("GARMIN_SESSION_KEY")
    if not secret:
        print("GARMIN_SESSION_KEY is missing.", file=sys.stderr)
        return 1
    stage = "initialize"
    try:
        import logging
        logging.disable(logging.CRITICAL)
        with open(os.devnull, "w", encoding="utf-8") as sink:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                from garmin_session import session
                stage = "load_session"
                with session(session_path, secret.encode()) as garmin:
                    stage = "activities"
                    today = dt.datetime.now(ZoneInfo("Asia/Tokyo")).date()
                    def fetch(start, limit):
                        return garmin.connectapi(ENDPOINT, params={"start": start, "limit": limit})
                    activities = collect(fetch, today)
                    if health_path:
                        stage = "health"
                        previous = json.loads(health_path.read_text()) if health_path.exists() else None
                        blocked = []
                        def health_fetch(p, params):
                            if blocked:
                                raise blocked[0]
                            try:
                                return garmin.connectapi(p, params=params)
                            except Exception as error:
                                if error_status(error) in ("http_401", "http_429"):
                                    blocked.append(error)
                                raise
                        health = collect_health(health_fetch, garmin.display_name, today, previous)
                        if blocked:
                            raise blocked[0]
        stage = 'write_snapshot'
        if health_path:
            write_snapshot(health_path, health)
        write_snapshot(path, {
            "schema_version": 1, "date": today.isoformat(), "window_days": DAYS,
            "activities": activities})
    except Exception as error:
        # Never print API responses, headers, credentials, or tracebacks in CI.
        print(f"Garmin export failed at {stage} ({type(error).__name__}, {error_status(error)}). No snapshot replaced.", file=sys.stderr)
        return 1
    print("Private snapshot written.")
    return 0

if __name__ == "__main__":
    sys.exit(main())

