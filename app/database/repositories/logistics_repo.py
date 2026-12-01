"""Bulk insertion and COPY-based PostgreSQL loader for high-throughput ingestion."""

import io
from collections.abc import Iterable

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.core.logging import get_logger

logger = get_logger(__name__)


def copy_dataframe_to_table(
    engine: Engine,
    df: pd.DataFrame,
    table_name: str,
    columns: list[str] | None = None,
) -> int:
    """Stream a DataFrame into PostgreSQL using psycopg2 COPY FROM STDIN."""
    if df.empty:
        return 0
    cols = columns or list(df.columns)
    buffer = io.StringIO()
    df[cols].to_csv(buffer, index=False, header=False, na_rep="\\N")
    buffer.seek(0)

    raw_conn = engine.raw_connection()
    try:
        cursor = raw_conn.cursor()
        try:
            col_list = ", ".join(cols)
            sql = f"COPY {table_name} ({col_list}) FROM STDIN WITH (FORMAT CSV, NULL '\\N')"
            cursor.copy_expert(sql, buffer)  # type: ignore[attr-defined]
        finally:
            cursor.close()
        raw_conn.commit()
        logger.info("Loaded %d rows into %s via COPY", len(df), table_name)
        return len(df)
    except Exception:
        raw_conn.rollback()
        raise
    finally:
        raw_conn.close()


def bulk_load_batches(
    engine: Engine,
    batches: Iterable[pd.DataFrame],
    table_name: str,
    columns: list[str] | None = None,
) -> int:
    """Load an iterable of DataFrames into PostgreSQL in batches."""
    total = 0
    for batch in batches:
        total += copy_dataframe_to_table(engine, batch, table_name, columns=columns)
    return total


def get_table_counts(engine: Engine, tables: list[str]) -> dict[str, int]:
    """Return row counts for the specified tables."""
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        for table in tables:
            counts[table] = int(
                conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
            )
    return counts
