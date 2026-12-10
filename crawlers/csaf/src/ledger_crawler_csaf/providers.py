"""CSAF providers crawled, each a curated vendor whose terms were checked (ADR 0009).

Add a provider only after reading its website terms and robots.txt, and record what they say
here. Checked 2026-12-10:

- Palo Alto Networks: robots.txt allows ``/.well-known/csaf/``; documents are TLP:CLEAR. The
  website terms forbid reproducing site content, and the project publishes only facts and a
  link. Their ban on crawling and bots is part of the Community forum rules.
- Not crawled: Trend Micro publishes CSAF, but its website terms forbid access "via any
  automatic device, process or means of access such as a robot or spider".
"""

from dataclasses import dataclass

from httpx import URL


@dataclass(frozen=True, slots=True)
class Provider:
    vendor_slug: str  # the curated vendor (data/seeds/vendors.csv)
    metadata_url: str  # its provider-metadata.json

    @property
    def host(self) -> str:
        return URL(self.metadata_url).host


PROVIDERS: tuple[Provider, ...] = (
    Provider(
        vendor_slug="palo-alto-networks",
        metadata_url="https://security.paloaltonetworks.com/.well-known/csaf/provider-metadata.json",
    ),
)


def provider_for(url: str) -> Provider | None:
    """The provider a fetched URL belongs to, by host."""
    host = URL(url).host
    return next((p for p in PROVIDERS if p.host == host), None)
