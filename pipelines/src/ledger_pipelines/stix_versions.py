"""Decides which STIX objects are new versions, and when each joined the feed (ADR 0010).

The rows live in ``ops.stix_versions``. The bundle and the TAXII feed are both written from them, so
an object has the same ``modified`` in each.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from datetime import datetime, timedelta
from typing import Any

from ledger_schemas import StixVersion, make_id
from ledger_schemas.stix import EXTENSIONS, StixProvenanceExtension

from ledger_pipelines.stix import timestamp

# Consumers may keep times in milliseconds only (OpenCTI does), so nothing finer is used.
TICK = timedelta(milliseconds=1)
WITHDRAWN = "Withdrawn from Compromise Ledger by a correction."

_PROVENANCE_ID = next(info.id for info in EXTENSIONS if info.model is StixProvenanceExtension)
# A source fetched again gets a new raw document and crawl time even when the fact is unchanged.
_FETCH_FIELDS = ("crawled_at", "raw_document_ids")

Object = dict[str, Any]


def _dumps(obj: Object) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _content(obj: Object) -> Object:
    """What makes an object a new version when it changes."""
    content = {k: v for k, v in obj.items() if k not in ("created", "modified")}
    if _PROVENANCE_ID in content.get("extensions", {}):
        content = deepcopy(content)
        for field in _FETCH_FIELDS:
            del content["extensions"][_PROVENANCE_ID][field]
    return content


def _versioned(obj: Object) -> bool:
    """Marking definitions and software have no ``modified``."""
    return obj["type"] not in ("marking-definition", "software")


def _stamp(obj: Object, modified: datetime) -> Object:
    """``obj`` with ``modified`` right after ``created``."""
    stamped: Object = {}
    for key, value in obj.items():
        stamped[key] = value
        if key == "created":
            stamped["modified"] = max(value, timestamp(modified))
    return stamped


def _revoked(obj: Object, modified: datetime) -> Object:
    """The last version of a withdrawn object: what STIX requires, and nothing it said.

    The name is unique and the description is replaced, not left out, because of OpenCTI: it
    merges organizations that share a name, and keeps the old value of a property that is missing.
    """
    kept = ("type", "spec_version", "id", "created_by_ref", "created")
    stub = _stamp({k: obj[k] for k in kept}, modified) | {"revoked": True}
    stub["description"] = WITHDRAWN
    if obj["type"] == "relationship":
        return stub | {k: obj[k] for k in ("relationship_type", "source_ref", "target_ref")}
    return stub | {"name": f"Withdrawn record {obj['id'].partition('--')[2]}"}


def _withdrawn(missing: Mapping[str, Object], suppressed: Iterable[str]) -> set[str]:
    """The missing objects that corrections removed: their targets, and what depended on them
    (a vendor's products, an organization's incidents, and the relationships of each)."""
    targets = set(suppressed)
    links = [o for o in missing.values() if o["type"] == "relationship"]
    while True:
        found = {
            i
            for link in links
            if targets & {link["source_ref"], link["target_ref"]}
            for i in (link["id"], link["source_ref"], link["target_ref"])
            if i in missing
        }
        if found <= targets:
            return targets & missing.keys()
        targets |= found


def publish(
    objects: Sequence[Object],
    previous: Iterable[StixVersion],
    *,
    suppressed: Iterable[str],
    at: datetime,
) -> list[StixVersion]:
    """Return the version of every object to publish at ``at``, in the order they were added.

    An object whose content is unchanged keeps its previous row. One that is missing is revoked
    if a correction (``suppressed``: the target IDs) removed it, and otherwise just dropped:
    revoking is permanent in STIX, so a source's bad day must not cause it.
    """
    before = {row.object_id: row for row in previous}
    kept: list[StixVersion] = [row for row in before.values() if row.revoked]
    changed: list[tuple[Object, bool]] = []
    for obj in objects:
        old = before.get(obj["id"])
        if old is None:
            changed.append((obj, False))
        elif not old.revoked:
            was = json.loads(old.object)
            if _content(was) == _content(obj):
                kept.append(old)
            else:
                created = {"created": was["created"]} if "created" in was else {}
                changed.append((obj | created, False))
    current = {obj["id"] for obj in objects}
    missing = {
        i: json.loads(row.object)
        for i, row in before.items()
        if i not in current and not row.revoked
    }
    for i in sorted(_withdrawn(missing, suppressed)):
        if _versioned(missing[i]):
            changed.append((missing[i], True))

    start = at.replace(microsecond=at.microsecond // 1000 * 1000)
    if before:
        start = max(start, max(row.date_added for row in before.values()) + TICK)
    added: list[StixVersion] = []
    for n, (obj, revoke) in enumerate(changed):
        date_added = start + n * TICK
        if revoke:
            obj = _revoked(obj, start)
        elif _versioned(obj):
            obj = _stamp(obj, start)
        version = obj.get("modified") or obj.get("created")
        added.append(
            StixVersion(
                object_id=obj["id"],
                stix_type=obj["type"],
                version=datetime.fromisoformat(version) if version else date_added,
                date_added=date_added,
                revoked=revoke,
                object=_dumps(obj),
            )
        )
    return sorted([*kept, *added], key=lambda row: row.date_added)


def bundle(versions: Iterable[StixVersion]) -> str:
    """The STIX bundle, as JSON, of every published object that hasn't been withdrawn."""
    objects = [row.object for row in sorted(versions, key=lambda r: r.object_id) if not row.revoked]
    text = ",".join(objects)
    bundle_id = make_id("bundle", hashlib.sha256(text.encode()).hexdigest())
    return f'{{"type":"bundle","id":"{bundle_id}","objects":[{text}]}}\n'
