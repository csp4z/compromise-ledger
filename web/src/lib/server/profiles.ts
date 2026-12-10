// Joins for the vendor and organization profile pages, all at build time from the gold export.
import {
	advisories,
	cveCounts,
	entityLinks,
	incidentFilings,
	incidents,
	kevAdvisories,
	kevEntries,
	vendorSignals,
	vendors
} from '#lib/server/gold.ts';
import type { Incident, Vendor } from '#lib/types.ts';

// A company is shown as a vendor (and the reverse) only when its name matched at this
// confidence or above. Every rule allowed for SEC and third-party names scores 85 or more; the
// weaker prefix (75) and core-name (80) rules are left out if they are ever extended to them.
export const MIN_LINK_CONFIDENCE = 85;

const strongLinks = () =>
	entityLinks().filter((l) => l.linked && l.confidence >= MIN_LINK_CONFIDENCE);

const newestFirst = (a: Incident, b: Incident) =>
	b.first_disclosed_on.localeCompare(a.first_disclosed_on) || a.incident_id.localeCompare(b.incident_id);

/** Each SEC filer's CIK, by its name as EDGAR gives it in the incidents. */
function cikByName(rows: Incident[]): Map<string, string> {
	const byName = new Map<string, string>();
	for (const incident of rows) byName.set(incident.organization_name, incident.sec_cik);
	return byName;
}

/** The vendor slug each SEC filer is, by CIK, for filers whose name matched a vendor. */
export function vendorByCik(): Map<string, string> {
	const cikOf = cikByName(incidents());
	const out = new Map<string, string>();
	for (const link of strongLinks()) {
		const cik = cikOf.get(link.name);
		if (link.name_kind === 'sec' && link.target_type === 'vendor' && cik && link.target_key)
			out.set(cik, link.target_key);
	}
	return out;
}

/** The profile page of the vendor or SEC filer a third party's name matched, if any. */
function thirdPartyHref(name: string | null | undefined): string | null {
	const link = strongLinks().find((l) => l.name_kind === 'third-party' && l.name === name);
	if (!link?.target_key) return null;
	if (link.target_type === 'org')
		return organizationCiks().has(link.target_key) ? `/organizations/${link.target_key}` : null;
	return `/vendors/${link.target_key}`;
}

/** Incidents whose filing names the given vendor or SEC filer as the third party. */
function namedAsThirdParty(target: 'vendor' | 'org', key: string): Incident[] {
	const names = new Set(
		strongLinks()
			.filter((l) => l.name_kind === 'third-party' && l.target_type === target && l.target_key === key)
			.map((l) => l.name)
	);
	return incidents()
		.filter((i) => i.third_party && names.has(i.third_party))
		.sort(newestFirst);
}

const organizationCiks = () => new Set(incidents().map((i) => i.sec_cik));

/** Vendors that get a page: any with KEV entries or a CVE count, or that an incident links to. */
export function profiledVendors(): Vendor[] {
	const linked = new Set([...vendorByCik().values(), ...cveCounts().map((c) => c.slug)]);
	for (const link of strongLinks())
		if (link.name_kind === 'third-party' && link.target_type === 'vendor' && link.target_key)
			linked.add(link.target_key);
	return vendors().filter((v) => v.kev_count > 0 || linked.has(v.slug));
}

export const organizationEntries = () => [...organizationCiks()].sort().map((cik) => ({ cik }));
export const vendorEntries = () => profiledVendors().map((v) => ({ slug: v.slug }));

/** What the vendor's own CSAF advisories say about its KEV entries, or null if it publishes none. */
function advisorySummary(slug: string) {
	const own = advisories().filter((a) => a.vendor_slug === slug);
	if (!own.length) return null;
	const kev = kevAdvisories().filter((k) => k.vendor_slug === slug);
	const timed = kev
		.map((k) => k.days_advisory_before_kev)
		.filter((d): d is number => d !== null)
		.sort((a, b) => a - b);
	const median = timed.length
		? (timed[Math.floor((timed.length - 1) / 2)]! + timed[Math.ceil((timed.length - 1) / 2)]!) / 2
		: null;
	return {
		count: own.length,
		first: own.reduce((min, a) => (a.initial_release < min ? a.initial_release : min), own[0]!.initial_release),
		kevCovered: timed.length,
		kevTotal: kev.length,
		before: timed.filter((d) => d > 0).length,
		sameDay: timed.filter((d) => d === 0).length,
		after: timed.filter((d) => d < 0).length,
		medianDaysBefore: median,
		byCve: Object.fromEntries(kev.map((k) => [k.cve_id, k]))
	};
}

export function vendorProfile(slug: string) {
	const vendor = vendors().find((v) => v.slug === slug);
	if (!vendor) return null;
	const filers = [...vendorByCik()].filter(([, s]) => s === slug).map(([cik]) => cik);
	const own = incidents();
	return {
		vendor,
		entries: kevEntries().filter((k) => k.vendor_slug === slug),
		cveCount: cveCounts().find((c) => c.slug === slug) ?? null,
		signals: vendorSignals().find((s) => s.slug === slug) ?? null,
		cnaNames: entityLinks()
			.filter((l) => l.name_kind === 'cna' && l.target_type === 'vendor' && l.target_key === slug)
			.map((l) => l.name)
			.sort((a, b) => a.localeCompare(b)),
		filers: filers.map((cik) => ({
			cik,
			name: own.find((i) => i.sec_cik === cik)?.organization_name ?? cik,
			incidents: own.filter((i) => i.sec_cik === cik).length
		})),
		namedIn: namedAsThirdParty('vendor', slug),
		advisories: advisorySummary(slug)
	};
}

export function organizationProfile(cik: string) {
	const own = incidents()
		.filter((i) => i.sec_cik === cik)
		.sort(newestFirst);
	const latest = own[0];
	if (!latest) return null;
	const filings = incidentFilings().filter((f) => f.sec_cik === cik);
	const slug = vendorByCik().get(cik);
	return {
		cik,
		name: latest.organization_name,
		tickers: latest.tickers?.split(';') ?? [],
		incidents: own.map((incident) => ({
			...incident,
			thirdPartyHref: thirdPartyHref(incident.third_party),
			filingRows: filings
				.filter((f) => f.incident_id === incident.incident_id)
				.sort((a, b) => a.disclosed_on.localeCompare(b.disclosed_on) || a.sec_accession.localeCompare(b.sec_accession))
		})),
		vendor: slug ? (vendors().find((v) => v.slug === slug) ?? null) : null,
		namedIn: namedAsThirdParty('org', cik),
		minLinkConfidence: MIN_LINK_CONFIDENCE
	};
}
