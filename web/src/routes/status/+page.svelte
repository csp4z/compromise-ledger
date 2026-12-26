<script lang="ts">
	import { onMount } from 'svelte';
	import { REPO_URL, count, dateTime } from '#lib/format.ts';
	import { ago, hoursSince, problemOf, stateOf, type State } from '#lib/status.ts';

	let { data } = $props();

	// The daily job builds this page, so it can't report that the job itself stopped. The reader's
	// browser can: it works out ages from its own clock. Without scripts, they are as of the build.
	let clock = $state<number | null>(null);
	const now = $derived(clock ?? Date.parse(data.generatedAt));
	onMount(() => {
		clock = Date.now();
		const timer = setInterval(() => (clock = Date.now()), 60_000);
		return () => clearInterval(timer);
	});

	// A daily job, plus the same slack the sources get.
	const JOB_LIMIT_HOURS = 36;
	const overdue = $derived(hoursSince(data.generatedAt, now) > JOB_LIMIT_HOURS);

	const LABELS: Record<State, { mark: string; text: string }> = {
		current: { mark: '✓', text: 'Up to date' },
		partial: { mark: '!', text: 'Partly updated' },
		failed: { mark: '!', text: 'Latest update failed' },
		stale: { mark: '✕', text: 'Out of date' },
		none: { mark: '✕', text: 'No data yet' }
	};

	const rows = $derived(
		data.sources
			.map((row) => ({ ...row, state: stateOf(row, row.maxAgeHours, now) }))
			// Problems first; otherwise by source ID, as exported.
			.sort((a, b) => Number(a.state === 'current') - Number(b.state === 'current'))
	);
	const current = $derived(rows.filter((r) => r.state === 'current').length);
</script>

<svelte:head>
	<title>Source status · Compromise Ledger</title>
	<meta
		name="description"
		content="When each source behind Compromise Ledger was last collected, and whether it worked."
	/>
</svelte:head>

<h1>Source status</h1>
<p class="lede">
	Sources are collected once a day. If one fails, the site keeps that source’s last good data until
	it works again.
</p>

{#if overdue}
	<p class="card notice" role="status">
		<strong>The daily update is overdue.</strong> The site was last updated
		{ago(data.generatedAt, now)}, so everything below may be out of date.
	</p>
{/if}

{#if rows.length}
	<p>
		<strong>{current} of {rows.length} sources are up to date.</strong> Last site update:
		<time datetime={data.generatedAt}>{dateTime(data.generatedAt)}</time>
		{#if clock !== null}({ago(data.generatedAt, now)}){/if}
	</p>
	<noscript><p>Without JavaScript, the statuses below are as of that update, not as of now.</p></noscript>

	<ul class="sources">
		{#each rows as row (row.source_id)}
			{@const label = LABELS[row.state]}
			{@const problem = problemOf(row)}
			<li class="card">
				<div class="head">
					<h2>{row.name}</h2>
					<span class="state {row.state}"><span aria-hidden="true">{label.mark}</span> {label.text}</span>
				</div>
				<code>{row.source_id}</code>
				{#if problem}<p>{problem}</p>{/if}
				<dl>
					<div>
						<dt>Last good download</dt>
						<dd>
							{#if row.last_good_crawl_at}
								<time datetime={row.last_good_crawl_at}>{dateTime(row.last_good_crawl_at)}</time>
								{#if clock !== null}<span class="muted">{ago(row.last_good_crawl_at, now)}</span>{/if}
							{:else}None yet{/if}
						</dd>
					</div>
					{#if row.last_crawl_at && row.last_crawl_at !== row.last_good_crawl_at}
						<div>
							<dt>Latest attempt</dt>
							<dd><time datetime={row.last_crawl_at}>{dateTime(row.last_crawl_at)}</time></dd>
						</div>
					{/if}
					<div>
						<dt>Records read</dt>
						<dd>{row.records === null ? '—' : count(row.records)}</dd>
					</div>
				</dl>
			</li>
		{/each}
	</ul>

	<p class="small muted">
		A source is out of date when its last good download is older than its limit, usually 36 hours.
		This page covers the sources only, not whether the site or API is up. The same facts are in
		<a href="/files/source_status.csv" download>source_status.csv</a>. Something looks wrong?
		<a href="{REPO_URL}/issues">Open an issue</a>.
	</p>
{:else}
	<p>Source status will appear after the next daily update.</p>
{/if}

<style>
	.sources {
		list-style: none;
		margin: 1.5rem 0;
		padding: 0;
		display: grid;
		gap: 0.75rem;
	}
	.head {
		display: flex;
		flex-wrap: wrap;
		gap: 0.25rem 1rem;
		align-items: baseline;
		justify-content: space-between;
	}
	h2 {
		font-size: 1.05rem;
		margin: 0;
	}
	.sources p {
		margin: 0.5rem 0 0;
	}
	.state {
		font-weight: 600;
		white-space: nowrap;
	}
	.partial,
	.failed,
	.stale,
	.none {
		color: var(--security);
	}
	.notice {
		border-color: var(--security);
	}
	dl {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem 2.5rem;
		margin: 0.75rem 0 0;
	}
	dt {
		color: var(--muted);
		font-size: 0.85rem;
	}
	dd {
		margin: 0;
		font-variant-numeric: tabular-nums;
	}
</style>
