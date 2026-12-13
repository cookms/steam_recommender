"""Revision-pinned Hugging Face source downloads with a local manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from huggingface_hub import HfApi, snapshot_download

from steam_recommender.utils.config import load_yaml_config
from steam_recommender.utils.logging import configure_logging
from steam_recommender.utils.paths import project_path

LOGGER = logging.getLogger(__name__)
MANIFEST = "download_manifest.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def download_dataset(
    repo_id: str, revision: str, raw_dir: Path,
    partitions: list[str] | None = None, max_workers: int = 4,
) -> dict:
    """Download all repository files or complete selected partitions plus README.

    A completed download manifest locks an existing directory to one repository
    and immutable commit. Use a fresh directory to download a different revision.
    Hugging Face's local metadata/cache avoids fetching unchanged file contents.
    """
    if max_workers < 1:
        raise ValueError("max_workers must be positive")
    raw_dir = Path(raw_dir).resolve()
    manifest_path = raw_dir / MANIFEST
    previous = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    )
    if previous and previous["repo_id"] != repo_id:
        raise ValueError("Raw directory belongs to another repository; use a new directory")
    # A branch name is resolved only on the first run; reruns reuse the recorded commit.
    effective_revision = revision
    if previous and revision in {previous["requested_revision"], previous["revision"]}:
        effective_revision = previous["revision"]
    LOGGER.info("Resolving dataset %s at %s", repo_id, effective_revision)
    info = HfApi().repo_info(
        repo_id=repo_id, repo_type="dataset", revision=effective_revision, files_metadata=True,
    )
    if previous and previous["revision"] != info.sha:
        raise ValueError("Raw directory is pinned to a different revision; use a new directory")
    files = {entry.rfilename: entry for entry in info.siblings}
    for name in files:
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or "\\" in name:
            raise ValueError(f"Unsafe repository path: {name}")
    available = sorted({name.split("/")[0] for name in files if "/" in name})
    selected = sorted({str(partition) for partition in partitions or []})
    if set(selected) - set(available):
        raise ValueError(f"Unknown partitions: {sorted(set(selected) - set(available))}")
    expected = sorted(
        name for name in files
        if not selected or name == "README.md" or name.split("/")[0] in selected
    )
    if "README.md" not in expected:
        raise ValueError("Source repository is missing README.md")
    LOGGER.info("Downloading/reusing %d files at commit %s", len(expected), info.sha)
    snapshot_download(
        repo_id=repo_id, repo_type="dataset", revision=info.sha,
        local_dir=raw_dir, allow_patterns=expected, max_workers=max_workers,
        force_download=False,
    )
    records = {item["path"]: item for item in previous.get("files", [])}
    now = datetime.now(UTC).isoformat()
    for name in expected:
        path = raw_dir / name
        if not path.is_file() or (
            files[name].size is not None and path.stat().st_size != files[name].size
        ):
            raise OSError(f"Missing or incomplete downloaded file: {name}")
        LOGGER.info("Verifying %s (%d bytes)", name, path.stat().st_size)
        records[name] = {
            "path": name, "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
    manifest = {
        "repo_id": repo_id, "repo_type": "dataset", "requested_revision": revision,
        "revision": info.sha, "first_downloaded_at_utc": previous.get(
            "first_downloaded_at_utc", now,
        ),
        "last_completed_at_utc": now, "selected_partitions": selected or available,
        "files": [records[name] for name in sorted(records)],
    }
    write_json(manifest_path, manifest)
    LOGGER.info("Download complete; manifest: %s", manifest_path)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=project_path("configs/data.yaml"))
    parser.add_argument("--partitions", nargs="+", help="Partition folders; default: config/all")
    parser.add_argument("--all", action="store_true", help="Download all partitions")
    parser.add_argument("--revision", help="Commit, tag, or branch (existing manifests pin reruns)")
    parser.add_argument("--raw-dir", type=Path)
    args = parser.parse_args()
    configure_logging()
    try:
        config = load_yaml_config(args.config)["dataset"]
        if args.all and args.partitions:
            raise ValueError("Use --all or --partitions, not both")
        download_dataset(
            config["repo_id"], args.revision or config["revision"],
            args.raw_dir or project_path(config["raw_dir"]),
            [] if args.all else args.partitions or config["partitions"], config["max_workers"],
        )
    except Exception as exc:
        LOGGER.error("Download failed: %s. Rerun to resume cached downloads.", exc)
        parser.exit(1)


if __name__ == "__main__":
    main()
