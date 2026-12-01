
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid

from datetime import datetime, timezone
from pathlib import Path

from aura.knowledge.snapshot_comparator import (
    SnapshotComparator,
    content_hash,
)

from aura.knowledge.synchroniser import (
    KnowledgeSynchroniser,
)


def utc_now() -> str:

    return datetime.now(timezone.utc).isoformat()


def file_hash(path: Path) -> str:

    digest = hashlib.sha256()

    with path.open("rb") as file:

        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b"",
        ):

            digest.update(chunk)

    return digest.hexdigest()


def atomic_write_json(path: Path, data: dict):

    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:

            temporary_path = Path(
                temporary.name
            )

            json.dump(
                data,
                temporary,
                indent=4,
                ensure_ascii=False,
                allow_nan=False,
            )

            temporary.flush()

            os.fsync(temporary.fileno())

        os.replace(
            temporary_path,
            path,
        )

    finally:

        if temporary_path is not None:

            temporary_path.unlink(
                missing_ok=True
            )


class VersionRegistryError(RuntimeError):

    pass


class KnowledgeVersionRegistry:

    SCHEMA_VERSION = "1.0"

    VERSION_PATTERN = re.compile(
        r"^[0-9]{8}_[0-9]{6}_[0-9a-f]{12}_[0-9a-f]{8}$"
    )

    def __init__(
        self,
        root: Path | str = "data/knowledge/versions",
    ):

        self.root = Path(root).resolve()

        self.releases = self.root / "releases"

        self.staging = self.root / "staging"

        self.registry_path = (
            self.root / "registry.json"
        )

        self.releases.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.staging.mkdir(
            parents=True,
            exist_ok=True,
        )

        if not self.registry_path.exists():

            atomic_write_json(
                self.registry_path,
                {
                    "schema_version": (
                        self.SCHEMA_VERSION
                    ),
                    "active_version": None,
                    "previous_version": None,
                    "history": [],
                },
            )

    def _validate_version_id(
        self,
        version_id: str,
    ):

        if (
            not isinstance(version_id, str)
            or not self.VERSION_PATTERN.fullmatch(
                version_id
            )
        ):

            raise VersionRegistryError(
                "Invalid version identifier."
            )

    def _release_path(
        self,
        version_id: str,
    ) -> Path:

        self._validate_version_id(version_id)

        path = self.releases / version_id

        if (
            path.is_symlink()
            or path.resolve().parent
            != self.releases.resolve()
        ):

            raise VersionRegistryError(
                "Unsafe release directory."
            )

        return path

    @staticmethod
    def _read_json(path: Path) -> dict:

        with path.open(
            "r",
            encoding="utf-8",
        ) as file:

            data = json.load(file)

        if not isinstance(data, dict):

            raise VersionRegistryError(
                f"Invalid JSON object: {path}"
            )

        return data

    def load_registry(self) -> dict:

        registry = self._read_json(
            self.registry_path
        )

        if registry.get("schema_version") != (
            self.SCHEMA_VERSION
        ):

            raise VersionRegistryError(
                "Unsupported registry schema."
            )

        for field in (
            "active_version",
            "previous_version",
        ):

            if field not in registry:

                raise VersionRegistryError(
                    f"Missing registry field: {field}"
                )

            value = registry[field]

            if value is not None:

                self._validate_version_id(value)

        if not isinstance(
            registry.get("history"),
            list,
        ):

            raise VersionRegistryError(
                "Invalid activation history."
            )

        return registry

    def get_active_version(self) -> str | None:

        return self.load_registry()[
            "active_version"
        ]

    def get_previous_version(self) -> str | None:

        return self.load_registry()[
            "previous_version"
        ]

    def register_snapshot(
        self,
        snapshot_path: Path | str,
        observed_build_id: str | None = None,
        *, complete: bool = False, asset_cache=None,
        offline: bool = True, workers: int = 4, refresh: bool = False,
    ) -> dict:

        snapshot_path = Path(
            snapshot_path
        ).resolve()

        if not snapshot_path.is_file():

            raise FileNotFoundError(
                snapshot_path
            )

        temporary = Path(
            tempfile.mkdtemp(
                prefix="candidate_",
                dir=self.staging,
            )
        )

        try:

            destination = (
                temporary / "snapshot.json"
            )

            shutil.copyfile(
                snapshot_path,
                destination,
            )

            catalogue = (
                KnowledgeSynchroniser.load_snapshot(
                    destination
                )
            )

            comparator = SnapshotComparator()

            # Reject duplicate or invalid identities.

            for records, identity in (
                (catalogue.heroes, "id"),
                (catalogue.items, "id"),
                (catalogue.ranks, "tier"),
            ):

                if not records:

                    raise VersionRegistryError(
                        "Required dataset is empty."
                    )

                comparator.index_records(
                    records,
                    identity,
                )

            canonical_hash = content_hash(
                comparator.catalogue_content(
                    catalogue
                )
            )

            timestamp = datetime.now(
                timezone.utc
            ).strftime("%Y%m%d_%H%M%S")

            version_id = (
                f"{timestamp}_"
                f"{canonical_hash[:12]}_"
                f"{uuid.uuid4().hex[:8]}"
            )

            manifest = {
                "schema_version": (
                    self.SCHEMA_VERSION
                ),
                "version_id": version_id,
                "created_at": utc_now(),
                "content_hash": canonical_hash,
                "snapshot_file_hash": (
                    file_hash(destination)
                ),
                "original_snapshot": (
                    snapshot_path.name
                ),
                "observed_build_id": (
                    observed_build_id
                ),
                "patch_verified": False,
                "release_type": "snapshot_only",
                "counts": {
                    "heroes": len(catalogue.heroes),
                    "items": len(catalogue.items),
                    "ranks": len(catalogue.ranks),
                },
            }

            if complete:
                from aura.knowledge.release_builder import build_components
                manifest.update(build_components(temporary, catalogue, asset_cache, offline, workers, refresh))
                manifest["release_type"] = "complete"

            atomic_write_json(
                temporary / "manifest.json",
                manifest,
            )

            validation = self._verify_directory(
                temporary,
                version_id,
            )

            if not validation["passed"]:

                raise VersionRegistryError(
                    str(validation["errors"])
                )

            release = self._release_path(
                version_id
            )

            if release.exists():

                raise VersionRegistryError(
                    "Version already exists."
                )

            # Publish only after validation.
            # Both directories are on the same volume.

            os.rename(
                temporary,
                release,
            )

            return manifest

        finally:

            if temporary.exists():

                shutil.rmtree(temporary)

    def _verify_directory(
        self,
        directory: Path,
        version_id: str,
    ) -> dict:

        errors = []

        try:

            manifest_path = (
                directory / "manifest.json"
            )

            snapshot_path = (
                directory / "snapshot.json"
            )

            if (
                manifest_path.is_symlink()
                or snapshot_path.is_symlink()
            ):

                raise VersionRegistryError(
                    "Unexpected symbolic link."
                )

            manifest = self._read_json(
                manifest_path
            )

            if manifest.get("schema_version") != (
                self.SCHEMA_VERSION
            ):

                errors.append(
                    "Unsupported manifest schema."
                )

            if manifest.get("version_id") != version_id:

                errors.append(
                    "Version identifier mismatch."
                )

            if manifest.get("release_type") not in ("snapshot_only", "complete"):

                errors.append(
                    "Unsupported release type."
                )

            if manifest.get("patch_verified") is not False:

                errors.append(
                    "Unexpected patch verification claim."
                )

            if file_hash(snapshot_path) != (
                manifest.get("snapshot_file_hash")
            ):

                errors.append(
                    "Snapshot file hash mismatch."
                )

            catalogue = (
                KnowledgeSynchroniser.load_snapshot(
                    snapshot_path
                )
            )

            comparator = SnapshotComparator()

            for records, identity in (
                (catalogue.heroes, "id"),
                (catalogue.items, "id"),
                (catalogue.ranks, "tier"),
            ):

                if not records:

                    errors.append(
                        "Required dataset is empty."
                    )

                comparator.index_records(
                    records,
                    identity,
                )

            actual_hash = content_hash(
                comparator.catalogue_content(
                    catalogue
                )
            )

            if actual_hash != manifest.get(
                "content_hash"
            ):

                errors.append(
                    "Catalogue content hash mismatch."
                )

            counts = {
                "heroes": len(catalogue.heroes),
                "items": len(catalogue.items),
                "ranks": len(catalogue.ranks),
            }

            if counts != manifest.get("counts"):

                errors.append(
                    "Dataset count mismatch."
                )

            if manifest.get("release_type") == "complete":
                from aura.knowledge.release_builder import validate_components
                validate_components(directory, catalogue, manifest)

        except Exception as error:

            errors.append(
                f"{type(error).__name__}: {error}"
            )

        return {
            "version_id": version_id,
            "passed": not errors,
            "errors": errors,
        }

    def verify_version(
        self,
        version_id: str,
    ) -> dict:

        directory = self._release_path(
            version_id
        )

        return self._verify_directory(
            directory,
            version_id,
        )

    def list_versions(self) -> list[dict]:

        versions = []

        for directory in sorted(
            self.releases.iterdir()
        ):

            if (
                not directory.is_dir()
                or directory.is_symlink()
                or not self.VERSION_PATTERN.fullmatch(
                    directory.name
                )
            ):

                continue

            validation = self.verify_version(
                directory.name
            )

            if validation["passed"]:

                manifest = self._read_json(
                    directory / "manifest.json"
                )

                versions.append({
                    **manifest,
                    "valid": True,
                })

            else:

                versions.append({
                    "version_id": directory.name,
                    "valid": False,
                    "errors": validation["errors"],
                })

        return versions

    def _activate(
        self,
        version_id: str,
        operation: str,
        reason: str,
    ) -> dict:

        registry = self.load_registry()

        validation = self.verify_version(
            version_id
        )

        if not validation["passed"]:

            raise VersionRegistryError(
                "Cannot activate invalid version: "
                + str(validation["errors"])
            )

        old_version = registry["active_version"]

        if old_version == version_id:

            return {
                "changed": False,
                "active_version": version_id,
                "previous_version": (
                    registry["previous_version"]
                ),
            }

        registry["previous_version"] = (
            old_version
        )

        registry["active_version"] = version_id

        registry["history"].append({
            "timestamp": utc_now(),
            "operation": operation,
            "from_version": old_version,
            "to_version": version_id,
            "reason": reason,
        })

        # The active pointer and history are committed
        # together in a single atomic replacement.

        atomic_write_json(
            self.registry_path,
            registry,
        )

        return {
            "changed": True,
            "active_version": version_id,
            "previous_version": old_version,
        }

    def activate(
        self,
        version_id: str,
        reason: str = "Validated snapshot activation",
    ) -> dict:

        return self._activate(
            version_id,
            operation="activate",
            reason=reason,
        )

    def rollback(self) -> dict:

        registry = self.load_registry()

        previous = registry["previous_version"]

        if previous is None:

            raise VersionRegistryError(
                "No previous version available."
            )

        return self._activate(
            previous,
            operation="rollback",
            reason="Restore previous snapshot version",
        )

    def load_active_catalogue(self):

        version_id = self.get_active_version()

        if version_id is None:

            raise VersionRegistryError(
                "No active knowledge version."
            )

        validation = self.verify_version(
            version_id
        )

        if not validation["passed"]:

            raise VersionRegistryError(
                "Active knowledge version is invalid."
            )

        return KnowledgeSynchroniser.load_snapshot(
            self._release_path(version_id)
            / "snapshot.json"
        )

    def inspect_recovery(self) -> dict:

        registry = self.load_registry()

        active = registry["active_version"]

        previous = registry["previous_version"]

        return {
            "active_version": active,
            "previous_version": previous,
            "active_validation": (
                self.verify_version(active)
                if active is not None
                else None
            ),
            "previous_validation": (
                self.verify_version(previous)
                if previous is not None
                else None
            ),
            "staging_entries": [
                path.name
                for path in sorted(
                    self.staging.iterdir()
                )
            ],
            "automatic_recovery_performed": False,
        }
