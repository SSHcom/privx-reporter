# UI Operational Guide

This operational guide describes day-to-day operation of the Reporter UI, with emphasis on authentication and administration workflows.

For implementation structure and report execution flow, see [UI high-level architecture](../development/guide/ui_hl_architecture.md) and [UI report execution](../development/guide/ui_report_execution.md).

## UI Access and Authentication

### Start and Access the UI

1. Start the UI service (for local development: `bin/serve_ui`).
2. Open `http://localhost:8501`.
3. Sign in with a UI account from the admin database.

### First Login on a Fresh Admin Database

When the admin database is new, the UI bootstraps an `admin` account automatically at startup. The password hash is random and is not stored anywhere, so login is not possible until you set a password.

Set the initial password for the `admin` user before first login:
- **Local development** (UI and admin database running, `.env` database settings correct): `bin/admin_passwd`
- **Installed UI container**: `docker exec -it reporter-ui /opt/reporter/bin/admin_passwd`

Also see [Quick Start](../development/QUICK_START.md) and the [standalone](install/STANDALONE.md) / [distributed](install/DISTRIBUTED.md) install guides.

### Login Behavior

- Login requires both username and password.
- Unknown username and wrong password both return the same error (`Invalid username or password`).
- Authentication supports local username/password and optional OIDC providers (enabled via `OIDC_1_ENABLED` / `OIDC_2_ENABLED`).
- If already authenticated, opening the login route redirects to Home.

For OIDC-based UI login setup and troubleshooting, see [OIDC UI Authentication Operational Guide](OIDC_UI_AUTH_GUIDE.md).

### Session Behavior

- UI authentication is session-based.
- Session lifetime is controlled by `UI_JWT_EXPIRATION_MINUTES` (inactivity timeout).
- `UI_JWT_EXPIRATION_MINUTES` is a sliding idle timeout: active authenticated requests refresh the timeout window.
- Cookie lifetime is controlled by `UI_COOKIE_MAX_AGE_MINUTES`.
- Session Debug panel visibility is controlled by `UI_ENABLE_SESSION_DEBUG` (default disabled).
- Active sessions are extended automatically as users continue interacting with the UI.
- Logout ends the server-side session and clears the browser session cookie.

Operational notes:

- If users are unexpectedly redirected to login, verify session-related environment variables first.
- For `ENV_SOURCE=env`, restart/recreate the UI service after changing `.env`.
- For `ENV_SOURCE=db`, apply changes in **Admin -> App Config** (app settings are DB-backed).

### Cookie Mismatch Warnings (Operational Note)

During long-running Streamlit sessions, the app can continue using a cached cookie view after browser cookie expiry/rotation. In that state, logs may show cookie mismatch warnings until the UI service is restarted.

This is expected and acceptable:

- Cookie mismatch warnings alone do not indicate a broken or insecure login state.
- The cookie primarily protects/anchors session continuity between requests; a page refresh does not necessarily require immediate re-login.
- User authentication still happens against the admin database at login time.

## Access Group Filtering for Host Reports

### What This Filtering Means

When a non-admin user runs host-related reports in the Reporter UI, results are automatically limited to hosts (and host-based connection records) that belong to the access groups allowed for that user's **User Group**.

In practice, this means:

- Users only see host information from approved access groups.
- Hosts outside those access groups are hidden from report output.
- Some reports may return fewer rows than expected, or no rows, if nothing matches the allowed groups.

This filtering is applied server-side when the report is generated.

### Which Reports Apply It

The following reports apply User Group access-group filtering when returning host information:

- **access**
    - `account`
    - `account-restrictions`
    - `hosts`
    - `role-map`
    - `query`
- **connections**
    - `details`
    - `query`
    - `query-db`
- **list**
    - `list hosts`

### How It Is Configured in User Groups

In the UI:

1. Open **Admin -> User Groups**.
2. Select a user group.
3. In **Access group filters**, enter a CSV list of allowed access group names.
    - Note: newly created non-admin user groups include **Default** automatically.
4. Click **Update**.

Important behavior:

- Matching is done by **access group name** (not ID).
- Name matching is case-insensitive, and extra spaces are ignored.
- Unknown names cause a permission error for filtered reports.
- Empty or invalid configuration means no host data can be returned for filtered reports.

### Notes for Admins

