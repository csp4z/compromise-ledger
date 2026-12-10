"""A read-only TAXII 2.1 server with one collection: the published STIX objects.

Specification: https://docs.oasis-open.org/cti/taxii/v2.1/os/taxii-v2.1-os.html. How to subscribe:
docs/STIX.md. Each object is served in its latest version only. An object's ``date_added`` is
unique, so it is also the cursor for paging.
"""

import json
import re
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response

from ledger_api.gold import Gold

MEDIA_TYPE = "application/taxii+json;version=2.1"
STIX_MEDIA_TYPE = "application/stix+json;version=2.1"
DISCOVERY = "/taxii2/"
ROOT = "/taxii2/ledger/"
# TAXII requires a random (version 4) UUID here. Subscribers configure it: it must never change.
COLLECTION_ID = "357a2658-8100-4aa0-a649-2c339b66e393"
COLLECTION_ALIAS = "compromise-ledger"
MAX_PAGE = 1000
"""Objects per response, and the most a client can ask for."""
MAX_VALUES = 100
"""How many comma-separated values one ``match`` parameter may have."""

_TIMESTAMP = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$")
_ACCEPTED = ("*/*", "application/*", "application/taxii+json", "application/stix+json")


type Endpoint = Callable[..., Response]


class TaxiiError(Exception):
    def __init__(self, status: int, title: str, description: str | None = None) -> None:
        super().__init__(title)
        self.status = status
        self.title = title
        self.description = description


def _respond(content: dict[str, Any], status: int = 200, **headers: str) -> Response:
    return Response(
        json.dumps(content, ensure_ascii=False, separators=(",", ":")),
        status_code=status,
        headers={name.replace("_", "-"): value for name, value in headers.items()},
        media_type=MEDIA_TYPE,
    )


