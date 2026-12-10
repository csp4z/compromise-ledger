<script lang="ts">
	import { REPO_URL, count, date, days, nvdUrl, percent } from '#lib/format.ts';

	let { data } = $props();
	const vendor = $derived(data.vendor);
	const products = $derived.by(() => {
		const cves = new Map<string, Set<string>>();
		for (const e of data.entries) cves.set(e.product_name, (cves.get(e.product_name) ?? new Set()).add(e.cve_id));
		return [...cves]
			.map(([name, ids]) => ({ name, count: ids.size }))
			.sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
	});
	const signals = $derived(data.signals);
</script>

<svelte:head>
	<title>{vendor.name} · Compromise Ledger</title>
	<meta
		name="description"
		content={`${vendor.name}: ${vendor.kev_count} entries in CISA's Known Exploited Vulnerabilities catalog, with the products, dates, and sources.`}
	/>
</svelte:head>

<p class="small muted"><a href="/vendors">Vendors</a></p>
<h1>
	{vendor.name}{#if vendor.is_security_vendor}<span class="security tag">security vendor</span>{/if}
</h1>

{#if vendor.kev_count}
	<p class="lede">
		<strong class:security={vendor.is_security_vendor}>{count(vendor.kev_count)}</strong>
		{vendor.kev_count === 1 ? 'vulnerability' : 'vulnerabilities'} in {count(vendor.kev_products)}
		{vendor.kev_products === 1 ? 'product' : 'products'} listed in CISA's Known Exploited
		Vulnerabilities catalog, from {date(vendor.first_kev_date)} to {date(vendor.last_kev_date)};
		{count(vendor.kev_ransomware_known)} known to be used by ransomware.
	</p>
{:else}
	<p class="lede">No products of {vendor.name} are in CISA's Known Exploited Vulnerabilities catalog.</p>
{/if}

{#if data.filers.length || data.namedIn.length}
	<h2>Incidents</h2>
	<ul>
		{#each data.filers as filer (filer.cik)}
			<li>
				{vendor.name} files with the SEC as
				<a href={`/organizations/${filer.cik}`}>{filer.name}</a>, which disclosed
				{filer.incidents}
				{filer.incidents === 1 ? 'cybersecurity incident' : 'cybersecurity incidents'}.
			</li>
		{/each}
		{#each data.namedIn as incident (incident.incident_id)}
			<li>
				Named as the third party in the incident
				<a href={`/organizations/${incident.sec_cik}`}>{incident.organization_name}</a> disclosed on
				{date(incident.first_disclosed_on)}.
			</li>
		{/each}
	</ul>
{/if}

{#if vendor.kev_count}
	<section class="tiles" aria-label="Measures for this vendor">
		{#if data.cveCount}
			<div class="card tile">
				<div class="value">{percent(data.cveCount.kev_share, 1)}</div>
				<div>of its CVEs in NVD are in KEV</div>
				<div class="versus">
					{count(data.cveCount.nvd_kev_count)} of {count(data.cveCount.nvd_cve_count)}, counted
					{date(data.cveCount.counted_at)}
				</div>
			</div>
		{/if}
		{#if signals?.ssvc_assessed}
			<div class="card tile">
				<div class="value">{signals.automatable_total} of {signals.ssvc_assessed}</div>
				<div>can be exploited automatically and give total control (CISA's SSVC assessment)</div>
			</div>
		{/if}
		{#if signals?.epss_asked}
			<div class="card tile">
				<div class="value">{signals.epss_unscored} of {signals.epss_asked}</div>
				<div>had no exploit-prediction score (EPSS) the day before listing</div>
				<div class="versus">
					{signals.epss_under_10pct} of the {signals.epss_scored} scored were under 10%
				</div>
			</div>
		{/if}
	</section>
	<p class="small muted">
		More KEV entries do not mean a vendor is less secure: widely deployed products attract more
		attackers, and vendors differ in how they disclose.
		{#if vendor.kev_count < 4}With so few entries, these counts are anecdotes, not trends.{/if}
		<a href="/method">How this is measured</a>.
	</p>

	{#if data.advisories}
		{@const adv = data.advisories}
		<h2>The vendor's own advisories</h2>
		<p>
			{vendor.name} publishes {count(adv.count)} machine-readable security advisories (CSAF), the
			earliest from {date(adv.first)}. They cover {adv.kevCovered} of its {adv.kevTotal} KEV
			entries{#if adv.kevCovered}: the advisory came before CISA's listing for {adv.before}, on
			the same day for {adv.sameDay}, and after it for {adv.after}{#if adv.medianDaysBefore !== null},
				a median of {days(adv.medianDaysBefore)} before{/if}{/if}.
		</p>
		<p class="small muted">
			An entry with no advisory here may still have one on the vendor's website: only the CSAF
			documents are counted. Days run from the advisory's first release to the day CISA listed the
			flaw. Only the advisories' facts and links are kept, never their text.
		</p>
	{/if}

	<h2>Products</h2>
	<p>
		{#each products as product, i (product.name)}{product.name} ({product.count}){i < products.length - 1
				? ', '
				: '.'}{/each}
	</p>

	<h2>KEV entries</h2>
	<div class="table-wrap">
		<table>
			<thead>
				<tr>
					<th>Added</th>
					<th>CVE</th>
					<th>Product</th>
					<th>Ransomware</th>
					<th class="num">Days from publication</th>
					{#if data.advisories}<th>Vendor advisory</th>{/if}
				</tr>
			</thead>
			<tbody>
				{#each data.entries as entry (`${entry.cve_id}-${entry.product_name}`)}
					<tr>
						<td>{date(entry.kev_date_added)}</td>
						<td><a href={nvdUrl(entry.cve_id)}>{entry.cve_id}</a></td>
						<td>{entry.product_name}</td>
						<td>{entry.kev_ransomware_use === 'known' ? 'Known' : '—'}</td>
						<td class="num">{entry.days_to_kev ?? '—'}</td>
						{#if data.advisories}
							{@const adv = data.advisories.byCve[entry.cve_id]}
							<td>
								{#if adv?.advisory_url}<a href={adv.advisory_url}>{adv.advisory_tracking_id}</a>
									<span class="muted">{date(adv.advisory_released)}</span>{:else}—{/if}
							</td>
						{/if}
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
{/if}

<h2>Sources</h2>
<p class="small muted">
	KEV entries come from CISA's catalog and publication dates from NVD; the vendor list is curated
	in the project's seed data, where its security-vendor call cites a source.
	{#if data.cnaNames.length}In CVE records, the organization that assigns this vendor's CVEs goes by
		{data.cnaNames.join(', ')}.{/if}
	Every row is in the <a href="/data">downloads</a> with its source and crawl time. To correct this
	page, quote the vendor ID <code>{vendor.slug}</code> and follow the
	<a href={`${REPO_URL}/blob/main/CORRECTIONS.md`}>corrections process</a>.
</p>

<style>
	.tag {
		margin-left: 0.6rem;
		font-size: 0.85rem;
		font-weight: 400;
		vertical-align: middle;
	}
</style>
