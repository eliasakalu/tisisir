<script lang="ts">
	import Download from '@lucide/svelte/icons/download';
	import KeyRound from '@lucide/svelte/icons/key-round';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { get, getOptions, post, Task } from '#lib/api.svelte.ts';
	import Copy from '#lib/ui/Copy.svelte';
	import Load from '#lib/ui/Load.svelte';
	import Tag from '#lib/ui/Tag.svelte';
	import TraceList from '#lib/ui/TraceList.svelte';
	import type { Build, Options } from '#lib/types.ts';
	import { save } from '#lib/words.ts';
	let b = $state<Build | null>(null), faults = $state<Options['faults']>([]);
	let redirects = $state(''), jwk = $state(''), fault = $state('aud_issuer'), made = $state(''), paste = $state(false);
	const task = new Task(), key = new Task(), red = new Task(), prac = new Task();
	const load = () => task.run(async () => { const d = await get<Build>('/build'); b = d; redirects = d.redirects.join('\n'); faults = (await getOptions()).faults; });
	onMount(() => {
		load();
		// New requests appear while the developer tests. Nothing is asked for while the tab is hidden.
		const t = setInterval(async () => {
			if (document.hidden || !b) return;
			try { const d = await get<Build>('/build'); if (b) { b.requests = d.requests; b.checks = d.checks; } } catch { /* the next round tries again */ }
		}, 4000);
		return () => clearInterval(t);
	});
	const secure = typeof crypto !== 'undefined' && !!crypto.subtle;
	const make = () => key.run(async () => {
		if (!b) return;
		const pair = await crypto.subtle.generateKey({ name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' }, true, ['sign', 'verify']);
		const priv = await crypto.subtle.exportKey('jwk', pair.privateKey);
		// Only the public half is sent. The private half goes straight into the downloaded file.
		const { kty, n, e } = priv;
		b = await post<Build>('/key', { jwk: JSON.stringify({ kty, n, e }) });
		save('fayda-test.env', Object.entries({
			FAYDA_CLIENT_ID: b.client_id, FAYDA_PRIVATE_KEY_BASE64: btoa(JSON.stringify({ keys: [{ ...priv, use: 'sig' }] })),
			FAYDA_REDIRECT_URI: b.redirects[0] ?? 'http://localhost:5000/callback', FAYDA_AUTHORIZE_URL: b.endpoints.authorize, FAYDA_TOKEN_URL: b.endpoints.token,
			FAYDA_USERINFO_URL: b.endpoints.userinfo, FAYDA_JWKS_URL: b.endpoints.jwks, FAYDA_ISSUER: b.endpoints.issuer
		}).map(([k, v]) => `${k}=${v}`).join('\n') + '\n');
		made = 'Public key registered. Your private key is in fayda-test.env, which was just downloaded. Keep that file secret.';
	});
	const register = (e: SubmitEvent) => { e.preventDefault(); return key.run(async () => { b = await post<Build>('/key', { jwk }); made = 'Public key registered.'; paste = false; }); };
	const saveRed = (e: SubmitEvent) => { e.preventDefault(); return red.run(async () => { b = await post<Build>('/redirects', { redirects }); redirects = b.redirects.join('\n'); }); };
	const run = (e: SubmitEvent) => { e.preventDefault(); return prac.run(async () => goto(`/requests/${(await post<{ id: number }>('/practice', { fault })).id}`)); };
	const passed = $derived(b?.checks.filter((c) => c.done).length ?? 0);
</script>

<svelte:head><title>Build and test | Tisisir</title></svelte:head>
<div class="wrap page">
	<div class="stack"><h1>Build and test</h1><p class="soft">Point your app at this test service. It behaves like Fayda sign-in, uses invented people and explains every failure.</p></div>
	<Load data={b} error={task.error} retry={load} />
	{#if b}
		<div class="cols">
			<ol class="steps">
				<li><h2>Set your redirect address</h2>
					<form class="stack" onsubmit={saveRed}><label>Redirect addresses<span class="hint">One on each line. Matched exactly, including any slash at the end.</span><textarea bind:value={redirects} rows="2" placeholder="http://localhost:5000/callback" aria-invalid={!!red.error}></textarea></label>
						{#if red.error}<p class="err" role="alert">{red.error.message}</p>{/if}
						<div class="row"><button class="btn plain" disabled={red.busy}>Save addresses</button>{#if b.redirects.length}<Tag tone="done">{b.redirects.length} saved</Tag>{/if}</div></form></li>
				<li><h2>Make your keys</h2><p class="soft">Your browser makes both halves. Only the public half is sent here.</p>
					{#if made}<p class="note done" role="status">{made}</p>{:else if b.key}<p><Tag tone="done">A public key is registered</Tag></p>{/if}
					{#if key.error}<p class="err" role="alert">{key.error.message}</p>{/if}
					<div class="row"><button class="btn {b.key ? 'plain' : ''}" onclick={make} disabled={key.busy || !secure}><KeyRound size={17} aria-hidden="true" />{b.key ? 'Make a new key pair' : 'Make a key pair'}</button><button class="btn plain" aria-expanded={paste} onclick={() => (paste = !paste)}>Paste a public key</button></div>
					{#if !secure}<p class="small soft">Your browser makes keys only on secure (https) pages. You can paste a public key instead.</p>{/if}
					{#if b.key}<p class="small soft">A new key replaces the old one and resets your four checks.</p>{/if}
					{#if paste}<form class="stack" onsubmit={register}><label>Public key (JWK)<textarea class="mono" bind:value={jwk} rows="4"></textarea></label><div><button class="btn plain" disabled={key.busy}>Register public key</button></div></form>{/if}</li>
				<li><h2>Run the sample app</h2><p class="soft">Each download has a connector and a small website that signs in with it. Put your fayda-test.env file in the same folder and follow the note at the top of the app file.</p>
					<div class="row"><a class="btn plain" href="/api/connectors/python" download data-sveltekit-reload><Download size={17} aria-hidden="true" />Python</a><a class="btn plain" href="/api/connectors/node" download data-sveltekit-reload><Download size={17} aria-hidden="true" />Node.js</a></div>
					<details><summary>Settings for your own code</summary><dl class="kv">{#each [['Client ID', b.client_id], ['Sign-in address', b.endpoints.authorize], ['Token address', b.endpoints.token], ['User details address', b.endpoints.userinfo], ['Public keys address', b.endpoints.jwks]] as [k, v] (k)}<dt>{k}</dt><dd class="copyline"><code>{v}</code><Copy text={v} /></dd>{/each}</dl></details></li>
			</ol>
			<div class="stack side">
				<section class="card"><div class="split"><h2>Four checks</h2><span class="soft">{passed} of 4</span></div><ul class="checks">{#each b.checks as c (c.key)}<li><span>{c.name}</span><Tag tone={c.done ? 'done' : ''}>{c.done ? 'Passed' : 'To do'}</Tag></li>{/each}</ul>{#if passed === 4}<a class="btn" href="/progress">See your progress</a>{/if}</section>
				<section class="card"><h2>{b.example ? 'Run a request' : 'Practise with a mistake'}</h2><p class="soft">{b.example ? 'In this example workspace, these requests count towards the four checks. Run a correct sign-in twice.' : 'See how a failure is explained. This does not count towards your checks.'}</p>
					<form class="stack" onsubmit={run}><label>Request<select bind:value={fault}>{#each faults as x (x.key)}<option value={x.key}>{x.label}</option>{/each}</select></label>{#if prac.error}<p class="err" role="alert">{prac.error.message}</p>{/if}<div><button class="btn plain" disabled={prac.busy}>Run it</button></div></form></section>
				<section class="card"><h2>Requests</h2><div aria-live="polite">{#if b.requests.length}<TraceList rows={b.requests.slice(0, 8)} />{:else}<p class="soft">Waiting for the first request. This list updates by itself.</p>{/if}</div></section>
			</div>
		</div>
	{/if}
</div>

<style>
	.cols { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 36px; align-items: start; }
	.steps { list-style: none; padding: 0; counter-reset: s; display: grid; gap: 34px; }
	.steps > li { counter-increment: s; display: grid; gap: 12px; padding-left: 52px; position: relative; min-width: 0; }
	.steps > li::before { content: counter(s); position: absolute; left: 0; top: -3px; width: 34px; height: 34px; display: grid; place-items: center; border-radius: 9px; background: var(--accent); color: #fff; font-weight: 700; }
	.side { gap: 20px; }
	.checks { list-style: none; padding: 0; display: grid; gap: 10px; }
	.checks li { display: flex; justify-content: space-between; gap: 10px; align-items: center; }
	summary { cursor: pointer; font-weight: 600; color: var(--accent); min-height: 40px; }
	.kv { grid-template-columns: 1fr; gap: 2px; }
	.copyline { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; }
	.mono { font: 0.92rem/1.5 var(--mono); }
	@media (max-width: 900px) { .cols { grid-template-columns: 1fr; } }
	@media (max-width: 520px) { .steps > li { padding-left: 0; } .steps > li::before { position: static; } }
</style>
