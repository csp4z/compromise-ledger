<script lang="ts">
	// The short form of CORRECTIONS.md, which is the full policy: keep the two in step.
	import { CONTACT_EMAIL, REPO_URL, date } from '#lib/format.ts';
	import type { CorrectionLogEntry } from '#lib/types.ts';

	let { data } = $props();

	const ACTIONS: Record<CorrectionLogEntry['action'], string> = {
		suppress: 'Removed',
		amend: 'Corrected',
		dispute: 'Marked as disputed'
	};
	const issue = (ref: string) => ref.match(/^github#(\d+)$/)?.[1];
</script>

<svelte:head>
	<title>Request a correction · Compromise Ledger</title>
	<meta
		name="description"
		content="How to correct, dispute, or remove a record in Compromise Ledger, by email or on GitHub, and every correction made so far."
	/>
</svelte:head>

<h1>Request a correction</h1>
<p class="lede">
	This dataset names real organizations. If a record about yours, or any other, is wrong, ask for it
	to be corrected. Anyone can ask, and you don't need an account.
</p>

<h2>How to ask</h2>
<div class="routes">
	<section class="card">
		<h3>By email</h3>
		<p>
			Write to <a href={`mailto:${CONTACT_EMAIL}?subject=Correction%20request`}>{CONTACT_EMAIL}</a>.
			Your message and your name are not published. The public log refers to your request only by a
			case number.
		</p>
	</section>
	<section class="card">
		<h3>On GitHub</h3>
		<p>
			Fill in the <a href={`${REPO_URL}/issues/new?template=correction.yml`}>correction form</a>. It
			needs a GitHub account, and everyone can read the request and the replies.
		</p>
	</section>
</div>
<p>Either way, include:</p>
<ul>
	<li>the address of the page, or the record's ID;</li>
	<li>what is wrong;</li>
	<li>a link to something that supports the change, if you have one.</li>
</ul>
<p>Please don't send leaked data, passwords, or personal information about other people.</p>

<h2>What you can ask for</h2>
<ul>
	<li>
		<strong>A correction:</strong> a fact is wrong, such as a date, a company or product name, or
		which vendor a flaw belongs to.
	</li>
	<li>
		<strong>A status change:</strong> the record should be marked as disputed, or its source has
		confirmed or withdrawn it.
	</li>
	<li>
		<strong>A removal:</strong> the record should not be published, for example because it identifies
		a person rather than an organization, or its source was withdrawn.
	</li>
</ul>

<h2>What happens next</h2>
<ol>
	<li>You get a reply within 5 business days.</li>
	<li>
		The request is decided within 14 days: accepted, partly accepted, or declined with the reasons.
	</li>
	<li>An accepted change is published within 2 days of the decision.</li>
</ol>
<p>
	These are targets. While a request about a government or regulatory record (CISA, NVD, SEC) is
	reviewed, the record stays visible, marked as disputed.
</p>

<h2>What can't be changed here</h2>
<ul>
	<li>
		Accurate facts from official public records, such as a company's own SEC filing, are not removed
		only because they are unflattering. How they are presented can be corrected.
	</li>
	<li>
		The original sources. To change an SEC filing or a CISA entry, contact the filer or the agency.
	</li>
</ul>

<h2>Corrections so far</h2>
{#if data.log.length}
	<div class="table-wrap">
		<table>
			<thead>
				<tr>
					<th>Decided</th>
					<th>Change</th>
					<th>Reason</th>
					<th>Note</th>
					<th>Record</th>
					<th>Request</th>
				</tr>
			</thead>
			<tbody>
				{#each data.log as entry (entry.correction_id)}
					{@const number = issue(entry.request_ref)}
					<tr>
						<td>{date(entry.decided_at)}</td>
						<td>
							{ACTIONS[entry.action] ?? entry.action}{#if entry.amend_field}: <code
									>{entry.amend_field}</code
								>{/if}
						</td>
						<td>{entry.reason.replaceAll('-', ' ')}</td>
						<td class="note">{entry.public_note ?? '—'}</td>
						<td><code>{entry.target_id}</code></td>
						<td>
							{#if number}<a href={`${REPO_URL}/issues/${number}`}>#{number}</a>{:else}{entry.request_ref.replace('private#', 'Case ')}{/if}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
	<p class="small muted">
		The same list is in <a href="/files/corrections_log.csv" download>corrections_log.csv</a>. Removed
		content is never repeated.
	</p>
{:else}
	<p>None yet. Each change will be listed here, without repeating what was removed.</p>
{/if}

<p class="small muted">
	The full policy: <a href={`${REPO_URL}/blob/main/CORRECTIONS.md`}>corrections process</a> and
	<a href={`${REPO_URL}/blob/main/docs/DATA_POLICY.md`}>data policy</a>.
</p>

<style>
	.routes {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(18rem, 100%), 1fr));
		gap: 0.75rem;
		margin: 1rem 0;
	}
	.routes h3 {
		margin: 0;
		font-size: 1.05rem;
	}
	.routes p {
		margin: 0.5rem 0 0;
	}
	.note {
		min-width: 14rem;
	}
</style>
