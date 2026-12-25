<script lang="ts">
	import Check from '@lucide/svelte/icons/check';
	import Clock from '@lucide/svelte/icons/clock';
	import Alert from '@lucide/svelte/icons/circle-alert';
	import type { Tone } from '#lib/types.ts';
	import type { Snippet } from 'svelte';
	let { tone = '', children }: { tone?: Tone; children: Snippet } = $props();
</script>

<span class="tag {tone}">
	{#if tone === 'done'}<Check size={14} aria-hidden="true" />{:else if tone === 'wait'}<Clock size={14} aria-hidden="true" />{:else if tone === 'bad'}<Alert size={14} aria-hidden="true" />{/if}
	{@render children()}
</span>
