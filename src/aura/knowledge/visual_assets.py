
from __future__ import annotations

import hashlib
import io
import json
import os
import time

import resvg_py

from xml.etree import ElementTree

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import (
    Request,
    build_opener,
    HTTPRedirectHandler,
)

from PIL import Image

from aura.knowledge.database import KnowledgeDatabase


ALLOWED_HOSTS = {
    "assets-bucket.deadlock-api.com",
    "assets.deadlock-api.com",
}

ALLOWED_FORMATS = {
    "PNG",
    "WEBP",
    "JPEG",
}

MAXIMUM_FILE_BYTES = 8 * 1024 * 1024
MAXIMUM_IMAGE_PIXELS = 16_000_000

HERO_ASSET_FIELDS = {
    "portrait": (
        "icon_image_small_webp",
        "icon_image_small",
    ),
    "minimap": (
        "minimap_image_webp",
        "minimap_image",
    ),
    "top_bar": (
        "top_bar_vertical_image_webp",
        "top_bar_vertical_image",
    ),
    "hero_card": (
        "icon_hero_card_webp",
        "icon_hero_card",
    ),
}

ITEM_ASSET_FIELDS = (
    "image_webp",
    "image",
    "shop_image_webp",
    "shop_image",
    "icon_image_webp",
    "icon_image",
)


def utc_now() -> str:

    return datetime.now(timezone.utc).isoformat()


def validate_asset_url(url: str) -> None:

    parsed = urlparse(url)

    if (
        parsed.scheme != "https"
        or parsed.hostname not in ALLOWED_HOSTS
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 443)
    ):

        raise ValueError(
            f"Unsupported asset URL: {url}"
        )


class SafeRedirectHandler(HTTPRedirectHandler):

    def redirect_request(
        self,
        req,
        fp,
        code,
        msg,
        headers,
        newurl,
    ):

        validate_asset_url(newurl)

        return super().redirect_request(
            req,
            fp,
            code,
            msg,
            headers,
            newurl,
        )


@dataclass(frozen=True)
class AssetReference:

    asset_id: str
    entity_type: str
    entity_id: int
    entity_name: str
    class_name: str
    asset_type: str
    source_url: str


@dataclass(frozen=True)
class AssetRecord:

    asset_id: str
    entity_type: str
    entity_id: int
    entity_name: str
    class_name: str
    asset_type: str
    source_url: str
    local_path: str
    sha256: str
    width: int
    height: int
    format: str
    size_bytes: int
    downloaded_at: str


