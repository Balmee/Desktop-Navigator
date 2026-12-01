
from __future__ import annotations

import hashlib
import json
import os
import time

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import requests


class DeadlockAPIError(RuntimeError):
    """Base exception for Deadlock API failures."""


class DeadlockCacheError(DeadlockAPIError):
    """Raised when cached knowledge is unavailable."""


class DeadlockHTTPError(DeadlockAPIError):
    """Raised when the API returns an unsuccessful response."""


@dataclass(frozen=True)
class DeadlockAPIConfig:
    base_url: str = "https://api.deadlock-api.com"

    cache_directory: Path = Path("data/knowledge/cache")

    timeout_seconds: float = 30.0
    maximum_attempts: int = 3

    retry_delay_seconds: float = 2.0
    maximum_retry_wait_seconds: float = 60.0

    cache_ttl_seconds: float = 86400.0

    allow_stale_cache: bool = True

    api_key: str | None = None

    def __post_init__(self) -> None:
        if self.maximum_attempts < 1:
            raise ValueError("At least one attempt is required.")

        if self.timeout_seconds <= 0:
            raise ValueError("Timeout must be positive.")

        if self.cache_ttl_seconds < 0:
            raise ValueError("Cache TTL cannot be negative.")

        if self.retry_delay_seconds < 0:
            raise ValueError("Retry delay cannot be negative.")

        if self.maximum_retry_wait_seconds < 0:
            raise ValueError("Maximum retry wait cannot be negative.")


@dataclass(frozen=True)
class APIResult:
    endpoint: str
    data: Any

    source: str
    fetched_at: str
    age_seconds: float

    stale: bool
    status_code: int | None

    processing_ms: float

    warning: str | None = None

    @property
    def record_count(self) -> int:
        if isinstance(self.data, list):
            return len(self.data)

        if isinstance(self.data, dict):
            return 1

        return 0

    def summary(self) -> dict:
        return {
            "endpoint": self.endpoint,
            "source": self.source,
            "fetched_at": self.fetched_at,
            "age_seconds": round(self.age_seconds, 3),
            "stale": self.stale,
            "status_code": self.status_code,
            "record_count": self.record_count,
            "processing_ms": round(self.processing_ms, 3),
            "warning": self.warning,
        }


