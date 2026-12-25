<script lang="ts">
	import { onMount } from 'svelte';
	import { get, post, Task } from '#lib/api.svelte.ts';
	import Load from '#lib/ui/Load.svelte';
	import type { Overview } from '#lib/types.ts';
	let o = $state<Overview | null>(null), url = $state(''), contact = $state('');
	const task = new Task(), send = new Task();
	const take = (d: Overview) => { o = d; url = d.case.live_redirect ?? ''; contact = d.case.security_contact ?? ''; };
	const load = () => task.run(async () => take(await get<Overview>('/case')));
	onMount(load);
	const act = (go: boolean) => send.run(async () => take(await post<Overview>('/launch', { live_redirect: url, security_contact: contact, go })));
	// The two fields on this page are saved together with the request, so they never block the button by themselves.
	const others = $derived(o?.blockers.filter((b) => !['live_missing', 'live_https', 'security'].includes(b.code)) ?? []);
	const mine = $derived(o?.blockers.filter((b) => ['live_missing', 'live_https', 'security'].includes(b.code)) ?? []);
	const where = (c: string) => (c === 'docs' ? '/documents' : '/build');
	let tried = $state(false);
	const ask = async () => { tried = true; await act(false); if (o && !send.error && !o.blockers.length) await act(true); };
</script>

<svelte:head><title>Go live | Tisisir</title></svelte:head>
<div class="wrap page narrow">
	<h1>Go live</h1>
	<Load data={o} error={task.error} retry={load} />
	{#if o}
		{#if o.case.launch_status === 'live'}<div class="card"><h2>You are live on Fayda</h2><p>Your live client ID is <code>{o.case.live_client_id}</code>.</p><p class="soft">Use a separate key for live, and keep the settings outside your code.</p></div>
		{:else if o.case.launch_status === 'requested'}<div class="card" role="status"><h2>Sent to FaydaVerse</h2><p>A reviewer makes the final decision. The result will appear on your progress page.</p><div><a class="btn plain" href="/progress">See your progress</a></div></div>
		{:else}
			{#if o.case.launch_status === 'returned'}<p class="note bad">FaydaVerse returned your request: {o.case.launch_note}</p>{/if}
			{#if others.length}<section class="card"><h2>Finish these first</h2><ul class="lines">{#each others as b (b.code)}<li class="split"><div><h3>{b.title}</h3><p class="soft">{b.fix}</p></div><a href={where(b.code)}>{b.code === 'docs' ? 'Open documents' : 'Open build'}</a></li>{/each}</ul></section>
			{:else}<p class="note done">Documents and testing are both done.</p>{/if}
			<form class="card" onsubmit={(e) => { e.preventDefault(); ask(); }}>
				<label>Live redirect address<span class="hint">It must use https and a real domain</span><input type="url" bind:value={url} placeholder="https://" /></label>
				<label>Security contact<span class="hint">Email or phone that FaydaVerse can reach in an incident</span><input bind:value={contact} /></label>
				{#if tried}{#each mine as b (b.code)}<p class="err" role="alert">{b.title}. {b.fix}</p>{/each}{/if}
				{#if send.error}<p class="err" role="alert">{send.error.message}</p>{/if}
				<div class="row"><button class="btn" disabled={send.busy || others.length > 0}>Ask to go live</button><button type="button" class="btn plain" disabled={send.busy} onclick={() => act(false)}>Save for later</button></div>
			</form>
		{/if}
	{/if}
</div>

<style>.narrow { max-width: 760px; }</style>
