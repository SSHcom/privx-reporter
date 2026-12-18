from administration.migration._shared.runner import DATA_DB


def up() -> dict[str, list[str]]:
    data_statements = [
        """
        CREATE TABLE IF NOT EXISTS login_summary (
            timestamp TIMESTAMP PRIMARY KEY,
            last_synced TIMESTAMP NOT NULL,
            people JSONB NOT NULL,
            api_clients JSONB NOT NULL
        )
        """,
        (
            "SELECT create_hypertable('login_summary', 'timestamp', if_not_exists => TRUE, "
            "chunk_time_interval => INTERVAL '1 day', migrate_data => TRUE);"
        ),
        "SELECT remove_retention_policy('login_summary', if_exists => TRUE)",
        "SELECT add_retention_policy('login_summary', INTERVAL '31 days')",
    ]
    return {DATA_DB: data_statements}


def down() -> dict[str, list[str]]:
    return {DATA_DB: ["DROP TABLE IF EXISTS login_summary"]}
