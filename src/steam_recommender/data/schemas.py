"""Canonical Pass 1 schemas. Playtime is measured in minutes."""

from __future__ import annotations

import pandas as pd

SCHEMAS = {
    "users": {"user_id": "string"},
    "games_source": {"app_id": "int64", "name": "string"},
    "ownerships": {
        "user_id": "string", "app_id": "int64",
        "playtime_forever": "Float64", "playtime_recent": "Float64",
    },
    "friendships": {"user_id": "string", "friend_user_id": "string"},
}
KEYS = {
    "users": ["user_id"], "games_source": ["app_id"],
    "ownerships": ["user_id", "app_id"], "friendships": ["user_id", "friend_user_id"],
}


class SchemaError(ValueError):
    """A source or canonical table violates the ingestion contract."""


def validate_table(table: str, frame: pd.DataFrame) -> None:
    """Validate columns, types, keys, identifiers, and playtime without coercion."""
    schema = SCHEMAS[table]
    if list(frame.columns) != list(schema):
        raise SchemaError(f"{table}: expected columns {list(schema)}")
    for column, dtype in schema.items():
        if str(frame[column].dtype) != dtype:
            raise SchemaError(f"{table}.{column}: expected dtype {dtype}")
        values = frame[column]
        if column in KEYS[table] and values.isna().any():
            raise SchemaError(f"{table}.{column}: null key")
        if column.endswith("user_id") and (
            values.str.strip().eq("").any() or values.ne(values.str.strip()).any()
        ):
            raise SchemaError(f"{table}.{column}: blank or untrimmed identifier")
        if column == "app_id" and ((values <= 0) | (values > 2**32 - 1)).any():
            raise SchemaError(f"{table}.app_id: expected positive uint32 application ID")
        if column.startswith("playtime_"):
            if column == "playtime_forever" and values.isna().any():
                raise SchemaError(f"{table}.{column}: missing lifetime playtime")
            present = values.dropna()
            if ((present < 0) | (present == float("inf"))).any():
                raise SchemaError(f"{table}.{column}: expected finite nonnegative minutes")
    if frame.duplicated(KEYS[table]).any():
        raise SchemaError(f"{table}: duplicate key {KEYS[table]}")
    if table == "ownerships" and (
        frame.playtime_recent > frame.playtime_forever
    ).any():
        raise SchemaError("ownerships: recent playtime exceeds lifetime playtime")


def validate_dataset(tables: dict[str, pd.DataFrame]) -> None:
    """Validate all four tables and their foreign keys."""
    if set(tables) != set(SCHEMAS):
        raise SchemaError(f"Expected tables {list(SCHEMAS)}")
    for name, frame in tables.items():
        validate_table(name, frame)
    for table, column, target in [
        ("ownerships", "user_id", "users"),
        ("ownerships", "app_id", "games_source"),
        ("friendships", "user_id", "users"),
        ("friendships", "friend_user_id", "users"),
    ]:
        if not tables[table][column].isin(tables[target][KEYS[target][0]]).all():
            raise SchemaError(f"{table}.{column}: unknown {target} key")
    edges = tables["friendships"]
    if edges.user_id.eq(edges.friend_user_id).any():
        raise SchemaError("friendships: self edges are not allowed")
