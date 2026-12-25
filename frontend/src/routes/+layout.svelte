<script lang="ts">
	import '../app.css';
	import { onMount, type Snippet } from 'svelte';
	import { goto } from '$app/navigation';
	import { enter, refresh, session, Task } from '#lib/api.svelte.ts';
	import Nav from '#lib/ui/Nav.svelte';
	let { children }: { children: Snippet } = $props();
	const task = new Task();
	onMount(refresh);
	const view = (role: 'partner' | 'staff') => task.run(async () => {
		if (session.user?.role === role) return;
		await enter('/example/switch', { role });
		await goto(role === 'staff' ? '/staff' : '/progress');
	});
</script>

<div class="mesh" aria-hidden="true"><i></i><i></i><i></i></div>
<a class="skip" href="#main">Skip to content</a>
<Nav />
{#if session.user?.example}
	<div class="wrap">
		<div class="example">
			<span><strong>Example workspace.</strong> Everything here is invented and deleted after a day.</span>
			<div class="as" role="group" aria-label="View as">
				<button aria-pressed={session.user.role === 'partner'} onclick={() => view('partner')}>Bank</button>
				<button aria-pressed={session.user.role === 'staff'} onclick={() => view('staff')}>Reviewer</button>
			</div>
		</div>
	</div>
{/if}
<main id="main" tabindex="-1">
	{#if session.failed}
		<div class="wrap page"><div class="card" role="alert"><h1>We cannot reach the server</h1><p>Check your connection, then try again.</p><div><button class="btn" onclick={refresh}>Try again</button></div></div></div>
	{:else if session.loaded}
		{@render children()}
	{/if}
</main>
<footer>
	<div class="wrap">
		<p>Tisisir (<span lang="am">ትስስር</span>, "linkage") helps institutions connect to Fayda sign-in. It is an independent prototype, not an official Fayda service.</p>
		<nav aria-label="Footer"><a href="/how-it-works">How it works</a><a href="/errors">Error guide</a><a href="/diagnose">Diagnose</a></nav>
	</div>
</footer>

<style>
	.mesh { position: fixed; inset: 0; z-index: -1; overflow: hidden; }
	.mesh i { position: absolute; border-radius: 50%; filter: blur(80px); }
	.mesh i:nth-child(1) { width: 560px; height: 460px; left: -160px; top: -60px; background: #c4f0ea; opacity: 0.75; }
	.mesh i:nth-child(2) { width: 640px; height: 480px; right: -180px; top: -140px; background: #d3e2ff; opacity: 0.8; }
	.mesh i:nth-child(3) { width: 420px; height: 320px; left: 42%; bottom: -200px; background: #ffeecb; opacity: 0.7; }
	.skip { position: absolute; left: -9999px; }
	.skip:focus { left: 16px; top: 16px; z-index: 30; background: #fff; padding: 12px 16px; border-radius: 8px; }
	main { min-height: 72vh; outline: none; }
	.example { margin-top: 14px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 16px; padding: 8px 8px 8px 16px; border-radius: 10px; background: var(--wait-mist); color: #5f3e00; }
	.as { display: flex; gap: 2px; background: #fff; border-radius: 8px; padding: 3px; }
	.as button { border: 0; background: none; min-height: 40px; padding: 6px 16px; border-radius: 6px; font-weight: 600; color: var(--soft); }
	.as [aria-pressed='true'] { background: var(--ink); color: #fff; }
	footer { border-top: 1px solid var(--rule); background: rgba(255, 255, 255, 0.7); padding-block: 30px; color: var(--soft); font-size: 0.95rem; }
	footer .wrap { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 16px 40px; }
	footer p { max-width: 62ch; }
	footer nav { display: flex; flex-wrap: wrap; gap: 6px 20px; }
	footer a { padding-block: 4px; }
</style>
