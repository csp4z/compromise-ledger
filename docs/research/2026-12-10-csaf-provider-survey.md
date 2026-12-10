# CSAF provider survey

Research record, 2026-12-10. Outcome: the cross-vendor CSAF crawl is parked (see
[ROADMAP.md](../ROADMAP.md), Phase 2 step 6, and [ADR 0009](../adr/0009-keep-extracted-facts-for-copyrighted-documents.md)).
Findings are as of that date and are not kept up to date.

Which of the 283 vendors in `data/seeds/vendors.csv` publish CSAF, and which could be used for a
cross-vendor "supply-chain lag" measure. All checks were made on **2026-12-10 (UTC)**.

## Recommendation: park it for now

The rule was: go ahead if at least 4 to 5 vendors allow crawling **and** publish third-party bulletins.

| Test | Vendors that pass |
|---|---|
| Publish CSAF in some form | 13, of which Oracle (public directory only) and Dell (login-only pilot) could not be confirmed from a document |
| Confirmed third-party bulletins | 9: Arista, Cisco, Fortinet, HPE, Microsoft, Palo Alto Networks, Red Hat, Schneider Electric, Siemens |
| Terms clearly allow it | 2: Red Hat, Intel |
| **Both** | **1: Red Hat** |

**The obstacle is permission, not data.** The bulletins exist and the lag can be computed (see
"Does the measure work?"). Most vendors' terms are silent, contradictory or could not be read.

**What would change the answer**

1. **Written permission.** Ask Siemens, Schneider Electric, HPE, Arista and Cisco whether a public
   dataset may fetch their CSAF files and publish facts with a link. Three yeses, with Red Hat,
   meet the rule.
2. **Or a policy decision.** ADR 0009 accepted Palo Alto Networks on a weaker test: robots.txt
   allows the path, no crawling ban covers it, and only facts and a link are published. On that
   test Arista and Schneider Electric also pass, making four with Red Hat and Palo Alto Networks.
   That meets the bottom of the range, but it accepts "unclear" as "allowed", so it is the
   maintainer's call.

**Order to add them, if unparked**

1. **Red Hat.** Clearest terms, and real "not affected" statements. Don't fetch all 81,368 VEX
   files: there is one per CVE, so fetch only those for KEV entries.
2. **Siemens**, once it confirms. Best third-party coverage: 892 advisories, with titles and dates in
   one feed file. The crawler would need ROLIE support, which it lacks today.
3. **Schneider Electric.** 298 documents, in the directory layout the crawler already reads.
4. **HPE**, once its terms are read. 119 documents, with a `changes.csv` but no provider metadata.
5. **Arista.** Small, and only its RSS feed lists the files.

**Limit to weigh first:** only three of these 13 are security vendors (Palo Alto Networks, Fortinet,
Trend Micro), and only the first two have confirmed third-party bulletins. The measure would mostly
compare general IT and industrial vendors, not the security vendors this project focuses on.

## Vendors that publish CSAF

KEV counts are from catalog release 2026-12-09 (1,821 entries). "Third-party" and "VEX" describe the
samples read, at most three per vendor. VEX "yes" means a `known_not_affected` status was seen.