class DeadlockAPIClient:
    RETRYABLE_STATUS_CODES = {
        429,
        500,
        502,
        503,
    }

    def __init__(
        self,
        config: DeadlockAPIConfig | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.config = config or DeadlockAPIConfig()

        self.cache_directory = Path(
            self.config.cache_directory
        )

        self.cache_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.session = session or requests.Session()

        self.session.headers.update({
            "Accept": "application/json",
            "User-Agent": "AURA-Deadlock-Coach/0.1",
        })

        api_key = (
            self.config.api_key
            or os.getenv("DEADLOCK_API_KEY")
        )

        if api_key:
            self.session.headers["X-API-KEY"] = api_key

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> DeadlockAPIClient:
        return self

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ) -> None:
        self.close()

    def _validate_endpoint(self, endpoint: str) -> str:
        if not endpoint.startswith("/v1/") and not endpoint.startswith("/v2/"):
            raise ValueError(
                "Expected a relative Deadlock API endpoint."
            )

        if "://" in endpoint or ".." in endpoint or "?" in endpoint:
            raise ValueError("Invalid endpoint.")

        return endpoint

    def _cache_path(
        self,
        endpoint: str,
        params: dict | None,
    ) -> Path:
        identity = json.dumps(
            {
                "base_url": self.config.base_url,
                "endpoint": endpoint,
                "params": params or {},
            },
            sort_keys=True,
            separators=(",", ":"),
        )

        digest = hashlib.sha256(
            identity.encode("utf-8")
        ).hexdigest()[:20]

        prefix = endpoint.strip("/").replace("/", "_")

        return self.cache_directory / (
            f"{prefix}_{digest}.json"
        )

    def _read_cache(
        self,
        path: Path,
    ) -> dict | None:
        if not path.exists():
            return None

        try:
            payload = json.loads(
                path.read_text(encoding="utf-8")
            )

            if not isinstance(payload, dict):
                return None

            if "data" not in payload:
                return None

            if not isinstance(
                payload.get("fetched_at_epoch"),
                (int, float),
            ):
                return None

            if not isinstance(
                payload.get("fetched_at"),
                str,
            ):
                return None

            if not isinstance(
                payload["data"],
                (dict, list),
            ):
                return None

            return payload

        except (
            OSError,
            json.JSONDecodeError,
            TypeError,
        ):
            return None

    def _write_cache(
        self,
        path: Path,
        endpoint: str,
        params: dict | None,
        data: Any,
    ) -> dict:
        now = datetime.now(timezone.utc)

        payload = {
            "endpoint": endpoint,
            "params": params or {},
            "fetched_at": now.isoformat(),
            "fetched_at_epoch": now.timestamp(),
            "data": data,
        }

        temporary_path = path.with_name(
            f"{path.name}.{uuid4().hex}.tmp"
        )

        try:
            temporary_path.write_text(
                json.dumps(
                    payload,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                ),
                encoding="utf-8",
            )

            temporary_path.replace(path)

        finally:
            temporary_path.unlink(missing_ok=True)

        return payload

    def _cache_age(
        self,
        payload: dict,
    ) -> float:
        return max(
            0.0,
            time.time() - payload["fetched_at_epoch"],
        )

    def _cached_result(
        self,
        endpoint: str,
        payload: dict,
        started: float,
        warning: str | None = None,
    ) -> APIResult:
        age = self._cache_age(payload)

        stale = (
            age >= self.config.cache_ttl_seconds
        )

        return APIResult(
            endpoint=endpoint,
            data=payload["data"],
            source="stale_cache" if stale else "cache",
            fetched_at=payload["fetched_at"],
            age_seconds=age,
            stale=stale,
            status_code=None,
            processing_ms=(
                time.perf_counter() - started
            ) * 1000,
            warning=warning,
        )

    def _retry_delay(
        self,
        response: requests.Response | None,
        attempt: int,
    ) -> float:
        if response is not None:
            retry_after = response.headers.get(
                "Retry-After"
            )

            if retry_after:
                try:
                    return max(
                        0.0,
                        float(retry_after),
                    )

                except ValueError:
                    try:
                        retry_date = parsedate_to_datetime(
                            retry_after
                        )

                        if retry_date.tzinfo is None:
                            retry_date = retry_date.replace(
                                tzinfo=timezone.utc
                            )

                        return max(
                            0.0,
                            (
                                retry_date
                                - datetime.now(timezone.utc)
                            ).total_seconds(),
                        )

                    except (
                        TypeError,
                        ValueError,
                        OverflowError,
                    ):
                        pass

        return (
            self.config.retry_delay_seconds
            * (2 ** (attempt - 1))
        )

    def _wait_before_retry(
        self,
        response: requests.Response | None,
        attempt: int,
    ) -> bool:
        delay = self._retry_delay(
            response,
            attempt,
        )

        # Never shorten a server-requested retry delay.
        # If the wait is excessive, stop and use the cache.
        if delay > self.config.maximum_retry_wait_seconds:
            return False

        time.sleep(delay)

        return True

    def get(
        self,
        endpoint: str,
        params: dict | None = None,
        force_refresh: bool = False,
        offline: bool = False,
    ) -> APIResult:
        started = time.perf_counter()

        endpoint = self._validate_endpoint(endpoint)

        params = {
            key: value
            for key, value in (params or {}).items()
            if value is not None
        }

        if "api_key" in params:
            raise ValueError(
                "Use header-based authentication instead."
            )

        cache_path = self._cache_path(
            endpoint,
            params,
        )

        cached = self._read_cache(cache_path)

        if offline:
            if cached is None:
                raise DeadlockCacheError(
                    f"No cached data for {endpoint}."
                )

            if (
                self._cache_age(cached)
                >= self.config.cache_ttl_seconds
                and not self.config.allow_stale_cache
            ):
                raise DeadlockCacheError(
                    f"Cached data has expired for {endpoint}."
                )

            return self._cached_result(
                endpoint,
                cached,
                started,
            )

        if (
            cached is not None
            and not force_refresh
            and self._cache_age(cached)
            < self.config.cache_ttl_seconds
        ):
            return self._cached_result(
                endpoint,
                cached,
                started,
            )

        url = (
            self.config.base_url.rstrip("/")
            + endpoint
        )

        last_error = "Unknown API failure."

        for attempt in range(
            1,
            self.config.maximum_attempts + 1,
        ):
            response = None

            try:
                response = self.session.get(
                    url,
                    params=params,
                    timeout=self.config.timeout_seconds,
                    allow_redirects=False,
                )

            except requests.RequestException as exc:
                last_error = (
                    f"Network failure: "
                    f"{type(exc).__name__}"
                )

                if attempt < self.config.maximum_attempts:
                    if self._wait_before_retry(None, attempt):
                        continue

                break

            if response.status_code == 200:
                try:
                    data = response.json()

                except ValueError:
                    last_error = (
                        "API returned invalid JSON."
                    )
                    break

                if not isinstance(data, (list, dict)):
                    last_error = (
                        "Unexpected JSON response structure."
                    )
                    break

                warning = None

                try:
                    payload = self._write_cache(
                        cache_path,
                        endpoint,
                        params,
                        data,
                    )

                    fetched_at = payload["fetched_at"]

                except (OSError, ValueError, TypeError):
                    fetched_at = datetime.now(
                        timezone.utc
                    ).isoformat()

                    warning = (
                        "Response retrieved but could not "
                        "be written to the local cache."
                    )

                return APIResult(
                    endpoint=endpoint,
                    data=data,
                    source="network",
                    fetched_at=fetched_at,
                    age_seconds=0.0,
                    stale=False,
                    status_code=200,
                    processing_ms=(
                        time.perf_counter() - started
                    ) * 1000,
                    warning=warning,
                )

            last_error = (
                f"HTTP {response.status_code} "
                f"from {endpoint}."
            )

            # The API specification advises narrowing
            # timed-out queries instead of repeating them.
            if response.status_code == 504:
                last_error += (
                    " Query timed out; narrow the filters."
                )
                break

            if (
                response.status_code
                not in self.RETRYABLE_STATUS_CODES
            ):
                break

            if attempt < self.config.maximum_attempts:
                if self._wait_before_retry(
                    response,
                    attempt,
                ):
                    continue

            break

        if cached is not None:
            cache_is_fresh = (
                self._cache_age(cached)
                < self.config.cache_ttl_seconds
            )

            if cache_is_fresh or self.config.allow_stale_cache:
                return self._cached_result(
                    endpoint,
                    cached,
                    started,
                    warning=last_error,
                )

        raise DeadlockHTTPError(last_error)

    def get_heroes(
        self,
        language: str | None = None,
        client_version: str | None = None,
        only_active: bool = True,
        **options,
    ) -> APIResult:
        return self.get(
            "/v1/assets/heroes",
            params={
                "language": language,
                "client_version": client_version,
                "only_active": str(only_active).lower(),
            },
            **options,
        )

    def get_items(
        self,
        language: str | None = None,
        client_version: str | None = None,
        **options,
    ) -> APIResult:
        return self.get(
            "/v1/assets/items",
            params={
                "language": language,
                "client_version": client_version,
            },
            **options,
        )

    def get_ranks(
        self,
        language: str | None = None,
        client_version: str | None = None,
        **options,
    ) -> APIResult:
        return self.get(
            "/v1/assets/ranks",
            params={
                "language": language,
                "client_version": client_version,
            },
            **options,
        )
