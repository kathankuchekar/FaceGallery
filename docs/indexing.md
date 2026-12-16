# Automatic photo indexing

Open **Library → Enable automatic indexing → Back up and upgrade** on a pre-v6 catalogue. For v6 choose **Enable smarter review**. This verifies a database backup and upgrades to schema 7. Automatic recognition starts after the upgrade. Fresh catalogues start with these settings. No Windows service is installed.

## Daily use

Add a folder in Source Folders. The background worker scans supported files and checks saved results. It processes missing detections and embeddings, then matches compatible saved faces against global groups. People starts updating after the first matching batch. Review uncertain suggestions before treating an album as accurate. Originals stay in place. A person normally needs three distinct photos to appear.

Use **Indexing** to see checked files, new or changed files, queued work, completed attempts, errors and matching progress. Counts are per source. An overlapping registration can report the same photo as handled while reusing its results. The top totals are catalogue-wide. Faces counts compatible non-ignored embeddings and Review counts suggestions for visible groups. Estimated time is approximate and excludes final grouping. Thumbnails are generated on demand within the selected cache limit.

- Pause stops new work on a job. A current CPU call may finish first. Resume continues pending work. A paused discovery restarts enumeration safely.
- Cancel retains saved results and suppresses automatic restarts for that source. Use Check again or an explicit rescan to restart.
- Check for new photos requests fresh scans and processing for unpaused sources, even when automatic processing is disabled. Retry failed photos clears errors for affected unpaused sources and checks again. A failed revision otherwise stays recorded until it changes.
- A disconnected source keeps its registrations and corrections. Reconnect it and allow monitoring to reconcile it or use Check again. An incomplete directory traversal cannot establish deletion.
- If space is low, check the data, scratch and cache drives. A preflight hold on processing clears after capacity returns. An explicit paused status needs Resume after fixing the cause. Clearing previews keeps saved recognition and corrections.

## Settings · Indexing

The defaults are automatic recognition, check on launch, monitor changes, resume interrupted work, and Balanced mode. Pausing on battery power is optional. Eco adds a longer break between attempts. Performance minimizes the break. All modes share one vision worker. No fixed CPU percentage is promised.

Closing normally stops processing. Tray mode keeps it running with an Open and Quit menu. Start with Windows is a separate opt-in setting. It registers the current executable under the current user's Windows Run key with a one-minute delay after launch. It is disabled for disposable test homes and debug builds. Disable it before moving the executable. The current development release still requires the repository and backend environment.

## Implementation

- The service owns one worker for scanning and one for inference. Discovery commits up to 24 files together. A source job stores phase, counts and manual request status. SQLite keeps pending photo IDs and errors by revision. Each detection, embedding and matching stage rechecks saved state, so interruptions can repeat a queue attempt without duplicating committed results.
- Detection runs include zero-face results. Matching runs after 24 handled photos and at the end of the queue, with at most 256 pending faces per comparison batch. Candidate selection checks same-photo exclusions and uses up to 16 examples per existing person on v7 or three on v6. See [recognition settings](recognition.md) for the optional second pass. An edit can invalidate a pending batch. The worker rechecks inputs before saving and retries stale comparisons.
- Folder monitoring uses Windows change notifications for registered roots, with a three-second quiet period and 15-minute reconciliation. When a notification handle is unavailable or app storage lies beneath a source, the fallback checks periodically. A notification triggers a metadata scan of that source. It does not force face recognition for unchanged files. New changes in a busy source can wait until the current pass finishes.
- The authenticated desktop bridge uses GET /indexing/status and POST /indexing/control. Actions use job IDs and validated preferences. Status returns the latest job per registered source and up to 50 current errors. No embeddings are sent to the dashboard.
- File size, modification time and file identity are used for change detection. Overwriting a file while preserving all of those values can evade this check. Use explicit redetection for known exceptions.

## Repeatable checks

Run `backend/.venv/Scripts/python.exe -m pytest backend/tests -q` and `backend/.venv/Scripts/python.exe scripts/benchmark_indexing.py`. The benchmark creates temporary 32 × 32 PNGs under the repository cache, measures metadata scanning and queue creation, then seeds synthetic zero-face results to test reuse. Python allocation tracking excludes native OpenCV buffers, SQLite and the desktop. This benchmark does not measure full-library recognition throughput or rendered frame rates.

For the native check, use an isolated catalogue with known public portraits. Upgrade, monitor Indexing, pause and resume, and check People without triggering manual inference. Test tray close, reopen and Quit. Verify saved run counts and SQLite integrity on the disposable database.
