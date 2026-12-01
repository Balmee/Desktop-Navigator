
from __future__ import annotations

import os

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import vdf


DEADLOCK_APP_ID = "1422450"

MANIFEST_FILENAME = (
    f"appmanifest_{DEADLOCK_APP_ID}.acf"
)


def utc_now() -> str:

    return datetime.now(
        timezone.utc
    ).isoformat()


def parse_integer(value) -> int | None:

    if isinstance(value, bool):

        return None

    try:

        result = int(str(value))

    except (TypeError, ValueError):

        return None

    return result if result >= 0 else None


def parse_timestamp(value) -> str | None:

    timestamp = parse_integer(value)

    if timestamp is None or timestamp == 0:

        return None

    try:

        return datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc,
        ).isoformat()

    except (ValueError, OverflowError, OSError):

        return None


@dataclass(frozen=True)
class GameVersion:

    detected: bool

    app_id: str = DEADLOCK_APP_ID

    game_name: str | None = None

    build_id: str | None = None

    target_build_id: str | None = None

    steam_root: str | None = None

    library_path: str | None = None

    manifest_path: str | None = None

    installation_path: str | None = None

    installation_exists: bool = False

    last_updated: str | None = None

    state_flags: int | None = None

    bytes_to_download: int | None = None

    bytes_downloaded: int | None = None

    update_pending: bool | None = None

    detected_at: str | None = None

    source: str = "steam_app_manifest"

    reason: str | None = None

    def to_dict(self) -> dict:

        return asdict(self)


