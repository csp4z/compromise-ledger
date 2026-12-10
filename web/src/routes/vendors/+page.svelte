<script lang="ts">
	import { count, date } from '#lib/format.ts';

	let { data } = $props();
	const security = $derived(data.vendors.filter((v) => v.is_security_vendor).length);
</script>

<svelte:head>
	<title>Vendors · Compromise Ledger</title>
	<meta
		name="description"
		content="Every curated vendor with products in CISA's Known Exploited Vulnerabilities catalog, with a profile page for each."
	/>
</svelte:head>

<h1>Vendors</h1>
<p class="lede">
	{count(data.vendors.length)} vendors have products in CISA's Known Exploited Vulnerabilities catalog
	or are linked to a company's incident; <strong class="security">{count(security)}</strong> are security
	vendors. Each name leads to its profile.
</p>

<div class="table-wrap">
	<table>
		<thead>
			<tr>
				<th>Vendor</th>
				<th class="num">KEV entries</th>
				<th class="num">Known ransomware use</th>
				<th class="num">Products</th>
				<th>Most recent</th>
			</tr>
		</thead>
		<tbody>
			{#each data.vendors as vendor (vendor.slug)}
				<tr>
					<td>
						<a href={`/vendors/${vendor.slug}`}>{vendor.name}</a>{#if vendor.is_security_vendor}<span
								class="security tag">security</span
							>{/if}
					</td>
					<td class="num">{vendor.kev_count}</td>
					<td class="num">{vendor.kev_ransomware_known}</td>
					<td class="num">{vendor.kev_products}</td>
					<td>{date(vendor.last_kev_date)}</td>
				</tr>
			{/each}
		</tbody>
	</table>
</div>
<p class="small muted">
	Vendors are curated, and a vendor counts as a security vendor when security is its primary
	business. <a href="/method">How this is measured</a>.
</p>

<style>
	.tag {
		margin-left: 0.4rem;
		font-size: 0.75rem;
	}
</style>
