// Rows of the gold export files (see pipelines/sql/gold/ and api/src/ledger_api/models.py).

export interface Manifest {
	dataset: string;
	generated_at: string;
	schema_version: string;
	license: string;
	attribution: string;
	sources: {
		id: string;
		description: string;
		license: string;
		attribution: string | null;
		// How old the last good crawl may get. Null for curated files; absent in older exports.
		max_age_hours?: number | null;
	}[];
	files: {
		path: string;
		table: string;
		format: 'parquet' | 'csv' | 'json' | 'stix';
		rows: number;
		bytes: number;
		sha256: string;
		iceberg_snapshot_id: number | null;
	}[];
}

// A source's latest crawl and parse, and the last good ones (gold.source_status). `empty` is a
// run that finished but found nothing.
export type RunOutcome = 'succeeded' | 'partial' | 'empty' | 'failed';

export interface SourceStatus {
	source_id: string;
	last_crawl_at: string | null;
	last_crawl_status: RunOutcome | null;
	last_good_crawl_at: string | null;
	last_parse_at: string | null;
	last_parse_status: RunOutcome | null;
	last_good_parse_at: string | null;
	records: number | null;
}

export interface GroupSummary {
	vendor_group: 'security_vendors' | 'all_other_vendors';
	kev_count: number;
	ransomware_known: number;
	ransomware_share: number;
	recent_cves: number;
	median_days_to_kev: number | null;
	p25_days_to_kev: number | null;
	p75_days_to_kev: number | null;
	share_within_7_days: number | null;
	time_to_kev_published_since: string;
}

export interface Month {
	month: string;
	kev_added: number;
	security_vendor_kev_added: number;
	security_vendor_share: number;
}

export interface Vendor {
	slug: string;
	name: string;
	is_security_vendor: boolean;
	kev_count: number;
	kev_ransomware_known: number;
	kev_products: number;
	first_kev_date: string | null;
	last_kev_date: string | null;
}

export interface KevEntry {
	cve_id: string;
	vendor_slug: string;
	vendor_name: string;
	is_security_vendor: boolean;
	product_name: string;
	kev_date_added: string;
	kev_ransomware_use: 'known' | 'unknown' | null;
	published: string | null;
	days_to_kev: number | null;
	// Absent in exports built before records could be marked as disputed.
	disputed?: boolean;
	dispute_note?: string | null;
}

export interface VendorCveCount {
	slug: string;
	name: string;
	is_security_vendor: boolean;
	cpe_vendor: string;
	nvd_cve_count: number;
	nvd_kev_count: number;
	kev_share: number | null;
	counted_at: string;
}

export interface Incident {
	incident_id: string;
	organization_name: string;
	sec_cik: string;
	tickers: string | null;
	status: 'claimed' | 'reported' | 'confirmed';
	first_disclosed_on: string;
	last_filed_on: string;
	filings: number;
	material: boolean;
	confidence: number;
	source_url: string;
	// Absent in exports built before the third-party list existed.
	via_third_party?: boolean;
	third_party?: string | null;
	disputed?: boolean;
	dispute_note?: string | null;
}

export interface IncidentFiling {
	incident_id: string;
	filing_id: string;
	sec_cik: string;
	disclosed_on: string;
	sec_form: string;
	sec_item: string;
	sec_accession: string;
	source_url: string;
}

// Names other sources use for a company, and the curated vendor or SEC filer each resolves to
// (gold.entity_links). Breach-notice names are never in the export.
export interface EntityLink {
	name_kind: 'cna' | 'sec' | 'third-party';
	name: string;
	linked: boolean;
	target_type: 'vendor' | 'org' | null;
	target_key: string | null;
	target_name: string | null;
	rule: string | null;
	confidence: number;
}

// A vendor's CSAF advisories (gold.advisories) and, per KEV entry of a vendor that publishes
// them, the earliest covering advisory (gold.kev_vendor_advisories). Facts and links only.
export interface Advisory {
	vendor_slug: string;
	tracking_id: string;
	initial_release: string;
	current_release: string;
	cves: number;
	document_url: string;
}

export interface KevAdvisory {
	cve_id: string;
	vendor_slug: string;
	kev_date_added: string;
	advisory_tracking_id: string | null;
	advisory_released: string | null;
	advisory_url: string | null;
	days_advisory_before_kev: number | null;
}

export interface IncidentMonth {
	month: string;
	material: number;
	other: number;
}

export interface UnresolvedName {
	vendor_name: string;
	mentions: number;
	sources: string;
}

// What SSVC, CVSS and EPSS say about a set of KEV entries (gold.vendor_signals and
// gold.security_vendor_signals). Counts, each with the number it was measured over.
export interface Signals {
	kev_count: number;
	ssvc_assessed: number;
	automatable: number;
	total_impact: number;
	automatable_total: number;
	cvss_both_scored: number;
	cna_scored_lower: number;
	cna_scored_higher: number;
	epss_asked: number;
	epss_scored: number;
	epss_unscored: number;
	epss_under_10pct: number;
	median_epss_before_kev: number | null;
	median_days_reserved_before_published: number | null;
}

export interface VendorSignals extends Signals {
	slug: string;
	name: string;
	is_security_vendor: boolean;
}

export interface GroupSignals extends Signals {
	vendor_group: 'security_vendors' | 'all_other_vendors';
	automatable_total_share: number | null;
	cna_scored_lower_share: number | null;
	epss_unscored_share: number | null;
	epss_under_10pct_share: number | null;
}

// Breach notifications filed with the Washington Attorney General, aggregated
// (gold.breach_notice_yearly and gold.breach_notice_groups). No file names the notifiers.
export interface BreachNoticeStats {
	notices: number;
	ransomware: number;
	ransomware_share: number;
	discover_measured: number;
	median_days_to_discover: number | null;
	notify_measured: number;
	median_days_to_notify: number | null;
	share_notified_after_30_days: number | null;
	residents_affected: number | null;
	latest_notice_on: string;
}

export interface BreachNoticeYear extends BreachNoticeStats {
	year: number;
	cyberattacks: number;
}

export interface BreachNoticeGroup extends BreachNoticeStats {
	dimension: 'industry' | 'cause' | 'attack_type';
	label: string;
	first_notice_on: string;
}

// The public changelog of accepted corrections (gold.corrections_log).
export interface CorrectionLogEntry {
	correction_id: string;
	target_id: string;
	action: 'suppress' | 'amend' | 'dispute';
	amend_field: string | null;
	reason: string;
	decided_at: string;
	request_ref: string;
	public_note: string | null;
}
