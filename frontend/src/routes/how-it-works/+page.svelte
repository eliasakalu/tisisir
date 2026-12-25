<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { enter, get, Task } from '#lib/api.svelte.ts';
	import Findings from '#lib/ui/Findings.svelte';
	import Load from '#lib/ui/Load.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import type { Issue, Trace, Verdict } from '#lib/types.ts';
	import { verdictTone, verdictWord } from '#lib/words.ts';
	interface Doc { text: string; verdict: Verdict; findings: Issue[] }
	interface Tour { expired: Doc; renewed: Doc; failed: Trace; passed: Trace }
	let tour = $state<Tour | null>(null);
	let step = $state(0);
	let head: HTMLElement | undefined = $state();
	const task = new Task(), open = new Task();
	const load = () => task.run(async () => (tour = await get<Tour>('/tour')));
	onMount(load);
	const names = ['A document problem', 'The corrected file', 'A failed sign-in', 'The corrected sign-in', 'Going live'];
	function go(n: number) { step = n; setTimeout(() => head?.focus()); }
	const example = () => open.run(async () => { await enter('/example'); await goto('/progress'); });
</script>

<svelte:head><title>How it works | Tisisir</title></svelte:head>
{#snippet file(d: Doc)}
	<div class="card"><div class="split"><h3>Bank licence</h3><Tag tone={verdictTone[d.verdict]}>{verdictWord[d.verdict]}</Tag></div><pre>{d.text}</pre>{#each d.findings as f (f.title)}<p><strong>{f.title}.</strong> {f.fix}</p>{/each}</div>
{/snippet}
<div class="wrap page">
	<div class="stack"><h1>Follow one bank to Fayda</h1><p class="soft">Abay Bank is invented. The checks are real: each result below was produced when you opened this page.</p></div>
	<Load data={tour} error={task.error} retry={load} />
	{#if tour}
		<div class="tour">
			<ol class="steps">{#each names as n, i (n)}<li><button aria-current={i === step ? 'step' : undefined} onclick={() => go(i)}><span>{i + 1}</span>{n}</button></li>{/each}</ol>
			<section class="stack">
				<h2 bind:this={head} tabindex="-1">{names[step]}</h2>
				{#if step === 0}<p>Abay Bank uploads its licence. The check reads the end date and refuses it at once, not days later.</p>{@render file(tour.expired)}
				{:else if step === 1}<p>The bank uploads the renewed licence. The name, number and date all match.</p>{@render file(tour.renewed)}
				{:else if step === 2}<p>Meanwhile the developer tries a first sign-in. Fayda would answer only <code>{tour.failed.error}</code>. Here is what was wrong:</p><Findings findings={tour.failed.findings} />
				{:else if step === 3}<p>The developer pastes the fix and tries again.</p><div class="card"><div class="split"><h3>{tour.passed.step}</h3><Tag tone={tour.passed.ok ? 'done' : 'bad'}>{tour.passed.ok ? 'Passed' : 'Failed'}</Tag></div><p>The test service accepted the request and returned the test person's details.</p></div>
				{:else}<p>Both tracks are done, so Abay Bank asks to go live. A FaydaVerse reviewer sees the evidence, makes the decision and enters the live client ID.</p><div class="card"><h3>Try the whole journey yourself</h3><p>The example workspace lets you play both sides: the bank, then the reviewer.</p><div class="row"><button class="btn" onclick={example} disabled={open.busy}>Open an example workspace</button></div>{#if open.error}<p class="err" role="alert">{open.error.message}</p>{/if}</div>{/if}
				<div class="row">{#if step > 0}<button class="btn plain" onclick={() => go(step - 1)}>Back</button>{/if}{#if step < 4}<button class="btn" onclick={() => go(step + 1)}>Next: {names[step + 1].toLowerCase()}</button>{/if}</div>
			</section>
		</div>
	{/if}
</div>

<style>
	.tour { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 40px; align-items: start; }
	.steps { list-style: none; padding: 0; display: grid; gap: 4px; }
	.steps button { width: 100%; display: flex; gap: 12px; align-items: center; text-align: left; border: 0; background: none; padding: 10px; border-radius: 10px; font-weight: 550; color: var(--soft); min-height: 48px; }
	.steps button:hover { background: var(--mist); }
	.steps span { width: 28px; height: 28px; border-radius: 7px; border: 1px solid #b9c6d0; display: grid; place-items: center; font-size: 0.92rem; background: #fff; }
	.steps [aria-current] { color: var(--ink); background: #fff; box-shadow: var(--lift); }
	.steps [aria-current] span { background: var(--accent); border-color: var(--accent); color: #fff; }
	h2 { outline: none; font-size: 1.7rem; }
	pre { margin: 0; padding: 14px 16px; background: var(--mist); border-radius: 8px; white-space: pre-wrap; font: 0.92rem/1.6 var(--mono); }
	@media (max-width: 860px) { .tour { grid-template-columns: 1fr; gap: 22px; } .steps { grid-template-columns: repeat(5, 1fr); } .steps button { font-size: 0; justify-content: center; gap: 0; } }
</style>
