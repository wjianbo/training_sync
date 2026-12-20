"""Decide whether the evening fallback still needs a data sync."""
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

def needs_sync(root, today):
    for name in ("activities.json", "health.json"):
        try:
            data = json.loads((root / "data" / name).read_text())
            if not isinstance(data, dict) or data.get("date") != today.isoformat():
                return True
        except (OSError, ValueError):
            return True
    return False

if __name__ == "__main__":
    today = dt.datetime.now(ZoneInfo("Asia/Tokyo")).date()
    print("true" if needs_sync(Path(sys.argv[1]), today) else "false")
