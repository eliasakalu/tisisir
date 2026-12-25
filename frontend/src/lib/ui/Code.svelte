<script module lang="ts">
	// The language stays the same on every page once chosen.
	let lang = $state<'python' | 'node'>('python');
	try { if (localStorage.getItem('lang') === 'node') lang = 'node'; } catch { /* storage may be blocked */ }
</script>

<script lang="ts">
	import Copy from './Copy.svelte';
	let { python, node }: { python: string; node: string } = $props();
	const names = { python: 'Python', node: 'Node.js' };
	function pick(k: 'python' | 'node') {
		lang = k;
		try { localStorage.setItem('lang', k); } catch { /* fine without it */ }
	}
</script>

<div class="code">
	<div class="bar">
		<div class="pick" role="group" aria-label="Language">
			{#each ['python', 'node'] as const as k (k)}
				<button type="button" aria-pressed={lang === k} onclick={() => pick(k)}>{names[k]}</button>
			{/each}
		</div>
		<Copy text={lang === 'python' ? python : node} label="Copy code" />
	</div>
	<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
	<pre tabindex="0" aria-label="{names[lang]} code"><code>{lang === 'python' ? python : node}</code></pre>
</div>

<style>
	.code { border: 1px solid var(--rule); border-radius: 10px; overflow: hidden; background: #fff; min-width: 0; }
	.bar { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 8px 8px 10px; border-bottom: 1px solid var(--rule); }
	.pick { display: flex; gap: 2px; }
	.pick button { border: 0; background: none; padding: 8px 12px; border-radius: 7px; font-weight: 600; font-size: 0.92rem; color: var(--soft); min-height: 40px; }
	.pick button:hover { background: var(--mist); }
	.pick [aria-pressed='true'] { background: var(--accent-mist); color: var(--accent); }
	pre { margin: 0; padding: 16px; overflow-x: auto; background: var(--mist); font-size: 0.92rem; line-height: 1.65; }
	pre code { overflow-wrap: normal; }
	pre:focus-visible { outline-offset: -3px; }
</style>
