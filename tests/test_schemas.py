"""Canonical schema and normalization boundary cases."""

import pandas as pd
import pytest

from steam_recommender.data.ingest_ownership import canonicalize
from steam_recommender.data.schemas import SchemaError, validate_table


def ownership(**overrides):
    return pd.DataFrame({
        "user_id": [" 0001 "], "app_id": ["00010"],
        "playtime_forever": ["2.5"], "playtime_recent": [None], **overrides,
    })


def test_normalizes_without_losing_identifier_precision():
    frame, _ = canonicalize("ownerships", ownership(), "hours")
    assert frame.user_id.tolist() == ["0001"]
    assert frame.app_id.tolist() == [10]
    assert frame.playtime_forever.tolist() == [150.0]
    assert frame.playtime_recent.isna().all()
    validate_table("ownerships", frame)


@pytest.mark.parametrize("column,value", [
    ("user_id", " "), ("user_id", None),
    ("app_id", "1.5"), ("app_id", "0"), ("app_id", "-1"),
    ("app_id", "4294967296"), ("app_id", "1e2"), ("app_id", None),
    ("app_id", "9999999999999999999999999999999999999"),
    ("playtime_forever", "-1"), ("playtime_forever", "inf"),
    ("playtime_forever", "NaN"), ("playtime_forever", None),
    ("playtime_recent", "garbage"), ("playtime_recent", "-inf"),
    ("playtime_recent", "3"),
])
def test_rejects_invalid_values(column, value):
    with pytest.raises(SchemaError):
        canonicalize("ownerships", ownership(**{column: [value]}), "minutes")


def test_exact_duplicates_collapse_but_conflicts_fail():
    original = ownership()
    frame, removed = canonicalize("ownerships", pd.concat([original, original]), "minutes")
    assert len(frame) == removed == 1
    conflict = ownership(playtime_forever=["99"])
    with pytest.raises(SchemaError, match="duplicate key"):
        canonicalize("ownerships", pd.concat([original, conflict]), "minutes")


def test_canonical_validator_rejects_wrong_dtype_and_duplicates():
    frame, _ = canonicalize("ownerships", ownership(), "minutes")
    with pytest.raises(SchemaError, match="dtype"):
        validate_table("ownerships", frame.assign(app_id=frame.app_id.astype("float64")))
    with pytest.raises(SchemaError, match="duplicate key"):
        validate_table("ownerships", pd.concat([frame, frame]))
