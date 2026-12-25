<script lang="ts">
	import type { Snippet } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { session } from '#lib/api.svelte.ts';
	let { role, children }: { role: 'partner' | 'staff'; children: Snippet } = $props();
	$effect(() => {
		if (session.loaded && !session.failed && !session.user) goto(`/login?next=${encodeURIComponent(page.url.pathname)}`, { replace: true });
	});
</script>

{#if session.user?.role === role}
	{@render children()}
{:else if session.user}
	<div class="wrap page"><div class="card"><h1>This page is for {role === 'staff' ? 'FaydaVerse reviewers' : 'institutions'}</h1><p>You are signed in as {session.user.name}.</p><div><a class="btn" href={session.user.role === 'staff' ? '/staff' : '/progress'}>Go to your workspace</a></div></div></div>
{/if}