| Slug | Security vendor | Provider metadata | Distribution | Documents | Own CNA | Third-party bulletins | VEX | Terms | KEV |
|---|---|---|---|---|---|---|---|---|---|
| `palo-alto-networks` | yes | [link](https://security.paloaltonetworks.com/.well-known/csaf/provider-metadata.json) (publisher) | Directory | 570 | yes | yes | yes (1) | unclear; already crawled under ADR 0009 | 16 |
| `fortinet` | yes | none | One file per advisory, linked from its web page | unknown | yes | yes | yes | unclear; terms not read | 32 |
| `trend-micro` | yes | [link](https://www.trendmicro.com/.well-known/csaf/provider-metadata.json) (trusted provider) | Directory | 9 (2 named as tests) | yes | unknown | no (1 sample) | **forbids** | 12 |
| `red-hat` | no | [link](https://security.access.redhat.com/data/csaf/v2/provider-metadata.json) (trusted provider) | Two directories | 33,504 advisories; 81,368 VEX | yes | yes | yes | **allows** | 9 |
| `siemens` | no | [link](https://cert-portal.siemens.com/productcert/csaf/provider-metadata.json) (trusted provider) | ROLIE, TLP:WHITE | 892 | yes | yes | yes | unclear | 2 |
| `schneider-electric` | no | [link](https://www.se.com/.well-known/csaf/provider-metadata.json) (trusted provider) | Directory | 298 | yes | yes | yes | unclear | 1 |
| `cisco` | no | [link](https://www.cisco.com/.well-known/csaf/provider-metadata.json) (trusted provider) | Directory | 2,900 | yes | yes | no | unclear, leaning forbids | 105 |
| `microsoft` | no | [link](https://msrc.microsoft.com/csaf/provider-metadata.json) (provider) | Two directories | 11,489 advisories; 32,569 VEX | yes | yes (2) | no | unclear | 394 |
| `hpe` | no | none | Directory: [`index.txt`](https://csaf.arubanetworking.hpe.com/index.txt) and `changes.csv`, networking products only | 119 | yes | yes | no | unclear; site terms not read | 2 (3) |
| `arista` | no | none | One file per advisory, listed in an [RSS feed](https://www.arista.com/en/support/advisories-notices/security-advisory-csaf) | 40 in the feed | yes | yes | no | unclear | 4 |
| `intel` | no | none | [GitHub repository](https://github.com/intel/security-center) | 317 | yes | unknown (4) | no | **allows**, no derivatives | 2 |
| `oracle` | no | none found | One file per quarterly update, according to a public directory | unknown | yes | unknown | unknown | unclear; site returned 403 | 46 |
| `dell` | no | none found | Pilot behind a login and a terms agreement | unknown | yes | unknown | unknown | unclear; terms PDF returned 403 | 2 |

1. Seen in the repository's own fixtures (CVE-2024-3400, CVE-2025-0108), not in the three samples.
2. Its VEX files cover open-source packages, such as a Linux kernel CVE.
3. KEV also has 2 entries under "Hewlett Packard (HP)", which are not counted here.
4. One of three samples covers a CVE assigned by MITRE, but nothing in it names a third-party component.

**TLP labels:** WHITE or CLEAR in most samples. Cisco, Fortinet and one HPE sample carry no label.
Intel's public repository includes at least one file marked **TLP:AMBER** (INTEL-TA-01132), so any
Intel crawler must filter on the label.

**CVSS:** 3.1 in nearly all samples. Intel uses 4.0, alone or with 3.1. The three Palo Alto Networks
bulletins and one Cisco sample had no scores.

**Microsoft's pace:** its robots.txt asks for 30 seconds between requests. Fetching every VEX file
would take about 11 days.

## Does the measure work?

Yes, in the samples. Lag is the advisory's first release date minus the CVE's publish date, for CVEs
assigned by someone other than the vendor.

| Upstream flaw | Vendor and advisory | Lag (days) |
|---|---|---|
| nginx, CVE-2026-123007 | Cisco, `cisco-sa-nginx-nov-2026` | 2 |
| nginx, CVE-2026-123007 | HPE, HPESBNW05199 | 13 |
| nginx, CVE-2026-123007 | Arista, advisory 231 | 17 |
| OpenSSH, CVE-2024-6387 | Cisco, `cisco-sa-openssh-rce-2024` | 1 |
| OpenSSH, CVE-2024-6387 | Fortinet, FG-IR-24-258 | 8 |
| RADIUS, CVE-2024-3596 | HPE, HPESBNW04662 | 3 |
| Brotli, CVE-2026-111497 | Schneider Electric, SEVD-2026-342-01 | 47 |
| OpenSSL, CVE-2025-15467 | Siemens, SSA-434797 | 133 |
| CodeMeter, CVE-2026-81572 | Siemens, SSA-909171 | 103 |
| glibc, CVE-2024-33599 | Palo Alto Networks, PAN-SA-2026-0005 | 702 |

These are hand-picked examples, not a ranking. Before building it:

- **Rolling bulletins distort the date.** Siemens and Palo Alto Networks add CVEs to existing
  bulletins, so the first release date can predate a CVE. The revision history would be needed,
  and `csaf-facts/1` drops it.
- **An advisory is not always a statement of impact.** Cisco's OpenJDK advisory
  (`cisco-sa-nov2026-java-rce`) lists no affected products at all.
- **Lag can be negative** when disclosure was coordinated (HPE's ARUBA-PSA-2022-001: -2 days).

## Terms, by vendor

**These are paraphrases, not quotes.** Each entry names the section, so the wording can be checked
at the link before a decision. None of this is legal advice.

### Red Hat: allows
- [Security data page](https://access.redhat.com/security/data): the data is provided so that customers
  and researchers can produce their own metrics, under CC BY 4.0 with attribution and a link. The
  sampled documents state the same licence.
- [Terms of use](https://www.redhat.com/en/about/terms-use), section 4, item (e): general site terms rule
  out deploying robots or spiders.
- robots.txt: none on `security.access.redhat.com` (404). The metadata invites aggregators to mirror it.
- **Why:** the specific licence and stated purpose outweigh the general clause.

### Intel: allows, no derivatives
- [Repository licence](https://github.com/intel/security-center/blob/main/LICENSE.MD): CC BY-ND 4.0, with
  attribution and a link. Adapted versions of the text may not be shared.
- [GitHub acceptable use policies](https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies),
  scraping section: permits scraping for listed purposes, including research published openly.
- [Intel's site terms](https://www.intel.com/content/www/us/en/legal/terms-of-use.html), 4.1.14 and 4.1.16:
  forbid bots and metadata harvesting on Intel's own sites. Use only the GitHub copy.

### Siemens: unclear
- [ProductCERT terms](https://productcert.siemens.com/terms-of-use/), special provisions: grant use,
  redistribution and modification of advisories, including commercially, with a link to the original.
  The purpose is limited to informing one's own organization, affiliates or customers.
- [General terms](https://www.siemens.com/en-us/terms-of-use/), section 6.2: forbid text and data mining,
  including automated scraping.
- robots.txt allows the CSAF path. The metadata invites aggregators to mirror the files.
- **Why:** fetching looks intended, but a public dataset may fall outside the stated purpose.

### Schneider Electric: unclear
- [Terms of use](https://www.se.com/ww/en/about-us/legal/terms-of-use/), clauses on use of content: no
  reproduction beyond personal, non-commercial use without written permission. No crawling clause found.
- robots.txt has no rule for the CSAF path. The metadata allows listing but not mirroring.
- **Why:** nothing forbids fetching, and nothing permits reuse. Same position as Palo Alto Networks.

### Cisco: unclear, leaning forbids
- [Web site terms](https://www.cisco.com/c/en/us/about/legal/terms-conditions.html), "Your Use of Our Site":
  cover all cisco.com pages, and list crawling and the use of bots or scripts among forms of abuse.
- [Vulnerability policy](https://sec.cloudapps.cisco.com/security/center/resources/security_vulnerability_policy.html),
  CSAF section: describes CSAF as a format that lets tools automate reading advisories.
- robots.txt has no rule for the CSAF path.
- **Why:** the two pages conflict. Treat it as "no" until Cisco confirms.

### Microsoft: unclear
- [Terms of use](https://www.microsoft.com/en-us/legal/terms-of-use), "Personal and Non-Commercial Use
  Limitation": bars copying, publishing or making derivative works from information on the services. The
  only scraping ban found applies to AI services.
- robots.txt on `msrc.microsoft.com` allows the path, with a 30-second crawl delay.
- **Why:** fetching is allowed at that pace, but publishing anything derived from it is doubtful.

### Arista: unclear
- [Terms of use](https://www.arista.com/en/terms-of-use), section 2: no reproduction without written
  permission. A crawling and bot ban appears under "Forum Rules", for people contributing to the site.
- robots.txt allows the files, with a 7-second crawl delay.
- **Why:** same position as Palo Alto Networks.

### HPE: unclear, not fully checked
- The licence note inside each sampled document permits free redistribution if the copy is complete and
  unmodified. It does not mention extracts.
- The [site terms](https://www.hpe.com/us/en/about/legal/terms-of-use.html) timed out, so they were not
  read. Search results suggest HPE restricts uses beyond evaluating its products and reserves rights over
  text and data mining.
- No robots.txt on the CSAF host (404).

### Fortinet: unclear, not fully checked
- `www.fortinet.com/robots.txt` disallows everything for unnamed crawlers, so its
  [legal page](https://www.fortinet.com/corporate/about-us/legal.html) was not fetched.
- `fortiguard.fortinet.com` allows advisory pages with a 2-second delay, but not URLs with a query string,
  which its own CSAF download links use. The file host has no robots.txt (404).
- **Why:** someone should read the legal page in a browser.

### Palo Alto Networks: unclear, already accepted in ADR 0009
- [Terms of use](https://www.paloaltonetworks.com/legal-notices/terms-of-use), "Our Site Content": personal,
  non-commercial use, and no reproduction without permission. The crawling and bot ban is in the Community
  "Rules of Conduct". robots.txt allows the CSAF path. This matches what ADR 0009 records.

### Trend Micro: forbids
- [Terms of use](https://www.trendmicro.com/en_us/about/legal/terms-of-use.html): personal, non-commercial
  use only, and no access by automatic means such as a robot or spider.
- **New:** the sampled document says its content is under CC BY 4.0. That settles reuse, not automated
  access, but it is a good reason to ask for permission.

### Oracle and Dell: unclear, not checked
- Oracle's site, robots.txt and terms all returned 403. Dell's advisory page describes a pilot that needs a
  login and acceptance of separate terms. Neither step was taken.

## Unverified vendors

**58 vendors** gave no usable answer on their main site, so they may or may not publish CSAF.

| Reason | Vendors |
|---|---|
| HTTP 403 (27) | balbooa, crushftp, dahua, dasan, delta-electronics, docker, eyesofnetwork, gigabyte, gitlab, jquery, micro-focus, mlflow, motex, nagios, netgear, osgeo, ptc, rockwell, samba, servicenow, tibco, treck, vbulletin, veritas, wso2, zabbix, zyxel |
| Web page instead of JSON (13) | arm, array-networks, **forgerock**, fxc, indusoft, kingsoft, north-grid, primetek, **pulse-secure**, realtek, sugarcrm, trihedral, zkteco |
| robots.txt disallows (6) | juniper, openssl, php, quest, reolink, sap |
| Connection error, timeout or redirect loop (6) | cacti, cyberpersons, edimax, **mcafee**, proftpd, yealink |
| Other HTTP status (4) | **check-point** (202), dnn (405), lantronix (400), vmware (400) |
| Domain no longer resolves (2) | ajax-net-professional, tvt |

Security vendors are in bold. Five more have no domain of their own to check: kludex, looking-glass,
reviewdog, spreadsheet-parseexcel and tj-actions.

The other **207** returned "not found" at the standard path on their main site. For 21 of them a secondary
host gave no clear answer, including hosts of Ivanti, SonicWall and WatchGuard.

**"Not found" does not prove a vendor has no CSAF.** Six of the 13 publishers (Arista, Dell, Fortinet, HPE,
Intel, Oracle) cannot be discovered by the standard method. They came from public lists, searches and
advisory pages, so others may have been missed.

## Suggested corrections to ADR 0009

- It says only Palo Alto Networks and Trend Micro publish CSAF among the security vendors. **Fortinet does
  too**, without provider metadata.
- Trend Micro's documents carry a CC BY 4.0 notice, which the ADR does not mention.
- The three Palo Alto Networks bulletins sampled declare CSAF **2.1**; the ADR and crawler describe 2.0.

## How it was checked

- **Lists:** the [BSI lister](https://wid.cert-bund.de/.well-known/csaf-aggregator/aggregator.json),
  [CERT@VDE aggregator](https://aggregator.certvde.com/.well-known/csaf-aggregator/aggregator.json),
  [isidaten directory](https://web.isidaten.com/en/csaf-quellen/), CISA's CSAF-Aggregator repository and the
  csaf-trove source list.
- **Scan:** finished 02:13 UTC. For each domain, it tried the 2.0 and 2.1 well-known paths, `security.txt` and
  `csaf.data.security.<domain>`. It named the project in its User-Agent, kept to one request per second per
  host or slower, and followed robots.txt, including wildcards and crawl delays.
- **CNA status:** the CVE Program's published CNA list. **CVE dates and assigners:** the CVE Services API.

**Limits**

- Vendor domains were mapped by hand, so a few may be wrong or incomplete.
- Document counts are rows in each publisher's own listing, not files checked one by one.
- Trend Micro's terms forbid automated access, so only one document was sampled instead of three. The scan
  still requested its standard paths, listing and terms page by script.
- Not checked: the Intevation provider index, which needs JavaScript; the HPE, Fortinet, Oracle and Dell
  terms; Oracle's and Dell's documents; and how many advisories per vendor are third-party bulletins.
