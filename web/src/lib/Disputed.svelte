<script lang="ts">
	// Marks a contested record. It stays published while the request is reviewed (CORRECTIONS.md).
	let { record }: { record: { disputed?: boolean } } = $props();
</script>

{#if record.disputed}<span class="disputed">disputed</span>{/if}

<style>
	.disputed {
		margin-left: 0.4rem;
		padding: 0 0.35rem;
		border: 1px solid currentColor;
		border-radius: 0.25rem;
		color: var(--security);
		font-size: 0.75rem;
		font-weight: 600;
		white-space: nowrap;
	}
</style>
