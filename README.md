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
   - `GARMIN_SESSION_KEY`: independent encryption key, set by the local setup command below. Do not commit or print it.
4. Authenticate locally (not in GitHub Actions). Install Python 3.12+ and GitHub CLI, run `gh auth login` if needed, then run in the public source checkout:

   ```sh
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python setup_session.py --code-repo OWNER/CODE_REPO --data-repo OWNER/PRIVATE_REPO
   ```

   Replace the two repository names. The script asks for Garmin credentials/MFA locally, commits only encrypted DI tokens to `state/garmin_session.enc` in the private repository, and sets the independent encryption key as an Actions secret. It checks destination privacy, never writes plaintext tokens to disk, and does not trigger sync. Keep schedules paused during setup or reauthentication; if either GitHub write fails, do not run sync until setup completes. The old `GARMIN_SECRET_STRING` is no longer used; remove it after validation.

5. Run **Sync private Garmin training** manually from Actions on the trusted `main` branch. Verify the resulting `data/activities.json` and `data/health.json` in the private repository.
6. The daily schedule runs at 06:37 JST (21:37 UTC on the previous day). Following successful DI authentication validation, the morning schedule is restored; the former evening fallback remains disabled to minimize unnecessary requests. Manual dispatch is retained for controlled verification. Garmin HTTP 429 or authentication failures stop the current run without publishing new snapshots; an already-rotated encrypted session may still be committed to preserve it; do not repeatedly retry rate-limited requests. Set Actions repository variable `ENABLE_DAILY_SYNC` to `false` to pause scheduled execution while keeping manual runs available.

Destination visibility is checked with the public source's read-only built-in Actions token before checkout and again before push. A known unrelated public repository must return HTTP 200 and the destination must return HTTP 404; all other results or transport failures stop the sync. This avoids shared unauthenticated API limits while preserving the fail-closed check. HTTP status codes alone are logged for diagnosis. A successful deploy-key checkout is required as a separate check. This does not prevent an owner from later changing the destination to public. Do not change the destination visibility. No personal data is intentionally logged, published as an artifact, or written to the source checkout. Restrict write access to the source repository and review every workflow or dependency change before merging; trusted workflows can access configured secrets. The public runner necessarily handles data transiently. Use a local runner instead if that is unacceptable.

## Local use

```sh
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest -v
# For advanced local use, supply GARMIN_SESSION_KEY securely in the environment.
python sync_training.py --output /path/to/private-directory/activities.json --health-output /path/to/private-directory/health.json --session /path/to/private-directory/state/garmin_session.enc
```

The pinned python-garminconnect client uses DI tokens; legacy Garth sessions are incompatible. The exporter decrypts the session only in memory, and atomically encrypts any usable rotated tokens even if a subsequent data fetch fails. GitHub Actions commits the encrypted state even on export failure, but does not stage failed data exports. The ciphertext is not safe if both it and the encryption key are compromised; keep the destination private and restrict source write access. A failed push or runner termination may lose a newly rotated session; reauthenticate locally if needed. Live validation is required. Authentication failures log only a fixed processing stage, exception class and HTTP status; never log raw authentication errors in public CI.

MIT license.

