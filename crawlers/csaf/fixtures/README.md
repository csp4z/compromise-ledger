# Fixtures

Recorded 2026-12-10 from Palo Alto Networks' CSAF directory
(`https://security.paloaltonetworks.com/.well-known/csaf/`):

- `provider-metadata.json` and `changes.csv`: as served. They hold the publisher's details,
  document paths, and change times, and no advisory text.
- `reduced/*.json`: three real documents **after** the `csaf-facts/1` reduction, with a final
  newline added, which is what the crawler stores and the parser reads. The documents as served
  are not committed: their text is Palo Alto Networks' copyright (DATA_POLICY.md, ADR 0009),
  and a test checks that these files carry none of it.
  - `cve-2024-3400.json`: a VEX document for one CVE in CISA KEV, scored in CVSS 4.0.
  - `cve-2025-0108.json`: one CVE with two CVSS 4.0 scores (8.8 and 5.9).
  - `pan-sa-2026-0005.json`: a bulletin about 12 CVEs in third-party components, unscored.

The reduction itself is tested on a synthetic CSAF document built in the tests, prose included,
so that dropping the text is checked without committing any vendor's.
