"""Small synthetic fixtures; no network or real user data in tests."""

import csv
import json
from types import SimpleNamespace

import pytest

from steam_recommender.data import download
from steam_recommender.data.download import MANIFEST, download_dataset, sha256_file
from steam_recommender.data.previews import generate_samples, inferred_type, preview_csv


@pytest.fixture
def remote(monkeypatch):
    contents = {
        "README.md": b"Original source README\n",
        "0/users.csv": b"user_id\n0001\n",
        "0/nested/games.csv": b"app_id,name\n10,Example\n",
        "20000/users.csv": b"user_id\n9007199254740993\n",
    }
    calls = []
    revisions = []

    class FakeApi:
        def repo_info(self, **kwargs):
            revisions.append(kwargs["revision"])
            return SimpleNamespace(sha="abc123", siblings=[
                SimpleNamespace(rfilename=name, size=len(value))
                for name, value in contents.items()
            ])

    def fake_snapshot(**kwargs):
        calls.append(kwargs)
        for name in kwargs["allow_patterns"]:
            path = kwargs["local_dir"] / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_bytes(contents[name])

    monkeypatch.setattr(download, "HfApi", FakeApi)
    monkeypatch.setattr(download, "snapshot_download", fake_snapshot)
    return contents, calls, revisions


def test_download_selected_partitions_preserves_source_and_manifest(tmp_path, remote):
    contents, calls, revisions = remote
    report = download_dataset("example/data", "main", tmp_path, [0])
    assert set(calls[0]["allow_patterns"]) == {"README.md", "0/users.csv", "0/nested/games.csv"}
    assert calls[0]["revision"] == report["revision"] == "abc123"
    assert calls[0]["repo_type"] == "dataset"
    assert calls[0]["force_download"] is False
    assert (tmp_path / "README.md").read_bytes() == contents["README.md"]
    assert report == json.loads((tmp_path / MANIFEST).read_text())
    first_date = report["first_downloaded_at_utc"]
    timestamp = (tmp_path / "0/users.csv").stat().st_mtime_ns
    report = download_dataset("example/data", "main", tmp_path, ["20000"])
    assert revisions == ["main", "abc123"]
    assert report["first_downloaded_at_utc"] == first_date
    assert len(report["files"]) == 4
    assert (tmp_path / "0/users.csv").stat().st_mtime_ns == timestamp
    for item in report["files"]:
        assert item["sha256"] == sha256_file(tmp_path / item["path"])


def test_download_all_and_reject_unknown_partition(tmp_path, remote):
    contents, calls, _ = remote
    download_dataset("example/data", "abc123", tmp_path)
    assert set(calls[0]["allow_patterns"]) == set(contents)
    with pytest.raises(ValueError, match="Unknown partitions"):
        download_dataset("example/data", "abc123", tmp_path, ["missing"])


def test_download_failure_never_records_success(tmp_path, remote, monkeypatch):
    def fail(**kwargs):
        raise OSError("network unavailable")

    monkeypatch.setattr(download, "snapshot_download", fail)
    with pytest.raises(OSError, match="network"):
        download_dataset("example/data", "abc123", tmp_path)
    assert not (tmp_path / MANIFEST).exists()


def test_incomplete_snapshot_does_not_record_success(tmp_path, remote, monkeypatch):
    monkeypatch.setattr(download, "snapshot_download", lambda **kwargs: None)
    with pytest.raises(OSError, match="Missing or incomplete"):
        download_dataset("example/data", "abc123", tmp_path)
    assert not (tmp_path / MANIFEST).exists()


def test_download_refuses_different_revision_or_repository(tmp_path, remote, monkeypatch):
    download_dataset("example/data", "main", tmp_path)
    with pytest.raises(ValueError, match="another repository"):
        download_dataset("different/data", "main", tmp_path)

    class ChangedApi:
        def repo_info(self, **kwargs):
            return SimpleNamespace(sha="different", siblings=[])

    monkeypatch.setattr(download, "HfApi", ChangedApi)
    with pytest.raises(ValueError, match="different revision"):
        download_dataset("example/data", "new", tmp_path)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(rows)


