# Sync Server Operational Guide

This operational guide explains how the sync server ingests, stores, and protects historical reporting data.

## Runtime Behavior

The sync server pulls historical data from PrivX into the local data database for time-series reporting.

Supported sources:
- System trends (daily, from local sync DB)
- Concurrent session stats (continuous background refresh)
- Audit events
- Connections
- Logins (counts per user, not raw events)

On startup, the sync server:
- Loads and validates sync configuration from environment variables.
- Connects to admin and data databases.
- Creates required sync tables if missing.
- Seeds the audit-event allowlist table in admin DB when empty.
- Starts a loop that checks source schedules every 5 seconds.

Loop resilience:
- Each sync cycle is wrapped in exception handling, so unexpected source errors do not terminate the server process.
- On non-interrupt failures, the cycle logs the error and retries on the next loop iteration.

For each due audit or connection run, it:
- Uses an effective sync start point (latest local timestamp, or first-run look-back window).
- Splits the full sync range into adaptive time windows (smallest configured size first).
- Fetches each time window from PrivX in offset-paginated API batches.
- Filters out records strictly older than the latest stored timestamp.
- Inserts rows with conflict-safe writes, making retries idempotent.
- On retryable failures, shrinks the current time window and retries with a narrower slice.
- When already at the minimum window size, retries transient PrivX API failures with exponential backoff before aborting the current source cycle.

## Stored Data

Data tables:
- `audit_event`: timestamp, deterministic `record_id`, event metadata, full payload JSON
- `connection`: timestamp, deterministic `record_id`, full payload JSON
- `login_summary`: one row per 2 hours with login counts per user

Primary key:
- `audit_event` and `connection`: `(timestamp, record_id)`
- `login_summary`: `timestamp` (start of the 2-hour period)

Retention:
- All three are Timescale hypertables with retention policies. `audit_event` and `connection` use the source settings, `login_summary` is fixed at 31 days.

## Source-Specific Notes

Audit event sync:
- Syncs only enabled audit event codes from the admin table.
- Also includes `802` principal-modification events when they contain principal account/user/role changes, even if `802` is disabled.
- Builds `record_id` as a SHA-256 hash of the canonical audit payload. We use a hash (instead of relying on `created` alone) because (although very unlikely) different events can share the same timestamp, and the payload hash still gives each event a stable unique ID.
- Normalizes nested `message.modifications` when it is JSON encoded as a string.

Connection sync:
- Uses `connected` timestamp for ordering/filtering.
- Requires both `id` and `connected` to build `record_id`; invalid rows are skipped.
- Does not use `created` for `record_id` because `created` reflects when the record was stored, which can differ from the actual connection event time (`connected`); using `connected` keeps idempotency keys aligned with the sync timestamp source.
- A connection that is open when it is synced is stored with status `CONNECTED`. At the end of each connection sync run, the stored connections that have ended since are updated with the current data from PrivX (status, end time, duration, byte counts).
- At most 200 connections are updated per run. After an upgrade, older rows are therefore corrected over several runs.
- A connection that PrivX no longer has stays `CONNECTED` until retention removes it.

Logins sync (`login` in `SYNC_SOURCES`):
- Counts logins (audit event `100`) into `login_summary` instead of storing the raw events. It does not depend on the `audit` source or on event `100` being enabled. Leave event `100` disabled unless you need the raw events: enabling it also stores every login in `audit_event`.
- Each row covers 2 hours and holds login counts per user and 15-minute slot, separately for people and API clients. Periods without logins have no row.
- `last_synced` is the newest login counted into the row. Only newer logins are added, in the same transaction that advances it, so re-runs never count a login twice.
- A login that PrivX returns late, with a timestamp older than `last_synced`, is not counted.
- Runs on the `SYNC_AUDIT` interval. The first run starts at the 2-hour bucket that contains `now - range_minutes`. Adaptive time windows are not used.
- Retention is fixed at 31 days. Catch-up after downtime is limited to 31 days or `SYNC_MAX_RANGE_HOURS`, whichever is shorter.
- Table size depends on the number of distinct users per 15-minute slot, not on the number of logins. Worst case, 100,000 logins per day all from different users, is roughly 5 MB per day. If that is not acceptable, leave `login` out of `SYNC_SOURCES`.

## Data Integrity

- Sync windows intentionally overlap so that records near the boundary between runs are never missed.
- Duplicates from the overlap are discarded by conflict-safe inserts on the `(timestamp, record_id)` primary key.
- See [Sync source: time-series](../development/guide/sync_source_time_series.md) and [Sync deterministic record IDs](../development/guide/sync_deterministic_record_ids.md) for details.