- This is separate from report visibility. A user group may be allowed to open a report, but still see only hosts from its configured access groups.
- Access group filtering is only relevant for non-admin UI access to reports. No filtering is applied when using the CLI.

## Admin Area Overview

The **Administration** section appears in the sidebar only for users in the admin group.

- **Dashboard**: PrivX status and usage. See [Dashboard](#dashboard) for the views and the data they need.
- **Users**: create users and open user profiles for updates.
- **User Groups**: control report access and access-group filters per group.
- **Report Groups**: create alternate report view groupings for sidebar navigation.

### App Configuration (superadmin)

When `ENV_SOURCE=db`, app settings are managed in **Admin -> App Config** by the `admin` account (superadmin).

- This includes OIDC provider settings (`OIDC_1_*`, `OIDC_2_*`, and related global OIDC options).
- Session timing and other app-level settings are also managed there.
- Backup schedule (`BACKUP_CONFIG`) is managed there when `ENV_SOURCE=db`.
- Backup directory (`BACKUP_DIR`) remains environment-based in `.env`.
- **Event sync selection**, at the bottom of the page, controls which audit events are synced.

## Dashboard

Open **Admin -> Dashboard** and select a view:

- **Overview**: instance health, logins, connections by type, latest file transfers and password rotation failures, critical alerts, disk usage and license.
- **Configuration Summary**: number of configured entities, and directory sources.
- **Performance & Activity**: concurrent sessions and connections, connection outcomes, top target hosts and top users.
- **Certificate Status**: certificates by status, and those that expire soon or have expired recently.

Most widgets in **Overview** and **Performance & Activity** read data that the sync server has stored in the data database. Instance health and License read the current state from the PrivX API.

### What each widget needs

| View | Widget | Needs |
| ---- | ------ | ----- |
| Overview | Instance health | Live PrivX API |
| Overview | Logins, unique people and API clients | `login` in `SYNC_SOURCES` |
| Overview | Connections by type (with SSH / RDP / WEB totals) | `connection` in `SYNC_SOURCES` |
| Overview | Top 10 file transfer trail | Events `320`, `321`, `322`, `323`, `342`, `343` |
| Overview | Top 10 password rotation failed trail | Event `1706` |
| Overview | Critical alerts | Events `0`, `1`, `99`, `325`, `335`, `338`, `405`, `930`, `932`, `1001`, `1002`, `1003`, `1006`, `1301`, `1608`, `1706`, `2003`, `2308`, `2311` |
| Overview | Disk used on PrivX servers | Event `1301` |
| Overview | License | Live PrivX API, with the `licenses-manage` permission |
| Performance & Activity | Concurrent sessions and connections (current, average and charts) | `concurrent` in `SYNC_SOURCES` |
| Performance & Activity | Connections – Authenticated, failed and closed | Events `301`, `303`, `304`, `900` |
| Performance & Activity | Top target hosts, Top users | `connection` in `SYNC_SOURCES` |

Widgets that need events also need `audit` in `SYNC_SOURCES`. For the PrivX API permissions, see [PrivX permissions](PRIVX_PERMISSIONS.md).

### Enable the events

Of the events above, only `304`, `930` and `1706` are synced by default. Enable the others if you want the widgets that use them:

- **`ENV_SOURCE=db`**: in **Admin -> App Config**, open **Event sync selection**. Choose **Show: Dashboard** and click **Enable all shown**, then do the same for **Show: Dashboard – Alerts**.
- **`ENV_SOURCE=env`**: run `admin event enable --code <code>` for each event. See the [CLI administration guide](CLI_ADMIN_GUIDE.md#enable-or-disable-an-event-code).

Every occurrence of an enabled event is stored as a record, so enable only what you use. Newly enabled events are collected from then on. To add older ones, run `admin sync backfill --source audit`.

### `SYNC_SOURCES` in the UI container

The UI reads `SYNC_SOURCES` to decide which widgets have data. Without it, all widgets based on synced data show "Not available".

- **`ENV_SOURCE=db`**: the UI reads the value from App Config.
- **Standalone with `ENV_SOURCE=env`**: the compose file passes the value from `.env` to both the sync server and the UI.
- **Distributed**: set `SYNC_SOURCES` in the environment of the UI host, to the same value as for the sync server.

### Reading the dashboard

- **Window** in **Overview** (1 hour to 1 month) applies to all widgets except Instance health, Disk used and License. Times are in UTC.
- A window only covers data that is still stored. With the example retention of 15 days for connections and audit events, **1 month** shows at most 15 days for them. Logins are kept for 31 days.
- **"Not available"** means that the source or the listed event codes are not synced. It does not mean that nothing happened.
- **Critical alerts** is shown as soon as one of its codes is synced, and lists the codes that are missing. It shows at most 200 rows.
- **Disk used** shows the latest reading from the last 3 hours. PrivX only reports paths above its own alert level, so an empty widget does not prove that there is enough free space.
- **File transfer trail** and **Password rotation failed trail** show the 10 latest events in the window. One unreachable host can cause many rotation failures and fill the list.

Instance health shows one row per PrivX server, Carrier, Extender and web proxy:

| Status | Meaning |
| ------ | ------- |
| Red    | A PrivX service is not running or has not reported for 10 minutes, or a disk is at least 95% used |
| Yellow | A PrivX service started in the last 24 hours, a Carrier, Extender or web proxy is not running or has not reported for 10 minutes, or a disk is at least 80% used |
| Green  | None of the above |

PrivX servers do not report disk usage here. Use **Disk used on PrivX servers** for them.

## User Administration

### Create Users

In **Admin -> Users -> Create User**:

- Required fields: Username, Display Name, Password, User Group.
- Username must be unique.
- For non-superadmin admins, the `admin` group is not assignable.
- `Can edit profile` controls whether a user can change their own display name/password.
  - If a user is created in the `admin` group, profile editing is always enabled.

### Edit User Profile

In **Admin -> Users -> Edit** (or **Account -> My Profile**):

- Update Display Name.
- Update Password.
- (Admin only) Move user to another user group.
- (Admin only) Toggle profile edit permission for non-admin-group users.

Permission constraints:

- Non-admin users can edit only their own profile (and only when profile editing is enabled).
- Non-superadmin admins cannot modify the `admin` account.
- Admin users cannot change their own user group.

### Delete Users

Delete is available in a profile page under **Delete User**.

Rules:

- Users cannot delete their own account.
- Only the `admin` account can delete users in the admin group.
- Deletion is confirmed in a modal dialog.

## User Group Administration

In **Admin -> User Groups**:

- Create new user groups.
- Assign which reports are visible to each user group.
- Maintain **Access group filters** (CSV) for host-based report filtering.

Important behavior:

- The `admin` group is protected:
  - It keeps full report access.
  - It is not managed through normal report-membership toggles.
- User groups cannot be deleted while users are still assigned to them.
- Updating report membership applies immediately for subsequent page loads/report access checks.

## Report Group Views (Navigation Grouping)

In **Admin -> Report Groups** you can build alternate sidebar groupings for reports.

- Create a named report-group view.
- Add one or more reports under a custom group label.
- Remove assignments or delete an entire view.

Use this to present reports by operational function (for example, SOC, audit, operations) without changing underlying report permissions.

## Authorization Model (Operational)

- Authentication answers: "Who is the user?"
- Authorization answers: "What can the user open and run?"

In practice:

- Non-admin users can only open reports assigned to their user group.
- Admin-group users can access all reports.
- A user may have report access but still receive reduced/no host rows due to access-group filtering.

## Auth and Admin Troubleshooting

### Invalid Login for Known User

Check:

- Correct username spelling.
- Password reset need (use **Admin -> Users -> Edit -> Change Password**).
- UI connected to the expected admin database instance.

### Session Expires Too Quickly or Lasts Too Long

Check:

- `UI_JWT_EXPIRATION_MINUTES`
- `UI_COOKIE_MAX_AGE_MINUTES`
- UI service restart after environment changes

### Admin Controls Not Visible

Check:

- User is assigned to admin user group.
- User logged out and back in after group changes.
- Profile is not being viewed with stale session credentials.

### Dashboard Widgets Show "Not available"

Check:

- The source named in the message is in `SYNC_SOURCES`, and the sync server was restarted after the change.
- The listed event codes are enabled.
- With environment-based configuration, the UI container also has `SYNC_SOURCES`. See [`SYNC_SOURCES` in the UI container](#sync_sources-in-the-ui-container).

### Instance Health or License Shows 403

The role of the Reporter API client is missing a permission. See [PrivX permissions](PRIVX_PERMISSIONS.md).

### Cannot Delete a User Group

Likely cause:

- One or more users are still assigned to that group.

Action:

- Reassign or delete those users first, then delete the group.
