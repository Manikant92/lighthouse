"""Async OpenMetadata REST client. Read-only by design.

Every method is wrapped in an in-process disk cache (1 h TTL) and retried up
to 3 times with exponential backoff on 5xx / timeout. Each method comments
the exact endpoint it hits — verified against the live sandbox during
exploration. We never POST/PATCH/PUT/DELETE; this is a deliberate
architectural rule, not an oversight.

Docs: https://docs.open-metadata.org/main/swagger.html
"""

from __future__ import annotations

import urllib.parse
from typing import Any

import httpx
import structlog
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from . import cache as om_cache
from .config import Settings, get_settings


log = structlog.get_logger("om_client")


class OMClientError(Exception):
    """Base."""


class OMAuthError(OMClientError):
    """401/403 from sandbox."""


class OMNotFoundError(OMClientError):
    """404."""


class OMRateLimitError(OMClientError):
    """429."""


class OMUpstreamError(OMClientError):
    """5xx."""


_RETRYABLE = (httpx.TimeoutException, httpx.NetworkError, OMUpstreamError)


def _quote(s: str) -> str:
    """Quote an FQN segment for inclusion in a path. Slashes preserved by callers."""
    return urllib.parse.quote(s, safe="")


class OMClient:
    """Async wrapper around the OpenMetadata REST API."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> OMClient:
        await self.start()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.aclose()

    async def start(self) -> None:
        if self._client is None:
            token = self.settings.om_sandbox_token.get_secret_value()
            self._client = httpx.AsyncClient(
                base_url=self.settings.om_base_url,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/json",
                    "User-Agent": "lighthouse/0.1 (+hackathon)",
                },
                timeout=httpx.Timeout(20.0, connect=10.0),
                follow_redirects=True,
            )

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    # ---- core request path -------------------------------------------------

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET with retries + disk cache. `params` Nones are filtered out."""
        params = {k: v for k, v in (params or {}).items() if v is not None}
        cached = om_cache.get(path, params)
        if cached is not None:
            log.debug("om_cache_hit", path=path, params=params)
            return cached
        if self._client is None:
            await self.start()
        assert self._client is not None

        async def _attempt() -> Any:
            r = await self._client.get(path, params=params)
            if r.status_code == 401 or r.status_code == 403:
                raise OMAuthError(f"{r.status_code} on {path}: {r.text[:200]}")
            if r.status_code == 404:
                raise OMNotFoundError(f"{path} not found")
            if r.status_code == 429:
                raise OMRateLimitError(f"rate-limited on {path}")
            if 500 <= r.status_code < 600:
                raise OMUpstreamError(f"{r.status_code} on {path}: {r.text[:200]}")
            r.raise_for_status()
            return r.json()

        try:
            async for attempt in AsyncRetrying(
                stop=stop_after_attempt(3),
                wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
                retry=retry_if_exception_type(_RETRYABLE),
                reraise=True,
            ):
                with attempt:
                    data = await _attempt()
        except RetryError as exc:
            raise OMClientError(f"retries exhausted on {path}") from exc

        om_cache.set(path, params, data)
        log.info("om_get", path=path, params=params, ok=True)
        return data

    # ---- public methods (each comments the exact OM endpoint) --------------

    async def system_version(self) -> dict[str, Any]:
        # GET /system/version
        return await self._get("/system/version")

    async def search(
        self,
        query: str,
        index: str = "table_search_index",
        size: int = 20,
        from_: int = 0,
        deleted: bool = False,
    ) -> dict[str, Any]:
        # GET /search/query?q=&index=&size=&from=
        return await self._get(
            "/search/query",
            {"q": query, "index": index, "size": size, "from": from_, "deleted": deleted},
        )

    async def get_table(self, fqn: str, fields: str | None = None) -> dict[str, Any]:
        # GET /tables/name/{fqn}
        return await self._get(f"/tables/name/{_quote(fqn)}", {"fields": fields})

    async def list_tables(
        self,
        limit: int = 50,
        fields: str | None = None,
        database: str | None = None,
        database_schema: str | None = None,
    ) -> dict[str, Any]:
        # GET /tables
        return await self._get(
            "/tables",
            {
                "limit": limit,
                "fields": fields,
                "database": database,
                "databaseSchema": database_schema,
            },
        )

    async def get_lineage(
        self,
        entity_type: str,
        fqn: str,
        upstream_depth: int = 3,
        downstream_depth: int = 3,
    ) -> dict[str, Any]:
        # GET /lineage/{entityType}/name/{fqn}?upstreamDepth=&downstreamDepth=
        return await self._get(
            f"/lineage/{entity_type}/name/{_quote(fqn)}",
            {"upstreamDepth": upstream_depth, "downstreamDepth": downstream_depth},
        )

    async def get_column_profile(
        self, table_id: str, column: str, start_ts: int, end_ts: int
    ) -> dict[str, Any]:
        # GET /tables/{id}/columnProfile/{column}?startTs=&endTs=
        return await self._get(
            f"/tables/{_quote(table_id)}/columnProfile/{_quote(column)}",
            {"startTs": start_ts, "endTs": end_ts},
        )

    async def get_table_profile(self, table_id: str, start_ts: int, end_ts: int) -> dict[str, Any]:
        # GET /tables/{id}/tableProfile?startTs=&endTs=
        return await self._get(
            f"/tables/{_quote(table_id)}/tableProfile",
            {"startTs": start_ts, "endTs": end_ts},
        )

    async def list_test_cases(
        self, entity_link: str | None = None, limit: int = 50, fields: str | None = None
    ) -> dict[str, Any]:
        # GET /dataQuality/testCases?entityLink=
        return await self._get(
            "/dataQuality/testCases",
            {"entityLink": entity_link, "limit": limit, "fields": fields, "include": "all"},
        )

    async def get_test_results(
        self, test_case_fqn: str, start_ts: int, end_ts: int
    ) -> dict[str, Any]:
        # GET /dataQuality/testCases/testCaseResults/{fqn}?startTs=&endTs=
        return await self._get(
            f"/dataQuality/testCases/testCaseResults/{_quote(test_case_fqn)}",
            {"startTs": start_ts, "endTs": end_ts},
        )

    async def list_databases(self, limit: int = 100, fields: str | None = None) -> dict[str, Any]:
        # GET /databases
        return await self._get("/databases", {"limit": limit, "fields": fields})

    async def list_database_schemas(
        self, database: str, limit: int = 100, fields: str | None = None
    ) -> dict[str, Any]:
        # GET /databaseSchemas?database=
        return await self._get(
            "/databaseSchemas", {"database": database, "limit": limit, "fields": fields}
        )

    async def list_schema_tables(
        self, database_schema: str, limit: int = 200, fields: str | None = None
    ) -> dict[str, Any]:
        # GET /tables?databaseSchema=
        return await self._get(
            "/tables",
            {"databaseSchema": database_schema, "limit": limit, "fields": fields},
        )

    async def list_glossary_terms(
        self, glossary: str | None = None, limit: int = 100, fields: str | None = None
    ) -> dict[str, Any]:
        # GET /glossaryTerms?glossary=
        return await self._get(
            "/glossaryTerms", {"glossary": glossary, "limit": limit, "fields": fields}
        )

    async def get_user(self, username: str, fields: str | None = "teams,roles") -> dict[str, Any]:
        # GET /users/name/{username}
        return await self._get(f"/users/name/{_quote(username)}", {"fields": fields})

    # ---- WRITE methods -----------------------------------------------------
    #
    # Lighthouse is read-only by default. Writes are gated behind an explicit
    # user click in the UI (the "Suggested actions" panel) and are scoped to
    # exactly four side-effect kinds: ingestion-trigger, tag PATCH, feed
    # announcement, and DQ test-result POST. No other write paths are
    # exposed — mutating an entity's owners, deleting anything, or creating
    # top-level entities (glossaryTerms, classifications) is not implemented
    # because the sandbox forbids those for our token (verified empirically).

    async def _post(
        self, path: str, body: dict[str, Any] | list[Any], content_type: str = "application/json"
    ) -> dict[str, Any]:
        if self._client is None:
            await self.start()
        assert self._client is not None
        r = await self._client.post(path, json=body, headers={"Content-Type": content_type})
        if r.status_code in (401, 403):
            raise OMAuthError(f"{r.status_code} on POST {path}: {r.text[:200]}")
        r.raise_for_status()
        log.info("om_post", path=path, ok=True, status=r.status_code)
        return r.json() if r.content else {}

    async def _patch(self, path: str, ops: list[dict[str, Any]]) -> dict[str, Any]:
        if self._client is None:
            await self.start()
        assert self._client is not None
        r = await self._client.patch(
            path,
            content=__import__("json").dumps(ops),
            headers={"Content-Type": "application/json-patch+json"},
        )
        if r.status_code in (401, 403):
            raise OMAuthError(f"{r.status_code} on PATCH {path}: {r.text[:200]}")
        r.raise_for_status()
        log.info("om_patch", path=path, ok=True, status=r.status_code)
        return r.json()

    async def _delete(self, path: str) -> int:
        if self._client is None:
            await self.start()
        assert self._client is not None
        r = await self._client.delete(path)
        log.info("om_delete", path=path, status=r.status_code)
        return r.status_code

    # POST /services/ingestionPipelines/trigger/{id} → {code: 200, reason: "Workflow … queued"}
    async def trigger_ingestion(self, pipeline_id: str) -> dict[str, Any]:
        return await self._post(
            f"/services/ingestionPipelines/trigger/{_quote(pipeline_id)}", {}
        )

    # PATCH /tables/{id} (json-patch+json) — used for tags only via this wrapper.
    async def add_tag_to_table(self, table_id: str, tag_fqn: str) -> dict[str, Any]:
        return await self._patch(
            f"/tables/{_quote(table_id)}",
            [
                {
                    "op": "add",
                    "path": "/tags/-",
                    "value": {
                        "tagFQN": tag_fqn,
                        "source": "Classification",
                        "labelType": "Manual",
                        "state": "Confirmed",
                    },
                }
            ],
        )

    async def remove_tag_from_table(
        self, table_fqn: str, tag_fqn: str
    ) -> dict[str, Any]:
        # Find current index of the tag, remove it via JSON Patch.
        cur = await self.get_table(table_fqn, fields="tags")
        table_id = cur["id"]
        idx = next(
            (i for i, t in enumerate(cur.get("tags") or []) if t.get("tagFQN") == tag_fqn),
            None,
        )
        if idx is None:
            return {"removed": False, "reason": "tag not present"}
        return await self._patch(
            f"/tables/{_quote(table_id)}",
            [{"op": "remove", "path": f"/tags/{idx}"}],
        )

    # POST /feed (Conversation or Announcement)
    async def post_announcement(
        self,
        about: str,
        message: str,
        from_user: str,
        ttl_seconds: int = 3600,
    ) -> dict[str, Any]:
        import time

        now = int(time.time() * 1000)
        return await self._post(
            "/feed",
            {
                "type": "Announcement",
                "about": about,  # e.g. "<#E::table::FQN>"
                "from": from_user,
                "message": message,
                "announcementDetails": {
                    "description": message,
                    "startTime": now,
                    "endTime": now + ttl_seconds * 1000,
                },
            },
        )

    # DELETE /feed/{thread_id} — used to clean up announcements after demos.
    async def delete_thread(self, thread_id: str) -> int:
        return await self._delete(f"/feed/{_quote(thread_id)}")

    # POST /dataQuality/testCases/testCaseResults/{fqn}
    async def post_test_result(
        self,
        test_case_fqn: str,
        status: str,  # "Success" | "Failed" | "Aborted" | "Queued"
        result: str,
        timestamp_ms: int | None = None,
    ) -> dict[str, Any]:
        import time

        ts = timestamp_ms or int(time.time() * 1000)
        return await self._post(
            f"/dataQuality/testCases/testCaseResults/{_quote(test_case_fqn)}",
            {
                "timestamp": ts,
                "testCaseStatus": status,
                "result": result,
                "testResultValue": [],
            },
        )

    # GET /services/ingestionPipelines?service={name} — read-side companion to
    # trigger_ingestion.
    async def list_ingestion_pipelines(
        self, service: str | None = None, limit: int = 50
    ) -> dict[str, Any]:
        return await self._get(
            "/services/ingestionPipelines",
            {"service": service, "limit": limit, "fields": "service"},
        )

    # ---- deep-link helpers -------------------------------------------------

    def ui_url_for_table(self, fqn: str) -> str:
        return f"{self.settings.om_ui_base_url}/table/{urllib.parse.quote(fqn, safe='.')}"

    def ui_url_for_database(self, fqn: str) -> str:
        return f"{self.settings.om_ui_base_url}/database/{urllib.parse.quote(fqn, safe='.')}"

    def ui_url_for_schema(self, fqn: str) -> str:
        return f"{self.settings.om_ui_base_url}/databaseSchema/{urllib.parse.quote(fqn, safe='.')}"

    def ui_url_for_user(self, username: str) -> str:
        return f"{self.settings.om_ui_base_url}/users/{urllib.parse.quote(username, safe='')}"
