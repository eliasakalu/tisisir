<script lang="ts">
	import type { Finding, Guide } from '#lib/types.ts';
	import Code from './Code.svelte';
	import Diff from './Diff.svelte';
	import Tag from './Tag.svelte';
	let { findings, code = null, guide = null, brief = false }: { findings: Finding[]; code?: string | null; guide?: Guide | null; brief?: boolean } = $props();
</script>

{#each findings as f (f.code + f.title)}
	<article class="card">
		<div class="split"><h2>{f.title}</h2><Tag tone={f.severity === 'error' ? 'bad' : 'wait'}>{f.severity === 'error' ? 'Stops sign-in' : 'Warning'}</Tag></div>
		{#if f.compare}<Diff c={f.compare} />{:else}<p>{f.why}</p>{/if}
		<p><strong>Fix:</strong> {f.fix}</p>
		{#if f.python && f.node}<Code python={f.python} node={f.node} />{/if}
		{#if !brief}
			<details>
				<summary>How we know</summary>
				{#if f.compare}<p>{f.why}</p>{/if}
				<ul>{#each f.evidence as e (e)}<li><code>{e}</code></li>{/each}</ul>
				{#if f.source.label}<p class="small soft">Source: {#if f.source.url}<a href={f.source.url} target="_blank" rel="noopener noreferrer">{f.source.label}</a>{:else}{f.source.label}{/if}</p>{/if}
			</details>
		{/if}
	</article>
{/each}
{#if guide && code && !brief}
	<section class="card">
		<h2>Steps to clear <code>{code}</code></h2>
		<p>{guide.means}</p>
		<ol>{#each guide.steps as s (s)}<li>{s}</li>{/each}</ol>
	</section>
{/if}

<style>
	details { display: grid; gap: 10px; }
	summary { cursor: pointer; font-weight: 600; color: var(--accent); min-height: 32px; }
	ul, ol { padding-left: 22px; display: grid; gap: 7px; margin-block: 8px; }
	ol { margin: 0; }
</style>