## Sync Strategy Tuning

### Sync Range and Time Window

Both are periods of time, but at different levels:

| | Sync range | Time window |
|---|---|---|
| What it is | The whole period one sync run must cover | One slice of the sync range |
| Starts at | The latest stored record, or `now - range_minutes` on the first run | Where the previous window ended |
| Ends at | `now`, read once when the run begins. Newer records are left for the next run | Start plus the current window size, but never after the end of the sync range |
| How many | One per run | One or more per run |
| Length | Fixed when the run starts, at most `SYNC_MAX_RANGE_HOURS` | Changes during the run, using the sizes in `SYNC_WINDOW_SIZES_MINUTES` |

For example, if the latest stored record is from 10:00 and a run starts at 11:00, the sync range is 10:00-11:00. The run covers that hour in windows of a few minutes each: 10:00-10:03, 10:03-10:07, and so on.

### How a Run Works

Sync uses two controls at the same time:
- **Time slicing**: split the sync range into time windows.
- **API pagination**: fetch each window in pages using offset/limit.

This means one source cycle effectively does:
1. Pick the sync range, `start_time -> end_time` (latest stored timestamp or first-run look-back, then clamp with `SYNC_MAX_RANGE_HOURS`).
2. Process the sync range one time window at a time (`SYNC_WINDOW_SIZES_MINUTES` controls possible window sizes).
3. For each window, fetch from PrivX page-by-page (`SYNC_BATCH_SIZE` is the per-request `limit`).
4. Insert rows idempotently; then decide the next window size from the window's `total_count` and `SYNC_MAX_RECORDS_PER_WINDOW`.

### How the Record Maximum Drives the Window Size

The goal is to keep each window at or below `SYNC_MAX_RECORDS_PER_WINDOW` records. The number of records in a period is not known in advance, so the sync adjusts the window size as it goes:

1. Fetch a window. PrivX reports how many records it contains.
2. Compare that number with `SYNC_MAX_RECORDS_PER_WINDOW`.
3. At or below the maximum: make the next window one size longer. Above it: make the next window shorter.

The window size therefore settles around the length that holds about `SYNC_MAX_RECORDS_PER_WINDOW` records. With the default settings (maximum 30,000):

- **Busy period, 5,000 records per minute**: 6 minutes hold 30,000 records, so the size moves between 5, 6 and 7 minutes.
- **Quiet period, 100 records per minute**: even 15 minutes hold only 1,500 records, so the size grows to 15 minutes and stays there.

The maximum is a target, not a hard limit. A window above it is still fetched and stored in full, and only the next window gets shorter. Apart from the record count, only retryable errors (explained below) change the window size.

### What Happens After Each Window

```mermaid
flowchart TD
    start[Start of sync range, smallest window size] --> more{Sync range covered?}
    more -->|yes| done[Run complete]
    more -->|no| fetch[Fetch window, page by page]
    fetch --> result{Result?}
    result -->|success| move[Move to next window]
    move --> count{Records in fetched window vs maximum?}
    count -->|at or below| grow[Grow one size]
    count -->|above| shrink[Shrink by down-step]
    count -->|no records| keep[Keep size]
    grow --> more
    shrink --> more
    keep --> more
    result -->|PrivX busy or unreachable| min{Smallest window size?}
    min -->|no| retry[Shrink, same start time]
    retry --> fetch
    min -->|yes, after 5 failed tries| stop[Stop run]
    result -->|any other error| stop
```

- The maximum is `SYNC_MAX_RECORDS_PER_WINDOW`, and the down-step is `SYNC_WINDOW_SIZE_DOWN_MINUTES`.
- Sizes never go beyond the smallest or largest value in `SYNC_WINDOW_SIZES_MINUTES`.

The sync handles two kinds of errors differently:

| | PrivX busy or unreachable (retryable) | Any other error |
|---|---|---|
| Examples | Connection error or timeout, HTTP 429, 502, 503 or 504 | HTTP 400, 401, 403 or 500, database error |
| Would a retry help? | Probably. The problem often passes, and a smaller window is less work for PrivX | Probably not. The same request is likely to fail again, for example when a permission is missing |
| What the sync does | Shrinks the window and tries again. At the smallest window size, tries each page request up to 5 times, with waits of 1, 2, 4 and 8 seconds, then stops the run | Stops the run and logs the error |

After a stopped run, records already stored are kept, and the sync tries again at the next scheduled run.

### Example Run

This example uses the default sizes (3 to 15 minutes), down-step (2) and maximum (30,000 records). The top bar is the sync range, here 29 minutes long. Each row below it is one attempt to fetch a time window.

