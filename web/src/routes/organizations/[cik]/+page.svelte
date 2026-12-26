<script lang="ts">
	import Disputed from '#lib/Disputed.svelte';
	import { REPO_URL, count, date } from '#lib/format.ts';

	let { data } = $props();
	const edgar = $derived(
		`https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${data.cik}&type=8-K`
	);
	const itemLabel = (item: string) =>
		item === '1.05' ? 'Item 1.05, material' : item === '8.01' ? 'Item 8.01' : `Item ${item}`;
</script>

<svelte:head>
	<title>{data.name} · Compromise Ledger</title>
	<!-- Organization pages are not indexed by search engines at first (roadmap, 2026-11-15). -->
	<meta name="robots" content="noindex" />
</svelte:head>

<p class="small muted"><a href="/incidents">Incidents</a></p>
<h1>{data.name}</h1>
<p class="muted">
	{#if data.tickers.length}{data.tickers.join(', ')}{' · '}{/if}SEC CIK {data.cik} ·
	<a href={edgar}>8-K filings on EDGAR</a>
</p>

<p class="lede">
	{data.name} disclosed <strong>{count(data.incidents.length)}</strong>
	{data.incidents.length === 1 ? 'cybersecurity incident' : 'cybersecurity incidents'} to the SEC.
	{#if data.vendor}It is also a software vendor:
		<a href={`/vendors/${data.vendor.slug}`}>{data.vendor.name}</a>{#if data.vendor.kev_count}, with
			{count(data.vendor.kev_count)} entries in CISA's Known Exploited Vulnerabilities catalog{/if}.{/if}
</p>

{#each data.incidents as incident (incident.incident_id)}
	<section class="card incident">
		<h2>
			Disclosed {date(incident.first_disclosed_on)}
			{#if incident.material}<span class="security tag">material</span>{/if}
			<Disputed record={incident} />
		</h2>
		<p>
			Status: <strong>{incident.status}</strong>, by the company's own filing.
			{#if incident.via_third_party}It happened at {#if incident.thirdPartyHref}<a
						href={incident.thirdPartyHref}>{incident.third_party}</a
					>{:else}{incident.third_party ?? 'a vendor or service provider'}{/if}, which held the company's or its customers' data, not in systems the company runs.{/if}
		</p>
		{#if incident.disputed}
			<p>
				<strong>Disputed:</strong> {incident.dispute_note} The record stays published while the request
				is reviewed.
			</p>
		{/if}
		<div class="table-wrap">
			<table>
				<thead>
					<tr>
						<th>Filed</th>
						<th>Form</th>
						<th>Item</th>
						<th>Filing</th>
					</tr>
				</thead>
				<tbody>
					{#each incident.filingRows as filing (filing.filing_id)}
						<tr>
							<td>{date(filing.disclosed_on)}</td>
							<td>{filing.sec_form}</td>
							<td>{itemLabel(filing.sec_item)}</td>
							<td><a href={filing.source_url}>{filing.sec_accession}</a></td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
		<p class="small muted">Incident ID <code>{incident.incident_id}</code></p>
	</section>
{/each}

{#if data.namedIn.length}
	<h2>Named in other companies' incidents</h2>
	<ul>
		{#each data.namedIn as other (other.incident_id)}
			<li>
				<a href={`/organizations/${other.sec_cik}`}>{other.organization_name}</a> named {data.name} as
				the third party in an incident disclosed {date(other.first_disclosed_on)}.
				<Disputed record={other} />
			</li>
		{/each}
	</ul>
{/if}

<h2>Sources</h2>
<p class="small muted">
	Each incident is built from the company's own Form 8-K filings, found through EDGAR full-text
	search; later filings about the same incident are grouped with it. Filed under Item 1.05 means the
	company judged the incident material; Item 8.01 filings are found by the phrases companies use to
	disclose an incident. A company is shown as a vendor only when its SEC name matches the curated
	vendor list at confidence {data.minLinkConfidence} or above. <a href="/method">How this is measured</a>. To correct this
	page, quote the incident ID and follow the
	<a href={`${REPO_URL}/blob/main/CORRECTIONS.md`}>corrections process</a>.
</p>

<style>
	.incident {
		margin: 1rem 0;
	}
	.incident h2 {
		margin-top: 0;
		font-size: 1.1rem;
	}
	.tag {
		margin-left: 0.5rem;
		font-size: 0.8rem;
		font-weight: 400;
	}
</style>
