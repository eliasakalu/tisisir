<script lang="ts">
	import type { Finding, Guide } from '#lib/types.ts';
	import Findings from './Findings.svelte';
	export interface Result { error: string | null; findings: Finding[]; notes: string[]; guide: Guide | null; candidates: string[]; need: string | null }
	let { r, brief = false }: { r: Result; brief?: boolean } = $props();
</script>

{#each r.notes as n (n)}<p class="note bad" role="alert">{n}</p>{/each}
<Findings findings={r.findings} code={r.error} guide={r.guide} {brief} />
{#if r.need}
	<section class="card">
		{#if r.candidates.length}
			<h2><code>{r.error}</code> alone does not name the cause</h2>
			<p>It can mean any of these:</p>
			<ul>{#each r.candidates as c (c)}<li>{c}</li>{/each}</ul>
		{:else}
			<h2>We found no known Fayda error here</h2>
		{/if}
		<p>To find the exact cause, add {r.need}.</p>
	</section>
{/if}

<style>ul { padding-left: 22px; display: grid; gap: 6px; }</style>
