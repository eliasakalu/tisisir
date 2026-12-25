<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { enter, getOptions, session, Task } from '#lib/api.svelte.ts';
	import type { Options } from '#lib/types.ts';
	let f = $state({ name: '', kind: '', person: '', email: '', password: '' });
	let kinds = $state<Options['kinds']>([]);
	const task = new Task(), first = new Task();
	onMount(() => first.run(async () => { kinds = (await getOptions()).kinds; }));
	const send = (e: SubmitEvent) => { e.preventDefault(); return task.run(async () => { await enter('/register', f); await goto('/progress'); }); };
	const known = ['name', 'kind', 'person', 'email', 'password'];
</script>

{#snippet err(k: string)}{#if task.at(k)}<span class="err" id="e-{k}" role="alert">{task.at(k)}</span>{/if}{/snippet}
<svelte:head><title>Start connecting | Tisisir</title></svelte:head>
<div class="wrap page narrow">
	<div class="stack"><h1>Start connecting</h1><p class="soft">You get a test client straight away, so your developers can begin today.</p></div>
	{#if !session.ready}<p class="note wait">Accounts are switched off until a database is connected to this site.</p>{/if}
	<form class="card" onsubmit={send} novalidate>
		<label>Institution name<span class="hint">As written on your licence</span><input bind:value={f.name} autocomplete="organization" aria-invalid={!!task.at('name')} />{@render err('name')}</label>
		<label>Kind of institution<select bind:value={f.kind} aria-invalid={!!task.at('kind')}><option value="" disabled>Choose one</option>{#each kinds as k (k.key)}<option value={k.key}>{k.label}</option>{/each}</select>{@render err('kind')}</label>
		<label>Your name<input bind:value={f.person} autocomplete="name" aria-invalid={!!task.at('person')} />{@render err('person')}</label>
		<label>Work email<input type="email" bind:value={f.email} autocomplete="email" aria-invalid={!!task.at('email')} />{@render err('email')}</label>
		<label>Password<span class="hint">At least 10 characters</span><input type="password" bind:value={f.password} autocomplete="new-password" aria-invalid={!!task.at('password')} />{@render err('password')}</label>
		{#if first.error}<p class="err" role="alert">{first.error.message}</p>{/if}
		{#if task.error && !known.includes(task.error.field ?? '')}<p class="err" role="alert">{task.error.message}</p>{/if}
		<button class="btn" disabled={task.busy}>Create account</button>
		<p class="small soft">Already registered? <a href="/login">Sign in</a></p>
	</form>
</div>

<style>.narrow { max-width: 560px; }</style>