class GameVersionDetector:

    MAXIMUM_MANIFEST_BYTES = 2 * 1024 * 1024

    def __init__(
        self,
        steam_root: Path | str | None = None,
    ):

        self.explicit_steam_root = (
            Path(steam_root)
            if steam_root is not None
            else None
        )

    @staticmethod
    def _unique_paths(
        paths: list[Path],
    ) -> list[Path]:

        unique = {}

        for path in paths:

            resolved = path.expanduser().resolve()

            key = os.path.normcase(
                str(resolved)
            )

            unique[key] = resolved

        return list(unique.values())

    @staticmethod
    def _registry_paths() -> list[Path]:

        try:

            import winreg

        except ImportError:

            return []

        locations = (
            (
                winreg.HKEY_CURRENT_USER,
                r"Software\Valve\Steam",
                "SteamPath",
            ),
            (
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\WOW6432Node\Valve\Steam",
                "InstallPath",
            ),
            (
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Valve\Steam",
                "InstallPath",
            ),
        )

        paths = []

        for hive, key, value in locations:

            try:

                with winreg.OpenKey(
                    hive,
                    key,
                ) as registry_key:

                    result, _ = winreg.QueryValueEx(
                        registry_key,
                        value,
                    )

                if isinstance(result, str) and result:

                    paths.append(Path(result))

            except OSError:

                continue

        return paths

    def discover_steam_roots(self) -> list[Path]:

        if self.explicit_steam_root is not None:

            candidates = [
                self.explicit_steam_root
            ]

        else:

            candidates = self._registry_paths()

            for variable in (
                "ProgramFiles(x86)",
                "ProgramFiles",
            ):

                directory = os.environ.get(variable)

                if directory:

                    candidates.append(
                        Path(directory) / "Steam"
                    )

        return [
            path
            for path in self._unique_paths(candidates)
            if (path / "steamapps").is_dir()
        ]

    def _read_vdf(self, path: Path) -> dict:

        with path.open("rb") as file:

            data = file.read(
                self.MAXIMUM_MANIFEST_BYTES + 1
            )

        if len(data) > self.MAXIMUM_MANIFEST_BYTES:

            raise ValueError(
                f"Steam configuration too large: {path}"
            )

        parsed = vdf.loads(
            data.decode("utf-8-sig")
        )

        if not isinstance(parsed, dict):

            raise ValueError(
                f"Invalid Steam configuration: {path}"
            )

        return parsed

    def discover_libraries(
        self,
        steam_root: Path,
    ) -> list[Path]:

        libraries = [steam_root]

        configuration = (
            steam_root
            / "steamapps"
            / "libraryfolders.vdf"
        )

        if not configuration.exists():

            return libraries

        parsed = self._read_vdf(configuration)

        entries = parsed.get(
            "libraryfolders",
            parsed.get("LibraryFolders", {}),
        )

        if not isinstance(entries, dict):

            raise ValueError(
                "Invalid Steam library configuration."
            )

        for key, entry in entries.items():

            if not str(key).isdigit():

                continue

            # Modern Steam library format.

            if isinstance(entry, dict):

                path = entry.get("path")

            # Older Steam library format.

            elif isinstance(entry, str):

                path = entry

            else:

                continue

            if isinstance(path, str) and path:

                libraries.append(Path(path))

        return [
            path
            for path in self._unique_paths(libraries)
            if (path / "steamapps").is_dir()
        ]

    @staticmethod
    def _build_id(value) -> str | None:

        if not isinstance(value, str):

            return None

        value = value.strip()

        if not value.isdigit():

            return None

        if int(value) <= 0:

            return None

        return value

    def read_manifest(
        self,
        manifest_path: Path | str,
        steam_root: Path | None = None,
    ) -> GameVersion:

        manifest_path = Path(
            manifest_path
        ).resolve()

        parsed = self._read_vdf(manifest_path)

        state = parsed.get("AppState")

        if not isinstance(state, dict):

            raise ValueError(
                "Missing AppState section."
            )

        app_id = str(state.get("appid", ""))

        if app_id != DEADLOCK_APP_ID:

            raise ValueError(
                f"Unexpected application ID: {app_id}"
            )

        build_id = self._build_id(
            state.get("buildid")
        )

        if build_id is None:

            raise ValueError(
                "Missing or invalid installed build ID."
            )

        target_build_id = self._build_id(
            state.get("TargetBuildID")
        )

        install_directory = state.get("installdir")

        if (
            not isinstance(install_directory, str)
            or not install_directory.strip()
        ):

            raise ValueError(
                "Missing installation directory."
            )

        relative = Path(install_directory)

        if (
            relative.is_absolute()
            or relative.drive
            or relative.anchor
            or ".." in relative.parts
        ):

            raise ValueError(
                "Unsafe installation directory."
            )

        library = manifest_path.parent.parent

        common = (
            library / "steamapps" / "common"
        ).resolve()

        installation = (
            common / relative
        ).resolve()

        if not installation.is_relative_to(common):

            raise ValueError(
                "Installation path escapes Steam library."
            )

        state_flags = parse_integer(
            state.get("StateFlags")
        )

        bytes_to_download = parse_integer(
            state.get("BytesToDownload")
        )

        bytes_downloaded = parse_integer(
            state.get("BytesDownloaded")
        )

        # Conservative assessment based only on
        # information present in the manifest.

        update_pending = None

        if target_build_id is not None:

            update_pending = (
                target_build_id != build_id
            )

        if (
            bytes_to_download is not None
            and bytes_downloaded is not None
        ):

            if bytes_to_download > bytes_downloaded:

                update_pending = True

        installation_exists = installation.is_dir()

        return GameVersion(
            detected=True,
            app_id=app_id,
            game_name=state.get("name"),
            build_id=build_id,
            target_build_id=target_build_id,
            steam_root=(
                str(steam_root.resolve())
                if steam_root is not None
                else None
            ),
            library_path=str(library),
            manifest_path=str(manifest_path),
            installation_path=str(installation),
            installation_exists=installation_exists,
            last_updated=parse_timestamp(
                state.get("LastUpdated")
            ),
            state_flags=state_flags,
            bytes_to_download=bytes_to_download,
            bytes_downloaded=bytes_downloaded,
            update_pending=update_pending,
            detected_at=utc_now(),
            reason=(
                None
                if installation_exists
                else "Installation directory not found."
            ),
        )

    def detect(self) -> GameVersion:

        roots = self.discover_steam_roots()

        if not roots:

            return GameVersion(
                detected=False,
                detected_at=utc_now(),
                reason="Steam installation not found.",
            )

        errors = []
        candidates = {}

        for root in roots:

            try:

                libraries = self.discover_libraries(
                    root
                )

            except Exception as error:

                errors.append(
                    f"{type(error).__name__}: {error}"
                )

                # Still inspect the primary library.

                libraries = [root]

            for library in libraries:

                manifest = (
                    library
                    / "steamapps"
                    / MANIFEST_FILENAME
                )

                if not manifest.is_file():

                    continue

                key = os.path.normcase(
                    str(manifest.resolve())
                )

                if key in candidates:

                    continue

                try:

                    version = self.read_manifest(
                        manifest,
                        steam_root=root,
                    )

                    candidates[key] = version

                except Exception as error:

                    errors.append(
                        f"{manifest}: "
                        f"{type(error).__name__}: {error}"
                    )

        installed = [
            version
            for version in candidates.values()
            if version.installation_exists
        ]

        if len(installed) == 1:

            return installed[0]

        if len(installed) > 1:

            return GameVersion(
                detected=False,
                detected_at=utc_now(),
                reason=(
                    "Multiple Deadlock installations found. "
                    "Select a manifest explicitly."
                ),
            )

        if len(candidates) == 1:

            return next(iter(candidates.values()))

        if candidates:

            reason = (
                "Multiple manifests found without "
                "a confirmed installation directory."
            )

        else:

            reason = "Deadlock manifest not found."

        if errors:

            reason += " " + " | ".join(errors)

        return GameVersion(
            detected=False,
            detected_at=utc_now(),
            reason=reason,
        )
