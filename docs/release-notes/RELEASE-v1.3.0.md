# PrivX Reporter v1.3.0

## Changes

### New: _Overview_ dashboard view

- Shows logins, connections by type, latest file transfers and password rotation failures, critical alerts and disk usage from synced data
- Shows instance health and license status directly from the PrivX API
- The previous _Overview_ is now called _Configuration Summary_

### Enhancement: _Performance & Activity_ dashboard view

- Also shows authenticated, failed and closed connections, top target hosts and top users from synced data

### New: `login` sync source

- Stores login counts per user instead of every login event, and keeps them for 31 days
- Included in the default sync sources for new installations. Existing installations must add it, see [Logins sync](#logins-sync)

### New: _Event sync selection_ on the _App Configuration_ page

- Select which audit events the `audit` sync source stores. Previously this was only possible with the `admin` CLI

### Fixed: connections stayed `CONNECTED`

- Connections that were open when synced never got an end time or duration. The `connection` sync now updates them when they end, including those stored before the upgrade

### Enhancement: `admin sync backfill`

- Supports `--source login`
- Fixed: `--source all` failed when `SYNC_SOURCES` contained `trends` or `concurrent`. They are now skipped

### Fixed: OIDC users were logged out when their access token expired

- Refreshing the OIDC token always failed, which ended the UI session. The session now continues for as long as the identity provider allows the refresh

### Other UI changes

- The Reporter version is shown under the logo in the sidebar
- Fixed: wrong colors in the _Report View_ selector

### Documentation

- The CLI needs Python 3.13 or newer, but it does not have to be the OS default. [Python version](../operations/install/PYTHON_VERSION.md) describes how to install it next to an older default version, for example on Rocky Linux 9 and RHEL 9

## Upgrade notes

Upgrade the installation as described in the upgrade guide for [standalone](../operations/install/UPGRADE.md#standalone) or [distributed](../operations/install/UPGRADE.md#distributed) installations. The new `login_summary` table is created automatically when the sync server or UI starts.

The steps below are optional. They are needed only for the new dashboard widgets. See [Dashboard](../operations/UI_ADMIN_GUIDE.md#dashboard) for details.

### Logins sync

Upgrading does not change your configured sync sources, so logins are not synced until you add `login` to them. Example: `trends,concurrent,connection,audit,login`

- **Database configuration** (default): add `login` to _Sync sources (order)_ on the _App Configuration_ page, then restart the sync server with `docker compose restart reporter-sync`
- **Environment-based configuration**: add `login` to `SYNC_SOURCES` in `.env`, then recreate the containers with `docker compose -f <compose file> up -d --force-recreate`

Optional: to add logins from before the upgrade, run `admin sync backfill --days 31 --source login`

### `SYNC_SOURCES` in the UI container

With environment-based configuration, the `reporter-ui` service now also needs `SYNC_SOURCES`. Otherwise widgets based on synced data show "Not available".

- The new compose files already include it. If you keep an old one, add `SYNC_SOURCES: ${SYNC_SOURCES}` to the `environment` of `reporter-ui`
- In a distributed installation, also set `SYNC_SOURCES` on the UI host to the same value as for the sync server

### Audit events

Most events used by the dashboard are not synced by default. [Enable the ones you need](../operations/UI_ADMIN_GUIDE.md#enable-the-events).

### License widget

Add the `licenses-manage` permission to the role of the Reporter API client. Without it, the widget shows a message instead.
