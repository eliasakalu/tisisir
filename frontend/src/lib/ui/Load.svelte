<script lang="ts" generics="T">
	import type { ApiError } from '#lib/api.svelte.ts';
	let { data, error, retry }: { data: T | null; error: ApiError | null; retry: () => void } = $props();
</script>

{#if error && !data}
	<div class="card" role="alert"><h2>{error.status === 404 ? 'We could not find that' : 'This page did not load'}</h2><p>{error.message}</p><div class="row"><button class="btn" onclick={retry}>Try again</button><a class="btn plain" href="/">Go to the start</a></div></div>
{:else if !data}
	<p class="soft" role="status">Loading</p>
{/if}
