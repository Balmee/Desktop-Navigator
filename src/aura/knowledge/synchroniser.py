
from __future__ import annotations

import hashlib
import json

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from aura.knowledge.deadlock_api import (
    DeadlockAPIClient,
)

from aura.knowledge.catalogue import (
    KnowledgeCatalogue,
    KnowledgeValidationError,
)


class KnowledgeSynchroniser:

    def __init__(
        self,
        client: DeadlockAPIClient,
        snapshot_directory: Path | str = (
            "data/knowledge/snapshots"
        ),
    ) -> None:

        self.client = client

        self.snapshot_directory = Path(
            snapshot_directory
        )

        self.snapshot_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

    @staticmethod
    def _content_hash(data: dict) -> str:

        encoded = json.dumps(
            data,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

        return hashlib.sha256(encoded).hexdigest()

    @staticmethod
    def _write_json(
        path: Path,
        data: dict,
    ) -> None:

        temporary = path.with_name(
            f"{path.name}.{uuid4().hex}.tmp"
        )

        try:

            temporary.write_text(
                json.dumps(
                    data,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            temporary.replace(path)

        finally:

            temporary.unlink(missing_ok=True)

    def synchronise(
        self,
        offline: bool = True,
        force_refresh: bool = False,
        allow_stale: bool = False,
    ) -> tuple[KnowledgeCatalogue, Path]:

        if offline and force_refresh:
            raise ValueError(
                "Offline mode cannot force a refresh."
            )

        options = {
            "offline": offline,
            "force_refresh": force_refresh,
        }

        responses = {
            "heroes": self.client.get_heroes(**options),
            "items": self.client.get_items(**options),
            "ranks": self.client.get_ranks(**options),
        }

        for label, result in responses.items():

            if result.stale and not allow_stale:

                raise KnowledgeValidationError(
                    f"Stale knowledge rejected: {label}"
                )

            if force_refresh and result.source != "network":

                raise KnowledgeValidationError(
                    f"Refresh failed for {label}: "
                    f"{result.warning}"
                )

        datasets = {
            label: result.data
            for label, result in responses.items()
        }

        content_hash = self._content_hash(datasets)

        now = datetime.now(timezone.utc)

        metadata = {
            "schema_version": (
                KnowledgeCatalogue.SCHEMA_VERSION
            ),
            "created_at": now.isoformat(),
            "content_hash": content_hash,
            "offline_synchronisation": offline,
            "client_version": None,
            "patch_verified": False,
            "sources": {
                label: result.summary()
                for label, result in responses.items()
            },
        }

        catalogue = KnowledgeCatalogue(
            heroes=datasets["heroes"],
            items=datasets["items"],
            ranks=datasets["ranks"],
            metadata=metadata,
        )

        audit = catalogue.audit()

        snapshot = {
            "metadata": metadata,
            "datasets": datasets,
            "audit": audit,
        }

        snapshot_id = (
            now.strftime("%Y%m%d_%H%M%S_%f")
            + "_"
            + content_hash[:12]
        )

        path = (
            self.snapshot_directory
            / f"{snapshot_id}.json"
        )

        self._write_json(
            path,
            snapshot,
        )

        return catalogue, path

    @classmethod
    def load_snapshot(
        cls,
        path: Path | str,
    ) -> KnowledgeCatalogue:

        path = Path(path)

        snapshot = json.loads(
            path.read_text(encoding="utf-8")
        )

        metadata = snapshot["metadata"]
        datasets = snapshot["datasets"]

        if (
            metadata.get("schema_version")
            != KnowledgeCatalogue.SCHEMA_VERSION
        ):
            raise KnowledgeValidationError(
                "Unsupported snapshot schema."
            )

        expected_hash = metadata.get(
            "content_hash"
        )

        actual_hash = cls._content_hash(
            datasets
        )

        if actual_hash != expected_hash:
            raise KnowledgeValidationError(
                "Snapshot content hash mismatch."
            )

        return KnowledgeCatalogue(
            heroes=datasets["heroes"],
            items=datasets["items"],
            ranks=datasets["ranks"],
            metadata=metadata,
        )
