# ADR 0010: Remember the published STIX versions

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

ADR 0004 makes STIX a projection: the bundle is generated from gold on every export, and nothing
about it is stored. That worked for a file that is downloaded whole. A TAXII 2.1 feed (roadmap
Phase 3, step 3) needs two things a projection can't give:

- **When each object was added.** Subscribers ask only for what was added after their last visit.
  The source dates can't answer that. A link found today between records crawled last month would
  look a month old, and every subscriber would miss it.
- **What has been withdrawn.** A correction removes a record from gold, so the next bundle lacks
  it. Subscribers merge what they receive, and would keep the withdrawn record for good. STIX's
  answer is a last version marked `revoked`, which needs a record of what was published.

The bundle's `modified` was also too eager. It followed the source's crawl time, so most objects
would have become a new version every day with nothing changed.

## Decision

1. **Keep one row per published object** in `ops.stix_versions`: its ID, type, version, the date it
   joined the feed, whether it is revoked, and its JSON. Each export compares the new projection
   with these rows and writes them back. The bundle and the feed are both made from them.
2. **A new version needs a change in content.** A new crawl time or raw document ID for the same fact
   is not one. `created` is kept from the first version.
3. **Dates added are unique** and in whole milliseconds, each later than all before it, and an object
   follows the ones it refers to. The date is then enough to page through the feed.
4. **Only corrections revoke.** When a correction suppresses a record, it and what went with it (an
   organization's incidents, and the relationships) get a last version holding its ID, dates, and a
   neutral name and description. An object missing for any other reason just leaves the feed,
   because revoking is permanent in STIX and a bad day at a source must not cause it.
5. **Only the latest version is kept.** TAXII allows that.

Facts still come only from gold. This table records what was published, not what is true.

## Consequences

- Subscribers receive only what changed, and withdrawals reach them.
- This is the first table that can't be rebuilt from bronze. It is in the nightly backup. If it is
  lost, the next export publishes everything as new, which is harmless for subscribers, and
  revokes nothing that was withdrawn before.
- A revoked ID is never published again, even if the correction is reversed. The record would
  return to the site and the tables, but not to the bundle or the feed.
- Changing the STIX mapping makes a new version of every object it affects, without a date to
  maintain by hand.
- The bundle is no longer a function of gold alone: `modified` depends on earlier exports.
- `software` has no versions in STIX and can't be revoked. A withdrawn vendor's products leave the
  feed, and their relationships are revoked.
