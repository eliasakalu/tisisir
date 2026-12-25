<script lang="ts">
	import { untrack } from 'svelte';
	import { page } from '$app/state';
	import { get, post, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	import StagePanel from '#lib/ui/StagePanel.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import Tracker from '#lib/ui/Tracker.svelte';
	import type { Overview, StageKey } from '#lib/types.ts';
	import { ago, verdictTone, verdictWord } from '#lib/words.ts';
	type Data = Overview & { claims: { label: string; sensitive: boolean }[]; log: { what: string; who: string; at: number }[] };
	let o = $state<Data | null>(null), stage = $state<StageKey>('documents'), note = $state(''), live = $state(''), returning = $state(false);
	const task = new Task(), act = new Task();
	const take = (d: Data) => { o = d; stage = d.case.docs_status === 'submitted' ? 'review' : d.case.launch_status !== 'none' ? 'launch' : d.next.stage; note = live = ''; returning = false; };
	const load = () => task.run(async () => take(await get<Data>(`/staff/cases/${encodeURIComponent(page.params.id ?? '')}`)));
	$effect(() => { void page.params.id; untrack(() => { o = null; load(); }); });
	const kind = $derived(o?.case.docs_status === 'submitted' ? 'documents' : o?.case.launch_status === 'requested' ? 'launch' : null);
	const decide = (accept: boolean) => act.run(async () => take(await post<Data>(`/staff/cases/${o!.case.id}/${kind}`, { accept, note, live_client_id: live })));
</script>

<svelte:head><title>{o?.case.name ?? 'Case'} | Tisisir</title></svelte:head>
<div class="wrap page">
	<p><a href="/staff">Back to the queue</a></p>
	<Load data={o} error={task.error} retry={load} />
	{#if o}
		<div><h1>{o.case.name}</h1><p class="soft">{o.case.kind_label}, started {ago(o.case.created)}</p></div>
		{#if kind}
			<section class="card decide"><h2>{kind === 'documents' ? 'Decide on the documents' : 'Decide on going live'}</h2>
				{#if kind === 'launch'}<dl class="kv"><dt>Live address</dt><dd><code>{o.case.live_redirect}</code></dd><dt>Security contact</dt><dd>{o.case.security_contact}</dd></dl>{:else}<p class="soft">Check the items marked for a person below.</p>{/if}
				{#if returning}<label>What should they change?<textarea bind:value={note} maxlength="1000" aria-invalid={!!act.at('note')}></textarea></label>
				{:else if kind === 'launch'}<label>Live client ID<span class="hint">Issued in Fayda's own system</span><input bind:value={live} aria-invalid={!!act.at('live_client_id')} /></label>{/if}
				{#if act.error}<p class="err" role="alert">{act.error.message}</p>{/if}
				<div class="row">{#if returning}<button class="btn" disabled={act.busy} onclick={() => decide(false)}>Return to {o.case.name}</button><button class="btn plain" onclick={() => { returning = false; act.error = null; }}>Cancel</button>
					{:else}<button class="btn" disabled={act.busy} onclick={() => decide(true)}>{kind === 'documents' ? 'Accept documents' : 'Approve going live'}</button><button class="btn plain" onclick={() => { returning = true; act.error = null; }}>Return</button>{/if}</div></section>
		{/if}
		{#each o.stall.reasons as r (r.text)}<p class="note bad"><strong>{r.who} to act.</strong> {r.text}</p>{/each}
		<div class="board"><Tracker t={o.tracker} bind:selected={stage} /><StagePanel {o} {stage} /></div>
		<div class="two">
			<section class="card"><h2>Files</h2><ul class="lines">{#each o.submission.files as f (f.key)}<li class="stack"><div class="split"><h3>{f.label}</h3>{#if f.file}<Tag tone={verdictTone[f.file.verdict]}>{verdictWord[f.file.verdict]}</Tag>{:else}<Tag>Not uploaded</Tag>{/if}</div>
				{#if f.file}{#if f.file.dispute}<p><strong>Disputed.</strong> {f.file.dispute}</p>{/if}{#each f.file.findings as i (i.title)}<p><strong>{i.title}.</strong> {i.fix}</p>{/each}<p class="small"><a href="/api/staff/documents/{f.file.id}" download data-sveltekit-reload>Download {f.file.filename}</a></p>{/if}</li>{/each}</ul></section>
			<div class="stack gap">
				<section class="card"><h2>Request</h2><dl class="kv"><dt>TIN</dt><dd>{o.case.tin || 'Not given'}</dd><dt>Licence number</dt><dd>{o.case.licence_no || 'Not given'}</dd><dt>Purpose</dt><dd>{o.case.purpose || 'Not given'}</dd><dt>User details</dt><dd class="row">{#each o.claims as c (c.label)}<Tag tone={c.sensitive ? 'wait' : ''}>{c.label}{c.sensitive ? ', sensitive' : ''}</Tag>{:else}None{/each}</dd></dl>{#each o.submission.problems as p (p.title)}<p><strong>{p.title}.</strong> {p.fix}</p>{/each}</section>
				<section class="card"><h2>History</h2>{#if o.log.length}<ul class="lines small">{#each o.log as l, i (i)}<li>{l.what[0].toUpperCase() + l.what.slice(1)}<br /><span class="soft">{l.who}, {ago(l.at)}</span></li>{/each}</ul>{:else}<p class="soft">Nothing recorded yet.</p>{/if}</section>
			</div>
		</div>
	{/if}
</div>

<style>
	.board { display: grid; grid-template-columns: minmax(0, 1fr) 348px; gap: 28px; }
	.gap { gap: 20px; }
	.decide { border-color: var(--accent); box-shadow: var(--lift); }
	li.stack { gap: 6px; }
	@media (max-width: 1020px) { .board { grid-template-columns: 1fr; } }
</style>
