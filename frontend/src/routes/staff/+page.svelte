<script lang="ts">
	import { onMount } from 'svelte';
	import { get, post, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import type { Stall } from '#lib/types.ts';
	import { ago } from '#lib/words.ts';
	interface Row { id: number; name: string; kind: string; days: number; decide: string | null; group: 'decide' | 'stuck' | 'moving'; reasons: Stall['reasons']; risk: Stall['risk'] }
	interface Q { id: number; text: string; at: number; case_id: number; institution: string }
	let d = $state<{ cases: Row[]; questions: Q[] } | null>(null), filter = $state(''), find = $state('');
	let open = $state(0), answer = $state(''), share = $state(false), shared = $state('');
	const task = new Task(), send = new Task();
	const load = () => task.run(async () => (d = await get('/staff/queue')));
	onMount(load);
	const names = { '': 'All', decide: 'Needs a decision', stuck: 'Stuck', moving: 'Moving' };
	const count = (k: string) => d?.cases.filter((c) => !k || c.group === k).length ?? 0;
	const rows = $derived((d?.cases ?? []).filter((c) => (!filter || c.group === filter) && c.name.toLowerCase().includes(find.trim().toLowerCase())));
	const reply = (e: SubmitEvent, id: number) => { e.preventDefault(); return send.run(async () => { d = await post(`/staff/questions/${id}`, { answer, share, shared }); open = 0; answer = shared = ''; share = false; }); };
</script>

<svelte:head><title>Queue | Tisisir</title></svelte:head>
<div class="wrap page">
	<div class="stack"><h1>Queue</h1><p class="soft">Decisions and delays the rules could not settle.</p></div>
	<Load data={d} error={task.error} retry={load} />
	{#if d}
		<div class="tools"><div class="row" role="group" aria-label="Filter">{#each Object.entries(names) as [k, n] (k)}<button class="pick" aria-pressed={filter === k} onclick={() => (filter = k)}>{n} <span>{count(k)}</span></button>{/each}</div><label class="find"><span class="sr">Search by name</span><input type="search" bind:value={find} placeholder="Search by name" /></label></div>
		<div class="card">
			{#if rows.length}
				<table><thead><tr><th scope="col">Institution</th><th scope="col">Day</th><th scope="col">Status</th></tr></thead>
					<tbody>{#each rows as c (c.id)}<tr><td><a href="/staff/cases/{c.id}"><strong>{c.name}</strong></a><br /><span class="small soft">{c.kind}</span></td><td>{c.days.toFixed(1)}</td>
						<td><div class="stack">{#if c.decide}<div><Tag tone="wait">Decide: {c.decide.toLowerCase()}</Tag></div>{/if}{#each c.reasons as r (r.text)}<p><strong>{r.who} to act.</strong> {r.text}</p>{/each}{#if !c.decide && !c.reasons.length}<p>On track.</p>{/if}{#if c.risk}<p class="small soft">{c.risk.stage}: {Math.round(c.risk.share * 100)}% chance of running late, from {c.risk.n} past cases that reached this point.</p>{/if}</div></td></tr>{/each}</tbody></table>
			{:else}<p class="soft">{d.cases.length ? 'No institution matches this filter.' : 'No open cases.'}</p>{/if}
		</div>
		<section class="stack"><h2>Questions without an answer</h2>
			{#each d.questions as q (q.id)}
				<article class="card"><div class="split"><h3>{q.text}</h3><span class="small soft"><a href="/staff/cases/{q.case_id}">{q.institution}</a>, {ago(q.at)}</span></div>
					{#if open === q.id}<form class="stack" onsubmit={(e) => reply(e, q.id)}><label>Answer<textarea bind:value={answer} maxlength="3000" aria-invalid={!!send.at('answer')}></textarea></label>
						<label class="box"><input type="checkbox" bind:checked={share} />Use this answer for other institutions too</label>
						{#if share}<label>General version of the question<span class="hint">Leave out this institution's details</span><input bind:value={shared} maxlength="300" aria-invalid={!!send.at('shared')} /></label>{/if}
						{#if send.error}<p class="err" role="alert">{send.error.message}</p>{/if}
						<div class="row"><button class="btn" disabled={send.busy}>Send answer</button><button type="button" class="btn plain" onclick={() => (open = 0)}>Cancel</button></div></form>
					{:else}<div><button class="btn plain" onclick={() => { open = q.id; answer = shared = ''; share = false; send.error = null; }}>Answer</button></div>{/if}</article>
			{:else}<p class="soft">None are waiting.</p>{/each}</section>
	{/if}
</div>

<style>
	.tools { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 12px; }
	.find { flex: 0 1 280px; }
	.pick { border: 1px solid #b9c6d0; background: #fff; border-radius: 8px; min-height: 46px; padding: 8px 14px; font-weight: 550; }
	.pick span { color: var(--soft); margin-left: 4px; }
	.pick:hover { border-color: var(--accent); }
	.pick[aria-pressed='true'], .pick[aria-pressed='true'] span { background: var(--ink); color: #fff; border-color: var(--ink); }
	.box { display: flex; align-items: center; gap: 10px; font-weight: 400; }
	.box input { width: 19px; height: 19px; accent-color: var(--accent); }
	td .stack { gap: 6px; }
	@media (max-width: 640px) { .find { flex: 1 1 100%; } thead { position: absolute; clip-path: inset(50%); } tr { display: grid; grid-template-columns: 1fr auto; padding-block: 14px; border-top: 1px solid var(--rule); } tbody tr:first-child { border-top: 0; padding-top: 0; } td { border: 0; padding: 0 0 6px; } td:nth-child(2)::before { content: 'Day '; } td:last-child { grid-column: 1 / 3; } }
</style>
