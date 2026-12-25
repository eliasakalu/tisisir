<script lang="ts">
	import Tag from './Tag.svelte';
	import { ago } from '#lib/words.ts';
	import type { TraceRow } from '#lib/types.ts';
	let { rows }: { rows: TraceRow[] } = $props();
</script>

<ul class="lines">
	{#each rows as r (r.id)}
		<li>
			<a href="/requests/{r.id}">
				<span class="split"><strong>{r.step}{r.practice ? ' (practice)' : ''}</strong><Tag tone={r.ok ? 'done' : 'bad'}>{r.ok ? 'Passed' : r.error}</Tag></span>
				<span class="split small soft"><span>{r.title ? r.title + (r.more ? `, and ${r.more} more` : '') : 'No problems found'}</span><span>{ago(r.at)}</span></span>
			</a>
		</li>
	{/each}
</ul>

<style>
	a { display: grid; gap: 4px; text-decoration: none; color: inherit; }
	a:hover strong { color: var(--accent); text-decoration: underline; text-underline-offset: 3px; }
</style>
