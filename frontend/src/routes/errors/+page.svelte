<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { get, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	import type { Guide } from '#lib/types.ts';
	type E = Guide & { code: string };
	let all = $state<E[] | null>(null);
	let q = $state(''), at = $state('');
	const task = new Task();
	const load = () => task.run(async () => (all = (await get<{ errors: E[] }>('/errors')).errors));
	onMount(load);
	// A link such as /errors#invalid_grant opens that entry, even while a search is hiding it.
	$effect(() => {
		const id = decodeURIComponent(page.url.hash.slice(1));
		if (!all || !id) return;
		q = at = '';
		setTimeout(() => { const d = document.getElementById(id); if (d instanceof HTMLDetailsElement) { d.open = true; d.scrollIntoView(); } });
	});
	const places = [['', 'All'], ['sign-in link', 'Sign-in link'], ['token', 'Token request'], ['user details', 'User details']];
	const shown = $derived((all ?? []).filter((e) => (!at || e.step.includes(at) || e.step === 'any') && (e.code + ' ' + e.code.replaceAll('_', ' ') + ' ' + e.means + ' ' + e.causes.join(' ')).toLowerCase().includes(q.trim().toLowerCase())));
</script>

<svelte:head><title>Error guide | Tisisir</title></svelte:head>
<div class="wrap page">
	<div class="stack"><h1>Error guide</h1><p class="soft">What each Fayda error code means and how to clear it. To get the exact cause for your own request, <a href="/diagnose">paste your log</a>.</p></div>
	<Load data={all} error={task.error} retry={load} />
	{#if all}
		<div class="tools"><label>Search<input type="search" bind:value={q} placeholder="For example, redirect or invalid_grant" /></label>
			<div class="row" role="group" aria-label="Where the error appears">{#each places as [k, n] (k)}<button class="pick" aria-pressed={at === k} onclick={() => (at = k)}>{n}</button>{/each}</div></div>
		<p class="soft small" role="status">{shown.length} of {all.length} codes</p>
		<div class="list">
			{#each shown as e (e.code)}
				<details id={e.code}><summary><code>{e.code}</code><span class="soft">{e.means}</span></summary>
					<div class="body"><div><h3>Possible causes</h3><ul>{#each e.causes as c (c)}<li>{c}</li>{/each}</ul></div><div><h3>Steps</h3><ol>{#each e.steps as s (s)}<li>{s}</li>{/each}</ol></div></div></details>
			{:else}<p class="card">No code matches. Try a shorter word, or clear the filter.</p>{/each}
		</div>
	{/if}
</div>

<style>
	.tools { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 16px; align-items: end; }
	.pick { border: 1px solid #b9c6d0; background: #fff; border-radius: 8px; min-height: 46px; padding: 8px 14px; font-weight: 550; }
	.pick:hover { border-color: var(--accent); }
	.pick[aria-pressed='true'] { background: var(--ink); color: #fff; border-color: var(--ink); }
	.list { display: grid; gap: 10px; }
	details { background: #fff; border: 1px solid var(--rule); border-radius: var(--r); }
	details[open] { box-shadow: var(--lift); }
	summary { cursor: pointer; padding: 18px 20px; display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 6px 20px; list-style: none; border-radius: var(--r); }
	summary::-webkit-details-marker { display: none; }
	summary code { font-weight: 650; font-size: 0.98rem; }
	summary:hover code { color: var(--accent); }
	.body { padding: 4px 20px 22px; display: grid; grid-template-columns: 1fr 1.4fr; gap: 24px; }
	.body ul, .body ol { padding-left: 20px; margin-top: 8px; display: grid; gap: 7px; }
	.body li::first-letter { text-transform: none; }
	@media (max-width: 860px) { .tools, summary, .body { grid-template-columns: 1fr; } }
</style>