def test_preview_preserves_headers_fields_and_reports_full_vs_sample(tmp_path):
    raw = tmp_path / "raw.csv"
    rows = [
        ["User ID", "Text", "Hours"],
        ["0001", "comma, quote\" and\nnewline", "0.5"],
        ["9007199254740993", "NA", ""],
        ["3", " ", "2"],
    ]
    write_csv(raw, rows)
    original = raw.read_bytes()
    preview = tmp_path / "preview.csv"
    report = preview_csv(raw, preview, rows_per_file=1)
    with preview.open(newline="", encoding="utf-8") as handle:
        assert list(csv.reader(handle)) == rows[:2]
    assert raw.read_bytes() == original
    assert report["full_file_statistics"] == {
        "scope": "entire source CSV; header excluded", "row_count": 3,
        "missing_counts": {"User ID": 0, "Text": 1, "Hours": 1},
    }
    sample = report["sample_statistics"]
    assert sample["row_count"] == 1
    assert sample["columns"][0]["inferred_type"] == "integer-like string"
    assert sample["columns"][2]["missing_count"] == 0


def test_reservoir_sampling_is_reproducible_and_in_source_order(tmp_path):
    raw = tmp_path / "raw.csv"
    write_csv(raw, [["id"]] + [[str(i)] for i in range(1000)])
    first, second, other = [tmp_path / f"{name}.csv" for name in ["a", "b", "c"]]
    preview_csv(raw, first, 25, "random", 42)
    preview_csv(raw, second, 25, "random", 42)
    preview_csv(raw, other, 25, "random", 43)
    assert first.read_bytes() == second.read_bytes() != other.read_bytes()
    values = [int(value) for value in first.read_text().splitlines()[1:]]
    assert len(set(values)) == 25
    assert values == sorted(values)
    assert max(values) > 25


def test_all_files_partitions_and_subset_have_same_random_samples(tmp_path):
    raw, out = tmp_path / "raw", tmp_path / "preview"
    for name in ["0/a.csv", "0/nested/b.csv", "20000/a.csv"]:
        write_csv(raw / name, [["id"]] + [[str(i)] for i in range(20)])
    report = generate_samples(raw, out, 5, "random", 42)
    assert len(report["files"]) == 3
    assert set(report["files"]) == {"0/a.csv", "0/nested/b.csv", "20000/a.csv"}
    subset = tmp_path / "subset"
    generate_samples(raw, subset, 5, "random", 42, ["20000"])
    assert (subset / "20000/a.csv").read_bytes() == (out / "20000/a.csv").read_bytes()
    assert not (subset / "0").exists()
    assert json.loads((out / "schema_report.json").read_text()) == report
    assert report["dataset"]["revision"] is None
    assert not report["files"]["0/a.csv"]["download_manifest_verified"]


def test_sampling_checks_download_manifest(tmp_path, remote):
    raw, preview = tmp_path / "raw", tmp_path / "preview"
    download_dataset("example/data", "abc123", raw)
    report = generate_samples(raw, preview)
    assert report["dataset"]["revision"] == "abc123"
    assert all(item["download_manifest_verified"] for item in report["files"].values())
    (raw / "0/users.csv").write_text("user_id\nchanged\n")
    with pytest.raises(ValueError, match="differs from download manifest"):
        generate_samples(raw, tmp_path / "changed")


@pytest.mark.parametrize("rows", [[["id"]], [["id"], ["1"]]])
def test_short_and_header_only_files(tmp_path, rows):
    raw = tmp_path / "raw.csv"
    write_csv(raw, rows)
    report = preview_csv(raw, tmp_path / "preview.csv", 1000, "random")
    assert report["sample_statistics"]["row_count"] == len(rows) - 1
    assert report["full_file_statistics"]["row_count"] == len(rows) - 1


@pytest.mark.parametrize("text", ["", "a,a\n1,2\n", "a,b\n1\n", 'a,b\n1,"unclosed'])
def test_malformed_sources_fail(tmp_path, text):
    raw = tmp_path / "raw.csv"
    raw.write_text(text)
    with pytest.raises((ValueError, csv.Error)):
        preview_csv(raw, tmp_path / "preview.csv")
    assert not (tmp_path / "preview.csv").exists()


def test_invalid_sampling_settings_and_overlapping_paths(tmp_path):
    with pytest.raises(ValueError, match="separate"):
        generate_samples(tmp_path, tmp_path / "preview")
    with pytest.raises(ValueError, match="positive"):
        generate_samples(tmp_path / "raw", tmp_path / "preview", 0)
    with pytest.raises(ValueError, match="No source CSV"):
        generate_samples(tmp_path / "raw", tmp_path / "preview")


@pytest.mark.parametrize("values,expected", [
    (["", " "], "unknown (all sampled values missing)"),
    (["1", "2"], "integer-like string"), (["0.5", "1"], "number-like string"),
    (["true", "False"], "boolean-like string"), (["NA", "null"], "string"),
])
def test_inferred_types_are_only_lexical_hints(values, expected):
    assert inferred_type(values) == expected
