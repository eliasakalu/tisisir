<script lang="ts">
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import { get, Task } from '#lib/api.svelte.ts';
	import Findings from '#lib/ui/Findings.svelte';
	import Load from '#lib/ui/Load.svelte';
	import type { Trace } from '#lib/types.ts';
	import { ago } from '#lib/words.ts';
	let t = $state<Trace | null>(null);
	const task = new Task();
	const load = () => task.run(async () => (t = await get<Trace>(`/requests/${encodeURIComponent(page.params.id ?? '')}`)));
	$effect(() => { void page.params.id; untrack(() => { t = null; load(); }); });
	const errs = $derived(t?.findings.filter((f) => f.severity === 'error').length ?? 0);
</script>

<svelte:head><title>Request details | Tisisir</title></svelte:head>
<div class="wrap page narrow">
	<p><a href="/build">Back to build and test</a></p>
	<Load data={t} error={task.error} retry={load} />
	{#if t}
		<div class="stack"><h1>{t.ok ? (t.findings.length ? 'It works, with a warning' : 'This request passed') : errs === 1 ? 'One thing is wrong' : `${errs} things are wrong`}</h1>
			<p class="soft">{t.step}{t.practice ? ' (practice)' : ''}, {ago(t.at)}. {#if !t.ok}Fayda would answer only <code>{t.error}</code>.{:else if t.findings.length}Clear the warning before you go live.{:else}There is nothing to change.{/if}</p></div>
		<Findings findings={t.findings} code={t.error} guide={t.guide} />
		<details class="card"><summary>What we received</summary><dl class="kv">{#each t.facts as f (f.name)}<dt>{f.name}</dt><dd><code>{f.value ?? 'missing'}</code></dd>{/each}</dl><p class="small soft">Signatures, codes and verifiers are never stored.</p></details>
		<div class="row"><a class="btn" href="/build">Try another request</a><a class="btn plain" href="/progress">See your progress</a></div>
	{/if}
</div>

<style>.narrow { max-width: 900px; } summary { cursor: pointer; font-weight: 600; min-height: 32px; } .kv { margin-block: 12px; }</style>