class VisualAssetManager:

    SCHEMA_VERSION = "1.0"

    DIRECTORIES = {
        "hero": "heroes",
        "ability": "abilities",
        "weapon": "weapons",
        "item": "items",
    }

    def __init__(
        self,
        database: KnowledgeDatabase,
        root: Path | str = "data/knowledge/assets",
        workers: int = 4,
        timeout: float = 20.0,
    ):

        if workers < 1 or workers > 8:

            raise ValueError(
                "Workers must be between 1 and 8."
            )

        if timeout <= 0:

            raise ValueError(
                "Timeout must be positive."
            )

        self.database = database
        self.root = Path(root).resolve()
        self.workers = workers
        self.timeout = timeout

        self.root.mkdir(
            parents=True,
            exist_ok=True,
        )

        for directory in self.DIRECTORIES.values():

            (self.root / directory).mkdir(
                parents=True,
                exist_ok=True,
            )

        self.manifest_path = (
            self.root / "manifest.json"
        )

    @staticmethod
    def _select_url(
        record: dict,
        fields: tuple[str, ...],
    ) -> str | None:

        for field in fields:

            value = record.get(field)

            if (
                isinstance(value, str)
                and value.startswith("https://")
            ):

                return value

        return None

    @staticmethod
    def _reference(
        entity: dict,
        entity_type: str,
        asset_type: str,
        url: str,
    ) -> AssetReference:

        entity_id = int(entity["id"])

        return AssetReference(
            asset_id=(
                f"{entity_type}:"
                f"{entity_id}:"
                f"{asset_type}"
            ),
            entity_type=entity_type,
            entity_id=entity_id,
            entity_name=(
                entity.get("name")
                or entity["class_name"]
            ),
            class_name=entity["class_name"],
            asset_type=asset_type,
            source_url=url,
        )

    @staticmethod
    def _normalise_image(
        data: bytes,
        source_url: str,
    ) -> bytes:

        if not data:

            raise ValueError("Empty image data.")

        if len(data) > MAXIMUM_FILE_BYTES:

            raise ValueError(
                "Image exceeds file size limit."
            )

        suffix = Path(
            urlparse(source_url).path
        ).suffix.lower()

        if suffix != ".svg":

            return data

        svg = data.decode("utf-8-sig")

        lowered = svg.lower()

        if (
            "<!doctype" in lowered
            or "<!entity" in lowered
        ):

            raise ValueError(
                "Unsupported SVG document declaration."
            )

        root = ElementTree.fromstring(svg)

        if root.tag.split("}")[-1] != "svg":

            raise ValueError(
                "Invalid SVG root element."
            )

        forbidden_tags = {
            "script",
            "foreignobject",
            "image",
            "style",
        }

        for element in root.iter():

            tag = element.tag.split("}")[-1].lower()

            if tag in forbidden_tags:

                raise ValueError(
                    f"Unsupported SVG element: {tag}"
                )

            for key, value in element.attrib.items():

                attribute = key.split("}")[-1].lower()

                if attribute.startswith("on"):

                    raise ValueError(
                        "SVG event handlers are prohibited."
                    )

                if (
                    attribute == "href"
                    and not value.startswith("#")
                ):

                    raise ValueError(
                        "External SVG references prohibited."
                    )

                if "url(" in value.lower():

                    raise ValueError(
                        "SVG URL references prohibited."
                    )

        png_data = resvg_py.svg_to_bytes(
            svg_string=svg,
            width=256,
            height=256,
        )

        return bytes(png_data)

    def discover_assets(self) -> list[AssetReference]:

        references = []

        hero_rows = (
            self.database.connection.execute(
                "SELECT raw_json FROM heroes ORDER BY id"
            ).fetchall()
        )

        for row in hero_rows:

            hero = json.loads(row["raw_json"])

            images = hero.get("images") or {}

            for asset_type, fields in (
                HERO_ASSET_FIELDS.items()
            ):

                url = self._select_url(
                    images,
                    fields,
                )

                if url:

                    references.append(
                        self._reference(
                            hero,
                            "hero",
                            asset_type,
                            url,
                        )
                    )

        item_rows = (
            self.database.connection.execute(
                """
                SELECT
                    raw_json,
                    type,
                    shop_eligible
                FROM items
                WHERE
                    type IN ('ability', 'weapon')
                    OR shop_eligible = 1
                ORDER BY id
                """
            ).fetchall()
        )

        for row in item_rows:

            item = json.loads(row["raw_json"])

            if row["type"] == "ability":

                entity_type = "ability"

            elif row["shop_eligible"]:

                entity_type = "item"

            else:

                entity_type = "weapon"

            url = self._select_url(
                item,
                ITEM_ASSET_FIELDS,
            )

            if url is None:

                images = item.get("images")

                if isinstance(images, dict):

                    url = self._select_url(
                        images,
                        ITEM_ASSET_FIELDS,
                    )

            if url:

                references.append(
                    self._reference(
                        item,
                        entity_type,
                        "icon",
                        url,
                    )
                )

        unique = {
            reference.asset_id: reference
            for reference in references
        }

        return [
            unique[key]
            for key in sorted(unique)
        ]

    def _load_resume_cache(self) -> dict:

        complete = self._load_manifest()

        records = dict(
            complete["assets"]
        )

        partial_path = (
            self.root / "manifest.partial.json"
        )

        if not partial_path.exists():

            return records

        partial = json.loads(
            partial_path.read_text(
                encoding="utf-8"
            )
        )

        if partial.get("schema_version") != (
            self.SCHEMA_VERSION
        ):

            return records

        partial_assets = partial.get("assets")

        if not isinstance(partial_assets, dict):

            return records

        for asset_id, record in partial_assets.items():

            if not isinstance(record, dict):

                continue

            if self.verify_record(record):

                records[asset_id] = record

        return records

    @staticmethod
    def inspect_image(data: bytes) -> dict:

        if not data:

            raise ValueError("Empty image data.")

        if len(data) > MAXIMUM_FILE_BYTES:

            raise ValueError(
                "Image exceeds file size limit."
            )

        with Image.open(io.BytesIO(data)) as image:

            width, height = image.size
            image_format = image.format

            if image_format not in ALLOWED_FORMATS:

                raise ValueError(
                    f"Unsupported format: {image_format}"
                )

            if (
                width < 1
                or height < 1
                or width * height > MAXIMUM_IMAGE_PIXELS
            ):

                raise ValueError(
                    "Invalid image dimensions."
                )

            if getattr(image, "n_frames", 1) != 1:

                raise ValueError(
                    "Animated images are not supported."
                )

            image.verify()

        # Decode the pixels as well as checking
        # the file structure.

        with Image.open(io.BytesIO(data)) as image:

            image.load()

        return {
            "width": width,
            "height": height,
            "format": image_format,
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        }

    def _download(self, url: str) -> bytes:

        validate_asset_url(url)

        opener = build_opener(
            SafeRedirectHandler()
        )

        request = Request(
            url,
            headers={
                "User-Agent": "AURA/1.0",
                "Accept": "image/*",
            },
        )

        with opener.open(
            request,
            timeout=self.timeout,
        ) as response:

            validate_asset_url(response.geturl())

            data = response.read(
                MAXIMUM_FILE_BYTES + 1
            )

        if len(data) > MAXIMUM_FILE_BYTES:

            raise ValueError(
                "Downloaded image exceeds size limit."
            )

        return data

    def _safe_path(self, relative_path: str) -> Path:

        relative = Path(relative_path)

        if (
            relative.is_absolute()
            or relative.drive
            or relative.anchor
            or ".." in relative.parts
        ):

            raise ValueError(
                f"Unsafe relative asset path: {relative_path}"
            )

        path = (self.root / relative).resolve()

        if not path.is_relative_to(self.root):

            raise ValueError(
                f"Asset path escapes library root: "
                f"root={self.root}, resolved={path}"
            )

        return path

    @staticmethod
    def _atomic_write(
        path: Path,
        data: bytes,
    ) -> None:

        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        temporary = path.with_name(
            path.name + ".tmp"
        )

        try:

            temporary.write_bytes(data)

            os.replace(temporary, path)

        finally:

            temporary.unlink(missing_ok=True)

    def _load_manifest(self) -> dict:

        if not self.manifest_path.exists():

            return {
                "schema_version": self.SCHEMA_VERSION,
                "assets": {},
            }

        manifest = json.loads(
            self.manifest_path.read_text(
                encoding="utf-8"
            )
        )

        if manifest.get("schema_version") != (
            self.SCHEMA_VERSION
        ):

            raise ValueError(
                "Unsupported asset manifest version."
            )

        if not isinstance(
            manifest.get("assets"),
            dict,
        ):

            raise ValueError(
                "Invalid asset manifest."
            )

        return manifest

    def verify_record(self, record: dict) -> bool:

        try:

            path = self._safe_path(
                record["local_path"]
            )

            if (
                not path.is_file()
                or path.stat().st_size
                > MAXIMUM_FILE_BYTES
            ):

                return False

            data = path.read_bytes()

            inspected = self.inspect_image(data)

            return all(
                inspected[key] == record[key]
                for key in (
                    "sha256",
                    "width",
                    "height",
                    "format",
                    "size_bytes",
                )
            )

        except Exception:

            return False

    def _process_reference(
        self,
        reference: AssetReference,
        cached: dict | None,
        offline: bool,
        refresh: bool,
    ) -> tuple[str, dict | None, str | None]:

        try:

            validate_asset_url(
                reference.source_url
            )

            if (
                not refresh
                and cached is not None
                and cached.get("source_url")
                == reference.source_url
                and self.verify_record(cached)
            ):

                record = {
                    **cached,
                    **asdict(reference),
                }

                return "cached", record, None

            if offline:

                return (
                    "missing",
                    None,
                    "Asset unavailable in offline cache.",
                )

            data = self._download(
                reference.source_url
            )

            data = self._normalise_image(
                data,
                reference.source_url,
            )

            inspected = self.inspect_image(data)

            extension = {
                "PNG": "png",
                "WEBP": "webp",
                "JPEG": "jpg",
            }[inspected["format"]]

            relative_path = (
                Path(
                    self.DIRECTORIES[
                        reference.entity_type
                    ]
                )
                / str(reference.entity_id)
                / (
                    f"{reference.asset_type}_"
                    f"{inspected['sha256'][:16]}"
                    f".{extension}"
                )
            )

            path = self._safe_path(
                relative_path.as_posix()
            )

            self._atomic_write(path, data)

            record = AssetRecord(
                **asdict(reference),
                local_path=relative_path.as_posix(),
                downloaded_at=utc_now(),
                **inspected,
            )

            return (
                "downloaded",
                asdict(record),
                None,
            )

        except Exception as error:

            return (
                "failed",
                None,
                f"{type(error).__name__}: {error}",
            )

    def synchronise(
        self,
        offline: bool = False,
        refresh: bool = False,
    ) -> dict:

        if offline and refresh:

            raise ValueError(
                "Cannot refresh in offline mode."
            )

        started = time.perf_counter()

        references = self.discover_assets()

        if not references:

            raise RuntimeError(
                "No visual references discovered."
            )

        previous_assets = self._load_resume_cache()

        records = {}
        failures = []

        counts = {
            "downloaded": 0,
            "cached": 0,
            "missing": 0,
            "failed": 0,
        }

        def process(reference):

            return self._process_reference(
                reference,
                previous_assets.get(
                    reference.asset_id
                ),
                offline,
                refresh,
            )

        # Database discovery is performed on the
        # owning thread. Workers only process files.

        with ThreadPoolExecutor(
            max_workers=self.workers
        ) as executor:

            results = executor.map(
                process,
                references,
            )

            for reference, result in zip(
                references,
                results,
            ):

                status, record, error = result

                counts[status] += 1

                if record is not None:

                    records[
                        reference.asset_id
                    ] = record

                else:

                    failures.append({
                        **asdict(reference),
                        "status": status,
                        "error": error,
                    })

        metadata = self.database.get_metadata().get(
            "catalogue_metadata",
            {},
        )

        manifest = {
            "schema_version": self.SCHEMA_VERSION,
            "updated_at": utc_now(),
            "knowledge_content_hash": metadata.get(
                "content_hash"
            ),
            "patch_verified": metadata.get(
                "patch_verified",
                False,
            ),
            "complete": not failures,
            "assets": records,
            "failures": failures,
        }

        # Preserve the previous manifest if the
        # new synchronisation is incomplete.

        output_path = self.manifest_path

        if failures:

            output_path = (
                self.root / "manifest.partial.json"
            )

        self._atomic_write(
            output_path,
            json.dumps(
                manifest,
                indent=4,
                ensure_ascii=False,
            ).encode("utf-8"),
        )

        if not failures:

            (
                self.root / "manifest.partial.json"
            ).unlink(missing_ok=True)

        categories = {}

        for record in records.values():

            category = record["entity_type"]

            categories[category] = (
                categories.get(category, 0) + 1
            )

        return {
            "discovered_assets": len(references),
            "available_assets": len(records),
            **counts,
            "coverage_pct": round(
                len(records) / len(references) * 100,
                4,
            ),
            "categories": categories,
            "total_asset_bytes": sum(
                record["size_bytes"]
                for record in records.values()
            ),
            "processing_ms": round(
                (time.perf_counter() - started)
                * 1000,
                4,
            ),
            "offline": offline,
            "refresh": refresh,
            "manifest_path": str(output_path),
            "knowledge_content_hash": metadata.get(
                "content_hash"
            ),
            "patch_verified": metadata.get(
                "patch_verified",
                False,
            ),
            "failures": failures,
            "passed": not failures,
        }

    def get_assets(
        self,
        entity_type: str,
        entity_id: int,
    ) -> list[dict]:

        manifest = self._load_manifest()

        return [
            record
            for record in manifest["assets"].values()
            if (
                record["entity_type"] == entity_type
                and record["entity_id"] == entity_id
            )
        ]

    def verify_library(self) -> dict:

        manifest = self._load_manifest()

        records = manifest["assets"]

        invalid = [
            asset_id
            for asset_id, record in records.items()
            if not self.verify_record(record)
        ]

        references = self.discover_assets()

        for reference in references:

            directory = (
                Path(
                    self.DIRECTORIES[
                        reference.entity_type
                    ]
                )
                / str(reference.entity_id)
            )

            self._safe_path(
                directory.as_posix()
            ).mkdir(
                parents=True,
                exist_ok=True,
            )

        expected = {
            reference.asset_id: reference.source_url
            for reference in references
        }

        missing = sorted(
            set(expected) - set(records)
        )

        unexpected = sorted(
            set(records) - set(expected)
        )

        mismatched_sources = [
            asset_id
            for asset_id in expected.keys()
            & records.keys()
            if records[asset_id]["source_url"]
            != expected[asset_id]
        ]

        metadata = self.database.get_metadata().get(
            "catalogue_metadata",
            {},
        )

        content_hash = metadata.get("content_hash")

        knowledge_matches = (
            content_hash is not None
            and manifest.get("knowledge_content_hash")
            == content_hash
        )

        return {
            "total_assets": len(records),
            "valid_assets": len(records) - len(invalid),
            "invalid_assets": invalid,
            "missing_assets": missing,
            "unexpected_assets": unexpected,
            "mismatched_sources": mismatched_sources,
            "knowledge_matches": knowledge_matches,
            "passed": (
                bool(records)
                and manifest.get("complete") is True
                and knowledge_matches
                and not invalid
                and not missing
                and not unexpected
                and not mismatched_sources
            ),
        }
