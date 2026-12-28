# Database and migrations

The reporter has two databases, `admin` and `data`. The schema is managed entirely from code: nobody runs SQL by hand, neither on installation nor on upgrade.

| What | Where |
| ---- | ----- |
| Migrations (create and change the schema) | `apps/python/administration/migration/_files/` |
| Migration runner | `apps/python/administration/migration/_shared/runner.py` |
| SQLAlchemy table models (used by queries) | `apps/python/lib/database/models/` (`admin/`, `sync/` for the data database) |

The models do not create or change tables. Every schema change needs both a migration and the matching model.

## How migrations are applied

- The Sync Server and the UI apply pending migrations on startup. `admin migration up|status|down` does it manually.
- Applied migrations are recorded by file name and target database in `migration_history` (admin database). A migration is pending until it is recorded there.
- Pending migrations run in file name order, so an installation that skips releases gets all of them.
- File names must be `YYYY-MM-DD-<name>.py`. Other files are silently ignored.

## Changing an existing table

Add a **new** migration file. Do not edit a released one: it is already recorded as applied, so the change never reaches existing installations. Editing its `CREATE TABLE IF NOT EXISTS` does not change an existing table either.

```python
from administration.migration._shared.runner import DATA_DB


def up() -> dict[str, list[str]]:
    return {DATA_DB: ["ALTER TABLE login_summary ADD COLUMN IF NOT EXISTS source VARCHAR NOT NULL DEFAULT ''"]}


def down() -> dict[str, list[str]]:
    return {DATA_DB: ["ALTER TABLE login_summary DROP COLUMN IF EXISTS source"]}
```

Then update the model and run the [schema parity test](../../operations/CLI_ADMIN_GUIDE.md#database-schema-parity-test) (`task test-database`).

## Limits of the runner

- **SQL only.** A migration is a list of SQL statements. A data conversion that needs Python or the PrivX API is not possible. If one is needed, the runner must be extended first.
- **Make statements safe to repeat** (`IF NOT EXISTS`, `IF EXISTS`). The statements for one database run in one transaction, but the history record is written separately. An interrupted run can therefore apply a migration again. A file that targets both databases is not atomic across them.
- **No locking.** The Sync Server and the UI may start at the same time and apply the same migration.
- **Statements that cannot run in a transaction** (for example `CREATE INDEX CONCURRENTLY`) do not work.
- **Large tables.** Migrations run during startup, so rewriting a large table delays the services.
- **Going back.** Upgrading does not run `down()` in reverse when an older version is installed again. An older version ignores migrations it does not know, so added tables and columns with defaults are harmless. Dropping, renaming or retyping breaks it. Say so in the release notes, because the [upgrade guide](../../operations/install/STANDALONE.md#going-back-to-the-previous-version) relies on them.

## Schema changes outside migrations

`apps/python/ui/db/session_repo.py` adds missing columns to the `session` table at runtime, for old installations. Do not follow this pattern: use a migration.

## Seeded data

`audit_event_sync` is filled from `administration/events_all.csv` only when the table is empty. New or changed rows in the CSV files do not reach existing installations unless a migration adds them.
