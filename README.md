# training_sync

Open-source code. Private data. Personalized training.

A read-only Garmin Connect exporter that keeps activity summaries outside the public source repository and commits them exclusively to a separate private Git repository. It is an unofficial integration; no Garmin account or data is bundled.

## Data

A rolling 90-calendar-day activity snapshot, including all activity types: distance, durations, average and max heart rate, speed, running cadence, training effects/load, VO₂ max and elevation when Garmin provides them. Null means unavailable. Distances/elevation are metres, durations seconds, speed m/s and heart rate bpm. No GPS, activity names, or profile data. A separate `data/health.json` snapshot includes nightly HRV (ms), sleep duration/stages (seconds) and score, resting heart rate (bpm), and the latest available Garmin training-readiness snapshot with recovery time in minutes. First sync looks back 7 days; later runs refresh 3 days, retaining up to 90 calendar days. Each metric has a fetch status; missing data stays null and prior values may be retained on incomplete requests. Recovery is as of the Garmin observation, not a live countdown. Resting heart rate uses the dedicated daily heart-rate endpoint when available, falling back to the resting heart rate reported in the sleep payload; the source is stored. If both are unavailable the value is null. Standalone device-generated Daily Suggested Workouts do not have a verified Connect endpoint; manually reported suggestions may be stored separately in the private `data/daily_suggestions.json`, never overwritten by the sync.

## Set up GitHub Actions

1. Create a separate **private** GitHub repository initialized on branch `main`. Do not make it public.
2. Generate a dedicated SSH key; add the public key as a **write-enabled deploy key** to that private repository. Never use your personal SSH key.
3. In this code repository, add Actions repository secrets:
   - `TRAINING_DATA_REPOSITORY`: destination in `owner/repo` format.
   - `TRAINING_DATA_DEPLOY_KEY`: the dedicated SSH private key.
   - `GARMIN_SECRET_STRING`: existing Garmin Garth session token. Do not commit or print it.
4. Run **Sync private Garmin training** manually from Actions on the trusted `main` branch. Verify the resulting `data/activities.json` and `data/health.json` in the private repository.
5. Scheduled runs are temporarily paused because Garmin repeatedly returned HTTP 429 when refreshing the legacy Garth OAuth session. Manual dispatch is retained for controlled verification after recovery or authentication migration. Previously the schedule ran at 06:37 JST with a conditional 18:17 JST fallback. Garmin HTTP 429 or authentication failures stop the current run without publishing new snapshots; do not repeatedly retry rate-limited requests. Set Actions repository variable `ENABLE_DAILY_SYNC` to `false` to pause scheduled execution while keeping manual runs available.

Destination visibility is checked with the public source's read-only built-in Actions token before checkout and again before push. A known unrelated public repository must return HTTP 200 and the destination must return HTTP 404; all other results or transport failures stop the sync. This avoids shared unauthenticated API limits while preserving the fail-closed check. HTTP status codes alone are logged for diagnosis. A successful deploy-key checkout is required as a separate check. This does not prevent an owner from later changing the destination to public. Do not change the destination visibility. No personal data is intentionally logged, published as an artifact, or written to the source checkout. Restrict write access to the source repository and review every workflow or dependency change before merging; trusted workflows can access configured secrets. The public runner necessarily handles data transiently. Use a local runner instead if that is unacceptable.

## Local use

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest -v
# Set GARMIN_SECRET_STRING securely in the environment first.
python sync_training.py --output /path/to/private-directory/activities.json --health-output /path/to/private-directory/health.json
```

Garth has been deprecated; existing valid OAuth sessions may continue to work, but new logins and future API compatibility are not guaranteed. Live validation is required. Authentication failures log only a fixed processing stage, exception class and HTTP status; never log raw authentication errors in public CI.

MIT license.
