<script lang="ts">
	import Menu from '@lucide/svelte/icons/menu';
	import X from '@lucide/svelte/icons/x';
	import { page } from '$app/state';
	import { afterNavigate, goto } from '$app/navigation';
	import { enter, session, Task } from '#lib/api.svelte.ts';
	let open = $state(false);
	let toggle: HTMLButtonElement | undefined = $state();
	const task = new Task();
	const links = $derived(
		session.user?.role === 'staff' ? [['/staff', 'Queue'], ['/staff/measures', 'Measures'], ['/errors', 'Error guide']]
		: session.user ? [['/progress', 'Progress'], ['/documents', 'Documents'], ['/build', 'Build'], ['/diagnose', 'Diagnose'], ['/ask', 'Ask'], ['/launch', 'Go live']]
		: [['/how-it-works', 'How it works'], ['/diagnose', 'Diagnose'], ['/errors', 'Error guide']]
	);
	const here = (href: string) => page.url.pathname === href || (href === '/build' && page.url.pathname.startsWith('/requests/')) || (href === '/staff' && page.url.pathname.startsWith('/staff/cases/'));
	afterNavigate(() => (open = false));
	const out = () => task.run(async () => { await enter('/logout'); await goto('/'); });
	function key(e: KeyboardEvent) {
		if (e.key === 'Escape' && open) { open = false; toggle?.focus(); }
	}
</script>

<svelte:window onkeydown={key} />
<header>
	<nav class="bar glass" aria-label="Main">
		<a class="brand" href={session.user ? (session.user.role === 'staff' ? '/staff' : '/progress') : '/'}>
			<svg width="30" height="30" viewBox="0 0 28 28" fill="none" stroke-width="3" aria-hidden="true"><rect x="2" y="2" width="15" height="15" rx="3" stroke="#12998c" /><rect x="11" y="11" width="15" height="15" rx="3" stroke="#0b1b2b" /></svg>
			Tisisir
		</a>
		<div class={['links', { open }]} id="links">
			{#each links as [href, text] (href)}<a {href} aria-current={here(href) ? 'page' : undefined}>{text}</a>{/each}
			<span class="end">
				{#if session.user}<button class="btn plain" onclick={out}>Sign out</button>
				{:else}<a href="/login" aria-current={here('/login') ? 'page' : undefined}>Sign in</a><a class="btn" href="/register">Start connecting</a>{/if}
			</span>
		</div>
		<button class="toggle" bind:this={toggle} aria-expanded={open} aria-controls="links" onclick={() => (open = !open)}>
			{#if open}<X size={22} aria-hidden="true" />{:else}<Menu size={22} aria-hidden="true" />{/if}<span class="sr">Menu</span>
		</button>
	</nav>
</header>

<style>
	header { position: sticky; top: 0; z-index: 20; padding: 12px 24px 0; }
	.bar { max-width: 1112px; margin: auto; display: flex; align-items: center; gap: 18px; padding: 8px 8px 8px 16px; min-height: 64px; background: rgba(255, 255, 255, 0.76); }
	.brand { display: flex; align-items: center; gap: 10px; font-weight: 750; font-size: 1.16rem; letter-spacing: -0.015em; color: var(--ink); text-decoration: none; }
	.links { display: flex; align-items: center; gap: 2px; flex: 1; justify-content: flex-end; }
	.links > a, .end > a:not(.btn) { padding: 10px 13px; border-radius: 8px; color: var(--soft); text-decoration: none; font-weight: 550; white-space: nowrap; }
	.links > a:hover, .end > a:not(.btn):hover { color: var(--ink); background: rgba(11, 27, 43, 0.05); }
	.links [aria-current='page']:not(.btn) { color: var(--accent); background: var(--accent-mist); }
	.end { display: flex; align-items: center; gap: 6px; margin-left: 10px; }
	.end .btn { white-space: nowrap; }
	.toggle { display: none; width: 48px; height: 48px; place-items: center; background: none; border: 0; border-radius: 8px; margin-left: auto; }
	.toggle:hover { background: var(--mist); }
	@media (max-width: 960px) {
		header { padding-inline: 16px; }
		.toggle { display: grid; }
		.links { display: none; position: absolute; left: 16px; right: 16px; top: 84px; flex-direction: column; align-items: stretch; gap: 4px; padding: 12px; background: #fff; border: 1px solid var(--rule); border-radius: var(--r); box-shadow: 0 20px 50px rgba(16, 42, 67, 0.18); }
		.links.open { display: flex; }
		.links > a { min-height: 48px; padding: 12px 14px; }
		.end { margin: 6px 0 0; padding-top: 12px; border-top: 1px solid var(--rule); flex-direction: column; align-items: stretch; }
	}
</style>
