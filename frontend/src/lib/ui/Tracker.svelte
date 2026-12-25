<script lang="ts">
	import FileText from '@lucide/svelte/icons/file-text';
	import UserCheck from '@lucide/svelte/icons/user-check';
	import Code from '@lucide/svelte/icons/code-xml';
	import Rocket from '@lucide/svelte/icons/radio-tower';
	import Check from '@lucide/svelte/icons/check';
	import Minus from '@lucide/svelte/icons/minus';
	import type { Stage, StageKey, Tracker } from '#lib/types.ts';
	import { stateWord } from '#lib/words.ts';
	let { t, selected = $bindable('documents') }: { t: Tracker; selected?: StageKey } = $props();
	const icons = { documents: FileText, review: UserCheck, build: Code, launch: Rocket };
	const built = $derived(t.build.state === 'done');
	const reviewed = $derived(t.review.state === 'done');
</script>

{#snippet tile(s: Stage, Icon: typeof FileText)}
	<button type="button" class={['tile glass', s.state, { late: s.late }]} aria-pressed={selected === s.key} onclick={() => (selected = s.key)}>
		<span class="top"><Icon size={22} aria-hidden="true" /><span class="state">{s.late ? 'Late' : stateWord[s.state]}</span></span>
		<strong>{s.name}</strong>
		<span class="sub">{s.note}</span>
		<svg class="meter" viewBox="0 0 100 4" preserveAspectRatio="none" aria-hidden="true"><rect width="100" height="4" class="base" /><rect width={s.share * 100} height="4" class="fill" /></svg>
	</button>
{/snippet}

<ol class="grid" aria-label="Progress">
	<li>{@render tile(t.documents, icons.documents)}</li>
	<li class={['link', { on: t.documents.state === 'done' }]} aria-hidden="true"></li>
	<li>{@render tile(t.review, icons.review)}</li>
	<li>{@render tile(t.build, icons.build)}</li>
	<li class={['link', { on: built }]} aria-hidden="true"></li>
	<li>
		<ul class="four" aria-label="Test checks">
			{#each t.checks as c (c.key)}
				<li class={{ ok: c.done }}>{#if c.done}<Check size={18} aria-hidden="true" />{:else}<Minus size={18} aria-hidden="true" />{/if}<span>{c.name}<span class="sr">{c.done ? ', done' : ', to do'}</span></span></li>
			{/each}
		</ul>
	</li>
	<li class="join" aria-hidden="true"><i class={['a', { on: reviewed }]}></i><i class={['b', { on: built }]}></i><i class={['c', { on: reviewed && built }]}></i></li>
	<li class="live">{@render tile(t.launch, icons.launch)}</li>
</ol>

<style>
	.grid { list-style: none; padding: 0; display: grid; grid-template-columns: 1fr 34px 1fr 50px 1fr; row-gap: 26px; align-items: center; }
	.tile { width: 100%; aspect-ratio: 1; display: flex; flex-direction: column; align-items: flex-start; text-align: left; padding: 16px; transition: background 0.18s, border-color 0.18s, box-shadow 0.18s; }
	.tile:hover { background: #fff; }
	.tile[aria-pressed='true'] { background: #fff; border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent), var(--lift); }
	.top { width: 100%; display: flex; justify-content: space-between; align-items: center; gap: 6px; color: var(--soft); }
	.state { font-size: 0.86rem; font-weight: 650; }
	.tile strong { margin-top: auto; font-size: 1.12rem; line-height: 1.2; letter-spacing: -0.012em; }
	.sub { color: var(--soft); font-size: 0.92rem; margin-top: 2px; }
	.meter { width: 100%; height: 4px; margin-top: 12px; border-radius: 2px; }
	.base { fill: #dbe3ea; }
	.fill { fill: var(--accent); transition: width 0.4s; }
	.done .top { color: var(--done); }
	.done .fill { fill: #1c8a53; }
	.you .top, .ready .top, .progress .top { color: var(--accent); }
	.reviewer .top { color: var(--wait); }
	.reviewer .fill { fill: #b87a08; }
	.late .top { color: var(--bad); }
	.locked { border-style: dashed; box-shadow: none; }
	.link { height: 3px; background: #ccd6de; transition: background 0.4s; }
	.link.on, .join .on { background: #1c8a53; }
	.four { list-style: none; padding: 0; aspect-ratio: 1; display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
	.four li { border: 1px solid var(--glass-edge); border-radius: 9px; background: var(--glass); padding: 11px; display: flex; flex-direction: column; justify-content: space-between; font-size: 0.88rem; line-height: 1.25; color: var(--soft); min-width: 0; }
	.four .ok { border-color: #8accaa; background: #fff; color: var(--ink); }
	.four .ok :global(svg) { color: var(--done); }
	.join { grid-column: 4; grid-row: 1 / 3; align-self: center; position: relative; width: 100%; height: calc(50% + 13px); }
	.join i { position: absolute; transition: background 0.4s; background: #ccd6de; }
	.a, .b { left: 0; width: 25px; height: 3px; }
	.a { top: 0; }
	.b { bottom: 0; }
	.a::after, .b::after { content: ''; position: absolute; right: 0; width: 3px; height: calc((100cqh) / 2); background: inherit; }
	.c { left: 22px; right: 0; top: calc(50% - 1.5px); height: 3px; }
	.join { container-type: size; }
	.a::after { top: 0; height: 50cqh; }
	.b::after { bottom: 0; height: 50cqh; }
	.live { grid-column: 5; grid-row: 1 / 3; }
	@media (max-width: 720px) {
		.grid { grid-template-columns: 1fr 16px 1fr; row-gap: 16px; }
		.join { display: none; }
		.live { grid-column: 1 / 4; grid-row: auto; }
		.live .tile { aspect-ratio: auto; min-height: 128px; }
		.tile { padding: 13px; }
		.four { gap: 8px; }
		.four li { padding: 9px; font-size: 0.86rem; }
	}
</style>
