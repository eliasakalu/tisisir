<script lang="ts">
	import type { Compare } from '#lib/types.ts';
	let { c }: { c: Compare } = $props();
	// Mark only the part of the expected value that the sent value does not share.
	const parts = $derived.by(() => {
		const a = c.sent ?? '', b = c.expected;
		let i = 0;
		while (i < a.length && i < b.length && a[i] === b[i]) i++;
		let j = 0;
		while (j < a.length - i && j < b.length - i && a[a.length - 1 - j] === b[b.length - 1 - j]) j++;
		return { sent: [a.slice(0, i), a.slice(i, a.length - j), a.slice(a.length - j)], want: [b.slice(0, i), b.slice(i, b.length - j), b.slice(b.length - j)] };
	});
</script>

<div class="diff">
	<div class="sent">
		<h3>You sent <code>{c.name}</code></h3>
		{#if c.sent === null}<p>Nothing. The field is missing.</p>{:else}<code>{parts.sent[0]}{#if parts.sent[1]}<del>{parts.sent[1]}</del>{/if}{parts.sent[2]}</code>{/if}
	</div>
	<div class="want">
		<h3>Fayda expects</h3>
		<code>{parts.want[0]}{#if parts.want[1]}<ins>{parts.want[1]}</ins>{/if}{parts.want[2]}</code>
	</div>
</div>

<style>
	.diff { display: grid; grid-template-columns: 1fr 1fr; border: 1px solid var(--rule); border-radius: 10px; overflow: hidden; background: #fff; }
	.diff > div { padding: 15px 16px; min-width: 0; display: grid; gap: 7px; align-content: start; }
	.want { border-left: 1px solid var(--rule); }
	h3 { font-size: 0.94rem; }
	.sent h3 { color: var(--bad); }
	.want h3 { color: var(--done); }
	del { text-decoration: none; background: var(--bad-mist); color: var(--bad); border-radius: 3px; }
	ins { text-decoration: none; background: #cfeedd; color: #07502b; border-radius: 3px; font-weight: 650; }
	@media (max-width: 640px) { .diff { grid-template-columns: 1fr; } .want { border-left: 0; border-top: 1px solid var(--rule); } }
</style>
