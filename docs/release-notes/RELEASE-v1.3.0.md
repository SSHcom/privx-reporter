# PrivX Reporter v1.3.0

## Upgrade notes

Upgrade the installation as described in the [standalone](../operations/install/STANDALONE.md#upgrading) or [distributed](../operations/install/DISTRIBUTED.md#upgrading) installation guide.

The steps below are then optional. They are needed only for the new _Sync Overview_ dashboard.

- **Logins sync**: add `login` to `SYNC_SOURCES` and restart the sync server. Existing installations keep their current `SYNC_SOURCES`, so logins are not synced until you do this.
  - `ENV_SOURCE=db`: change _Sync sources_ on the _App Configuration_ page
  - `ENV_SOURCE=env`: change `SYNC_SOURCES` in `.env`
  - To add logins from before the upgrade, run `admin sync backfill --days 31 --source login`
- **Environment-based configuration**: the UI container now also needs `SYNC_SOURCES`. Otherwise widgets based on synced data show "Not available".
  - Standalone: use the new `docker-compose-env.yml` and recreate the containers
  - Distributed: use the new UI compose file and set `SYNC_SOURCES` on the UI host to the same value as for the sync server
- **Audit events**: most events used by the dashboard are not synced by default. Enable the ones you need.
- **License widget**: add the `licenses-manage` permission to the role of the Reporter API client. Without it, the widget shows a message instead.

See _Sync Overview Dashboard_ in `docs/operations/UI_ADMIN_GUIDE.md` for details.

The new `login_summary` table is created automatically when the sync server or UI starts.

## Changes

- **New** _Sync Overview_ dashboard view
  - Shows logins, connections, file transfers, password rotation, disk usage and critical alerts from synced data
  - Shows instance health and license status directly from the PrivX API

- Fixed: connections that were open when synced stayed `CONNECTED`, without end time and duration. The `connection` sync now updates them when they end, including those stored before the upgrade

- **New** `login` sync source
  - Stores login counts per user instead of every login event, and keeps them for 31 days
  - Included in the default sync sources for new installations

- **New** _Event sync selection_ on the _App Configuration_ page
  - Select which audit events are synced. This was previously only possible with `admin event`

- `admin sync backfill`
  - Supports `--source login`
  - Fixed: `--source all` failed when `SYNC_SOURCES` contained `trends` or `concurrent`. They are now skipped
