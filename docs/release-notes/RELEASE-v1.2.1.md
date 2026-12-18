# PrivX Reporter v1.2.1

Maintenance update.

## Changes

- Fixed a database connection error, by:
  - Pinning SQLAlchemy to the 2.1 series (`>=2.1,<2.2`)
  - Explicitly using the `psycopg2` driver for PostgreSQL connections (`postgresql+psycopg2://`)
- `uv.lock` is now under version control, so installations use reproducible dependency versions
