<script lang="ts">
	import { onMount } from 'svelte';
	import { get, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	import StagePanel from '#lib/ui/StagePanel.svelte';
	import TraceList from '#lib/ui/TraceList.svelte';
	import Tracker from '#lib/ui/Tracker.svelte';
	import type { Overview, StageKey, TraceRow } from '#lib/types.ts';
	import { ago } from '#lib/words.ts';
	let o = $state<(Overview & { recent: TraceRow[] }) | null>(null);
	let stage = $state<StageKey>('documents');
	const task = new Task();
	const load = () => task.run(async () => { const d = await get<Overview & { recent: TraceRow[] }>('/case'); if (!o) stage = d.next.stage; o = d; });
	onMount(load);
	const where: Record<StageKey, [string, string]> = { documents: ['/documents', 'Open documents'], review: ['/documents', 'See the files'], build: ['/build', 'Open build'], launch: ['/launch', 'Open go live'] };
</script>

<svelte:head><title>Progress | Tisisir</title></svelte:head>
<div class="wrap page">
	<Load data={o} error={task.error} retry={load} />
	{#if o}
		<div class="split"><div><h1>{o.case.name}</h1><p class="soft">Started {ago(o.case.created)}</p></div></div>
		<section class="next">
			<div><h2>{o.next.title}</h2><p>{o.next.text}</p></div>
			{#if o.next.href}<a class="btn" href={o.next.href}>{o.next.label}</a>{/if}
		</section>
		<div class="board"><Tracker t={o.tracker} bind:selected={stage} />
			<StagePanel {o} {stage}>{#snippet actions()}<a class="btn plain" href={where[stage][0]}>{where[stage][1]}</a>{/snippet}</StagePanel></div>
		{#if o.case.launch_status === 'returned'}<p class="note bad">FaydaVerse returned your go-live request: {o.case.launch_note}</p>{/if}
		<div class="two">
			<section class="card"><h2>Latest test requests</h2>{#if o.recent.length}<TraceList rows={o.recent} />{:else}<p class="soft">None yet. They appear here when your app contacts the test service.</p>{/if}</section>
			<section class="card"><h2>What is late</h2>{#if o.stall.reasons.length}<ul class="lines">{#each o.stall.reasons as r (r.text)}<li>{r.text} <strong>{r.who} to act.</strong></li>{/each}</ul>{:else}<p class="soft">Nothing is late.</p>{/if}<p class="small soft">The stage targets are placeholders until FaydaVerse confirms them.</p></section>
		</div>
	{/if}
</div>

<style>
	.next { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 14px 24px; padding-block: 18px; border-block: 1px solid var(--rule); }
	.next p { color: var(--soft); margin-top: 4px; }
	.board { display: grid; grid-template-columns: minmax(0, 1fr) 348px; gap: 28px; }
	@media (max-width: 1020px) { .board { grid-template-columns: 1fr; } }
</style>
