<script lang="ts">
	import { NVD_NOTICE, REPO_URL, bytes, count, date } from '#lib/format.ts';
	import type { Manifest } from '#lib/types.ts';

	let { data } = $props();

	const DESCRIPTIONS: Record<string, string> = {
		'stix.bundle':
			'For threat-intelligence tools: vulnerabilities, vendors, products, SEC filers and incidents as one STIX 2.1 bundle.',
		'stix.versions':
			'The same objects as the TAXII feed serves them: when each version was added, and which are withdrawn.',
		'gold.kev_vendor_products': 'One row per KEV entry and affected vendor product. Start here.',
		'gold.vulnerabilities':
			'One row per CVE, merging CISA KEV, NVD, the CVE List (assigner, SSVC) and EPSS before listing.',
		'gold.vendors': 'Each curated vendor, whether it is a security vendor, and its KEV totals.',
		'gold.security_vendor_summary': 'Security vendors vs everyone else: the headline numbers.',
		'gold.security_vendor_kev_monthly': 'KEV additions per month, and how many are security vendors’.',
		'gold.unresolved_vendor_names': 'Source vendor names that match no curated vendor.',
		'gold.vendor_cve_counts':
			'Per curated vendor: CVEs in NVD, how many reached KEV, and the share.',
		'gold.corrections_log': 'Accepted corrections: which record changed, how, why, and when.',
		'gold.source_status':
			'Per source: the latest crawl and parse, the last good ones, and the records they gave.',
		'gold.incidents': 'Cybersecurity incidents disclosed in SEC 8-K filings, one row per incident.',
		'gold.incident_filings': 'Each 8-K filing behind the incidents, with its provenance.',
		'gold.vendor_signals':
			'Per vendor with KEV entries: SSVC, CNA against NVD scoring, and EPSS before listing.',
		'gold.security_vendor_signals': 'The same signals, security vendors vs everyone else.',
		'gold.breach_notice_yearly':
			'Washington breach notifications per year: causes, time to discover and to notify.',
		'gold.breach_notice_groups': 'The same measures by industry, cause, and kind of attack.',
		'gold.entity_links':
			'Names other sources use (CVE assigners, SEC filers, third parties) and the vendor or filer each resolves to.',
		'gold.entity_resolution_summary':
			'Per source: names seen, resolved, unresolved, and distinct entities.',
		'gold.breach_notifier_summary':
			'Counts only: organizations behind the breach notices, repeat notifiers, and overlap with SEC filers.'
	};

	const TITLES: Record<string, string> = {
		'stix.bundle': 'STIX 2.1 bundle',
		'stix.versions': 'STIX object versions'
	};

	type File = Manifest['files'][number];
	const tables = $derived(
		Object.entries(
			data.manifest.files.reduce<Record<string, File[]>>((acc, file) => {
				(acc[file.table] ??= []).push(file);
				return acc;
			}, {})
		)
	);
</script>

<svelte:head>
	<title>Data downloads · Compromise Ledger</title>
</svelte:head>

<h1>Data</h1>
<p class="lede">
	Every number on this site comes from these files. They are rebuilt daily; this export was
	generated {date(data.manifest.generated_at)} (schema {data.manifest.schema_version}).
</p>

<p>
	<a href="/files/datasets.json">datasets.json</a> lists every file with its row count, full SHA-256
	checksum, and Iceberg snapshot. Verify a download with <code>shasum -a 256 &lt;file&gt;</code>
	against it; the table below shows the first characters.
</p>

<p>
	Threat-intelligence tools can subscribe to the TAXII 2.1 feed at <code>/taxii2/</code> instead
	(<a href="{REPO_URL}/blob/main/docs/STIX.md#taxii-21-feed">how to subscribe</a>).
</p>

{#each tables as [table, files] (table)}
	<section class="card dataset">
		<h2>{TITLES[table] ?? table.replace('gold.', '')}</h2>
		<p class="muted">{DESCRIPTIONS[table] ?? ''}
			{count(files[0]?.rows ?? 0)}
			{table.startsWith('stix.') ? 'objects' : 'rows'}.</p>
		<div class="table-wrap">
			<table>
				<thead>
					<tr><th>File</th><th class="num">Size</th><th>SHA-256</th></tr>
				</thead>
				<tbody>
					{#each files as file (file.path)}
						<tr>
							<td><a href={`/files/${file.path}`} download>{file.path}</a></td>
							<td class="num">{bytes(file.bytes)}</td>
							<td><code title={file.sha256}>{file.sha256.slice(0, 12)}…</code></td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	</section>
{/each}

<h2>Licenses and attribution</h2>
<p>{data.manifest.attribution}</p>
<div class="table-wrap">
	<table>
		<thead><tr><th>Source</th><th>License</th><th>Notice</th></tr></thead>
		<tbody>
			{#each data.manifest.sources as source (source.id)}
				<tr>
					<td>{source.description}</td>
					<td><code>{source.license}</code></td>
					<td>{source.attribution ?? '—'}</td>
				</tr>
			{/each}
		</tbody>
	</table>
</div>
<p class="small muted">{NVD_NOTICE}</p>

<h2>Unresolved vendor names</h2>
<p>
	Vendor names from the sources that match no curated vendor. Their entries count toward totals
	but not toward any vendor.
</p>
<ul>
	{#each data.unresolved as name (name.vendor_name)}
		<li>{name.vendor_name} ({name.mentions} {name.mentions === 1 ? 'entry' : 'entries'})</li>
	{/each}
</ul>

<style>
	.dataset {
		margin: 1rem 0;
	}
	.dataset h2 {
		margin-top: 0;
	}
</style>