![Example of sync window sizes changing over one sync run](diagrams/sync_window_timeline.svg)

- Green: a "light" window, with 30,000 records or fewer. The next window is one size larger.
- Yellow: a "heavy" window, with more than 30,000 records. Its records are kept, and only the next window is smaller.
- Red outline: a failed window. It is retried with a smaller size from the same start time.

### `SYNC_WINDOW_SIZES_MINUTES`

- Comma-separated positive integers (for example `3,4,5,6,7,8,9,10,11,12,13,14,15`).
- The list is sorted and used as the allowed window-size ladder.
- Every cycle starts at the smallest value.
- If a window is "light" (`total_count <= SYNC_MAX_RECORDS_PER_WINDOW`), next window grows to the next size.
- If a window is empty (PrivX returns no records), the next window keeps the same size.
- If a window is "heavy" (`total_count > SYNC_MAX_RECORDS_PER_WINDOW`), next window shrinks by `SYNC_WINDOW_SIZE_DOWN_MINUTES`, mapped to the nearest configured size.
- On retryable API errors, the current window is shrunk first; only the minimum size window uses retry-with-backoff logic.

Practical effect: this controls *how much time* each API query covers.

### `SYNC_MAX_RECORDS_PER_WINDOW`

- Positive integer threshold used by adaptive windowing.
- Compared against the first page `total_count` reported for each window.
- Does **not** limit rows written directly; it is a signal that the current time slice is too dense (or safe to grow).

Practical effect: this controls *target record density per time slice* and helps avoid overly large/heavy windows.

### `SYNC_WINDOW_SIZE_DOWN_MINUTES`

- Positive integer down-step size in minutes (default `2`).
- Controls how aggressively windows shrink after a "heavy" window or retryable error.
- The down-step is always mapped onto values from `SYNC_WINDOW_SIZES_MINUTES`, so effective sizes stay on the configured ladder.

Practical effect: this controls *how fast* adaptive windows narrow under load.

### `SYNC_BATCH_SIZE`

- Positive integer passed to PrivX fetch calls as `limit`.
- Also used as the pagination step (`offset += SYNC_BATCH_SIZE`) until a page returns fewer than `SYNC_BATCH_SIZE` items.
- Applied inside each adaptive time window.

Practical effect: this controls *how many records one API request asks for*, independent of window duration.

### How These Four Work Together

- `SYNC_WINDOW_SIZES_MINUTES` decides time coverage per window.
- `SYNC_MAX_RECORDS_PER_WINDOW` decides whether to widen or narrow that coverage for the next window.
- `SYNC_WINDOW_SIZE_DOWN_MINUTES` decides how large each downward adaptation step is.
- `SYNC_BATCH_SIZE` decides request size while paginating inside the current window.

If you increase `SYNC_BATCH_SIZE`, each request gets larger, but window adaptation still depends on `SYNC_MAX_RECORDS_PER_WINDOW`.  
If you increase `SYNC_MAX_RECORDS_PER_WINDOW`, windows are more likely to grow to larger durations from `SYNC_WINDOW_SIZES_MINUTES`.  
If you reduce available window sizes, the sync stays in narrower time slices even when API pages are small.

## `SYNC_MAX_RANGE_HOURS` Clamp

- For both sources, start-time selection first chooses a candidate: latest local timestamp when data exists, otherwise `now - range_minutes` from that source's config (`SYNC_AUDIT` or `SYNC_CONNECTION`).
- `range_minutes` is the second value in `SYNC_AUDIT` / `SYNC_CONNECTION` (`minutes,range_minutes,retention_days`) and defines first-run look-back per source.
- If the candidate start is older than `now - SYNC_MAX_RANGE_HOURS`, it is clamped to that maximum-backfill boundary.
- Practical effect: `SYNC_MAX_RANGE_HOURS` caps both first-run look-back and catch-up after downtime, while overlap/idempotency logic still applies at the effective boundary.

## Environment Variables

Sync-specific scheduling variables include:

- `SYNC_SOURCES`
- `SYNC_BATCH_SIZE`
- `SYNC_WINDOW_SIZES_MINUTES`
- `SYNC_WINDOW_SIZE_DOWN_MINUTES`
- `SYNC_MAX_RECORDS_PER_WINDOW`
- `SYNC_MAX_RANGE_HOURS`
- `SYNC_TREND_HOUR`
- `SYNC_AUDIT`
- `SYNC_CONNECTION`

The full environment variable reference (including database and PrivX API settings required by sync at runtime) is documented in [ENVIRONMENT_VARIABLES.md](ENVIRONMENT_VARIABLES.md).
