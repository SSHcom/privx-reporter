"""Tests are not necessary for this module."""

from sqlalchemy import Column, DateTime, Table
from sqlalchemy.dialects.postgresql import JSONB

# Table belongs to data database
from lib.database.models.meta import data_db_metadata

# One row per 2-hour bucket. people and api_clients hold {user_id: {quarter: login_count}},
# where quarter "1"-"8" is the 15-minute slot within the bucket.
LoginSummaryTable = Table(
    "login_summary",
    data_db_metadata,
    Column("timestamp", DateTime, primary_key=True, nullable=False),
    Column("last_synced", DateTime, nullable=False),
    Column("people", JSONB, nullable=False),
    Column("api_clients", JSONB, nullable=False),
)
