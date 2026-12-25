<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { enter, session, Task } from '#lib/api.svelte.ts';
	let email = $state(''), password = $state('');
	const task = new Task(), open = new Task();
	const send = (e: SubmitEvent) => { e.preventDefault(); return task.run(async () => {
		await enter('/login', { email, password });
		const next = page.url.searchParams.get('next') ?? '';
		await goto(/^\/(?![/\\])/.test(next) ? next : session.user?.role === 'staff' ? '/staff' : '/progress');
	}); };
	const example = () => open.run(async () => { await enter('/example'); await goto('/progress'); });
</script>

<svelte:head><title>Sign in | Tisisir</title></svelte:head>
<div class="wrap page narrow">
	<h1>Sign in</h1>
	{#if !session.ready}<p class="note wait">Accounts are switched off until a database is connected to this site. The error guide and diagnosis still work.</p>{/if}
	<form class="card" onsubmit={send}>
		<label>Email<input type="email" bind:value={email} required autocomplete="username" /></label>
		<label>Password<input type="password" bind:value={password} required autocomplete="current-password" aria-invalid={!!task.error} /></label>
		{#if task.error}<p class="err" role="alert">{task.error.message}</p>{/if}
		<button class="btn" disabled={task.busy}>Sign in</button>
		<p class="small soft">New here? <a href="/register">Start connecting</a></p>
	</form>
	<div class="card"><h2>Only looking?</h2><p class="soft">Open an example workspace. No account needed.</p><button class="btn plain" onclick={example} disabled={open.busy}>Open an example workspace</button>{#if open.error}<p class="err" role="alert">{open.error.message}</p>{/if}</div>
</div>

<style>.narrow { max-width: 520px; }</style>
