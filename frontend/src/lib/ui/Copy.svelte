<script lang="ts">
	import Check from '@lucide/svelte/icons/check';
	import CopyIcon from '@lucide/svelte/icons/copy';
	let { text, label = 'Copy' }: { text: string; label?: string } = $props();
	let state = $state<'idle' | 'done' | 'failed'>('idle');
	async function copy() {
		try {
			await navigator.clipboard.writeText(text);
			state = 'done';
		} catch {
			// Older browsers and plain http pages have no clipboard access. This older way still works there.
			const t = Object.assign(document.createElement('textarea'), { value: text });
			t.style.position = 'fixed';
			document.body.append(t);
			t.select();
			state = document.execCommand('copy') ? 'done' : 'failed';
			t.remove();
		}
		setTimeout(() => (state = 'idle'), 1800);
	}
</script>

<button type="button" onclick={copy}>
	{#if state === 'done'}<Check size={16} aria-hidden="true" />{:else}<CopyIcon size={16} aria-hidden="true" />{/if}
	<span aria-live="polite">{state === 'done' ? 'Copied' : state === 'failed' ? 'Select and copy' : label}</span>
</button>

<style>
	button { display: inline-flex; align-items: center; gap: 7px; min-height: 40px; padding: 6px 12px; border-radius: 8px; border: 1px solid #b9c6d0; background: #fff; color: var(--accent); font-weight: 600; font-size: 0.92rem; white-space: nowrap; }
	button:hover { border-color: var(--accent); background: var(--accent-mist); }
</style>