def _format(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _format_version(value: datetime) -> str:
    """As STIX writes ``modified``, so that clients can compare the two as text."""
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _parse_time(name: str, value: str) -> datetime:
    if _TIMESTAMP.match(value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise TaxiiError(400, "Invalid parameter", f"{name} must be a UTC timestamp ending in Z")


def _check_accept(request: Request) -> None:
    """Refuse only clients that ask for something else, such as another TAXII version."""
    header = request.headers.get("accept", "")
    for media_range in header.split(",") if header.strip() else ["*/*"]:
        name, *parameters = [part.strip().lower() for part in media_range.split(";")]
        versions = [p.partition("=")[2].strip('" ') for p in parameters if p.startswith("version")]
        if name in _ACCEPTED and all(version == "2.1" for version in versions):
            return
    raise TaxiiError(406, "Not acceptable", f"This server provides {MEDIA_TYPE}")


def _one(request: Request, name: str) -> str | None:
    values = request.query_params.getlist(name)
    if len(values) > 1:
        raise TaxiiError(400, "Invalid parameter", f"{name} may be given only once")
    if values and not values[0]:
        raise TaxiiError(400, "Invalid parameter", f"{name} is empty")
    return values[0] if values else None


def _match(request: Request, field: str) -> list[str]:
    name = f"match[{field}]"
    value = _one(request, name)
    values = value.split(",") if value else []
    if len(values) > MAX_VALUES or "" in values:
        raise TaxiiError(400, "Invalid parameter", f"{name} takes 1 to {MAX_VALUES} values")
    return values


def _version_filter(values: Sequence[str]) -> list[datetime] | None:
    """The exact versions asked for, or None for the one this server keeps of each object."""
    if len(set(values)) != len(values) or ("all" in values and len(values) > 1):
        raise TaxiiError(400, "Invalid parameter", "match[version] has conflicting values")
    if not values or {"first", "last", "all"} & set(values):
        return None
    return [_parse_time("match[version]", v) for v in values]


class _Page:
    """The rows one request asks for, oldest first."""

    def __init__(self, gold: Gold, request: Request, columns: str, object_id: str | None) -> None:
        conditions: list[str] = []
        params: list[Any] = []

        def any_of(column: str, values: Sequence[Any]) -> None:
            conditions.append(f"{column} IN ({', '.join('?' for _ in values)})")
            params.extend(values)

        for name in ("added_after", "next"):
            if value := _one(request, name):
                conditions.append("date_added > ?")
                params.append(_parse_time(name, value))
        if object_id is not None:
            any_of("object_id", [object_id])
        for field, column in (("id", "object_id"), ("type", "stix_type")):
            if object_id is None and (values := _match(request, field)):
                any_of(column, values)
        if (versions := _version_filter(_match(request, "version"))) is not None:
            any_of("version", versions)
        specs = _match(request, "spec_version")
        if specs and "2.1" not in specs:
            conditions.append("false")

        limit = self._limit(request)
        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        # The columns and conditions are constants; every value is bound.
        rows = gold.query(
            f"SELECT date_added, {columns} FROM stix_versions{where} "  # noqa: S608
            "ORDER BY date_added LIMIT ?",
            [*params, limit + 1],
        )
        self.more = len(rows) > limit
        self.rows = rows[:limit]

    @staticmethod
    def _limit(request: Request) -> int:
        value = _one(request, "limit")
        if value is None:
            return MAX_PAGE
        if not re.fullmatch(r"[0-9]{1,15}", value) or int(value) < 1:
            raise TaxiiError(400, "Invalid parameter", "limit must be a positive integer")
        return min(int(value), MAX_PAGE)

    def respond(self, key: str, items: list[Any]) -> Response:
        if not self.rows:
            return _respond({})  # no dates to report, and TAXII leaves out empty lists
        first, last = (_format(self.rows[i]["date_added"]) for i in (0, -1))
        content: dict[str, Any] = {"more": self.more}
        if self.more:
            # TAXII defines `next` for objects only. The manifest has it too, because the common
            # Python client (taxii2-client) otherwise asks for the first page forever.
            content["next"] = last
        return _respond(
            content | {key: items}, X_TAXII_Date_Added_First=first, X_TAXII_Date_Added_Last=last
        )


def _collection() -> dict[str, Any]:
    return {
        "id": COLLECTION_ID,
        "title": "Compromise Ledger",
        "description": "Exploited vulnerabilities, their vendors and products, and incidents "
        "disclosed to the SEC. CC BY 4.0; keep source attribution and status labels.",
        "alias": COLLECTION_ALIAS,
        "can_read": True,
        "can_write": False,
        "media_types": [STIX_MEDIA_TYPE],
    }


def add_taxii(app: FastAPI, gold: Gold) -> None:
    """Add the TAXII endpoints to ``app``."""
    router = APIRouter(tags=["taxii"], default_response_class=Response)
    collection_path = ROOT + "collections/{collection_id}/"
    objects_path = collection_path + "objects/"

    @app.exception_handler(TaxiiError)
    async def taxii_error(  # pyright: ignore[reportUnusedFunction]
        request: Request, exc: TaxiiError
    ) -> Response:
        content = {"title": exc.title, "http_status": str(exc.status)}
        if exc.description:
            content["description"] = exc.description
        return _respond(content, exc.status)

    def check(request: Request, collection_id: str = COLLECTION_ID) -> None:
        _check_accept(request)
        if collection_id not in (COLLECTION_ID, COLLECTION_ALIAS):
            raise TaxiiError(404, "No such collection")

    def get(path: str, summary: str) -> Callable[[Endpoint], Endpoint]:
        """Serve ``path`` with and without its trailing slash. A redirect from one to the other
        would be wrong behind the proxy, which doesn't use the API's root path here."""

        def register(endpoint: Endpoint) -> Endpoint:
            router.add_api_route(path, endpoint, summary=summary)
            router.add_api_route(path.rstrip("/"), endpoint, include_in_schema=False)
            return endpoint

        return register

    @get(DISCOVERY, summary="TAXII 2.1 discovery")
    def discovery(request: Request) -> Response:
        check(request)
        return _respond(
            {
                "title": "Compromise Ledger",
                "description": "A read-only feed of the Compromise Ledger dataset.",
                "default": ROOT,
                "api_roots": [ROOT],
            }
        )

    @get(ROOT, summary="TAXII API root")
    def api_root(request: Request) -> Response:
        check(request)
        return _respond(
            {
                "title": "Compromise Ledger",
                "versions": [MEDIA_TYPE],
                "max_content_length": 1,  # nothing can be sent to this server
            }
        )

    @get(ROOT + "collections/", summary="TAXII collections")
    def collections(request: Request) -> Response:
        check(request)
        return _respond({"collections": [_collection()]})

    @get(collection_path, summary="The TAXII collection")
    def collection(request: Request, collection_id: str) -> Response:
        check(request, collection_id)
        return _respond(_collection())

    @get(objects_path, summary="STIX objects, oldest first")
    def objects(request: Request, collection_id: str) -> Response:
        check(request, collection_id)
        page = _Page(gold, request, "object", None)
        return page.respond("objects", [json.loads(r["object"]) for r in page.rows])

    @get(objects_path + "{object_id}/", summary="One STIX object")
    def object_by_id(request: Request, collection_id: str, object_id: str) -> Response:
        check(request, collection_id)
        if not gold.count("SELECT 1 FROM stix_versions WHERE object_id = ?", [object_id]):
            raise TaxiiError(404, "No such object")
        page = _Page(gold, request, "object", object_id)
        return page.respond("objects", [json.loads(r["object"]) for r in page.rows])

    @get(objects_path + "{object_id}/versions/", summary="An object's versions")
    def versions(request: Request, collection_id: str, object_id: str) -> Response:
        check(request, collection_id)
        if not gold.count("SELECT 1 FROM stix_versions WHERE object_id = ?", [object_id]):
            raise TaxiiError(404, "No such object")
        page = _Page(gold, request, "version", object_id)
        return page.respond("versions", [_format_version(r["version"]) for r in page.rows])

    @get(collection_path + "manifest/", summary="What the collection holds")
    def manifest(request: Request, collection_id: str) -> Response:
        check(request, collection_id)
        page = _Page(gold, request, "object_id, version", None)
        records = [
            {
                "id": r["object_id"],
                "date_added": _format(r["date_added"]),
                "version": _format_version(r["version"]),
                "media_type": STIX_MEDIA_TYPE,
            }
            for r in page.rows
        ]
        return page.respond("objects", records)

    @router.get(ROOT + "status/{status_id}/", include_in_schema=False)
    def status(request: Request, status_id: str) -> Response:
        check(request)
        raise TaxiiError(404, "No such status", "Nothing can be added to this server.")

    @router.post(objects_path, include_in_schema=False)
    @router.delete(objects_path + "{object_id}/", include_in_schema=False)
    def read_only(request: Request, collection_id: str) -> Response:
        check(request, collection_id)
        raise TaxiiError(403, "This collection is read-only")

    app.include_router(router)
