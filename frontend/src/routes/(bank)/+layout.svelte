<script lang="ts">
	import type { Snippet } from 'svelte';
	import Guard from '#lib/ui/Guard.svelte';
	let { children }: { children: Snippet } = $props();
</script>

<Guard role="partner">{@render children()}</Guard>
